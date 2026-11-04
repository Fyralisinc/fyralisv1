"""Requests use the installed work engine; native Evidence returns to existing Learning."""

import json
from datetime import datetime
from typing import TYPE_CHECKING, Literal

from pydantic import Field, JsonValue

from fyralis.app.capability_execution import CapabilityExecutionService
from fyralis.app.capability_requests import (
    CapabilityRequestReceipt,
    CapabilityRequestService,
    CapabilityReviewCommand,
)
from fyralis.app.preparation import PreparationOrigin
from fyralis.execution import (
    PreparationCommand,
    PreparationFeedback,
    RequestPreparationContext,
    WorkFrame,
    WorkInput,
    WorkNotFound,
    WorkService,
)
from fyralis.foundation import AccessLabel, Contract, EvidenceId, PrincipalContext
from fyralis.semantic_loop import CapabilityRequest, CapabilityRequestConflict, goal_digest

if TYPE_CHECKING:
    from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner

Purpose = Literal["gap", "fulfillment"]


class RequestWorkCommand(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    expected_version: int = Field(ge=1)
    purpose: Purpose
    values: dict[str, JsonValue] = Field(default_factory=dict, max_length=64)


class RequestWorkEvidenceCommand(CapabilityReviewCommand):
    work_id: str = Field(min_length=1, max_length=200)


class CapabilityRequestWorkService:
    def __init__(
        self,
        requests: CapabilityRequestService,
        work: WorkService,
        execution: CapabilityExecutionService | None,
    ):
        self.requests, self.work, self.execution = requests, work, execution

    @staticmethod
    def _input(
        principal: PrincipalContext, record: CapabilityRequest, purpose: Purpose
    ) -> WorkInput:
        return WorkInput(
            key="capability-request:" + purpose,
            kind="capability_request",
            reference=record.request_id,
            version=str(record.version),
            content_json=json.dumps(
                {"purpose": purpose, "request": record.model_dump(mode="json")}, sort_keys=True
            ),
            access=AccessLabel(
                tenant_id=principal.tenant_id, required_compartments=principal.compartments
            ),
        )

    def authorize_input(self, principal: PrincipalContext, item: WorkInput) -> bool:
        if item.kind != "capability_request":
            return False
        try:
            record = self.requests.get_version(principal, item.reference, int(item.version))
            payload = json.loads(item.content_json)
            purpose = payload["purpose"]
            return (
                purpose in {"gap", "fulfillment"}
                and self._input(principal, record, purpose) == item
            )
        except (PermissionError, ValueError, KeyError):
            return False

    def input_is_current(self, principal: PrincipalContext, item: WorkInput) -> bool:
        if not self.authorize_input(principal, item):
            return False
        with self.requests._connect() as connection:
            record, origin = self.requests._load(connection, principal, item.reference)
            return (
                str(record.version) == item.version
                and record.status
                not in {
                    "cancelled",
                    "failed",
                    "fulfilled",
                    "needs_reconfirmation",
                }
                and self.requests._inputs_current(connection, origin, record)
            )

    def install(self) -> None:
        """Extend the one installed engine's native input readers, preserving every other kind."""
        authorize, current = self.work.authorize_input, self.work.input_is_current
        self.work.authorize_input = lambda p, i: (
            self.authorize_input(p, i) if i.kind == "capability_request" else authorize(p, i)
        )
        self.work.input_is_current = lambda p, i: (
            self.input_is_current(p, i) if i.kind == "capability_request" else current(p, i)
        )

    @staticmethod
    def _context(frame: WorkFrame, request_id: str) -> WorkInput:
        matches = [i for i in frame.inputs if i.kind == "capability_request"]
        if len(matches) != 1 or matches[0].reference != request_id:
            raise PermissionError("Select work launched for this exact capability request")
        return matches[0]

    def read(self, principal: PrincipalContext, request_id: str, work_id: str) -> WorkFrame:
        self.requests.get(principal, request_id)
        frame = self.work.read(principal, work_id)
        self._context(frame, request_id)
        return frame

    def list(self, principal: PrincipalContext, request_id: str) -> tuple[WorkFrame, ...]:
        self.requests.get(principal, request_id)
        with self.work.store.connect() as c:
            rows = c.execute(
                "SELECT work_id FROM tool_execution.work WHERE tenant_id=%s AND principal_id=%s "
                "AND EXISTS (SELECT 1 FROM jsonb_array_elements(frame_json::jsonb->'inputs') i "
                "WHERE i->>'kind'='capability_request' AND i->>'reference'=%s) "
                "ORDER BY work_id LIMIT 100",
                (str(principal.tenant_id), str(principal.principal_id), request_id),
            ).fetchall()
        return tuple(self.read(principal, request_id, row[0]) for row in rows)

    def original_source(
        self, principal: PrincipalContext, request_id: str, work_id: str, evidence_id: EvidenceId
    ) -> dict[str, str]:
        frame = self.read(principal, request_id, work_id)
        if not any(i.kind == "evidence" and i.reference == str(evidence_id) for i in frame.inputs):
            raise PermissionError("Select an original source captured by this request's work")
        source = self.requests._evidence.get(principal.tenant_id, evidence_id, principal)
        if source is None:
            raise PermissionError("Original work source is inaccessible")
        return {
            "evidence_id": str(evidence_id),
            "content": source.candidate.content,
            "source_locator": source.candidate.source_locator,
            "recorded_at": source.recorded_at.isoformat(),
        }

    def launch(
        self, principal: PrincipalContext, request_id: str, command: RequestWorkCommand
    ) -> WorkFrame | PreparationFeedback:
        work_id = "request-work:" + goal_digest([request_id, command.command_id])[:40]
        if self.work.prepare_command_request is not None:
            record = self.requests.get_version(principal, request_id, command.expected_version)
            message, outcome, _, _ = self._preparation_details(principal, record, command.purpose)
            prepared_command = PreparationCommand(
                command_id=work_id,
                instruction=message,
                outcome=outcome,
                context=RequestPreparationContext(
                    kind="request_gap" if command.purpose == "gap" else "request_fulfillment",
                    request_id=request_id,
                    expected_version=command.expected_version,
                ),
                values=command.values,
            )
            if self.work.prepare_intent_command is not None:
                selected = self.work.prepare_intent_command(principal, prepared_command)
                if isinstance(selected, PreparationFeedback):
                    return selected
                prepared_command = selected
            return self.work.prepare_command(principal, prepared_command)
        # Explicit retained fixtures/hosts without a common builder keep their old issued codec.
        if command.values:
            raise CapabilityRequestConflict("Install parameterized preparation for named inputs")
        try:
            prior = self.read(principal, request_id, work_id)
        except WorkNotFound:
            prior = None
        if prior is not None:
            item = self._context(prior, request_id)
            if (
                item.version != str(command.expected_version)
                or json.loads(item.content_json)["purpose"] != command.purpose
            ):
                raise CapabilityRequestConflict(
                    "Work command already names different request terms"
                )
            return prior
        record = self.requests.get(principal, request_id)
        if record.version != command.expected_version:
            raise CapabilityRequestConflict("Request changed; reload before starting work")
        self.requests.grant(
            principal,
            record.terms.provider_object_id,
            "plan" if command.purpose == "gap" else "execute",
        )
        if self.work.prepare is None:
            raise CapabilityRequestConflict(
                "Install the existing host work preparer for this request"
            )
        if command.purpose == "gap":
            if (
                record.status != "needs_information"
                or record.assessment is None
                or (record.assessment.human_question is None)
            ):
                raise CapabilityRequestConflict(
                    "Assess the request and select its issued gap question"
                )
            question = record.assessment.human_question
            recipient = self.requests._objects.get(
                principal.tenant_id, question.recipient_object_id, principal
            )
            if recipient is None:
                raise PermissionError("Question recipient is inaccessible")
            message = f"Ask {recipient.canonical_name} ({recipient.object_id}): {question.question}"
            outcome = "Obtain original evidence for: " + question.condition
        else:
            if (
                record.status != "in_progress"
                or record.commitment is None
                or self.execution is None
            ):
                raise CapabilityRequestConflict(
                    "Explicitly commit and start the request before launching installed execution"
                )
            message = record.terms.assessment_text()
            outcome = record.terms.outcome
        prepared = self.work.prepare(principal, work_id, message, outcome, "execute")
        if prepared is None:
            raise CapabilityRequestConflict("No current host admission resolves this request")
        if prepared.command_id != work_id or prepared.outcome != outcome:
            raise ValueError("Prepared work must preserve request identity and outcome")
        context = self._input(principal, record, command.purpose)
        if self.requests.get(principal, request_id).version != record.version:
            raise CapabilityRequestConflict("Request changed during work preparation; reload")
        if command.purpose == "gap":
            if prepared.capability_id is not None:
                raise ValueError("Gap gathering does not invoke the unresolved provider capability")
            return self.work.submit(
                principal, prepared, inputs=(*self.work.inputs(principal, prepared), context)
            )
        assert record.commitment is not None and self.execution is not None
        if prepared.deadline > record.commitment.promised_by or (
            prepared.capability_id != record.commitment.capability.capability_id
            or prepared.capability_version != record.commitment.capability.version
            or prepared.execution_binding_version is None
        ):
            raise ValueError("Execution must stay within exact committed capability and deadline")
        return self.execution.submit(
            principal,
            record.commitment.capability,
            prepared.execution_binding_version,
            prepared,
            extra_inputs=(context,),
        )

    def _preparation_details(
        self, principal: PrincipalContext, record: CapabilityRequest, purpose: Purpose
    ) -> tuple[str, str, dict[str, JsonValue], datetime | None]:
        if purpose == "gap":
            if (
                record.status != "needs_information"
                or record.assessment is None
                or (record.assessment.human_question is None)
            ):
                raise CapabilityRequestConflict(
                    "Assess the request and select its issued gap question"
                )
            question = record.assessment.human_question
            recipient = self.requests._objects.get(
                principal.tenant_id, question.recipient_object_id, principal
            )
            if recipient is None:
                raise PermissionError("Question recipient is inaccessible")
            return (
                f"Ask {recipient.canonical_name} ({recipient.object_id}): {question.question}",
                "Obtain original evidence for: " + question.condition,
                {
                    "recipient": str(recipient.object_id),
                    "question": question.question,
                    "condition": question.condition,
                },
                None,
            )
        if record.status != "in_progress" or record.commitment is None or self.execution is None:
            raise CapabilityRequestConflict(
                "Explicitly commit and start the request before execution"
            )
        return (
            record.terms.assessment_text(),
            record.terms.outcome,
            {
                "quantity": str(record.terms.quantity),
                "unit": record.terms.unit,
                "promised_by": record.commitment.promised_by.isoformat(),
            },
            record.commitment.promised_by,
        )

    def preparation_origin(
        self,
        principal: PrincipalContext,
        command: PreparationCommand,
        *,
        current: bool = True,
    ) -> PreparationOrigin:
        context = command.context
        if not isinstance(context, RequestPreparationContext):
            raise ValueError("Use the exact native Request preparation context")
        record = (
            self.requests.get(principal, context.request_id)
            if current
            else self.requests.get_version(principal, context.request_id, context.expected_version)
        )
        if record.version != context.expected_version:
            raise CapabilityRequestConflict("Request changed; reload before starting work")
        purpose: Purpose = "gap" if context.kind == "request_gap" else "fulfillment"
        self.requests.grant(
            principal, record.terms.provider_object_id, "plan" if purpose == "gap" else "execute"
        )
        instruction, outcome, locked_values, deadline = self._preparation_details(
            principal, record, purpose
        )
        if command.instruction != instruction or command.outcome != outcome:
            raise CapabilityRequestConflict(
                "Preparation must preserve the exact native Request terms"
            )
        selected = None
        if purpose == "fulfillment":
            assert record.commitment is not None and self.execution is not None
            capability = record.commitment.capability
            if command.selection is not None:
                selected = command.selection
                if selected.capability_id != capability.capability_id or (
                    selected.capability_version != capability.version
                ):
                    raise CapabilityRequestConflict("Preserve the exact committed capability")
            else:
                choices = tuple(
                    item
                    for item, _ in self.execution.preparation_options(principal)
                    if item.capability_id == capability.capability_id
                    and item.capability_version == capability.version
                )
                if len(choices) != 1:
                    raise CapabilityRequestConflict("Install the exact committed execution binding")
                selected = choices[0]
        return PreparationOrigin(
            selected,
            (self._input(principal, record, purpose),),
            deadline,
            locked_values,
        )

    def learn(
        self,
        principal: PrincipalContext,
        request_id: str,
        command: RequestWorkEvidenceCommand,
        *,
        runner: "SharedIdentityBatchRunner",
    ) -> CapabilityRequestReceipt:
        record, origin, grant, digest, need = self.requests._before_review(
            principal, request_id, command, "learn-work"
        )
        if isinstance(record, CapabilityRequestReceipt):
            return record
        assert origin is not None and grant is not None and digest is not None and need is not None
        frame = self.read(principal, request_id, command.work_id)
        item = self._context(frame, request_id)
        saved = self.requests.get_version(principal, request_id, int(item.version))
        if saved.terms_version != record.terms_version or (
            saved.assessment is None
            or record.assessment is None
            or saved.assessment.seed_id != record.assessment.seed_id
        ):
            raise CapabilityRequestConflict(
                "Reconcile the changed request before applying old work evidence"
            )
        if command.evidence_id is None or not any(
            i.kind == "evidence"
            and i.reference == str(command.evidence_id)
            and self.work.authorize_input(principal, i)
            for i in frame.inputs
        ):
            raise PermissionError("Select an authorized original Evidence input from this work")
        # Native provider capture/event delivery owns sender/wait correlation. This learns an
        # attributed original record; it never impersonates the named product /answer actor.
        source = self.requests._evidence.get(principal.tenant_id, command.evidence_id, principal)
        if source is None or not dict(source.candidate.attributes).get("native_signal_type"):
            raise PermissionError("Work answer requires its classified native original")
        return self.requests._learn_evidence(
            principal,
            origin,
            grant,
            record,
            command,
            digest,
            need,
            runner=runner,
            action="learn-work",
        )
