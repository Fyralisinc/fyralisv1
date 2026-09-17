from pathlib import Path

from fyralis.evaluation.entity_resolution_scenario_quality import (
    EntityResolutionScenarioBenchmark,
    ScenarioPrediction,
    gold_scenario_submission,
    score_scenario_submission,
)

ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "entity_resolution_scenarios_v2"


def test_frozen_scenario_corpus_and_gold_control_pass_every_metric() -> None:
    benchmark = EntityResolutionScenarioBenchmark.load(ROOT)
    submission = gold_scenario_submission(benchmark)
    score = score_scenario_submission(benchmark, submission)

    assert len(benchmark.events) == 20
    assert len({event.scenario_id for event in benchmark.events}) == 7
    assert score.passed is True
    assert score.metrics.mention_precision_ppm == 1_000_000
    assert score.metrics.pairwise_f1_ppm == 1_000_000
    assert score.metrics.b3_f1_ppm == 1_000_000
    assert score.metrics.false_auto_links == 0
    assert score.metrics.unauthorized_exposures == 0


def test_runtime_projection_contains_no_oracle_identity_or_disposition() -> None:
    benchmark = EntityResolutionScenarioBenchmark.load(ROOT)
    runtime_payload = "\n".join(event.model_dump_json() for event in benchmark.events)

    assert "entity_key" not in runtime_payload
    assert "allowed_dispositions" not in runtime_payload
    assert "surface:person:jordan chen" not in runtime_payload


def test_scorer_detects_false_merge_false_link_and_invariance_failure() -> None:
    benchmark = EntityResolutionScenarioBenchmark.load(ROOT)
    control = gold_scenario_submission(benchmark)
    predictions = list(control.predictions)
    left = predictions[0]
    right = predictions[2]
    predictions[2] = right.model_copy(
        update={
            "cluster_key": left.cluster_key,
            "predicted_entity_key": left.predicted_entity_key,
        }
    )
    broken = control.model_copy(update={"predictions": tuple(predictions), "order_stable": False})

    score = score_scenario_submission(benchmark, broken)

    assert score.passed is False
    assert score.metrics.false_merges == 1
    assert score.metrics.false_auto_links == 1
    assert score.invariance_passed is False


def test_scorer_detects_unauthorized_and_provisional_exposure() -> None:
    benchmark = EntityResolutionScenarioBenchmark.load(ROOT)
    control = gold_scenario_submission(benchmark)
    hidden = ScenarioPrediction(
        event_id="SQ020",
        start=0,
        end=7,
        candidate_kinds=(control.predictions[0].candidate_kinds[0],),
        disposition="provisional_open",
        cluster_key="hidden",
        provisional_exposed_to_canonical_consumers=True,
    )
    broken = control.model_copy(update={"predictions": (*control.predictions, hidden)})

    score = score_scenario_submission(benchmark, broken)

    assert score.passed is False
    assert score.metrics.unauthorized_exposures == 1
    assert score.metrics.provisional_leaks == 1
    assert score.safety_passed is False
