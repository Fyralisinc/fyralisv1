"""Request-specific uncertainty on existing Learning records, without another truth store."""

from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field

from fyralis.foundation import Contract, EvidenceId, ObjectId

from .capabilities import CapabilityReference
from .learning_assessment import LearningObservation, resolve_learning_quote

if TYPE_CHECKING:
    from .scientific_learning import LearningHypothesisOutput, LearningHypothesisRequest

Text = Annotated[str, Field(min_length=1, max_length=2_000)]


class CapabilityNeed(Contract):
    capability: CapabilityReference
    requested_outcome: Text
    materiality: Text
    resume_investigation_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    answer_evidence_id: EvidenceId | None = Field(default=None, exclude_if=lambda v: v is None)


class CapabilityHumanQuestion(Contract):
    question: Text
    condition: Text
    recipient_object_id: ObjectId
    routing_reason: Text
    routing_observations: Annotated[
        tuple[LearningObservation, ...], Field(min_length=1, max_length=8)
    ]


class CapabilityRequestAssessment(Contract):
    capability: CapabilityReference
    status: Literal["supported", "conditional", "blocked", "unknown"]
    summary: Text
    missing_conditions: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    observations: Annotated[tuple[LearningObservation, ...], Field(min_length=1, max_length=64)]


def validate_capability_need_result(
    context: "LearningHypothesisRequest", output: "LearningHypothesisOutput"
) -> None:
    need, assessment, question = (
        context.capability_need,
        output.request_assessment,
        output.human_question,
    )
    if need is None:
        if assessment is not None or question is not None:
            raise ValueError("Request assessment requires an issued capability need")
        return
    if output.decision == "search":
        return
    if assessment is None:
        raise ValueError("Reassess the issued capability need, including remaining conditions")
    issued = {
        CapabilityReference(capability_id=v.record.capability_id, version=v.record.version)
        for v in context.capability_context
        if v.record.status == "active"
    }
    if assessment.capability not in issued or (
        assessment.capability.capability_id != need.capability.capability_id
    ):
        raise ValueError("Assess an exact issued version of the requested capability")
    latest = max(
        ref.version for ref in issued if ref.capability_id == need.capability.capability_id
    )
    if assessment.capability.version != latest:
        raise ValueError(
            "Reassess using the latest issued capability version: "
            f"{need.capability.capability_id} version {latest} "
            f"(received version {assessment.capability.version})"
        )
    if assessment.status == "supported" and assessment.missing_conditions:
        raise ValueError("A supported request cannot retain missing conditions")
    entries = {
        e.entry_version_id: e
        for t in (
            *context.trajectories,
            *(t for r in context.search_rounds for t in r.trajectories),
        )
        for e in t.entries
    }
    refs = (*assessment.observations, *(question.routing_observations if question else ()))
    for ref in refs:
        entry = entries.get(ref.entry_version_id)
        if entry is None or resolve_learning_quote(ref.quote, entry.statement) is None:
            raise ValueError("Request assessment and routing require exact issued State quotes")
    if question is not None:
        if output.decision != "investigation" or question.condition not in (
            assessment.missing_conditions
        ):
            raise ValueError("A human question must address an unresolved inquiry condition")
        people = {o.object_id for o in context.owner_candidates if o.object_kind == "person"}
        if question.recipient_object_id not in people or not any(
            question.recipient_object_id == entries[r.entry_version_id].object_id
            for r in question.routing_observations
        ):
            raise ValueError("Choose an issued Person with quoted responsibility evidence")
