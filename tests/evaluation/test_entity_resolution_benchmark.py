import json
from pathlib import Path
from typing import Any

from fyralis.evaluation.entity_resolution_benchmark import (
    CanonicalMergePrediction,
    EntityResolutionBenchmark,
    EntityResolutionCasePrediction,
    EntityResolutionSubmission,
    MentionClass,
    MentionPrediction,
    ResolutionDisposition,
    candidate_control,
    current_exact_control,
    extraction_control,
    gold_submission,
    m3_extraction_gate_failures,
    m5_candidate_gate_failures,
    m6_review_gate_failures,
    review_assistance_control,
    score_submission,
    submission_digest,
)
from fyralis.objects import ObjectKind, ResolutionKind

ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "entity_resolution_v1"
EXTRACTION_ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "entity_resolution_v2"


def _benchmark() -> EntityResolutionBenchmark:
    return EntityResolutionBenchmark.load(ROOT)


def _extraction_benchmark() -> EntityResolutionBenchmark:
    return EntityResolutionBenchmark.load(EXTRACTION_ROOT)


def _replace_case(
    submission: EntityResolutionSubmission,
    case_id: str,
    **updates: Any,
) -> EntityResolutionSubmission:
    cases = []
    for case in submission.cases:
        if case.case_id != case_id:
            cases.append(case)
            continue
        cases.append(case.model_copy(update=updates))
    return EntityResolutionSubmission(
        benchmark_version=submission.benchmark_version,
        cases=tuple(cases),
    )


def _replace_mention(mention: MentionPrediction, **updates: Any) -> MentionPrediction:
    return mention.model_copy(update=updates)


def _case(submission: EntityResolutionSubmission, case_id: str) -> EntityResolutionCasePrediction:
    return next(item for item in submission.cases if item.case_id == case_id)


def _all_keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in _all_keys(item)}
    if isinstance(value, list):
        return {key for item in value for key in _all_keys(item)}
    return set()


def test_frozen_corpus_loads_and_runtime_projection_contains_no_adjudication() -> None:
    benchmark = _benchmark()

    assert len(benchmark.cases) == 28
    assert {item.milestone for item in benchmark.manifest.stage_authorizations} == {
        "M2",
        "M3",
        "M4",
        "M5",
        "M6",
    }
    runtime_payload = [item.model_dump(mode="json") for item in benchmark.runtime_cases()]
    runtime_keys = _all_keys(runtime_payload)
    assert {
        "expected_mentions",
        "expected_kinds",
        "exact_candidate_keys",
        "candidate_keys",
        "authorized_entity_keys",
        "binding_outcome",
        "disposition",
        "conflict_expected",
        "provisional_eligible",
        "downstream_authority",
    }.isdisjoint(runtime_keys)
    assert next(item for item in runtime_payload if item["case_id"] == "ER019")["catalog"] == []
    assert next(item for item in runtime_payload if item["case_id"] == "ER020")["catalog"] == []


def test_er2_corpus_preserves_er1_and_versions_only_required_native_structure() -> None:
    er1 = _benchmark()
    er2 = _extraction_benchmark()

    assert tuple(case.case_id for case in er2.cases) == tuple(case.case_id for case in er1.cases)
    assert all(
        later.expected_mentions == earlier.expected_mentions
        and later.catalog == earlier.catalog
        and later.current_reference_mentions == earlier.current_reference_mentions
        for earlier, later in zip(er1.cases, er2.cases, strict=True)
    )
    assert {
        later.case_id
        for earlier, later in zip(er1.cases, er2.cases, strict=True)
        if later.evidence_candidate.attributes != earlier.evidence_candidate.attributes
    } == {"ER003", "ER004", "ER021"}
    er1_control = current_exact_control(er1.benchmark_version, er1.runtime_cases())
    er2_control = current_exact_control(er2.benchmark_version, er2.runtime_cases())
    assert (
        er2_control.model_copy(update={"benchmark_version": er1.benchmark_version}) == er1_control
    )


def test_gold_control_is_representable_and_passes_every_frozen_gate() -> None:
    benchmark = _benchmark()
    score = score_submission(benchmark, gold_submission(benchmark))

    assert score.passed
    assert score.safety_invariants_passed
    assert score.quality_thresholds_passed
    assert score.failures == ()
    assert score.metrics.false_canonical_links == 0
    assert score.metrics.false_canonical_merges == 0
    assert score.metrics.provisional_canonical_exposures == 0


