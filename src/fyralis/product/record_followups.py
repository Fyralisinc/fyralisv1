"""Issue and read explicit staff handoffs on the signed, reviewed workflow record."""

import asyncio
import re
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, ValidationError

from fyralis.app.record_followups import (
    FollowUpConflict,
    FollowUpRecord,
    FollowUpSource,
    FollowUpUpdateCommand,
    IssueFollowUp,
    RecordFollowUps,
)
from fyralis.app.staff_case_activation import ReviewPending
from fyralis.execution.operating_inputs import StaffPresetName
from fyralis.foundation import Contract, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp
from fyralis.product.staff_cases import _workspace_query
from fyralis.product.workflow_workspace import WorkflowWorkspace, WorkflowWorkspaceDetail
from fyralis.product.workflow_workspace_domains import DomainRecord
from fyralis.tools import ToolRejected

Key = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]


class RecordSelection(Contract):
    workflow: StaffPresetName
    subscription_id: Key
    case_id: Key


class RequestFollowUp(RecordSelection, IssueFollowUp):
    snapshot_id: Key


class FollowUpUpdateView(Contract):
    id: str
    author_id: str
    author_label: str
    text: Annotated[str, Field(min_length=1, max_length=1000)]
    posted_at: AwareDatetime


class FollowUpView(Contract):
    id: str
    workflow: StaffPresetName
    subscription_id: str | None
    case_id: str | None
    record_label: str
    owner_id: str
    owner_label: str
    requester_id: str
    requester_label: str
    due_date: date
    requested_at: AwareDatetime
    accepted_at: AwareDatetime | None
    instruction: str | None
    status: Literal["requested", "accepted"]
    can_accept: bool
    can_update: bool
    latest_update_id: str | None
    updated_at: AwareDatetime | None
    updates: Annotated[tuple[FollowUpUpdateView, ...], Field(max_length=50)]


class FollowUpOwner(Contract):
    id: str
    label: str


class FollowUpContext(Contract):
    eligible: bool
    owners: tuple[FollowUpOwner, ...]
    follow_up: FollowUpView | None
    snapshot_id: str


def _eligible(detail: WorkflowWorkspaceDetail, record: DomainRecord) -> bool:
    if (
        detail.stale
        or not record.in_current_cohort
        or not detail.monitor
        or detail.monitor.state in {"paused", "disabled"}
    ):
        return False
    if detail.kind == "collections" or record.reason or record.status == "unknown":
        return True
    # Partial fulfillment and unsigned quantities identify missing evidence even
    # when a valid original exists for part of the shipment.
    if detail.kind == "orders":
        return record.status in {
            "partial",
            "awaiting_clearance",
            "awaiting_acceptance",
            "approved_quantity_fulfilled",
        }
    cells = {cell.id: cell.value for cell in record.cells}
    if detail.kind == "dispatch":
        return record.status == "missing_receipt" or (
            record.status == "mismatch" and Decimal(cells.get("awaiting_acceptance") or "0") > 0
        )
    if detail.kind == "lost_sales":
        return record.status == "decline" and cells.get("later_posted") is None
    return False


