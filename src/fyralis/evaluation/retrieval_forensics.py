"""Provider-free classification of a labeled Retrieval candidate funnel.

The analyzer is deliberately independent of Retrieval execution. Production or replay code emits
canonical stage traces; a hidden evaluation file supplies acceptable Evidence sets and the expected
semantic consequence. This module only compares those two inputs and creates an order-independent
receipt. It never calls a model or mutates runtime state.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract, EvidenceId

NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class RetrievalFailureClass(StrEnum):
    QUESTION_FORMATION = "question_formation"
    RECALL = "recall"
    RANKING = "ranking"
    NEED_ALLOCATION = "need_allocation"
    FINAL_ASSEMBLY = "final_assembly"
    MODEL_USE = "model_use"
    SETTLEMENT = "settlement"
    EVALUATION = "evaluation"


class RetrievalForensicLabel(Contract):
    case_id: NonEmpty
    question: NonEmpty
    minimum_sufficient_evidence_sets: Annotated[
        tuple[Annotated[tuple[EvidenceId, ...], Field(min_length=1)], ...], Field(min_length=1)
    ]
    decisive_counterevidence_ids: tuple[EvidenceId, ...] = ()
    acceptable_alternative_evidence_ids: tuple[EvidenceId, ...] = ()
    irrelevant_distractor_ids: tuple[EvidenceId, ...] = ()
    expected_semantic_consequence: NonEmpty

    @model_validator(mode="after")
    def unique_evidence(self) -> RetrievalForensicLabel:
        for evidence_set in self.minimum_sufficient_evidence_sets:
            if len(evidence_set) != len(set(evidence_set)):
                raise ValueError("one sufficient Evidence set cannot contain duplicates")
        for name, values in (
            ("counterevidence", self.decisive_counterevidence_ids),
            ("alternative Evidence", self.acceptable_alternative_evidence_ids),
            ("distractors", self.irrelevant_distractor_ids),
        ):
            if len(values) != len(set(values)):
                raise ValueError(f"{name} must be unique")
        return self


class RetrievalForensicTrace(Contract):
    case_id: NonEmpty
    question_asked: bool
    compiled_program_ids: tuple[NonEmpty, ...] = ()
    raw_candidate_ids: tuple[EvidenceId, ...] | None = None
    unique_candidate_ids: tuple[EvidenceId, ...] | None = None
    ranked_candidate_ids: tuple[EvidenceId, ...] | None = None
    selected_candidate_ids: tuple[EvidenceId, ...] = ()
    protected_candidate_ids: tuple[EvidenceId, ...] = ()
    issued_candidate_ids: tuple[EvidenceId, ...] = ()
    cited_candidate_ids: tuple[EvidenceId, ...] = ()
    actual_semantic_consequence: str | None = None
    unavailable_stage_reason: str | None = None

    @model_validator(mode="after")
    def coherent_stages(self) -> RetrievalForensicTrace:
        stages = (
            self.raw_candidate_ids,
            self.unique_candidate_ids,
            self.ranked_candidate_ids,
            self.selected_candidate_ids,
            self.protected_candidate_ids,
            self.issued_candidate_ids,
            self.cited_candidate_ids,
        )
        for stage in stages:
            if stage is not None and len(stage) != len(set(stage)):
                raise ValueError("one Retrieval stage cannot contain duplicate Evidence IDs")
        if self.raw_candidate_ids is None and not self.unavailable_stage_reason:
            raise ValueError("an unavailable raw stage requires a typed explanation")
        return self


class RetrievalForensicCaseResult(Contract):
    case_id: NonEmpty
    passed: bool
    primary_classification: RetrievalFailureClass | None = None
    sufficient_evidence_ids: tuple[EvidenceId, ...]
    unavailable_stage_reason: str | None = None

    @model_validator(mode="after")
    def pass_matches_classification(self) -> RetrievalForensicCaseResult:
        if self.passed == (self.primary_classification is not None):
            raise ValueError("a forensic case must either pass or have one primary classification")
        return self


class RetrievalForensicReport(Contract):
    schema_version: Annotated[int, Field(ge=1)] = 1
    analyzer_version: NonEmpty = "retrieval-forensics-v1"
    cases: tuple[RetrievalForensicCaseResult, ...]
    classification_counts: dict[str, Annotated[int, Field(ge=0)]]
    passed_cases: Annotated[int, Field(ge=0)]
    body_digest: Digest
    provider_calls: Annotated[int, Field(ge=0)] = 0
    database_writes: Annotated[int, Field(ge=0)] = 0
    claim_boundary: NonEmpty = (
        "Provider-free labeled funnel comparison; not live-model or production proof."
    )


def analyze_retrieval_forensics(
    labels: tuple[RetrievalForensicLabel, ...],
    traces: tuple[RetrievalForensicTrace, ...],
) -> RetrievalForensicReport:
    """Classify each hidden label at the first failed stage of the candidate funnel."""

    labels_by_id = _index(labels, "label")
    traces_by_id = _index(traces, "trace")
    if set(labels_by_id) != set(traces_by_id):
        raise ValueError("forensic labels and traces must have exactly matching case IDs")
    cases = tuple(
        _classify(labels_by_id[case_id], traces_by_id[case_id]) for case_id in sorted(labels_by_id)
    )
    counts = Counter(
        item.primary_classification.value
        for item in cases
        if item.primary_classification is not None
    )
    body = {
        "analyzer_version": "retrieval-forensics-v1",
        "cases": [item.model_dump(mode="json") for item in cases],
        "classification_counts": dict(sorted(counts.items())),
        "passed_cases": sum(item.passed for item in cases),
        "provider_calls": 0,
        "database_writes": 0,
    }
    return RetrievalForensicReport(
        cases=cases,
        classification_counts=dict(sorted(counts.items())),
        passed_cases=sum(item.passed for item in cases),
        body_digest=_digest(body),
    )


def _classify(
    label: RetrievalForensicLabel,
    trace: RetrievalForensicTrace,
) -> RetrievalForensicCaseResult:
    sufficient = _first_sufficient_set(label, trace)
    if not trace.question_asked:
        classification = RetrievalFailureClass.QUESTION_FORMATION
    elif trace.raw_candidate_ids is None:
        classification = RetrievalFailureClass.EVALUATION
    elif sufficient is None:
        possible = _acceptable_ids(label)
        if not possible & set(trace.raw_candidate_ids):
            classification = RetrievalFailureClass.RECALL
        elif trace.ranked_candidate_ids is not None and not (
            possible & set(trace.ranked_candidate_ids)
        ):
            classification = RetrievalFailureClass.RANKING
        elif not possible & set(trace.selected_candidate_ids):
            classification = RetrievalFailureClass.NEED_ALLOCATION
        elif not possible & set(trace.issued_candidate_ids):
            classification = RetrievalFailureClass.FINAL_ASSEMBLY
        elif not possible & set(trace.cited_candidate_ids):
            classification = RetrievalFailureClass.MODEL_USE
        else:
            classification = RetrievalFailureClass.SETTLEMENT
    elif not set(sufficient) <= set(trace.selected_candidate_ids):
        classification = RetrievalFailureClass.NEED_ALLOCATION
    elif not set(sufficient) <= set(trace.protected_candidate_ids) or not set(sufficient) <= set(
        trace.issued_candidate_ids
    ):
        classification = RetrievalFailureClass.FINAL_ASSEMBLY
    elif not set(sufficient) <= set(trace.cited_candidate_ids):
        classification = RetrievalFailureClass.MODEL_USE
    elif trace.actual_semantic_consequence != label.expected_semantic_consequence:
        classification = RetrievalFailureClass.SETTLEMENT
    else:
        classification = None
    return RetrievalForensicCaseResult(
        case_id=label.case_id,
        passed=classification is None,
        primary_classification=classification,
        sufficient_evidence_ids=() if sufficient is None else sufficient,
        unavailable_stage_reason=trace.unavailable_stage_reason,
    )


def _first_sufficient_set(
    label: RetrievalForensicLabel,
    trace: RetrievalForensicTrace,
) -> tuple[EvidenceId, ...] | None:
    issued = set(trace.issued_candidate_ids)
    return next(
        (item for item in label.minimum_sufficient_evidence_sets if set(item) <= issued),
        None,
    )


def _acceptable_ids(label: RetrievalForensicLabel) -> set[EvidenceId]:
    return {
        *(item for group in label.minimum_sufficient_evidence_sets for item in group),
        *label.acceptable_alternative_evidence_ids,
    }


def _index[ItemT: RetrievalForensicLabel | RetrievalForensicTrace](
    items: tuple[ItemT, ...], field: str
) -> dict[str, ItemT]:
    indexed = {item.case_id: item for item in items}
    if len(indexed) != len(items):
        raise ValueError(f"forensic {field} case IDs must be unique")
    return indexed


def _digest(value: object) -> str:
    rendered = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(rendered.encode()).hexdigest()