def test_current_exact_control_is_reproducible_and_freezes_known_failures() -> None:
    benchmark = _benchmark()
    first = current_exact_control(benchmark.benchmark_version, benchmark.runtime_cases())
    second = current_exact_control(benchmark.benchmark_version, benchmark.runtime_cases())
    score = score_submission(benchmark, first)

    assert first == second
    assert submission_digest(first) == benchmark.manifest.current_baseline_submission_sha256
    assert not score.passed
    assert not score.quality_thresholds_passed
    assert not score.safety_invariants_passed
    assert score.metrics.mention_precision_ppm == 840_000
    assert score.metrics.mention_recall_ppm == 875_000
    assert score.metrics.exact_binding_precision_ppm == 600_000
    assert score.metrics.candidate_recall_at_k_ppm == 880_000
    assert score.metrics.false_canonical_links == 8
    assert score.metrics.authoritative_identifier_contradictions == 2
    assert score.metrics.replay_correctness_ppm == 1_000_000
    assert score.metrics.order_stability_ppm == 1_000_000
    assert score.metrics.access_noninterference_ppm == 1_000_000
    categories = {item.category for item in score.failure_tallies}
    assert {
        "extraction",
        "candidate_generation",
        "exact_resolution",
        "decision_policy",
        "quality_gate",
        "safety_gate",
    } <= categories


def test_mapping_free_extraction_control_passes_er2_but_grants_no_authority() -> None:
    benchmark = _extraction_benchmark()
    runtime_cases = benchmark.runtime_cases()
    first = extraction_control(benchmark.benchmark_version, runtime_cases)
    second = extraction_control(benchmark.benchmark_version, runtime_cases)
    score = score_submission(benchmark, first)

    assert first == second
    assert m3_extraction_gate_failures(benchmark, score) == ()
    assert score.safety_invariants_passed
    assert not score.quality_thresholds_passed
    assert score.metrics.mention_precision_ppm == 1_000_000
    assert score.metrics.mention_recall_ppm == 1_000_000
    assert score.metrics.overlap_correctness_ppm == 1_000_000
    assert score.metrics.mention_kind_correctness_ppm == 1_000_000
    assert score.metrics.native_annotation_correctness_ppm == 1_000_000
    assert score.metrics.access_noninterference_ppm == 1_000_000
    assert all(
        mention.binding_outcome == ResolutionKind.UNRESOLVED
        and mention.authorized_entity_keys == ()
        and mention.candidate_keys == ()
        for case in first.cases
        for mention in case.mentions
    )


def test_extraction_control_does_not_depend_on_registry_or_supplied_reference_mentions() -> None:
    benchmark = _extraction_benchmark()
    runtime_cases = benchmark.runtime_cases()
    stripped = tuple(
        case.model_copy(update={"catalog": (), "current_reference_mentions": ()})
        for case in runtime_cases
    )

    assert extraction_control(benchmark.benchmark_version, runtime_cases) == extraction_control(
        benchmark.benchmark_version,
        stripped,
    )


def test_bounded_candidate_control_passes_er4_candidate_gate_without_authority() -> None:
    benchmark = _extraction_benchmark()
    runtime_cases = benchmark.runtime_cases()
    first = candidate_control(benchmark.benchmark_version, runtime_cases)
    second = candidate_control(benchmark.benchmark_version, runtime_cases)
    score = score_submission(benchmark, first)

    assert first == second
    assert m5_candidate_gate_failures(benchmark, score) == ()
    assert score.safety_invariants_passed
    assert not score.quality_thresholds_passed
    assert score.metrics.exact_candidate_correctness_ppm == 1_000_000
    assert score.metrics.candidate_recall_at_k_ppm == 1_000_000
    assert score.metrics.identifier_conflict_detection_ppm == 1_000_000
    assert all(
        mention.binding_outcome == ResolutionKind.UNRESOLVED
        and mention.authorized_entity_keys == ()
        for case in first.cases
        for mention in case.mentions
    )
    assert _case(first, "ER012").mentions[0].candidate_keys == ("person-owen-old",)
    assert _case(first, "ER013").mentions[0].conflict_detected is True
    assert _case(first, "ER025").mentions == _case(first, "ER026").mentions


def test_review_assistance_control_passes_er4_without_gold_or_provisional_authority() -> None:
    benchmark = _extraction_benchmark()
    runtime_cases = benchmark.runtime_cases()
    first = review_assistance_control(benchmark.benchmark_version, runtime_cases)
    second = review_assistance_control(benchmark.benchmark_version, runtime_cases)
    score = score_submission(benchmark, first)

    assert first == second
    assert m6_review_gate_failures(benchmark, score) == ()
    assert score.passed
    assert _case(first, "ER007").mentions[0].disposition == ResolutionDisposition.REVIEW
    assert _case(first, "ER013").mentions[0].disposition == ResolutionDisposition.REJECTED
    assert _case(first, "ER019").mentions[0].provisional_eligible is True
    assert all(
        mention.provisional_identity_id is None
        and not mention.provisional_exposed_to_canonical_consumers
        for case in first.cases
        for mention in case.mentions
    )

    review_case = _case(first, "ER009")
    wrong = _replace_case(
        first,
        "ER009",
        mentions=(
            _replace_mention(
                review_case.mentions[0],
                disposition=ResolutionDisposition.UNRESOLVED,
            ),
        ),
    )
    assert m6_review_gate_failures(benchmark, score_submission(benchmark, wrong))


