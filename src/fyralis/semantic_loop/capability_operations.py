"""Human-operated requests: explicit terms, commitments, reports and acceptance.

This is an operational contract. It neither dispatches equipment nor establishes empirical truth.
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, Self

from pydantic import Field, model_validator

from fyralis.foundation import Contract, EvidenceId, ObjectId
from fyralis.semantic_loop.capabilities import CapabilityReference
from fyralis.semantic_loop.capability_inquiries import (
    CapabilityHumanQuestion,
    CapabilityRequestAssessment,
)

Text = Annotated[str, Field(min_length=1, max_length=2000)]
Key = Annotated[str, Field(min_length=1, max_length=200)]
Quantity = Annotated[Decimal, Field(ge=0, allow_inf_nan=False, max_digits=20, decimal_places=6)]
Role = Literal["request", "plan", "execute", "accept"]
Status = Literal[
    "requested",
    "needs_information",
    "ready",
    "committed",
    "needs_reconfirmation",
    "in_progress",
    "awaiting_acceptance",
    "fulfilled",
    "failed",
    "cancelled",
]


def aware(value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Use an explicit timezone for every operational time")


class CapabilityRequestTerms(Contract):
    capability: CapabilityReference
    provider_object_id: ObjectId
    outcome: Text
    quantity: Quantity
    unit: Key
    destination: Text
    specification: Text
    deliver_by: datetime | None = None
    acceptance_criteria: Annotated[tuple[Key, ...], Field(min_length=1, max_length=12)]

    @model_validator(mode="after")
    def meaningful(self) -> Self:
        if self.deliver_by is not None:
            aware(self.deliver_by)
        if self.quantity <= 0:
            raise ValueError("Requested quantity must be positive")
        if len(set(self.acceptance_criteria)) != len(self.acceptance_criteria):
            raise ValueError("Acceptance criteria must be unique")
        if any(
            not x.strip()
            for x in (
                self.unit,
                self.outcome,
                self.destination,
                self.specification,
                *self.acceptance_criteria,
            )
        ):
            raise ValueError("Request terms must not be blank")
        if len(self.assessment_text()) > 2000:
            raise ValueError(
                "Narrow the request terms and criteria to fit one 2000-character assessment"
            )
        return self

    def assessment_text(self) -> str:
        deadline = (
            self.deliver_by.isoformat()
            if self.deliver_by is not None
            else "not supplied; requires human confirmation before commitment"
        )
        return (
            f"{self.outcome}; quantity={self.quantity} {self.unit}; "
            f"destination={self.destination}; specification={self.specification}; "
            f"deliver by={deadline}; acceptance={list(self.acceptance_criteria)}"
        )


class ResourceWindow(Contract):
    resource_object_id: ObjectId
    starts_at: datetime
    ends_at: datetime

    @model_validator(mode="after")
    def ordered(self) -> Self:
        aware(self.starts_at)
        aware(self.ends_at)
        if self.ends_at <= self.starts_at:
            raise ValueError("Resource booking must end after it starts")
        return self


def resource_conflicts(
    first: tuple[ResourceWindow, ...], second: tuple[ResourceWindow, ...]
) -> bool:
    return any(
        a.resource_object_id == b.resource_object_id
        and a.starts_at < b.ends_at
        and b.starts_at < a.ends_at
        for a in first
        for b in second
    )


class RequestAssessment(Contract):
    learning_run_id: Key
    terms_version: Annotated[int, Field(ge=1)]
    assessment: CapabilityRequestAssessment
    seed_id: str = ""
    human_question: CapabilityHumanQuestion | None = None
    question_id: str | None = None
    investigation_id: str | None = None


class CommitmentInput(Contract):
    assessment_run_id: Key
    capability: CapabilityReference
    promised_by: datetime
    reservation_reference: Text
    inventory_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=16)]
    resources: Annotated[tuple[ResourceWindow, ...], Field(min_length=1, max_length=12)]

    @model_validator(mode="after")
    def meaningful(self) -> Self:
        aware(self.promised_by)
        if not self.reservation_reference.strip():
            raise ValueError("Name the actual inventory/scheduling reservation")
        if len(set(self.inventory_evidence_ids)) != len(self.inventory_evidence_ids):
            raise ValueError("Inventory evidence must be unique")
        if len({r.resource_object_id for r in self.resources}) != len(self.resources):
            raise ValueError("Declare each exclusive resource once")
        return self


class CapabilityCommitment(CommitmentInput):
    actor_object_id: ObjectId
    terms_version: int
    evidence_id: EvidenceId
    committed_at: datetime


class DeliveryReportInput(Contract):
    quantity: Quantity
    unit: Key
    observed_at: datetime
    completed: bool = False
    note: Text
    source_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(max_length=16)] = ()
    corrects_evidence_id: EvidenceId | None = None

    @model_validator(mode="after")
    def meaningful(self) -> Self:
        aware(self.observed_at)
        if not self.unit.strip() or not self.note.strip():
            raise ValueError("Delivery report requires a unit and a meaningful note")
        if len(set(self.source_evidence_ids)) != len(self.source_evidence_ids):
            raise ValueError("Report evidence must be unique")
        return self


class CapabilityDeliveryReport(DeliveryReportInput):
    actor_object_id: ObjectId
    evidence_id: EvidenceId
    reported_at: datetime


class AcceptanceInput(Contract):
    report_evidence_id: EvidenceId
    confirmed_criteria: Annotated[tuple[Key, ...], Field(min_length=1, max_length=12)]
    destination_confirmed: bool
    specification_confirmed: bool
    note: Text

    @model_validator(mode="after")
    def meaningful(self) -> Self:
        if not self.note.strip():
            raise ValueError("Acceptance requires a meaningful human note")
        return self


class CapabilityAcceptance(AcceptanceInput):
    actor_object_id: ObjectId
    evidence_id: EvidenceId
    accepted_at: datetime


class CapabilityRequest(Contract):
    request_id: Key
    version: Annotated[int, Field(ge=1)]
    terms_version: Annotated[int, Field(ge=1)]
    terms: CapabilityRequestTerms
    requester_object_id: ObjectId
    created_at: datetime
    started_at: datetime | None = None
    status: Status = "requested"
    assessment: RequestAssessment | None = None
    commitment: CapabilityCommitment | None = None
    report: CapabilityDeliveryReport | None = None
    acceptance: CapabilityAcceptance | None = None
    feedback: RequestAssessment | None = None
    evidence_ids: tuple[EvidenceId, ...] = ()
    last_reason: str | None = None


class CreateCapabilityRequest(Contract):
    command_id: Key
    terms: CapabilityRequestTerms

    @model_validator(mode="after")
    def meaningful(self) -> Self:
        if not self.command_id.strip():
            raise ValueError("Command ID must not be blank")
        return self


class CapabilityNoteInput(Contract):
    text: Text
    reference: Key
    observed_at: datetime

    @model_validator(mode="after")
    def meaningful(self) -> Self:
        aware(self.observed_at)
        if not self.text.strip() or not self.reference.strip():
            raise ValueError(
                "Describe the attributed information and its paper, voice or human source"
            )
        return self


class CapabilityOperationCommand(Contract):
    command_id: Key
    expected_version: Annotated[int, Field(ge=1)]
    action: Literal[
        "revise", "commit", "start", "report", "accept", "reject", "fail", "cancel", "note"
    ]
    terms: CapabilityRequestTerms | None = None
    commitment: CommitmentInput | None = None
    report: DeliveryReportInput | None = None
    acceptance: AcceptanceInput | None = None
    reason: Text | None = None
    note: CapabilityNoteInput | None = None

    @model_validator(mode="after")
    def coherent(self) -> Self:
        required = {
            "note": "note",
            "revise": "terms",
            "commit": "commitment",
            "report": "report",
            "accept": "acceptance",
            "reject": "reason",
            "fail": "reason",
            "cancel": "reason",
        }
        for name in ("terms", "commitment", "report", "acceptance", "reason", "note"):
            if (getattr(self, name) is not None) != (required.get(self.action) == name):
                raise ValueError(
                    f"{self.action} requires only {required.get(self.action, 'no payload')}"
                )
        if not self.command_id.strip():
            raise ValueError("Command ID must not be blank")
        if self.reason is not None and not self.reason.strip():
            raise ValueError("Describe the reason for the exception or withdrawal")
        return self


class CapabilityRequestConflict(ValueError):
    pass


def new_request(
    request_id: str,
    command: CreateCapabilityRequest,
    *,
    actor: ObjectId,
    at: datetime,
    evidence_id: EvidenceId,
) -> CapabilityRequest:
    aware(at)
    if command.terms.deliver_by is not None and command.terms.deliver_by <= at:
        raise CapabilityRequestConflict("Request a future delivery deadline")
    return CapabilityRequest(
        request_id=request_id,
        version=1,
        terms_version=1,
        terms=command.terms,
        requester_object_id=actor,
        created_at=at,
        evidence_ids=(evidence_id,),
    )


def assessment_transition(
    record: CapabilityRequest,
    assessment: RequestAssessment,
    *,
    feedback: bool = False,
    inputs_current: bool = True,
) -> CapabilityRequest:
    if assessment.terms_version != record.terms_version:
        raise CapabilityRequestConflict("Request terms changed; reassess the current terms")
    if assessment.assessment.capability.capability_id != record.terms.capability.capability_id:
        raise CapabilityRequestConflict("Assessment belongs to another capability")
    if feedback:
        return record.model_copy(update={"version": record.version + 1, "feedback": assessment})
    if record.status in {"in_progress", "awaiting_acceptance", "fulfilled", "failed", "cancelled"}:
        raise CapabilityRequestConflict("Use outcome feedback after execution has started")
    status = (
        "needs_reconfirmation"
        if record.commitment
        else (
            "ready"
            if assessment.assessment.status == "supported"
            and not assessment.assessment.missing_conditions
            and record.terms.deliver_by is not None
            and inputs_current
            else "needs_information"
        )
    )
    return record.model_copy(
        update={
            "version": record.version + 1,
            "assessment": assessment,
            "status": status,
            "last_reason": None
            if inputs_current
            else ("Capability or assessment inputs need review; reassess before commitment."),
        }
    )


def transition(
    record: CapabilityRequest,
    command: CapabilityOperationCommand,
    *,
    actor: ObjectId,
    at: datetime,
    evidence_id: EvidenceId,
    inputs_current: bool = True,
    resource_collision: bool = False,
) -> CapabilityRequest:
    """Only host-authenticated human commands enter this pure state transition."""
    aware(at)
    if command.expected_version != record.version:
        raise CapabilityRequestConflict("Request changed; reload it and submit the current version")
    if record.status in {"fulfilled", "failed", "cancelled"} and command.action != "note":
        raise CapabilityRequestConflict("This request is terminal; its history cannot be rewritten")
    change: dict[str, Any] = {
        "version": record.version + 1,
        "evidence_ids": (*record.evidence_ids, evidence_id),
    }
    action = command.action
    if action == "note":
        assert command.note is not None
        if command.note.observed_at > at:
            raise CapabilityRequestConflict("Information cannot be observed in the future")
    elif action == "revise":
        if record.commitment:
            raise CapabilityRequestConflict(
                "Committed terms are immutable; cancel and request new terms"
            )
        assert command.terms is not None
        if command.terms.deliver_by is not None and command.terms.deliver_by <= at:
            raise CapabilityRequestConflict("Request a future delivery deadline")
        if command.terms.provider_object_id != record.terms.provider_object_id:
            raise CapabilityRequestConflict("A request cannot change provider")
        change.update(
            terms=command.terms,
            terms_version=record.terms_version + 1,
            assessment=None,
            status="requested",
        )
    elif action == "commit":
        draft, review = command.commitment, record.assessment
        assert draft is not None
        if record.terms.deliver_by is None:
            raise CapabilityRequestConflict(
                "Confirm a delivery deadline, revise the request and reassess before committing"
            )
        if record.status not in {"ready", "needs_reconfirmation", "committed"} or review is None:
            raise CapabilityRequestConflict(
                "Resolve missing conditions and reassess before committing"
            )
        if review.assessment.status != "supported" or review.assessment.missing_conditions:
            raise CapabilityRequestConflict(
                "A commitment requires a supported assessment without gaps"
            )
        if (
            draft.assessment_run_id != review.learning_run_id
            or draft.capability != review.assessment.capability
            or review.terms_version != record.terms_version
            or not inputs_current
        ):
            raise CapabilityRequestConflict(
                "Assessment or inputs changed; reassess and explicitly reconfirm"
            )
        if draft.promised_by > record.terms.deliver_by or draft.promised_by <= at:
            raise CapabilityRequestConflict(
                "Commit to a future delivery within the requested deadline"
            )
        if any(r.ends_at > draft.promised_by or r.starts_at < at for r in draft.resources):
            raise CapabilityRequestConflict(
                "Resource bookings must be future windows within the commitment"
            )
        if resource_collision:
            raise CapabilityRequestConflict(
                "Declared resource is already booked; choose another window"
            )
        change.update(
            status="committed",
            commitment=CapabilityCommitment(
                **draft.model_dump(),
                actor_object_id=actor,
                terms_version=record.terms_version,
                evidence_id=evidence_id,
                committed_at=at,
            ),
        )
    elif action == "start":
        if record.status != "committed" or record.commitment is None:
            raise CapabilityRequestConflict("Start requires an explicit current human commitment")
        if not inputs_current:
            raise CapabilityRequestConflict(
                "Inputs changed; reassess and explicitly reconfirm before starting"
            )
        if at >= record.commitment.promised_by:
            raise CapabilityRequestConflict(
                "The commitment deadline has passed; record failure or cancel"
            )
        change.update(status="in_progress", started_at=at)
    elif action == "report":
        if record.status not in {"in_progress", "awaiting_acceptance"}:
            raise CapabilityRequestConflict(
                "Report progress only after work has explicitly started"
            )
        report_draft = command.report
        assert report_draft is not None
        if report_draft.unit != record.terms.unit:
            raise CapabilityRequestConflict(
                "Use the exact requested unit; implicit conversions are not supported"
            )
        if report_draft.observed_at > at:
            raise CapabilityRequestConflict("Delivery observations cannot be in the future")
        if record.started_at is None or report_draft.observed_at < record.started_at:
            raise CapabilityRequestConflict(
                "Report delivery observed after this request's work started"
            )
        if report_draft.corrects_evidence_id is not None:
            if (
                record.report is None
                or report_draft.corrects_evidence_id != record.report.evidence_id
            ):
                raise CapabilityRequestConflict("Correct the exact latest report")
        elif record.report and (
            report_draft.quantity < record.report.quantity
            or report_draft.observed_at < record.report.observed_at
        ):
            raise CapabilityRequestConflict(
                "Cumulative progress cannot decrease; explicitly correct the latest report"
            )
        change.update(
            status="awaiting_acceptance" if report_draft.completed else "in_progress",
            report=CapabilityDeliveryReport(
                **report_draft.model_dump(),
                actor_object_id=actor,
                evidence_id=evidence_id,
                reported_at=at,
            ),
        )
    elif action == "accept":
        report, acceptance = record.report, command.acceptance
        assert acceptance is not None
        if record.status != "awaiting_acceptance" or report is None or not report.completed:
            raise CapabilityRequestConflict("Acceptance requires a reported completion")
        if acceptance.report_evidence_id != report.evidence_id:
            raise CapabilityRequestConflict("Accept the exact latest delivery report")
        assert record.commitment is not None
        if (
            report.quantity < record.terms.quantity
            or report.observed_at > record.commitment.promised_by
        ):
            raise CapabilityRequestConflict(
                "Reported delivery is short or late; reject, correct, or record failure"
            )
        if (
            not acceptance.destination_confirmed
            or not acceptance.specification_confirmed
            or set(acceptance.confirmed_criteria) != set(record.terms.acceptance_criteria)
            or len(acceptance.confirmed_criteria) != len(record.terms.acceptance_criteria)
        ):
            raise CapabilityRequestConflict(
                "Confirm destination, specification and every agreed criterion"
            )
        change.update(
            status="fulfilled",
            acceptance=CapabilityAcceptance(
                **acceptance.model_dump(),
                actor_object_id=actor,
                evidence_id=evidence_id,
                accepted_at=at,
            ),
        )
    elif action == "reject":
        if record.status != "awaiting_acceptance":
            raise CapabilityRequestConflict("Reject a reported completion before further work")
        change.update(status="in_progress", last_reason=command.reason)
    else:
        change.update(
            status="failed" if action == "fail" else "cancelled", last_reason=command.reason
        )
    return record.model_copy(update=change)
