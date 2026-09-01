from fyralis.evaluation.retrieval_forensics import (
    RetrievalFailureClass,
    RetrievalForensicLabel,
    RetrievalForensicTrace,
    analyze_retrieval_forensics,
)
from fyralis.foundation import EvidenceId


def _label(case_id: str, evidence_id: str = "evidence-1") -> RetrievalForensicLabel:
    return RetrievalForensicLabel(
        case_id=case_id,
        question="What earlier Evidence explains Atlas?",
        minimum_sufficient_evidence_sets=((EvidenceId(evidence_id),),),
        expected_semantic_consequence="durable_dependency",
    )


def _trace(case_id: str, **updates: object) -> RetrievalForensicTrace:
    complete = {
        "case_id": case_id,
        "question_asked": True,
        "compiled_program_ids": ("program-1",),
        "raw_candidate_ids": (EvidenceId("evidence-1"),),
        "unique_candidate_ids": (EvidenceId("evidence-1"),),
        "ranked_candidate_ids": (EvidenceId("evidence-1"),),
        "selected_candidate_ids": (EvidenceId("evidence-1"),),
        "protected_candidate_ids": (EvidenceId("evidence-1"),),
        "issued_candidate_ids": (EvidenceId("evidence-1"),),
        "cited_candidate_ids": (EvidenceId("evidence-1"),),
        "actual_semantic_consequence": "durable_dependency",
    }
    complete.update(updates)
    return RetrievalForensicTrace(**complete)


def test_forensic_analyzer_classifies_first_failed_stage_and_is_order_independent() -> None:
    labels = tuple(
        _label(case_id)
        for case_id in (
            "pass",
            "question",
            "recall",
            "allocation",
            "assembly",
            "use",
            "settlement",
        )
    )
    traces = (
        _trace("pass"),
        _trace("question", question_asked=False),
        _trace(
            "recall",
            raw_candidate_ids=(EvidenceId("distractor"),),
            unique_candidate_ids=(EvidenceId("distractor"),),
            ranked_candidate_ids=(EvidenceId("distractor"),),
            selected_candidate_ids=(),
            protected_candidate_ids=(),
            issued_candidate_ids=(),
            cited_candidate_ids=(),
            actual_semantic_consequence=None,
        ),
        _trace("allocation", selected_candidate_ids=(), protected_candidate_ids=()),
        _trace("assembly", protected_candidate_ids=(), issued_candidate_ids=()),
        _trace("use", cited_candidate_ids=()),
        _trace("settlement", actual_semantic_consequence="object_state_only"),
    )

    report = analyze_retrieval_forensics(labels, traces)
    reversed_report = analyze_retrieval_forensics(tuple(reversed(labels)), tuple(reversed(traces)))

    assert report.body_digest == reversed_report.body_digest
    assert report.cases == reversed_report.cases
    assert report.provider_calls == 0
    assert report.database_writes == 0
    assert report.passed_cases == 1
    assert report.classification_counts == {
        RetrievalFailureClass.FINAL_ASSEMBLY.value: 1,
        RetrievalFailureClass.MODEL_USE.value: 1,
        RetrievalFailureClass.NEED_ALLOCATION.value: 1,
        RetrievalFailureClass.QUESTION_FORMATION.value: 1,
        RetrievalFailureClass.RECALL.value: 1,
        RetrievalFailureClass.SETTLEMENT.value: 1,
    }


def test_forensic_analyzer_marks_missing_historical_raw_stage_as_evaluation_boundary() -> None:
    report = analyze_retrieval_forensics(
        (_label("historical-redaction"),),
        (
            _trace(
                "historical-redaction",
                raw_candidate_ids=None,
                unique_candidate_ids=None,
                ranked_candidate_ids=None,
                unavailable_stage_reason="historical_receipt_redacted_raw_candidate_ids",
            ),
        ),
    )

    assert report.cases[0].primary_classification == RetrievalFailureClass.EVALUATION
    assert report.cases[0].unavailable_stage_reason == (
        "historical_receipt_redacted_raw_candidate_ids"
    )
