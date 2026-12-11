"""Finite host intake from confirmed native Slack reads into the existing Work inbox."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal

from pydantic import TypeAdapter

from fyralis.connectors import SlackDmRecord, SlackDmThread, Timestamp, UserId
from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.execution import WorkFrame, WorkInput, WorkWait
from fyralis.execution import settle_result
from fyralis.execution import ExternalEvent, ExternalExpectation, WorkEventService
from fyralis.execution import operation_id
from fyralis.execution import WorkConflict
from fyralis.foundation import AccessLabel, Contract, EvidenceId, PrincipalContext, SourceInstanceId
from fyralis.tools import (
    ToolDescription,
    ToolInvocation,
    ToolRef,
    ToolRejected,
    ToolResult,
    canonical_json,
)

if TYPE_CHECKING:
    from fyralis.app.company_work_installation import CompanyWorkInstallation

READ = ToolRef(tool_id="slack.dm.thread.read", version=1)
POST = ToolRef(tool_id="slack.dm.post", version=1)
OPEN = ToolRef(tool_id="slack.dm.open", version=1)
REPLY_AUTHOR = "fyralis:native-slack-reply:v1"
RESUME_AUDIT_SOURCE = SourceInstanceId("fyralis:native-work-resume-audit:v1")


class NativeWorkResumeAudit(Contract):
    kind: Literal["native_work_resume_audit"] = "native_work_resume_audit"
    pursuit_id: str
    work_id: str
    expectation_id: str
    reply_evidence_id: EvidenceId
    reply_event_id: Timestamp
    reply_actor_id: UserId
    thread_id: Timestamp
    delivered_work_version: int
    empty_poll_command_id: str | None
    transition: Literal["waiting -> queued by external_response"] = (
        "waiting -> queued by external_response"
    )


def _time(timestamp: str) -> datetime:
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(
        microseconds=int(Decimal(timestamp) * 1_000_000)
    )


def _message(raw: object, channel: str) -> dict[str, Any] | None:
    if not isinstance(raw, dict) or raw.get("channel", channel) != channel:
        return None
    try:
        TypeAdapter(Timestamp).validate_python(raw.get("ts"))
        TypeAdapter(UserId).validate_python(raw.get("user"))
        TypeAdapter(Timestamp).validate_python(raw.get("thread_ts", raw["ts"]))
        _time(raw["ts"])
    except (ValueError, OverflowError):
        return None
    return dict(raw, channel=channel)


class WorkReplyIntake:
    def __init__(self, host: "CompanyWorkInstallation", *, interval_seconds: int):
        if not 30 <= interval_seconds <= 3600:
            raise ValueError("Reply reads require a finite 30-3600 second interval")
        self.host, self.interval = host, timedelta(seconds=interval_seconds)
        self.events = WorkEventService(
            host.work,
            authorize_event=self.authorize_event,
            authorize_expectation=lambda p, f, e: (
                not e.follow_up_at
                and not e.artifact_requirements
                and e.expected_actor_ids
                == frozenset({self._origin(f, e.originating_action_id).resource_id})
            ),
        )

    @staticmethod
    def planning_tools(tools: tuple[ToolDescription, ...]) -> tuple[ToolDescription, ...]:
        """Disclose native reply continuation only for a jointly granted DM route."""
        by_ref = {tool.tool: tool for tool in tools}
        post, read = by_ref.get(POST), by_ref.get(READ)
        if (
            post is None
            or read is None
            or post.connection_id != read.connection_id
            or not set(post.resource_ids).intersection(read.resource_ids)
        ):
            return tools
        described = ToolDescription.model_validate(
            {
                **read.model_dump(),
                "description": (
                    "Read a Slack DM thread. Work can wait on its own confirmed Slack post. "
                    "For a recipient granted both tools, the worker polls the original thread "
                    "and resumes the same Work on a matching reply."
                ),
            }
        )
        return tuple(described if tool is read else tool for tool in tools)

    @staticmethod
    def _origin(frame: WorkFrame, command: str) -> SlackDmRecord:
        result = next(r for r in frame.results if r.command_id == command and r.tool == POST)
        return SlackDmRecord.model_validate_json(result.data_json or "null")

    @staticmethod
    def _wait_posts(frame: WorkFrame, wait: WorkWait) -> tuple[ToolResult, ...]:
        return tuple(
            result
            for result in frame.results
            if result.tool == POST
            and result.status == "completed"
            and result.command_id not in frame.invalidated_commands
            and wait.originating_action_id in (None, result.command_id)
        )

    def resolve_wait(
        self, p: PrincipalContext, frame: WorkFrame, wait: WorkWait
    ) -> WorkWait | None:
        posts = self._wait_posts(frame, wait)
        if len(posts) != 1 or READ not in frame.request.tools:
            return None
        (result,) = posts
        origin = self._origin(frame, result.command_id)
        resources = {
            (resource.connection_id, resource.resource_id)
            for resource in result.resources
            if resource.role in {"target", "destination"}
            and resource.resource_id == origin.resource_id
        }
        if not origin.complete or not any(
            (reader.connection_id, origin.resource_id) in resources
            and origin.resource_id in reader.resource_ids
            for reader in self.host.dispatcher.discover(p, refs=frozenset({READ}))
        ):
            return None
        return wait.model_copy(update={"originating_action_id": result.command_id})

    def authorize_input(self, p: PrincipalContext, item: WorkInput) -> bool:
        if item.kind != "evidence" or not item.key.startswith("provider-reply:"):
            return False
        assert self.host.evidence is not None
        evidence = self.host.evidence.get(p.tenant_id, EvidenceId(item.reference), p)
        if evidence is None or (
            item.content_json != evidence.candidate.content
            or item.version != evidence.stable_payload_digest
            or item.access != evidence.candidate.access
            or evidence.candidate.author_locator != REPLY_AUTHOR
        ):
            return False
        try:
            data = json.loads(item.content_json)
            frame = self.host.work.store.read(p, data["source_work"])
            invocation = next(
                i for i in frame.invocations if i.command_id == data["source_command"]
            )
            result = next(r for r in frame.results if r.command_id == invocation.command_id)
            if invocation.tool != READ or result.status != "completed":
                return False
            self.host.dispatcher.reauthorize(
                p, invocation, resource_ids=frame.request.resource_ids, result=result
            )
            record = SlackDmRecord.model_validate_json(result.data_json or "null")
            return (
                item.access == result.access
                and data["connection_id"]
                == next(
                    r.connection_id for r in result.resources if r.resource_id == record.resource_id
                )
                and data["message"]
                in [
                    _message(message, record.conversation_id)
                    for message in json.loads(record.content_json).get("messages", [])
                ]
                and data["message"]["channel"] == record.conversation_id
                and item.key == "provider-reply:" + str(evidence.evidence_id)
            )
        except (KeyError, ValueError, StopIteration, PermissionError):
            return False

    def completed_question(
        self, p: PrincipalContext, frame: WorkFrame, effects: dict[ToolRef, str]
    ) -> bool:
        """Recognize a closed information request from its confirmed reply, not send verbs."""
        if any(
            result.status == "uncertain"
            or (effects.get(result.tool) != "read" and result.tool not in {OPEN, POST})
            for result in frame.results
        ):
            return False
        posts = [
            result
            for result in frame.results
            if result.tool == POST and result.status == "completed"
        ]
        if len(posts) != 1:
            return False
        post = SlackDmRecord.model_validate_json(posts[0].data_json or "null")
        if any(
            SlackDmRecord.model_validate_json(result.data_json or "null").conversation_id
            != post.conversation_id
            for result in frame.results
            if result.tool == OPEN and result.status == "completed"
        ):
            return False
        for item in frame.inputs:
            if not self.authorize_input(p, item):
                continue
            data = json.loads(item.content_json)
            message = data["message"]
            if (
                data["source_work"] == frame.request.command_id
                and message["channel"] == post.conversation_id
                and message.get("thread_ts") == post.native_id
                and message["user"] == post.resource_id
            ):
                return True
        return False

    def publish_resume_audit(
        self, p: PrincipalContext, reply: Evidence, pursuit_ids: frozenset[str]
    ) -> EvidenceId | None:
        """Publish the authorized worker transition from the delivered native reply."""
        data = json.loads(reply.candidate.content)
        frame = self.host.work.read(p, data["source_work"])
        step = frame.request.goal_step
        if step is None or step.pursuit_id not in pursuit_ids:
            return None
        item = next((i for i in frame.inputs if i.reference == reply.evidence_id), None)
        if item is None or not self.authorize_input(p, item):
            raise PermissionError("The original reply is unavailable to the Work resume audit")
        message = data["message"]
        owner = self.host.work.store.key(p, data["source_work"])
        with self.host.connect() as conn:
            row = conn.execute(
                "SELECT i.payload_json, i.delivered_version, e.payload_json "
                "FROM tool_execution.provider_event_inbox i "
                "JOIN tool_execution.external_expectations e "
                "USING (tenant_id, principal_id, work_id, expectation_id, connection_id) "
                "JOIN tool_execution.work_events w "
                "ON (w.tenant_id,w.principal_id,w.work_id,w.version) = "
                "(i.tenant_id,i.principal_id,i.work_id,i.delivered_version) "
                "WHERE (i.tenant_id,i.principal_id,i.work_id)=(%s,%s,%s) "
                "AND i.connection_id=%s AND i.native_event_id=%s AND i.status='delivered' "
                "AND e.status='consumed' AND e.consumed_event_id=i.native_event_id "
                "AND w.event='external_response' AND w.frame_json::jsonb->>'status'='queued'",
                (*owner, data["connection_id"], message["ts"]),
            ).fetchone()
            if row is None:
                return None
            event = ExternalEvent.model_validate_json(row[0])
            expectation = ExternalExpectation.model_validate_json(row[2])
            if item not in event.inputs or event.thread_id != expectation.thread_id:
                raise PermissionError("The reply differs from the recorded Work resume event")
            polls = conn.execute(
                "SELECT command_id FROM tool_execution.work_commands "
                "WHERE (tenant_id,principal_id,work_id)=(%s,%s,%s) "
                "AND intent_json::jsonb->>'kind'='external_poll' "
                "AND intent_json::jsonb->>'wait_key'=%s "
                "AND (intent_json::jsonb->>'at')::timestamptz < %s "
                "ORDER BY (intent_json::jsonb->>'at')::timestamptz, command_id LIMIT 1",
                (*owner, expectation.wait_key, event.occurred_at),
            ).fetchone()
        empty_poll = None
        if polls is not None:
            result = next((r for r in frame.results if r.command_id == polls[0]), None)
            if result is not None and result.status == "completed" and result.tool == READ:
                record = SlackDmRecord.model_validate_json(result.data_json or "null")
                messages = json.loads(record.content_json)["messages"]
                if record.complete and all(
                    m["user"] != event.actor_id or m["ts"] == expectation.native_request_id
                    for m in messages
                ):
                    empty_poll = result.command_id
        audit = NativeWorkResumeAudit(
            pursuit_id=step.pursuit_id,
            work_id=data["source_work"],
            expectation_id=expectation.expectation_id,
            reply_evidence_id=reply.evidence_id,
            reply_event_id=event.native_event_id,
            reply_actor_id=event.actor_id,
            thread_id=event.thread_id,
            delivered_work_version=row[1],
            empty_poll_command_id=empty_poll,
        )
        ledger = self.host.evidence
        assert ledger is not None
        ledger.register_source(
            SourceDescriptor(
                tenant_id=p.tenant_id,
                source_instance_id=RESUME_AUDIT_SOURCE,
                descriptor_version=1,
                source_type="native_work_resume_audit",
                semantic_role="Recorded automatic continuation of an external Work wait",
                authority_notes="Execution history only. No new authorization or outcome proof.",
                freshness_notes="Immutable matched reply and queued Work transition",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        identity = hashlib.sha256(
            (audit.work_id + ":" + str(reply.evidence_id)).encode()
        ).hexdigest()
        return ledger.append(
            EvidenceCandidate(
                tenant_id=p.tenant_id,
                source_instance_id=RESUME_AUDIT_SOURCE,
                source_item_key=identity,
                revision_key="r1",
                kind=EvidenceKind.EVENT,
                content=canonical_json(audit.model_dump(mode="json")),
                source_locator="fyralis-work-resume:" + identity,
                author_locator=str(RESUME_AUDIT_SOURCE),
                access=AccessLabel(
                    tenant_id=p.tenant_id,
                    required_compartments=p.compartments
                    | frozenset().union(
                        *(label.required_compartments for label in frame.effective_labels())
                    ),
                ),
            ),
            "work-resume-audit:" + identity,
        ).evidence.evidence_id

    def authorize_event(self, p: PrincipalContext, event: ExternalEvent) -> bool:
        if len(event.inputs) != 1 or not self.authorize_input(p, event.inputs[0]):
            return False
        data = json.loads(event.inputs[0].content_json)
        message = data["message"]
        return (
            event.connection_id == data["connection_id"]
            and event.native_event_id == message["ts"]
            and event.actor_id == message["user"]
            and event.conversation_id == message["channel"]
            and event.thread_id == message.get("thread_ts", message["ts"])
            and event.in_reply_to_id is None
            and event.occurred_at == _time(message["ts"])
        )

    def poll(self, p: PrincipalContext, work_id: str) -> None:
        work = self.host.work
        frame = work.read(p, work_id)
        now = self.host.clock.now()
        if (
            frame.status != "waiting"
            or frame.wait is None
            or frame.wait.reason != "external_event"
            or frame.pending is not None
            or min(frame.wait.expires_at, frame.request.deadline) <= now
            or READ not in frame.request.tools
            or not work.authorize(p, frame.request)
        ):
            return
        wait = frame.wait
        step = frame.request.goal_step
        goal = self.host.goal_completion

        def goal_owns_reply() -> bool:
            if step is None:
                return True
            if goal is None:
                return False
            state = goal.pursuits.read(p, step.pursuit_id)
            if not goal.pursuits.owns_reply_poll(state, step, work_id):
                return False
            goal.authorize_pursuit(p, state)
            return True

        if not goal_owns_reply():
            return
        posts = self._wait_posts(frame, wait)
        # An unqualified model wait cannot choose among several outgoing requests.
        # The current single-request intake refuses ambiguity; explicit expectations stay native.
        if len(posts) != 1:
            if frame.request.goal_completion is not None:

                def clarify(latest: WorkFrame) -> WorkFrame:
                    if latest.status != "waiting" or latest.wait != wait:
                        raise WorkConflict("The ambiguous external wait has changed")
                    return latest.model_copy(
                        update={
                            "status": "queued",
                            "wait": None,
                            "messages": (
                                *latest.messages,
                                "Reply scope needs correction: set originating_action_id "
                                "to one exact confirmed Slack DM post command. "
                                "Use a fresh wait key; do not resend "
                                "the request or change the Goal, permissions or limits.",
                            ),
                        }
                    )

                work.store.command(
                    p,
                    work_id,
                    "reply-scope:" + hashlib.sha256((work_id + wait.key).encode()).hexdigest(),
                    frame.version,
                    {"kind": "reply_scope_feedback", "wait_key": wait.key},
                    clarify,
                )
            return
        origin = self._origin(frame, posts[0].command_id)
        connection = next(
            r.connection_id for r in posts[0].resources if r.resource_id == origin.resource_id
        )
        available = self.host.dispatcher.discover(p, refs=frozenset({READ}))
        if not any(
            tool.connection_id == connection and origin.resource_id in tool.resource_ids
            for tool in available
        ):
            return
        if not work._context_is_current(p, frame):
            raise PermissionError(
                "Restore the original request context before polling its response"
            )
        invocation = next(i for i in frame.invocations if i.command_id == posts[0].command_id)
        args = json.loads(invocation.arguments_json)
        expectation = ExternalExpectation(
            expectation_id="reply:"
            + hashlib.sha256((work_id + frame.wait.key).encode()).hexdigest(),
            wait_key=frame.wait.key,
            originating_action_id=posts[0].command_id,
            connection_id=connection,
            conversation_id=origin.conversation_id,
            thread_id=args.get("thread_ts") or origin.native_id,
            native_request_id=origin.native_id,
            expected_actor_ids=frozenset({origin.resource_id}),
            expires_at=frame.wait.expires_at,
        )
        self.events.register(p, work_id, expectation, expected_version=frame.version)
        if work.store.read(p, work_id).version != frame.version:
            return  # Registration may have consumed a previously received reply.
        with work.store.connect() as conn:
            prior = conn.execute(
                "SELECT intent_json FROM tool_execution.work_commands "
                "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s "
                "AND intent_json::jsonb->>'kind'='external_poll' "
                "AND intent_json::jsonb->>'wait_key'=%s "
                "ORDER BY (intent_json::jsonb->>'at')::timestamptz DESC LIMIT 1",
                (*work.store.key(p, work_id), frame.wait.key),
            ).fetchone()
        thread = SlackDmThread(
            resource_id=origin.resource_id,
            conversation_id=origin.conversation_id,
            thread_ts=expectation.thread_id,
        )
        cursor = None
        if prior:
            intent = json.loads(prior[0])
            observed_at = datetime.fromisoformat(intent["at"])
            prior_read = next(
                (i for i in frame.invocations if i.command_id == intent["invocation"]), None
            )
            previous = next(
                (r for r in frame.results if r.command_id == intent["invocation"]), None
            )
            if (
                prior_read is not None
                and prior_read.tool == READ
                and previous is not None
                and previous.status == "completed"
                and previous.command_id not in frame.invalidated_commands
                and SlackDmThread.model_validate_json(prior_read.arguments_json).model_copy(
                    update={"cursor": None}
                )
                == thread
                and any(
                    resource.connection_id == connection
                    and resource.resource_id == origin.resource_id
                    for resource in previous.resources
                )
            ):
                # Publish the page already paid for before deciding whether another read is due.
                cursor = self._publish_poll_page(p, work_id, expectation, previous, observed_at)
                if work.store.read(p, work_id).version != frame.version:
                    return
            if now < observed_at + self.interval:
                return
        if frame.tool_calls >= frame.request.max_tool_calls:
            return
        poll = ToolInvocation(
            command_id=operation_id(work_id, "external-poll:" + str(frame.tool_calls)),
            tool=READ,
            arguments_json=thread.model_copy(update={"cursor": cursor}).model_dump_json(),
        )

        def reserve(latest: WorkFrame) -> WorkFrame:
            if latest.wait != frame.wait or latest.status != "waiting":
                raise WorkConflict("The original external wait has changed")
            return latest.model_copy(
                update={
                    "tool_calls": latest.tool_calls + 1,
                    "invocations": (*latest.invocations, poll),
                }
            )

        intent = {
            "kind": "external_poll",
            "wait_key": wait.key,
            "at": now.isoformat(),
            "invocation": poll.command_id,
        }
        try:
            keep_tool_calls = work.runner.require_readback_capacity(p, frame, (poll,))
            with work.store.connect() as conn:
                if step is not None and (
                    goal is None
                    or not goal.pursuits.reserve_reply_poll(
                        conn, p, step, work_id, poll.command_id, keep_tool_calls=keep_tool_calls
                    )
                ):
                    return
                reserved = work.store.command(
                    p, work_id, poll.command_id, frame.version, intent, reserve, _connection=conn
                )
        except (WorkConflict, ToolRejected):
            return

        def guard() -> None:
            current = work.read(p, work_id)
            if (
                current.status != "waiting"
                or current.wait != frame.wait
                or self.host.clock.now() >= min(frame.request.deadline, wait.expires_at)
                or not work.authorize(p, current.request)
                or not goal_owns_reply()
            ):
                raise ToolRejected("wait_changed", "The external wait is no longer active")

        result = self.host.dispatcher.invoke(
            p,
            poll,
            resource_ids=frame.request.resource_ids,
            input_labels=reserved.effective_labels(),
            pre_dispatch=guard,
        )
        # Settlement does not reopen a wait or undo a concurrent cancellation. A lost read
        # acknowledgement conservatively consumes its original reservation across restarts.
        with work.store.connect() as conn:
            row = work.store._load(conn, p, work_id, lock=True)
            work.store._write(
                conn, p, row, settle_result(row["frame"], result), "external_poll_result"
            )
        if result.status == "completed":
            self._publish_poll_page(p, work_id, expectation, result, now)

    def _publish_poll_page(
        self,
        p: PrincipalContext,
        work_id: str,
        expectation: ExternalExpectation,
        result: ToolResult,
        observed_at: datetime,
    ) -> str | None:
        connection = expectation.connection_id
        record = SlackDmRecord.model_validate_json(result.data_json or "null")
        for raw in json.loads(record.content_json).get("messages", []):
            message = _message(raw, record.conversation_id)
            # Root requests are not replies. A snapshot newer than this observation is
            # retained by the provider for a future poll, never accepted as a current reply.
            if (
                message is None
                or message.get("thread_ts") != expectation.thread_id
                or message.get("ts") == expectation.native_request_id
                or not isinstance(message.get("user"), str)
            ):
                continue
            occurred = _time(message["ts"])
            if occurred > observed_at or occurred <= _time(expectation.native_request_id):
                continue
            assert self.host.evidence is not None
            source_id = SourceInstanceId(
                "native-slack-replies:" + hashlib.sha256(connection.encode()).hexdigest()
            )
            self.host.evidence.register_source(
                SourceDescriptor(
                    tenant_id=p.tenant_id,
                    source_instance_id=source_id,
                    descriptor_version=1,
                    source_type="slack_native_reply",
                    semantic_role="Native thread response snapshot",
                    authority_notes="Native read custody; source text does not authorize actions",
                    freshness_notes="Immutable observed event, not a current message-edit claim",
                    revision_capability=RevisionCapability.IMMUTABLE_EVENT,
                )
            )
            key = record.conversation_id + ":" + message["ts"]
            head = self.host.evidence.head(p.tenant_id, source_id, key)
            evidence = self.host.evidence.get(p.tenant_id, head.evidence_id, p) if head else None
            if evidence is None:
                evidence = self.host.evidence.append(
                    EvidenceCandidate(
                        tenant_id=p.tenant_id,
                        source_instance_id=source_id,
                        source_item_key=key,
                        revision_key="observed",
                        kind=EvidenceKind.MESSAGE,
                        content=canonical_json(
                            {
                                "connection_id": connection,
                                "message": message,
                                "source_work": work_id,
                                "source_command": result.command_id,
                            }
                        ),
                        source_locator="slack-thread:" + key,
                        author_locator=REPLY_AUTHOR,
                        access=result.access,
                    ),
                    "reply:" + hashlib.sha256((connection + key).encode()).hexdigest(),
                ).evidence
            if json.loads(evidence.candidate.content)["message"] != message:
                raise WorkConflict(
                    "An observed reply was edited; review the original event before continuation"
                )
            item = WorkInput(
                key="provider-reply:" + str(evidence.evidence_id),
                kind="evidence",
                reference=str(evidence.evidence_id),
                version=evidence.stable_payload_digest,
                content_json=evidence.candidate.content,
                access=evidence.candidate.access,
            )
            self.events.ingest(
                p,
                ExternalEvent(
                    connection_id=connection,
                    native_event_id=message["ts"],
                    actor_id=message["user"],
                    conversation_id=record.conversation_id,
                    thread_id=expectation.thread_id,
                    occurred_at=occurred,
                    received_at=evidence.recorded_at,
                    inputs=(item,),
                ),
            )
        return record.next_cursor
