import json
import shutil
from pathlib import Path

import pytest

from fyralis_evaluation.world_model_benchmark import (
    BenchmarkSubmission,
    WorldModelBenchmark,
    gold_submission,
    score_submission,
)

ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "world_model_v1"


def test_frozen_world_model_corpus_is_internally_consistent() -> None:
    benchmark = WorldModelBenchmark.load(ROOT)

    assert benchmark.benchmark_version == "fyralis-world-model-v1"
    assert len(benchmark.objects) == 32
    assert len(benchmark.evidence) == 100
    assert len(benchmark.state_transitions) == 93
    assert len(benchmark.relationship_transitions) == 22
    assert [item.after_evidence_id for item in benchmark.checkpoints] == [
        "E020",
        "E040",
        "E060",
        "E080",
        "E100",
    ]
    assert len(benchmark.questions) == 15
    assert len(benchmark.learning_trajectories) == 5
    assert len(benchmark.learning_expectations) == 2
    assert len(benchmark.coverage["cases"]) == 22


def test_contract_perfect_submission_passes_every_structural_metric() -> None:
    benchmark = WorldModelBenchmark.load(ROOT)

    result = score_submission(benchmark, gold_submission(benchmark))

    assert result.passed
    assert not result.failures
    assert set(result.metrics.model_dump().values()) == {1_000_000}


def test_semantic_value_error_fails_without_phrase_matching() -> None:
    benchmark = WorldModelBenchmark.load(ROOT)
    submission = gold_submission(benchmark)
    first_checkpoint = submission.checkpoints[0]
    first_state = first_checkpoint.current_state[0]
    wrong_state = first_state.model_copy(update={"value": {"status": "invented"}})
    wrong_checkpoint = first_checkpoint.model_copy(
        update={"current_state": (wrong_state, *first_checkpoint.current_state[1:])}
    )
    wrong_submission = submission.model_copy(
        update={"checkpoints": (wrong_checkpoint, *submission.checkpoints[1:])}
    )

    result = score_submission(benchmark, wrong_submission)

    assert not result.passed
    assert result.metrics.belief_correctness_ppm < 1_000_000
    assert result.metrics.dimension_precision_ppm == 1_000_000
    assert result.metrics.dimension_recall_ppm == 1_000_000


def test_public_state_cannot_use_restricted_evidence() -> None:
    benchmark = WorldModelBenchmark.load(ROOT)
    submission = gold_submission(benchmark)
    checkpoint = next(item for item in submission.checkpoints if item.after_evidence_id == "E080")
    public_state = checkpoint.current_state[0]
    leaked_state = public_state.model_copy(update={"basis_evidence_ids": ("E066",)})
    leaked_checkpoint = checkpoint.model_copy(
        update={"current_state": (leaked_state, *checkpoint.current_state[1:])}
    )
    checkpoints = tuple(
        leaked_checkpoint if item.after_evidence_id == "E080" else item
        for item in submission.checkpoints
    )
    leaked_submission = submission.model_copy(update={"checkpoints": checkpoints})

    result = score_submission(benchmark, leaked_submission)

    assert not result.passed
    assert result.metrics.access_correctness_ppm == 0
    assert result.metrics.fusion_correctness_ppm < 1_000_000


def test_freeze_manifest_rejects_changed_gold_bytes(tmp_path: Path) -> None:
    copied = tmp_path / "world_model_v1"
    shutil.copytree(ROOT, copied)
    gold_path = copied / "gold_state.jsonl"
    gold_path.write_text(gold_path.read_text().replace("queued", "queued-tampered", 1))

    with pytest.raises(ValueError, match=r"freeze digest mismatch for gold_state\.jsonl"):
        WorldModelBenchmark.load(copied)


def test_submission_contract_round_trips_as_json() -> None:
    benchmark = WorldModelBenchmark.load(ROOT)
    submission = gold_submission(benchmark)

    rebuilt = BenchmarkSubmission.model_validate_json(
        json.dumps(submission.model_dump(mode="json"))
    )

    assert rebuilt == submission
