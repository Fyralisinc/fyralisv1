import json
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from psycopg import Connection

from fyralis.app import compose_runtime
from fyralis.app.companyyear import MutableCorpusClock, ProviderFreeCorpusModel
from fyralis.evaluation.world_model_benchmark import (
    BenchmarkSubmission,
    WorldModelBenchmark,
    gold_submission,
)
from fyralis.evaluation.world_model_runtime import (
    CodexWorldModelProjector,
    CodexWorldModelProjectorConfig,
    FyralisWorldModelLearningRunner,
    FyralisWorldModelRunner,
    ProviderFreeWorldModelLearningModel,
    WorldModelRuntimeObservation,
    _benchmark_answer_text,
    build_gold_blind_request,
    diagnose_submission,
    validate_projection_fidelity,
)
from fyralis.foundation import EvidenceId
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    SemanticExecutionConfig,
)

ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "world_model_v1"


def test_runtime_answer_text_replaces_unstable_evidence_ids() -> None:
    assert (
        _benchmark_answer_text(
            "Supported by [Evidence ev_runtime_1].",
            {EvidenceId("ev_runtime_1"): "E014"},
        )
        == "Supported by [Evidence E014]."
    )


def _config() -> SemanticExecutionConfig:
    return SemanticExecutionConfig(
        provider_id="world-model-provider-free-test",
        model_version="native-runtime-mirror-v1",
        prompt_version=STATE_ONLY_PROMPT_VERSION,
        protocol_version=STATE_ONLY_PROTOCOL_VERSION,
        bootstrap_max_characters=100_000,
        max_search_rounds=2,
        max_questions_per_search=2,
        search_max_results=12,
        search_max_characters=12_000,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
        max_actions_per_finalization=16,
        max_evidence_references_per_finalization=64,
    )


def test_gold_blind_runtime_request_excludes_expected_answers_and_effects() -> None:
    benchmark = WorldModelBenchmark.load(ROOT)

    request = build_gold_blind_request(benchmark)
    payload = request.model_dump_json()

    assert len(request.evidence) == 100
    assert len(request.questions) == 15
    assert len(request.relationship_vocabulary) == 10
    assert len(request.learning_tasks) == 2
    assert "ideal_answer" not in payload
    assert "required_current_state_keys" not in payload
    assert "expected_effects" not in payload
    assert "gold_state" not in payload


def test_codex_projector_is_one_call_and_receives_no_gold_fields(tmp_path: Path) -> None:
    benchmark = WorldModelBenchmark.load(ROOT)
    request = build_gold_blind_request(benchmark)
    observation = WorldModelRuntimeObservation(
        benchmark_version=benchmark.benchmark_version,
        execution_id="projector-test",
        tenant_id="projector-test-tenant",
        completed_through_evidence_id=None,
        batches=(),
    )
    empty = BenchmarkSubmission(
        benchmark_version=benchmark.benchmark_version,
        operations=(),
        checkpoints=(),
        questions=(),
        learnings=(),
    )
    prompts: list[str] = []

    def run(
        command: tuple[str, ...],
        prompt: str,
        workspace: Path,
        timeout: float,
    ) -> subprocess.CompletedProcess[str]:
        del workspace, timeout
        prompts.append(prompt)
        output = Path(command[command.index("--output-last-message") + 1])
        output.write_text(json.dumps(empty.model_dump(mode="json")))
        return subprocess.CompletedProcess(command, 0, "", "")

    projector = CodexWorldModelProjector(
        CodexWorldModelProjectorConfig(executable="codex-test"),
        runner=run,
    )

    assert projector.project(request, observation) == empty
    assert projector.call_count == 1
    assert "ideal_answer" not in prompts[0]
    assert "required_current_state_keys" not in prompts[0]
    assert request.evidence[0].content not in prompts[0]
    assert '"learning_trajectories"' not in prompts[0]
    divergences = diagnose_submission(benchmark, empty)
    assert {item.surface for item in divergences} == {
        "checkpoint",
        "learning",
        "lifecycle",
        "question",
    }

    fidelity = validate_projection_fidelity(
        request,
        observation,
        gold_submission(benchmark),
    )
    assert fidelity
    assert {item.surface for item in fidelity} >= {
        "checkpoint",
        "learning",
        "operation",
        "question",
    }


def test_first_batch_runs_through_real_postgres_composition(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    benchmark = WorldModelBenchmark.load(ROOT)
    request = build_gold_blind_request(benchmark)
    clock = MutableCorpusClock(datetime.now(UTC) - timedelta(seconds=1))
    config = _config()
    application = compose_runtime(
        connection_factory,
        ProviderFreeCorpusModel(search_before_finalization=False),
        clock=clock,
        semantic_config=config,
        assimilation_batch_size=5,
    )
    runner = FyralisWorldModelRunner(
        application,
        connection_factory,
        clock,
        semantic_config=config,
    )

    observation = runner.execute(
        request,
        execution_id="provider-free-first-batch",
        max_batches=1,
        ask_questions=False,
    )

    assert observation.completed_through_evidence_id == "E005"
    assert len(observation.batches) == 1
    assert [item.benchmark_evidence_id for item in observation.batches[0].evidence] == [
        "E001",
        "E002",
        "E003",
        "E004",
        "E005",
    ]
    assert observation.batches[0].workflows
    assert observation.semantic_calls >= 1
    assert all(
        item.access_scope
        for item in (
            *observation.batches[0].current_state,
            *observation.batches[0].current_propositions,
        )
    )
    assert observation.learning_status.value == "unsupported"


def test_public_learning_miniworld_runs_real_postgres_loop_and_replays(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    benchmark = WorldModelBenchmark.load(ROOT)
    request = build_gold_blind_request(benchmark)
    clock = MutableCorpusClock(datetime.now(UTC) - timedelta(seconds=1))
    config = _config()
    learning_model = ProviderFreeWorldModelLearningModel()
    application = compose_runtime(
        connection_factory,
        ProviderFreeCorpusModel(search_before_finalization=False),
        clock=clock,
        semantic_config=config,
        assimilation_batch_size=5,
        learning_model=learning_model,
    )
    runner = FyralisWorldModelRunner(
        application,
        connection_factory,
        clock,
        semantic_config=config,
        learning_runner=FyralisWorldModelLearningRunner(
            application,
            config,
            learning_model,
        ),
    )

    observation = runner.execute(
        request,
        execution_id="provider-free-learning-miniworld",
        max_batches=1,
        ask_questions=False,
    )

    assert observation.learning_status.value == "completed", observation.learning_error
    assert [item.learning_id for item in observation.learned_outputs] == ["L-01", "L-02"]
    assert len(learning_model.requests) == 1
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status FROM semantic_runs.learning_batches"
        ).fetchone() == ("completed",)
        assert connection.execute(
            """
            SELECT count(*)
            FROM semantic_runs.object_local_state_entry_versions
            WHERE formation_mode = 'synthesized'
            """
        ).fetchone() == (1,)
