"""Optional read-only Goal-gap proposals; application admission owns every later effect."""

import hashlib
import json
from datetime import datetime
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract, HandleKind, RunHandle

ShortText = Annotated[str, Field(min_length=1, max_length=1000)]
LongText = Annotated[str, Field(min_length=1, max_length=2000)]
EvidenceBasis = Annotated[tuple[RunHandle, ...], Field(min_length=1, max_length=8)]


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


class GoalGapAnswerDetails(Contract):
    supporting_inquiries: Annotated[tuple[GoalGapInquiryProposal, ...], Field(max_length=3)] = ()
    next_review_at: datetime | None = None
    review_reason: LongText | None = None
    review_basis_evidence: Annotated[tuple[RunHandle, ...], Field(max_length=8)] = ()

    @model_validator(mode="after")
    def coherent(self) -> "GoalGapAnswerDetails":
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