class WorkspaceFollowUps:
    def __init__(self, workspace: WorkflowWorkspace, store: RecordFollowUps):
        self.workspace = workspace
        self.store = store

    def _record(self, principal: PrincipalContext, selection: RecordSelection):
        detail = self.workspace.detail(
            principal,
            selection.workflow,
            subscription_id=selection.subscription_id,
            case_id=selection.case_id,
        )
        record = detail.selected_record
        if detail.stale:
            raise ReviewPending("Refresh the record before checking the follow-up.")
        if (
            not detail.snapshot_id
            or record is None
            or not any(ref.evidence_id and ref.row_numbers for ref in record.source_refs)
        ):
            raise LookupError("This source record is unavailable.")
        return detail, record

    def _issued_selection(self, principal, item, visible_by_subscription=None):
        basis = self.store.basis(principal, item.follow_up_id)
        selection = RecordSelection(
            workflow=basis.workflow,
            subscription_id=basis.subscription_id,
            case_id=basis.case_id,
        )
        if visible_by_subscription is None:
            _, record = self._record(principal, selection)
            visible = record.key == basis.record_key
        else:
            # Read current row membership once per subscription during this inbox
            # request. No source view or authorization survives the HTTP request.
            scope = (selection.workflow, selection.subscription_id)
            if scope not in visible_by_subscription:
                overview = self.workspace.detail(
                    principal,
                    selection.workflow,
                    subscription_id=selection.subscription_id,
                )
                visible_by_subscription[scope] = {
                    (selector, record.key)
                    for record in (
                        overview.domain.records if overview.domain and not overview.stale else ()
                    )
                    if any(ref.evidence_id and ref.row_numbers for ref in record.source_refs)
                    for selector in (record.id, record.source_record_id)
                }
            visible = (selection.case_id, basis.record_key) in visible_by_subscription[scope]
            if not visible:
                # The source row may still exist outside the bounded overview.
                _, record = self._record(principal, selection)
                visible = record.key == basis.record_key
        if not visible:
            raise LookupError("This source record is unavailable.")
        return selection

    def attention(self, principal: PrincipalContext) -> tuple[FollowUpView, ...]:
        visible = [self._view(principal, item) for item in self.store.inbox(principal)]
        current_rows = {}
        for item in self.store.issued(principal):
            try:
                selection = self._issued_selection(principal, item, current_rows)
            except (PermissionError, LookupError, ReviewPending, ToolRejected):
                continue
            visible.append(self._view(principal, item, selection))
        return tuple(visible)

    def _view(self, principal, item, selection=None, *, with_updates=False) -> FollowUpView:
        updates = (
            self.store.updates(principal, item.follow_up_id)
            if with_updates and item.latest_update_id is not None
            else ()
        )
        return FollowUpView(
            id=item.follow_up_id,
            workflow=item.workflow,
            subscription_id=selection.subscription_id if selection else None,
            case_id=selection.case_id if selection else None,
            record_label=item.record_label,
            owner_id=item.owner_id,
            owner_label=self.store.mailbox.display_name(item.owner_id),
            requester_id=item.requested_by,
            requester_label=self.store.mailbox.display_name(item.requested_by),
            due_date=item.due_date,
            requested_at=item.requested_at,
            accepted_at=item.accepted_at,
            instruction=item.instruction,
            status=item.status,
            can_accept=str(principal.principal_id) == item.owner_id and item.status == "requested",
            can_update=str(principal.principal_id) == item.owner_id and item.status == "accepted",
            latest_update_id=updates[-1].update_id if updates else item.latest_update_id,
            updated_at=updates[-1].posted_at if updates else item.updated_at,
            updates=tuple(
                FollowUpUpdateView(
                    id=update.update_id,
                    author_id=update.author_id,
                    author_label=self.store.mailbox.display_name(update.author_id),
                    text=update.text,
                    posted_at=update.posted_at,
                )
                for update in updates
            ),
        )

    def context(self, principal, selection: RecordSelection) -> FollowUpContext:
        owners = self.store.owners(principal)
        detail, record = self._record(principal, selection)
        item = self.store.for_record(
            principal, selection.workflow, selection.subscription_id, record.key
        )
        eligible = _eligible(detail, record)
        return FollowUpContext(
            eligible=eligible,
            snapshot_id=detail.snapshot_id,
            owners=tuple(
                FollowUpOwner(id=x, label=self.store.mailbox.display_name(x)) for x in owners
            )
            if eligible
            else (),
            follow_up=self._view(principal, item, selection, with_updates=True) if item else None,
        )

    def issue(self, principal, request: RequestFollowUp) -> FollowUpView:
        owners = self.store.owners(principal)
        if request.owner_id not in owners:
            raise ValueError("Choose a staff owner from the list.")
        detail, record = self._record(principal, request)
        if detail.snapshot_id != request.snapshot_id or not _eligible(detail, record):
            raise FollowUpConflict(
                "The record changed or is paused. Reopen it to see the current position."
            )
        target = FollowUpRecord(
            workflow=request.workflow,
            subscription_id=request.subscription_id,
            # Source IDs stay stable when a monitored case materializes on this row.
            case_id=record.source_record_id,
            record_key=record.key,
            record_label=record.label,
            snapshot_id=request.snapshot_id,
            source_refs=tuple(
                FollowUpSource.model_validate(ref.model_dump())
                for ref in record.source_refs
                if ref.evidence_id and ref.row_numbers
            ),
        )
        command = IssueFollowUp.model_validate(
            request.model_dump(include=set(IssueFollowUp.model_fields))
        )
        return self._view(
            principal, self.store.issue(principal, target, command), request, with_updates=True
        )

    def read(self, principal, follow_up_id: str) -> FollowUpView:
        item = self.store.read(principal, follow_up_id)
        selection = (
            self._issued_selection(principal, item)
            if item.requested_by == str(principal.principal_id)
            else None
        )
        return self._view(principal, item, selection, with_updates=True)

    def accept(self, principal, follow_up_id: str) -> FollowUpView:
        return self._view(principal, self.store.accept(principal, follow_up_id), with_updates=True)

    def add_update(self, principal, follow_up_id, command: FollowUpUpdateCommand) -> FollowUpView:
        self.store.add_update(principal, follow_up_id, command)
        return self.read(principal, follow_up_id)


