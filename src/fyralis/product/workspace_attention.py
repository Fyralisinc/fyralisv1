"""Signed personal inbox derived from native requests and source-backed cases."""

from __future__ import annotations

import asyncio
import hashlib
import re
from collections.abc import Callable, Iterator, Mapping
from contextlib import nullcontext
from datetime import date
from typing import TYPE_CHECKING, Annotated, Any, Literal, cast

from pydantic import AwareDatetime, Field

from fyralis.app import StaffChannel
from fyralis.execution import StaffPresetName, WorkFrame
from fyralis.foundation import Contract, ObjectId, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp
from fyralis.product.dealer_order_journeys import DealerOrderJourney
from fyralis.product.record_followups import FollowUpAttention
from fyralis.tools import canonical_json

if TYPE_CHECKING:
    from psycopg import Connection

    from fyralis.app import DecisionService, StaffQuestions
    from fyralis.execution import WorkService
    from fyralis.product.gateway_application import ASGIReceive, ASGISend
    from fyralis.product.record_followups import FollowUpView
    from fyralis.product.workflow_workspace import WorkflowWorkspace


class DecisionTarget(Contract):
    kind: Literal["decision"] = "decision"
    decision_id: str


class QuestionTarget(Contract):
    kind: Literal["staff_question"] = "staff_question"
    question_id: str
    channel: StaffChannel


class WorkTarget(Contract):
    kind: Literal["work"] = "work"
    work_id: str


class CaseTarget(Contract):
    kind: Literal["case"] = "case"
    workflow: StaffPresetName
    case_id: str
    subscription_id: str


class RecordFollowUpTarget(Contract):
    kind: Literal["record_follow_up"] = "record_follow_up"
    follow_up_id: str
    workflow: StaffPresetName
    direction: Literal["received", "sent"]
    due_date: date
    latest_update_id: str | None = Field(default=None, exclude_if=lambda value: value is None)


class AttentionItem(Contract):
    item_id: str
    target: Annotated[
        DecisionTarget | QuestionTarget | WorkTarget | CaseTarget | RecordFollowUpTarget,
        Field(discriminator="kind"),
    ]
    title: str
    detail: str | None = None
    due_at: AwareDatetime | None = None
    state: Literal[
        "unresolved",
        "reply_received",
        "decision_recorded",
        "follow_up_requested",
        "follow_up_accepted",
        "follow_up_updated",
    ] = "unresolved"
    unread: bool = True
    follow_up: FollowUpAttention | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )


class AttentionInbox(Contract):
    items: tuple[AttentionItem, ...]
    dealer_order_journeys: tuple[DealerOrderJourney, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )


class AttentionRead(Contract):
    item_id: str
    unread: Literal[False] = False


def _digest(parts: object) -> str:
    return hashlib.sha256(canonical_json(parts).encode()).hexdigest()


def _item_id(kind: str, *parts: object) -> str:
    return _digest([kind, *parts])


