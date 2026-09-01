from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract, EvidenceId, ObjectId

NonEmpty = Annotated[str, Field(min_length=1)]
SCORER_VERSION = "semantic-commitments-v1"


class StateCommitmentExpectation(Contract):
    expectation_id: NonEmpty
    object_id: ObjectId
    dimension: NonEmpty
    required_concepts: Annotated[tuple[tuple[NonEmpty, ...], ...], Field(min_length=1)]
    forbidden_concepts: tuple[tuple[NonEmpty, ...], ...] = ()
    required_support_evidence_ids: tuple[EvidenceId, ...] = ()
    effective_at: datetime | None = None
    active: bool = True

    @model_validator(mode="after")
    def nonempty_concept_alternatives(self) -> StateCommitmentExpectation:
        if any(not alternatives for alternatives in self.required_concepts):
            raise ValueError("required semantic concepts need at least one alternative")
        if any(not alternatives for alternatives in self.forbidden_concepts):
            raise ValueError("forbidden semantic concepts need at least one alternative")
        return self


class ObservedStateCommitment(Contract):
    object_id: ObjectId
    dimension: NonEmpty
    statement: NonEmpty
    support_evidence_ids: tuple[EvidenceId, ...] = ()
    effective_at: datetime | None = None
    active: bool = True


class StateCommitmentScore(Contract):
    scorer_version: NonEmpty = SCORER_VERSION
    expectation_id: NonEmpty
    object_found: bool
    dimension_found: bool
    currentness_correct: bool
    meaning_correct: bool
    effective_time_correct: bool
    support_correct: bool
    passed: bool
    errors: tuple[NonEmpty, ...] = ()


class AnswerCommitmentExpectation(Contract):
    expectation_id: NonEmpty
    required_concepts: Annotated[tuple[tuple[NonEmpty, ...], ...], Field(min_length=1)]
    forbidden_concepts: tuple[tuple[NonEmpty, ...], ...] = ()
    citation_required: bool = True


class ObservedAnswerCommitment(Contract):
    text: str | None = None
    citation_count: Annotated[int, Field(ge=0)] = 0
    search_count: Annotated[int, Field(ge=0)] = 0
    error_type: str | None = None


class AnswerCommitmentScore(Contract):
    scorer_version: NonEmpty = SCORER_VERSION
    expectation_id: NonEmpty
    answered: bool
    meaning_correct: bool
    citation_correct: bool
    search_count: Annotated[int, Field(ge=0)]
    passed: bool
    errors: tuple[NonEmpty, ...] = ()


def score_state_commitment(
    expected: StateCommitmentExpectation,
    observed: tuple[ObservedStateCommitment, ...],
) -> StateCommitmentScore:
    object_matches = tuple(item for item in observed if item.object_id == expected.object_id)
    dimension = _normalize_dimension(expected.dimension)
    lineage_matches = tuple(
        item for item in object_matches if _normalize_dimension(item.dimension) == dimension
    )
    active_matches = tuple(item for item in lineage_matches if item.active)
    object_found = bool(object_matches)
    dimension_found = bool(lineage_matches)
    currentness_correct = bool(active_matches) == expected.active
    candidate = active_matches[0] if expected.active and len(active_matches) == 1 else None
    meaning_correct = candidate is not None and _meaning_matches(
        candidate.statement,
        expected.required_concepts,
        expected.forbidden_concepts,
    )
    effective_time_correct = candidate is not None and (
        expected.effective_at is None or candidate.effective_at == expected.effective_at
    )
    support_correct = candidate is not None and set(expected.required_support_evidence_ids) <= set(
        candidate.support_evidence_ids
    )
    if not expected.active:
        meaning_correct = effective_time_correct = support_correct = currentness_correct
    errors: list[str] = []
    if not object_found:
        errors.append("object_missing")
    if not dimension_found:
        errors.append("dimension_missing")
    if not currentness_correct:
        errors.append("currentness_wrong")
    if not meaning_correct:
        errors.append("meaning_wrong")
    if not effective_time_correct:
        errors.append("effective_time_wrong")
    if not support_correct:
        errors.append("support_wrong")
    return StateCommitmentScore(
        expectation_id=expected.expectation_id,
        object_found=object_found,
        dimension_found=dimension_found,
        currentness_correct=currentness_correct,
        meaning_correct=meaning_correct,
        effective_time_correct=effective_time_correct,
        support_correct=support_correct,
        passed=not errors,
        errors=tuple(errors),
    )


def score_answer_commitment(
    expected: AnswerCommitmentExpectation,
    observed: ObservedAnswerCommitment,
) -> AnswerCommitmentScore:
    answered = observed.error_type is None and bool(observed.text)
    meaning_correct = answered and _meaning_matches(
        observed.text or "",
        expected.required_concepts,
        expected.forbidden_concepts,
    )
    citation_correct = not expected.citation_required or observed.citation_count > 0
    errors: list[str] = []
    if not answered:
        errors.append("unanswered")
    if not meaning_correct:
        errors.append("meaning_wrong")
    if not citation_correct:
        errors.append("citation_missing")
    return AnswerCommitmentScore(
        expectation_id=expected.expectation_id,
        answered=answered,
        meaning_correct=meaning_correct,
        citation_correct=citation_correct,
        search_count=observed.search_count,
        passed=not errors,
        errors=tuple(errors),
    )


def _meaning_matches(
    text: str,
    required: tuple[tuple[str, ...], ...],
    forbidden: tuple[tuple[str, ...], ...],
) -> bool:
    terms = _semantic_terms(text)
    return all(
        any(_semantic_terms(alternative) <= terms for alternative in alternatives)
        for alternatives in required
    ) and not any(
        any(_semantic_terms(alternative) <= terms for alternative in alternatives)
        for alternatives in forbidden
    )


def _semantic_terms(value: str) -> frozenset[str]:
    aliases = {
        "approval": "approve",
        "approved": "approve",
        "approves": "approve",
        "blocked": "block",
        "blocking": "block",
        "resumed": "resume",
        "resumption": "resume",
        "restored": "restore",
    }
    return frozenset(
        aliases.get(token, token) for token in re.findall(r"[a-z0-9]+", value.casefold())
    )


def _normalize_dimension(value: str) -> str:
    return " ".join(value.casefold().split())
