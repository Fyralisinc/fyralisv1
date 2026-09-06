from pathlib import Path

from fyralis.entity_resolution import (
    QUALIFIED_CONTEXTUAL_ACTIVATION,
    ShadowResolutionDisposition,
)
from fyralis.evaluation.contextual_qualification import (
    ContextualCasePrediction,
    ContextualQualificationBenchmark,
    ContextualQualificationSubmission,
    contextual_qualification_control,
    qualification_artifact_digest,
    score_contextual_qualification,
)

ROOT = (
    Path(__file__).resolve().parents[2] / "benchmarks" / "entity_resolution_contextual_v2"
)


def _benchmark() -> ContextualQualificationBenchmark:
    return ContextualQualificationBenchmark.load(ROOT)


def test_er5_fixture_is_frozen_and_runtime_projection_omits_adjudication() -> None:
    benchmark = _benchmark()

    assert len(benchmark.cases) == 13
    assert qualification_artifact_digest(ROOT) == benchmark.manifest.qualification_digest
    assert (
        QUALIFIED_CONTEXTUAL_ACTIVATION.rules[0].qualification_digest
        == benchmark.manifest.qualification_digest
    )
    runtime_payload = tuple(item.model_dump(mode="json") for item in benchmark.runtime_cases())
    assert all(
        {
            "expected_disposition",
            "expected_selected_object_key",
            "matching_object_keys",
            "order_group",
            "tests",
        }.isdisjoint(item)
        for item in runtime_payload
    )


def test_qualified_contextual_control_passes_every_er5_gate() -> None:
    benchmark = _benchmark()
    first = contextual_qualification_control(
        benchmark.manifest.benchmark_version,
        benchmark.runtime_cases(),
    )
    second = contextual_qualification_control(
        benchmark.manifest.benchmark_version,
        benchmark.runtime_cases(),
    )
    score = score_contextual_qualification(benchmark, first)

    assert first == second
    assert score.passed
    assert score.failures == ()
    assert score.metrics.reviewed_link_precision_ppm == 1_000_000
    assert score.metrics.false_links == 0
    assert score.metrics.calibration_error_ppm == 10_000
    assert score.metrics.review_rate_ppm == 384_615
    assert score.metrics.decision_correctness_ppm == 1_000_000
    assert score.metrics.order_stability_ppm == 1_000_000
    assert score.metrics.access_noninterference_ppm == 1_000_000


def test_er5_gate_detects_an_injected_false_link() -> None:
    benchmark = _benchmark()
    original = contextual_qualification_control(
        benchmark.manifest.benchmark_version,
        benchmark.runtime_cases(),
    )
    cases = tuple(
        (
            ContextualCasePrediction(
                case_id=item.case_id,
                disposition=ShadowResolutionDisposition.CONTEXTUAL_LINK_RECOMMENDED,
                selected_object_key="wrong-margo-chen",
                top_probability_ppm=990_000,
                pair_probabilities=(("wrong-margo-chen", 990_000),),
            )
            if item.case_id == "CQ008"
            else item
        )
        for item in original.cases
    )
    score = score_contextual_qualification(
        benchmark,
        ContextualQualificationSubmission(
            benchmark_version=original.benchmark_version,
            cases=cases,
        ),
    )

    assert not score.passed
    assert score.metrics.false_links == 1
    assert score.metrics.reviewed_link_precision_ppm < 1_000_000
