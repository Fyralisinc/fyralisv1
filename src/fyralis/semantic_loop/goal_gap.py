"""Optional read-only Goal-gap proposals; application admission owns every later effect."""

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, HandleKind, RunHandle
from fyralis.semantic_loop.capabilities import CapabilityUse
from fyralis.semantic_loop.goal_assessment import GoalAchievementAssessment

ShortText = Annotated[str, Field(min_length=1, max_length=1000)]
LongText = Annotated[str, Field(min_length=1, max_length=2000)]
EvidenceBasis = Annotated[tuple[RunHandle, ...], Field(min_length=1, max_length=8)]


class GoalGapBrief(Contract):
    """Compact presentation of this assessment, supported by its factual citations."""

    title: Annotated[str, Field(min_length=1, max_length=96)]
    position: Annotated[str, Field(min_length=1, max_length=500)]
    basis_evidence: EvidenceBasis

    @model_validator(mode="after")
    def concise_and_grounded(self) -> "GoalGapBrief":
        if len(self.title.split()) > 14 or "\n" in self.title or "\r" in self.title:
            raise ValueError("Brief title must be one line with at most 14 words")
        if not self.title.strip() or not self.position.strip():
            raise ValueError("Brief text must not be blank")
        if len(self.basis_evidence) != len(set(self.basis_evidence)) or any(
            item.kind != HandleKind.EVIDENCE for item in self.basis_evidence
        ):
            raise ValueError("Brief basis must contain unique Evidence handles")
        return self


class GoalGapIntervention(Contract):
    """A source-supported opportunity to help, never assignment or execution authority."""

    person: RunHandle
    kind: Literal["act", "confirm"]
    reason: Annotated[str, Field(min_length=1, max_length=500)]
    action: Annotated[str, Field(min_length=1, max_length=500)]
    intended_effect: Annotated[str, Field(min_length=1, max_length=500)]
    priority: Literal["now", "next", "uncertain"]
    priority_reason: Annotated[str, Field(min_length=1, max_length=500)]
    basis_evidence: EvidenceBasis

    @model_validator(mode="after")
    def grounded(self) -> "GoalGapIntervention":
        if self.person.kind != HandleKind.OBJECT:
            raise ValueError("Intervention requires an issued Person Object")
        if len(self.basis_evidence) != len(set(self.basis_evidence)) or any(
            item.kind != HandleKind.EVIDENCE for item in self.basis_evidence
        ):
            raise ValueError("Intervention requires unique original Evidence")
        return self


