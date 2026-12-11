"""Addressed staff questions and their native Work continuation."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, Literal, cast

from pydantic import AwareDatetime, Field

from fyralis.app.staff_questions import (
    Key,
    Message,
    StaffChannel,
    StaffQuestion,
    StaffQuestions,
    StaffReply,
    staff_channel_resource,
)
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.execution import (
    ExternalEvent,
    ExternalExpectation,
    WorkEventService,
    WorkFrame,
    WorkInput,
    WorkWait,
    operation_id,
    require_step_ready,
)
from fyralis.foundation import AccessLabel, Contract, EvidenceId, PrincipalContext, SourceInstanceId
from fyralis.tools import (
    ToolBinding,
    ToolContext,
    ToolRef,
    ToolRejected,
    ToolResource,
    ToolResult,
    canonical_json,
    confirmed_readback,
)

if TYPE_CHECKING:
    from fyralis.app.company_work_installation import CompanyWorkInstallation

SEND = ToolRef(tool_id="staff.question.send", version=1)
READ = ToolRef(tool_id="staff.question.read", version=1)
SOURCE = SourceInstanceId("fyralis:simulated-staff-reply:v1")
WEB_SOURCE = SourceInstanceId("fyralis:web-staff-reply:v1")
INPUT_PREFIX = "staff-reply:"


def _digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


class SendQuestion(Contract):
    case_id: Key
    recipient: Key
    question: Message


class ReadQuestion(Contract):
    recipient: Key
    question_id: Key


class SentQuestion(Contract):
    native_id: Key
    resource_id: Key
    owner_id: Key
    case_id: Key
    recipient: Key
    question: Message
    sent_at: AwareDatetime
    channel: StaffChannel = Field(
        default="simulated_whatsapp", exclude_if=lambda value: value == "simulated_whatsapp"
    )
    complete: Literal[True] = True

    @classmethod
    def from_question(cls, q: StaffQuestion) -> SentQuestion:
        return cls(
            native_id=q.question_id,
            resource_id=staff_channel_resource(q.channel, q.recipient),
            **q.model_dump(exclude={"replies", "question_id"}),
        )


def staff_question_bindings(connection: str, mailbox: StaffQuestions) -> tuple[ToolBinding, ...]:
    if mailbox.channel == "web":
        send_description = (
            "Post one addressed question for a case in the employee's signed Fyralis web inbox. "
            "The receipt confirms the posting in Fyralis. Work may wait for the employee's reply."
        )
        read_description = (
            "Read a posted web staff question and every signed reply in arrival order. "
            "Use the newest correction and the addressed employee's exact recipient ID."
        )
    else:
        send_description = (
            "Send one simulated WhatsApp question to a roster employee for a case. "
            "Work may wait for a reply to the confirmed send command."
        )
        read_description = (
            "Read a simulated WhatsApp question and every reply in arrival order. "
            "Use the newest correction and the addressed employee's exact recipient ID."
        )

    def resource(ctx: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        args = cast(SendQuestion | ReadQuestion, value)
        try:
            mailbox.actor(ctx.principal)
            if args.recipient not in mailbox.members:
                raise PermissionError
            if (
                isinstance(args, ReadQuestion)
                and mailbox.read(ctx.principal, args.question_id).recipient != args.recipient
            ):
                raise PermissionError
        except PermissionError as exc:
            raise ToolRejected(
                "staff_question_unavailable",
                "Choose an authorized staff question and its addressed employee.",
            ) from exc
        return (
            ToolResource(
                connection_id=connection,
                resource_id=mailbox.resource_id(args.recipient),
                role="target" if isinstance(args, SendQuestion) else "input",
                label=(
                    mailbox.destination_label(args.recipient)
                    if isinstance(args, SendQuestion)
                    else mailbox.question_label(ctx.principal, args.question_id)
                ),
            ),
        )

    def send(ctx: ToolContext, value: Contract) -> SentQuestion:
        args = cast(SendQuestion, value)
        ctx.check_dispatch()
        return SentQuestion.from_question(
            mailbox.send(ctx.principal, args.case_id, ctx.command_id, args.recipient, args.question)
        )

    def sent(ctx: ToolContext, value: Contract) -> SentQuestion | None:
        args = cast(SendQuestion, value)
        try:
            q = mailbox.read(ctx.principal, mailbox.question_id(ctx.principal, ctx.command_id))
        except PermissionError:
            return None
        if (q.case_id, q.recipient, q.question) != (args.case_id, args.recipient, args.question):
            return None
        return SentQuestion.from_question(q)

    def read(ctx: ToolContext, value: Contract) -> StaffQuestion:
        args = cast(ReadQuestion, value)
        q = mailbox.read(ctx.principal, args.question_id)
        if q.recipient != args.recipient:
            raise ToolRejected("staff_question_unavailable", "Choose the addressed employee.")
        return q

    def historical_read(ctx: ToolContext, value: Contract, out: Contract) -> bool:
        current, saved = read(ctx, value), cast(StaffQuestion, out)
        return (
            current.model_copy(update={"replies": current.replies[: len(saved.replies)]}) == saved
        )

    return (
        ToolBinding(
            SEND,
            send_description,
            "write",
            connection,
            SendQuestion,
            SentQuestion,
            resource,
            send,
            reconcile=confirmed_readback(sent),
            authorize_output=lambda c, a, o: sent(c, a) == o,
        ),
        ToolBinding(
            READ,
            read_description,
            "read",
            connection,
            ReadQuestion,
            StaffQuestion,
            resource,
            read,
            authorize_output=historical_read,
            output_is_current=lambda c, a, o: read(c, a) == o,
            recheck_before_write=True,
            authoritative_output_currentness=True,
        ),
    )


class ReplySource(StaffReply):
    question_id: Key
    case_id: Key
    owner_id: Key
    recipient: Key

    @classmethod
    def from_reply(cls, question: StaffQuestion, reply: StaffReply) -> ReplySource:
        return cls(
            question_id=question.question_id,
            case_id=question.case_id,
            owner_id=question.owner_id,
            recipient=question.recipient,
            **reply.model_dump(),
        )


class StaffQuestionIntake:
    def __init__(self, host: CompanyWorkInstallation, mailbox: StaffQuestions):
        self.host, self.mailbox = host, mailbox
        self.source = WEB_SOURCE if mailbox.channel == "web" else SOURCE
        self.events = WorkEventService(
            host.work,
            authorize_event=self._authorize_event,
            authorize_expectation=self._authorize_expectation,
            retain_plan=self._retain_plan,
        )

    @staticmethod
    def _read_wait(frame: WorkFrame, result: ToolResult) -> tuple[str, WorkWait] | None:
        if (
            result.tool != SEND
            or result.status != "completed"
            or result.command_id in frame.invalidated_commands
            or frame.request.goal_step is not None
            or frame.plan_needs_revision
            or not frame.plan_history
        ):
            return None
        source_step = frame.invocation_steps.get(result.command_id)
        targets = {
            handoff.target_step
            for handoff in frame.request.handoffs
            if handoff.source_step == source_step
            and handoff.source_tool == SEND
            and handoff.output_pointer == "/native_id"
            and handoff.target_tool == READ
            and handoff.argument_pointer == "/question_id"
        }
        if len(targets) != 1:
            return None
        (step,) = targets
        if not any(s.key == step for s in frame.plan_history[-1].steps):
            return None
        try:
            require_step_ready(frame, step)
        except ToolRejected:
            return None
        return step, WorkWait(
            key="staff-read:" + _digest([frame.request.command_id, result.command_id, step]),
            reason="external_event",
            originating_action_id=result.command_id,
            question="Wait for the addressed employee's reply.",
            expires_at=frame.request.deadline,
        )

    def settle_send(self, frame: WorkFrame, result: ToolResult) -> WorkFrame:
        """Park a reviewed staff handoff at its exact reply read without a model decision."""
        if frame.status != "running" or frame.wait is not None:
            return frame
        route = self._read_wait(frame, result)
        if route is None:
            return frame
        step, wait = route
        return frame.model_copy(update={"status": "waiting", "wait": wait, "active_step_key": step})

    def _retain_plan(self, frame: WorkFrame, expected: ExternalExpectation) -> bool:
        result = next(
            (r for r in frame.results if r.command_id == expected.originating_action_id), None
        )
        return result is not None and (
            self._read_wait(frame, result) == (frame.active_step_key, frame.wait)
        )

    def _granted(self, principal: PrincipalContext, recipient: str, tool: ToolRef) -> bool:
        return any(
            description.connection_id == self.host.connection_id
            and self.mailbox.resource_id(recipient) in description.resource_ids
            for description in self.host.dispatcher.discover(principal, refs=frozenset({tool}))
        )

    def _authorize_expectation(
        self, principal: PrincipalContext, frame: WorkFrame, expected: ExternalExpectation
    ) -> bool:
        if (
            READ not in frame.request.tools
            or SEND not in frame.request.tools
            or expected.follow_up_at
            or expected.artifact_requirements
        ):
            return False
        result = next(
            (
                r
                for r in frame.results
                if r.command_id == expected.originating_action_id
                and r.tool == SEND
                and r.status == "completed"
                and r.command_id not in frame.invalidated_commands
            ),
            None,
        )
        if result is None:
            return False
        sent = SentQuestion.model_validate_json(result.data_json or "null")
        return (
            sent.owner_id == str(principal.principal_id)
            and sent.channel == self.mailbox.channel
            and sent.resource_id == self.mailbox.resource_id(sent.recipient)
            and expected.connection_id == self.host.connection_id
            and expected.conversation_id == sent.resource_id
            and expected.thread_id == expected.native_request_id == sent.native_id
            and expected.expected_actor_ids == frozenset({sent.recipient})
            and self._granted(principal, sent.recipient, READ)
            and self._granted(principal, sent.recipient, SEND)
            and self.mailbox.question_id(principal, result.command_id) == sent.native_id
        )

    def authorize_input(self, p: PrincipalContext, item: WorkInput) -> bool:
        if not (item.kind == "evidence" and item.key == INPUT_PREFIX + item.reference):
            return False
        ledger = self.host.evidence
        assert ledger is not None
        try:
            source = ReplySource.model_validate_json(item.content_json)
            if (
                source.channel != self.mailbox.channel
                or source.owner_id != str(p.principal_id)
                or not self._granted(p, source.recipient, READ)
            ):
                return False
            q = self.mailbox.read(p, source.question_id)
            evidence = ledger.get(p.tenant_id, EvidenceId(item.reference), p)
            return (
                evidence is not None
                and item.version == evidence.stable_payload_digest
                and item.access == evidence.candidate.access
                and evidence.candidate.source_instance_id == self.source
                and evidence.candidate.content == _digest(source.model_dump(mode="json"))
                and any(
                    reply.message_id == source.message_id
                    and ReplySource.from_reply(q, reply) == source
                    for reply in q.replies
                )
            )
        except (ValueError, PermissionError):
            return False

    def _authorize_event(self, p: PrincipalContext, event: ExternalEvent) -> bool:
        if len(event.inputs) != 1 or not event.inputs[0].key.startswith(INPUT_PREFIX):
            return False
        try:
            source = ReplySource.model_validate_json(event.inputs[0].content_json)
        except ValueError:
            return False
        # WorkEventService separately verifies the evidence and native mailbox message.
        return (
            event.connection_id == self.host.connection_id
            and source.channel == self.mailbox.channel
            and event.conversation_id == self.mailbox.resource_id(source.recipient)
            and event.thread_id == event.in_reply_to_id == source.question_id
            and event.actor_id == source.recipient
            and event.occurred_at == source.received_at
            and event.native_event_id
            == _digest([source.question_id, source.recipient, source.message_id])
        )

    def _event(self, p: PrincipalContext, q: StaffQuestion, reply: StaffReply) -> ExternalEvent:
        ledger = self.host.evidence
        assert ledger is not None
        source = ReplySource.from_reply(q, reply)
        payload_digest = _digest(source.model_dump(mode="json"))
        native_id = _digest([q.question_id, q.recipient, reply.message_id])
        ledger.register_source(
            SourceDescriptor(
                tenant_id=p.tenant_id,
                source_instance_id=self.source,
                descriptor_version=1,
                source_type=(
                    "signed_web_staff_reply_receipt"
                    if self.mailbox.channel == "web"
                    else "simulated_whatsapp_reply_receipt"
                ),
                semantic_role="Digest of an addressed staff reply",
                authority_notes="Signed mailbox participant access controls the original message.",
                freshness_notes="Later messages can correct an immutable reply.",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        evidence = ledger.append(
            EvidenceCandidate(
                tenant_id=p.tenant_id,
                source_instance_id=self.source,
                source_item_key=native_id,
                revision_key=native_id,
                kind=EvidenceKind.EVENT,
                source_created_at=reply.received_at,
                content=payload_digest,
                source_locator="staff-question-receipt:" + native_id,
                access=AccessLabel(tenant_id=p.tenant_id),
            ),
            "staff-question-receipt:" + native_id,
        ).evidence
        item = WorkInput(
            key=INPUT_PREFIX + str(evidence.evidence_id),
            kind="evidence",
            reference=str(evidence.evidence_id),
            version=evidence.stable_payload_digest,
            content_json=source.model_dump_json(),
            access=evidence.candidate.access,
        )
        return ExternalEvent(
            connection_id=self.host.connection_id,
            actor_id=q.recipient,
            conversation_id=self.mailbox.resource_id(q.recipient),
            native_event_id=native_id,
            thread_id=q.question_id,
            in_reply_to_id=q.question_id,
            occurred_at=reply.received_at,
            received_at=evidence.recorded_at,
            inputs=(item,),
        )

    def poll(self, p: PrincipalContext, work_id: str) -> bool:
        work = self.host.work
        if self.host.saved_reads_only:
            return False
        frame = work.read(p, work_id)
        wait = frame.wait
        if (
            frame.status != "waiting"
            or wait is None
            or wait.reason != "external_event"
            or frame.pending is not None
            or frame.request.goal_step is not None
            or READ not in frame.request.tools
            or SEND not in frame.request.tools
        ):
            return False
        origin = (
            operation_id(work_id, wait.originating_action_id)
            if wait.originating_action_id
            else None
        )
        confirmed = [
            r
            for r in frame.results
            if r.status == "completed" and r.command_id not in frame.invalidated_commands
        ]
        posts = [r for r in confirmed if r.tool == SEND]
        candidates = [r for r in posts if origin in (None, r.command_id)]
        competing = any(
            r.tool != SEND and any(a.role in {"target", "destination"} for a in r.resources)
            for r in confirmed
        )
        if not posts or (competing and (not candidates or origin is None)):
            return False
        # An older mailbox read can have a new correction while the next employee
        # is still replying. Reauthorize its custody now and let the queued Work
        # refresh that read before dispatch. Other sources must still be current.
        refresh_after_delivery = (
            frozenset({READ})
            if (
                frame.request.maintenance is None
                and len(candidates) == 1
                and self._read_wait(frame, candidates[0]) == (frame.active_step_key, wait)
            )
            else frozenset()
        )
        if not work.authorize(p, frame.request) or not work._context_is_current(
            p, frame, refresh_after_delivery=refresh_after_delivery
        ):
            raise PermissionError(
                "The original Work and its source context must still be authorized."
            )
        if len(candidates) != 1:
            feedback = (
                "Choose the exact confirmed staff send command for originating_action_id. "
                "Use a fresh wait key. The question was already sent."
            )
            work.store.command(
                p,
                work_id,
                "staff-wait-scope:" + _digest([work_id, frame.version]),
                frame.version,
                {"kind": "staff_wait_scope_feedback", "wait_key": wait.key},
                lambda latest: latest.model_copy(
                    update={
                        "status": "needs_attention" if feedback in latest.messages else "queued",
                        "wait": None,
                        "messages": (*latest.messages, feedback),
                    }
                ),
            )
            return True
        result = candidates[0]
        sent = SentQuestion.model_validate_json(result.data_json or "null")
        if not self._granted(p, sent.recipient, READ):
            raise PermissionError(
                "The original staff question and its reply route must still be authorized."
            )
        expected = ExternalExpectation(
            expectation_id="staff-question:" + _digest([work_id, wait.key, result.command_id]),
            wait_key=wait.key,
            originating_action_id=result.command_id,
            connection_id=self.host.connection_id,
            conversation_id=sent.resource_id,
            thread_id=sent.native_id,
            native_request_id=sent.native_id,
            expected_actor_ids=frozenset({sent.recipient}),
            expires_at=wait.expires_at,
        )
        self.events.register(p, work_id, expected, expected_version=frame.version)
        if work.store.read(p, work_id).version != frame.version:
            return True
        q = self.mailbox.read(p, sent.native_id)
        if q.replies:
            self.events.ingest(p, self._event(p, q, q.replies[-1]))
        return True