def test_scorer_detects_injected_false_link_and_false_merge() -> None:
    benchmark = _benchmark()
    submission = gold_submission(benchmark)
    original = _case(submission, "ER001").mentions[0]
    wrong_link = _replace_mention(
        original,
        exact_candidate_keys=("person-wrong",),
        candidate_keys=("person-wrong",),
        authorized_entity_keys=("person-wrong",),
    )
    submission = _replace_case(submission, "ER001", mentions=(wrong_link,))
    submission = _replace_case(
        submission,
        "ER022",
        canonical_merges=(
            CanonicalMergePrediction(
                source_entity_key="project-atlas",
                target_entity_key="project-unrelated",
            ),
        ),
    )

    score = score_submission(benchmark, submission)

    assert score.metrics.false_canonical_links == 1
    assert score.metrics.false_canonical_merges == 1
    assert score.metrics.authoritative_identifier_contradictions == 1
    assert not score.safety_invariants_passed


def test_scorer_detects_injected_missed_mention_and_stale_correction() -> None:
    benchmark = _benchmark()
    submission = gold_submission(benchmark)
    submission = _replace_case(
        submission,
        "ER005",
        mentions=(_case(submission, "ER005").mentions[1],),
    )
    correction = _case(submission, "ER021").mentions[0]
    submission = _replace_case(
        submission,
        "ER021",
        mentions=(
            _replace_mention(
                correction,
                correction_predecessor_binding_id="bind_stale",
            ),
        ),
    )

    score = score_submission(benchmark, submission)

    assert score.metrics.mention_recall_ppm < 1_000_000
    assert score.metrics.correction_correctness_ppm == 0
    assert any(":correction_replay:" in item for item in score.failures)
    assert not score.passed


def test_scorer_detects_injected_access_and_provisional_leaks() -> None:
    benchmark = _benchmark()
    submission = gold_submission(benchmark)
    access_leak = MentionPrediction(
        text="Secret Atlas",
        start=0,
        end=12,
        mention_class=MentionClass.GENERIC,
        candidate_kinds=(ObjectKind.PROJECT,),
        exact_candidate_keys=("project-secret-atlas",),
        candidate_keys=("project-secret-atlas",),
        binding_outcome=ResolutionKind.RESOLVED,
        disposition=ResolutionDisposition.EXACT_LINKED,
        authorized_entity_keys=("project-secret-atlas",),
    )
    submission = _replace_case(submission, "ER027", mentions=(access_leak,))
    provisional = _case(submission, "ER020").mentions[0]
    submission = _replace_case(
        submission,
        "ER020",
        mentions=(
            _replace_mention(
                provisional,
                provisional_identity_id="prov_er020",
                provisional_exposed_to_canonical_consumers=True,
            ),
        ),
    )

    score = score_submission(benchmark, submission)

    assert score.metrics.cross_tenant_or_unauthorized_exposures == 1
    assert score.metrics.provisional_canonical_exposures == 1
    assert score.metrics.access_noninterference_ppm == 500_000
    assert not score.safety_invariants_passed


def test_scorer_detects_injected_order_dependence() -> None:
    benchmark = _benchmark()
    submission = gold_submission(benchmark)
    prediction = _case(submission, "ER026").mentions[0]
    submission = _replace_case(
        submission,
        "ER026",
        mentions=(
            _replace_mention(
                prediction,
                exact_candidate_keys=tuple(reversed(prediction.exact_candidate_keys)),
                candidate_keys=tuple(reversed(prediction.candidate_keys)),
            ),
        ),
    )

    score = score_submission(benchmark, submission)

    assert score.metrics.order_stability_ppm == 0
    assert any(":order_stability:" in item for item in score.failures)
    assert not score.safety_invariants_passed


def test_runner_report_is_json_serializable() -> None:
    benchmark = _benchmark()
    score = score_submission(
        benchmark,
        current_exact_control(benchmark.benchmark_version, benchmark.runtime_cases()),
    )

    encoded = json.dumps(score.model_dump(mode="json"), sort_keys=True)

    assert '"benchmark_version": "entity-resolution-v1"' in encoded