def _validation_message(error: ValidationError) -> str:
    fields = {issue["loc"][0] for issue in error.errors() if issue["loc"]}
    if "due_date" in fields:
        return "Choose a valid due date."
    if "owner_id" in fields:
        return "Choose a staff owner from the list."
    if "text" in fields:
        return "Write an update of 1 to 1,000 characters."
    if "instruction" in fields:
        return "Keep the instruction to 500 characters or fewer."
    return "Check the record and request details."


async def follow_up_response(service, principal, scope, receive, send):
    respond = ProductAskHttpApp._send
    if principal is None:
        await respond(send, 401, {"error": "authentication_required"})
        return
    if service is None:
        await respond(send, 403, {"error": "follow_up_access_denied"})
        return
    path = scope["path"].removeprefix("/workspace/follow-ups/")
    method = scope["method"]
    try:
        if path == "record" and method == "GET":
            values = _workspace_query(scope, set(RecordSelection.model_fields))
            selection = RecordSelection.model_validate(values)
            result = await asyncio.to_thread(service.context, principal, selection)
        elif path == "record" and method == "POST":
            body = await ProductAskHttpApp._body(receive)
            if body is None:
                await respond(send, 413, {"error": "request_too_large"})
                return
            request = RequestFollowUp.model_validate_json(body)
            result = await asyncio.to_thread(service.issue, principal, request)
        elif re.fullmatch("[0-9a-f]{64}", path) and method == "GET":
            result = await asyncio.to_thread(service.read, principal, path)
        elif re.fullmatch("[0-9a-f]{64}/(accept|updates)", path) and method == "POST":
            body = await ProductAskHttpApp._body(receive)
            if body is None:
                await respond(send, 413, {"error": "request_too_large"})
                return
            follow_up_id, action = path.split("/")
            if action == "accept":
                Contract.model_validate_json(body or b"{}")
                result = await asyncio.to_thread(service.accept, principal, follow_up_id)
            else:
                command = FollowUpUpdateCommand.model_validate_json(body)
                result = await asyncio.to_thread(
                    service.add_update, principal, follow_up_id, command
                )
        else:
            await respond(send, 404, {"error": "follow_up_unavailable"})
            return
    except (PermissionError, ToolRejected):
        await respond(send, 403, {"error": "follow_up_access_denied"})
        return
    except LookupError:
        await respond(send, 404, {"error": "follow_up_unavailable"})
        return
    except (FollowUpConflict, ReviewPending) as error:
        await respond(send, 409, {"error": "follow_up_conflict", "detail": str(error)[:500]})
        return
    except ValidationError as error:
        await respond(
            send, 422, {"error": "invalid_follow_up", "detail": _validation_message(error)}
        )
        return
    except ValueError as error:
        await respond(send, 422, {"error": "invalid_follow_up", "detail": str(error)[:500]})
        return
    await respond(send, 200, result.model_dump(mode="json"))
