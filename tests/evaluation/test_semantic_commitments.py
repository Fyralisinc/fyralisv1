from datetime import UTC, datetime

from fyralis_evaluation.semantic_commitments import (
    AnswerCommitmentExpectation,
    ObservedAnswerCommitment,
    ObservedStateCommitment,
    StateCommitmentExpectation,
    score_answer_commitment,
    score_state_commitment,
)


def test_pipeline_meaning_on_migration_lineage_is_not_counted_as_correct() -> None:
    product = "obj_443de1a63d02c7d6be62fa5cab773e41"
    observed = (
        ObservedStateCommitment(
            object_id=product,
            dimension="architecture migration proposal",
            statement=(
                "Product 8A6F7B entered enterprise pipeline on 2022-09-22 with tracked value 41."
            ),
            support_evidence_ids=("ev_7420212b0dfe200fe971160a4f7dfd4d",),
            effective_at=datetime(2022, 9, 22, tzinfo=UTC),
        ),
    )
    expected = StateCommitmentExpectation(
        expectation_id="product-012-enterprise-pipeline",
        object_id=product,
        dimension="enterprise pipeline",
        required_concepts=(("Product 8A6F7B",), ("enterprise pipeline",), ("tracked value 41",)),
        required_support_evidence_ids=("ev_7420212b0dfe200fe971160a4f7dfd4d",),
        effective_at=datetime(2022, 9, 22, tzinfo=UTC),
    )

    score = score_state_commitment(expected, observed)

    assert not score.passed
    assert score.object_found
    assert not score.dimension_found
    assert "dimension_missing" in score.errors


def test_correct_object_dimension_currentness_time_and_support_pass() -> None:
    expected = StateCommitmentExpectation(
        expectation_id="customer-026-launch",
        object_id="customer-026",
        dimension="current customer launch status",
        required_concepts=(("blocked",), ("security remediation",), ("tracked value 50",)),
        required_support_evidence_ids=("e-security",),
        effective_at=datetime(2022, 9, 17, tzinfo=UTC),
    )
    observed = (
        ObservedStateCommitment(
            object_id="customer-026",
            dimension="current customer launch status",
            statement=(
                "Customer 6A4F5F is blocked pending security remediation with tracked value 50."
            ),
            support_evidence_ids=("e-security",),
            effective_at=datetime(2022, 9, 17, tzinfo=UTC),
        ),
    )

    score = score_state_commitment(expected, observed)

    assert score.passed
    assert not score.errors


def test_unanswered_score_preserves_search_accounting() -> None:
    expected = AnswerCommitmentExpectation(
        expectation_id="product-012-resumption-answer",
        required_concepts=(("resumed", "restored"), ("September 7", "2022-09-07")),
    )

    score = score_answer_commitment(
        expected,
        ObservedAnswerCommitment(
            search_count=2,
            error_type="QuestionNotAnswered",
        ),
    )

    assert not score.passed
    assert score.search_count == 2
    assert score.errors == ("unanswered", "meaning_wrong", "citation_missing")


def test_answer_accepts_supported_status_without_optional_platform_names() -> None:
    expected = AnswerCommitmentExpectation(
        expectation_id="product-012-resumption-answer",
        required_concepts=(("resumed", "restored"), ("September 7", "2022-09-07")),
    )

    score = score_answer_commitment(
        expected,
        ObservedAnswerCommitment(
            text=(
                "Product 8A6F7B resumed after a verified correction on September 7. "
                "The available Evidence does not name the source or destination platforms."
            ),
            citation_count=2,
            search_count=1,
        ),
    )

    assert score.passed