class WorkspaceAttention:
    def __init__(
        self,
        *,
        connect: Callable[[], Connection[Any]],
        actor_object_id: ObjectId | None,
        decisions: DecisionService | None,
        staff_questions: StaffQuestions | None,
        work: WorkService | None,
        workspace: WorkflowWorkspace | None = None,
        web_staff_questions: StaffQuestions | None = None,
        record_followups: Callable[
            [PrincipalContext], tuple[tuple[FollowUpView, FollowUpAttention | None], ...]
        ]
        | None = None,
    ) -> None:
        self.connect = connect
        self.actor_object_id = actor_object_id
        self.decisions = decisions
        self.work = work
        self.workspace = workspace
        self.record_followups = record_followups
        self.mailboxes = tuple(m for m in (web_staff_questions, staff_questions) if m is not None)

    def _questions(self, principal: PrincipalContext) -> Iterator[AttentionItem]:
        for mailbox in self.mailboxes:
            threads = mailbox.attention_threads(principal)
            reply_events = {
                _digest([q.question_id, q.recipient, message_id]): q.question_id
                for q, reply_ids in threads
                for message_id in reply_ids
            }
            # A consumed expectation and delivery are committed with the Work transition.
            # Only ask for exact event IDs derived from this recipient's own conversation.
            delivered = set()
            if reply_events:
                with self.connect() as db:
                    delivered = {
                        reply_events[event_id]
                        for (event_id,) in db.execute(
                            """SELECT native_event_id FROM tool_execution.provider_event_inbox
                               WHERE tenant_id=%s AND status='delivered' AND work_id IS NOT NULL
                               AND native_event_id=ANY(%s)
                               AND payload_json::jsonb->>'actor_id'=%s
                               AND payload_json::jsonb->>'conversation_id'=%s""",
                            (
                                str(principal.tenant_id),
                                list(reply_events),
                                str(principal.principal_id),
                                mailbox.resource_id(str(principal.principal_id)),
                            ),
                        )
                    }
            for q, reply_ids in threads:
                if q.question_id not in delivered:
                    yield AttentionItem(
                        item_id=_item_id("staff_question", q.question_id),
                        target=QuestionTarget(question_id=q.question_id, channel=q.channel),
                        title=q.question,
                        detail=f"From {q.owner_id}",
                        state="reply_received" if reply_ids else "unresolved",
                    )

    def _follow_ups(self, principal: PrincipalContext) -> Iterator[AttentionItem]:
        if self.record_followups is None:
            return
        rows = sorted(
            self.record_followups(principal),
            key=lambda entry: (
                entry[1].days_overdue if entry[1] and entry[0].status == "requested" else 0,
                entry[0].updated_at or entry[0].accepted_at or entry[0].requested_at,
            ),
            reverse=True,
        )
        for row, follow_up in rows:
            received = row.owner_id == str(principal.principal_id)
            direction: Literal["received", "sent"] = "received" if received else "sent"
            accepted = row.status == "accepted"
            latest_update = row.latest_update_id if not received else None
            # Each new acknowledgement or update is unread for the requester.
            # Keep the owner's original read receipt throughout the conversation.
            event = "issued" if received or not accepted else "accepted"
            state: Literal["follow_up_accepted", "follow_up_requested", "follow_up_updated"] = (
                "follow_up_accepted" if accepted else "follow_up_requested"
            )
            detail = f"Requested by {row.requester_label}"
            if latest_update:
                event = "update:" + latest_update
                state = "follow_up_updated"
                detail = f"Update from {row.owner_label}"
            elif not received:
                detail = (
                    f"Accepted by {row.owner_label}"
                    if accepted
                    else f"Waiting for {row.owner_label}"
                )
            yield AttentionItem(
                item_id=_item_id("record_follow_up", row.id, direction, event),
                target=RecordFollowUpTarget(
                    follow_up_id=row.id,
                    workflow=row.workflow,
                    direction=direction,
                    due_date=row.due_date,
                    latest_update_id=latest_update,
                ),
                title=row.record_label,
                detail=detail,
                state=state,
                unread=received or accepted,
                follow_up=follow_up,
            )

    def _cases(
        self, principal: PrincipalContext
    ) -> Iterator[tuple[AttentionItem, tuple[str, ...]]]:
        if self.workspace is None:
            return
        index = self.workspace.index(principal)
        for workflow in index.workflows:
            for subscription in workflow.subscriptions:
                sid = subscription.subscription_id
                try:
                    cases = self.workspace.attention_cases(principal, workflow.kind, sid)
                except (LookupError, PermissionError):
                    continue
                for case in sorted(cases, key=lambda case: (case.due_at is None, case.due_at)):
                    yield (
                        AttentionItem(
                            item_id=_item_id(
                                "case",
                                sid,
                                case.case_id,
                                case.basis_revision,
                                case.due_at.isoformat() if case.due_at else None,
                            ),
                            target=CaseTarget(
                                workflow=workflow.kind,
                                case_id=case.case_id,
                                subscription_id=sid,
                            ),
                            title=" · ".join(case.key),
                            detail=f"Waiting for {case.next_actor}" if case.next_actor else None,
                            due_at=case.due_at,
                        ),
                        case.work_ids,
                    )

    def _work_items(
        self, principal: PrincipalContext, visible_decisions: set[str]
    ) -> Iterator[tuple[AttentionItem | None, str]]:
        if self.work is None:
            return
        now = self.work.runner.clock.now()
        for status in ("waiting", "needs_attention"):
            cursor = None
            while True:
                page = cast(
                    dict[str, Any],
                    self.work.list(principal, status=status, cursor=cursor, saved_only=True),
                )
                for raw in page["items"]:
                    work = WorkFrame.model_validate_json(canonical_json(raw))
                    revision: str | int
                    wait = work.wait
                    if work.status == "waiting":
                        if (
                            wait is None
                            or wait.reason != "human_decision"
                            or min(wait.expires_at, work.request.deadline) <= now
                        ):
                            continue
                        if wait.native_decision_id is not None:
                            # An open native decision already has a single actor-addressed row.
                            # Keep the exact decision visible between choice and Work continuation.
                            if wait.native_decision_id in visible_decisions:
                                yield None, work.request.command_id
                            else:
                                pending = self._recorded_choice(principal, wait.native_decision_id)
                                if pending is not None:
                                    yield pending, work.request.command_id
                            continue
                        revision = wait.key
                    elif work.status == "needs_attention":
                        revision = work.version
                        wait = None
                    else:
                        continue
                    yield (
                        AttentionItem(
                            item_id=_item_id("work", work.request.command_id, revision),
                            target=WorkTarget(work_id=work.request.command_id),
                            title=wait.question if wait else work.request.outcome,
                            detail="Your response is needed" if wait else "Work needs a review",
                            due_at=min(wait.expires_at, work.request.deadline) if wait else None,
                        ),
                        work.request.command_id,
                    )
                cursor = page["next_cursor"]
                if cursor is None:
                    break

    def _recorded_choice(
        self, principal: PrincipalContext, decision_id: str
    ) -> AttentionItem | None:
        if self.actor_object_id is None or self.decisions is None:
            return None
        try:
            decision = self.decisions.get(principal, decision_id)
        except PermissionError:
            return None
        if decision.status != "committed" or decision.committed_by != self.actor_object_id:
            return None
        return AttentionItem(
            item_id=_item_id("decision", decision.decision_id),
            target=DecisionTarget(decision_id=decision.decision_id),
            title=decision.question,
            state="decision_recorded",
        )

    def _items(self, principal: PrincipalContext) -> tuple[AttentionItem, ...]:
        items = []
        visible_decisions = set()
        if self.actor_object_id is not None and self.decisions is not None:
            queue = self.decisions.waiting_on_you(principal, actor_object_id=self.actor_object_id)
            for request in queue.items:
                if request.user_object_id != self.actor_object_id:
                    continue
                visible_decisions.add(request.item_id)
                items.append(
                    AttentionItem(
                        item_id=_item_id("decision", request.item_id),
                        target=DecisionTarget(decision_id=request.item_id),
                        title=request.title,
                        detail=request.why,
                    )
                )
        follow_ups = tuple(self._follow_ups(principal))
        items.extend(
            item
            for item in follow_ups
            if item.state == "follow_up_requested"
            and cast(RecordFollowUpTarget, item.target).direction == "received"
        )
        items.extend(
            item
            for item in follow_ups
            if cast(RecordFollowUpTarget, item.target).direction == "sent"
        )
        questions = tuple(self._questions(principal))
        items.extend(item for item in questions if item.state == "unresolved")
        work_ids = set()
        for item, work_id in self._work_items(principal, visible_decisions):
            work_ids.add(work_id)
            if item is not None:
                items.append(item)
        items.extend(
            item
            for item, represented_work in self._cases(principal)
            if not work_ids.intersection(represented_work)
        )
        items.extend(
            item
            for item in follow_ups
            if item.state == "follow_up_accepted"
            and cast(RecordFollowUpTarget, item.target).direction == "received"
        )
        items.extend(item for item in questions if item.state == "reply_received")
        return tuple({item.item_id: item for item in items}.values())

    def read(self, principal: PrincipalContext) -> AttentionInbox:
        service = self.workspace.cases if self.workspace is not None else None
        with service.workspace_read_authority(principal) if service is not None else nullcontext():
            items = self._items(principal)
            journeys = self.workspace.dealer_order_journeys(principal) if self.workspace else ()
        if not items:
            return AttentionInbox(items=(), dealer_order_journeys=journeys)
        with self.connect() as db:
            receipts = {
                receipt.removeprefix("attention:")
                for (receipt,) in db.execute(
                    """SELECT notification_id FROM semantic_runs.product_notification_reads
                       WHERE tenant_id=%s AND principal_id=%s AND notification_id=ANY(%s)""",
                    (
                        str(principal.tenant_id),
                        str(principal.principal_id),
                        ["attention:" + item.item_id for item in items],
                    ),
                )
            }
        return AttentionInbox(
            items=tuple(
                item.model_copy(update={"unread": False}) if item.item_id in receipts else item
                for item in items
            ),
            dealer_order_journeys=journeys,
        )

    def mark_read(self, principal: PrincipalContext, item_id: str) -> AttentionRead:
        if not any(item.item_id == item_id for item in self._items(principal)):
            raise LookupError("This attention item is no longer available")
        with self.connect() as db:
            db.execute(
                """INSERT INTO semantic_runs.product_notification_reads
                       (tenant_id, principal_id, notification_id) VALUES (%s, %s, %s)
                   ON CONFLICT DO NOTHING""",
                (str(principal.tenant_id), str(principal.principal_id), "attention:" + item_id),
            )
        return AttentionRead(item_id=item_id)


async def attention_response(
    attention: WorkspaceAttention,
    principal: PrincipalContext | None,
    scope: Mapping[str, Any],
    receive: ASGIReceive,
    send: ASGISend,
) -> None:
    respond = ProductAskHttpApp._send
    if principal is None:
        await respond(send, 401, {"error": "authentication_required"})
        return
    method, path = scope["method"], scope["path"]
    match = re.fullmatch(r"/workspace/attention/([a-f0-9]{64})/read", path)
    result: AttentionInbox | AttentionRead
    try:
        if path == "/workspace/attention" and method == "GET":
            result = await asyncio.to_thread(attention.read, principal)
        elif match and method == "POST":
            result = await asyncio.to_thread(attention.mark_read, principal, match[1])
        else:
            await respond(send, 404, {"error": "attention_item_unavailable"})
            return
    except PermissionError:
        await respond(send, 403, {"error": "attention_access_denied"})
        return
    except LookupError:
        await respond(send, 404, {"error": "attention_item_unavailable"})
        return
    await respond(send, 200, result.model_dump(mode="json"))