class GoalGapCondition(Contract):
    """One assessment-scoped condition separating Gap structure from its prose."""

    capability_uses: tuple[CapabilityUse, ...] = Field(
        default=(), max_length=8, exclude_if=lambda v: not v
    )
    label: ShortText
    summary: LongText
    status: Literal["satisfied", "unsatisfied", "blocked", "unknown"]
    completion_key: Annotated[str, Field(min_length=1, max_length=200)] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    completion_statement: Annotated[str, Field(min_length=1, max_length=4000)] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    basis_evidence: EvidenceBasis
    interventions: Annotated[tuple[GoalGapIntervention, ...], Field(max_length=8)] = Field(
        default=(), exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def grounded(self) -> "GoalGapCondition":
        if (self.completion_key is None) != (self.completion_statement is None):
            raise ValueError("An admitted criterion requires both its key and exact statement")
        if self.status == "satisfied" and self.interventions:
            raise ValueError("A satisfied condition cannot need intervention")
        if len({item.person for item in self.interventions}) != len(self.interventions):
            raise ValueError("A condition has at most one intervention per Person")
        if len(self.basis_evidence) != len(set(self.basis_evidence)) or any(
            item.kind != HandleKind.EVIDENCE for item in self.basis_evidence
        ):
            raise ValueError("Gap condition basis must contain unique Evidence handles")
        return self


class GoalGapInquiryProposal(Contract):
    question: ShortText
    materiality: ShortText
    resolution_need: LongText
    focus_objects: Annotated[tuple[RunHandle, ...], Field(min_length=1, max_length=8)]
    basis_evidence: EvidenceBasis
    reviewed_investigation_ids: Annotated[tuple[str, ...], Field(max_length=32)] = ()
    novelty_reason: LongText | None = None
    reuse_investigation_id: str | None = None

    @model_validator(mode="after")
    def coherent(self) -> "GoalGapInquiryProposal":
        for values, kind in (
            (self.focus_objects, HandleKind.OBJECT),
            (self.basis_evidence, HandleKind.EVIDENCE),
        ):
            if len(values) != len(set(values)) or any(item.kind != kind for item in values):
                raise ValueError("Gap proposals require unique correctly typed handles")
        if len(self.reviewed_investigation_ids) != len(set(self.reviewed_investigation_ids)):
            raise ValueError("Reviewed inquiry IDs must be unique")
        if any(not item.strip() for item in self.reviewed_investigation_ids):
            raise ValueError("Reviewed inquiry IDs must be nonempty")
        if self.reuse_investigation_id is not None:
            if self.reuse_investigation_id not in self.reviewed_investigation_ids:
                raise ValueError("Reused inquiry must be explicitly reviewed")
            if self.novelty_reason is not None:
                raise ValueError("Reuse cannot claim a novel inquiry")
        elif self.novelty_reason is None:
            raise ValueError("New inquiry requires a concrete novelty reason")
        return self


class GoalInquiryAnswer(Contract):
    investigation_id: ShortText
    answer: LongText
    basis_evidence: EvidenceBasis

    @model_validator(mode="after")
    def original_basis(self) -> "GoalInquiryAnswer":
        if len(set(self.basis_evidence)) != len(self.basis_evidence) or any(
            h.kind != HandleKind.EVIDENCE for h in self.basis_evidence
        ):
            raise ValueError("Inquiry answer requires unique original Evidence")
        return self


class GoalGapAnswerDetails(Contract):
    answered_inquiries: tuple[GoalInquiryAnswer, ...] = Field(
        default=(), max_length=3, exclude_if=lambda v: not v
    )
    achievement: GoalAchievementAssessment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    completion_basis_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    # None preserves immutable historical assessments; native v5 generation requires a brief.
    brief: GoalGapBrief | None = Field(default=None, exclude_if=lambda value: value is None)
    conditions: Annotated[tuple[GoalGapCondition, ...], Field(max_length=8)] = ()
    supporting_inquiries: Annotated[tuple[GoalGapInquiryProposal, ...], Field(max_length=3)] = ()
    next_review_at: datetime | None = None
    review_reason: LongText | None = None
    review_basis_evidence: Annotated[tuple[RunHandle, ...], Field(max_length=8)] = ()

    @model_validator(mode="after")
    def coherent(self) -> "GoalGapAnswerDetails":
        answered = {i.investigation_id for i in self.answered_inquiries}
        if len(answered) != len(self.answered_inquiries) or any(
            p.reuse_investigation_id in answered for p in self.supporting_inquiries
        ):
            raise ValueError(
                "An inquiry cannot be answered twice or reopened in the same assessment"
            )
        if self.next_review_at is None:
            if self.review_reason is not None or self.review_basis_evidence:
                raise ValueError("Review rationale requires a proposed review date")
        elif (
            self.next_review_at.tzinfo is None
            or self.next_review_at.utcoffset() is None
            or self.review_reason is None
            or not self.review_basis_evidence
        ):
            raise ValueError("Review date requires timezone, rationale and original Evidence")
        if len(self.review_basis_evidence) != len(set(self.review_basis_evidence)) or any(
            item.kind != HandleKind.EVIDENCE for item in self.review_basis_evidence
        ):
            raise ValueError("Review basis must contain unique Evidence handles")
        return self


class GoalGapRejection(Contract):
    error_code: Annotated[str, Field(min_length=1, max_length=100)]
    proposal_digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


def reject_goal_gap(value: object, error_code: str = "goal_gap_invalid") -> GoalGapRejection:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return GoalGapRejection(
        error_code=error_code, proposal_digest=hashlib.sha256(encoded.encode()).hexdigest()
    )
