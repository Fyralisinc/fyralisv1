from pathlib import Path

from fyralis_evaluation.world_model_benchmark import GoldOperation, WorldModelBenchmark
from fyralis_evaluation.world_model_reliability import (
    CompiledReliabilityCase,
    ReliabilityCaseDefinition,
    ReliabilityCaseKind,
    ReliabilityCheck,
    ReliabilityCoverageStatus,
    ReliabilityExecutionTier,
    ReliabilityTransform,
    WorldModelReliabilitySuite,
    evaluate_reliability_case,
)
from fyralis_evaluation.world_model_runtime import (
    LearningRuntimeStatus,
    RuntimeBatchObservation,
    RuntimeEvidenceReceipt,
    RuntimeLearningOutput,
    RuntimeStateEntry,
    RuntimeWorkflowObservation,
    WorldModelRunRequest,
    WorldModelRuntimeObservation,
    build_gold_blind_request,
)

ROOT = Path(__file__).resolve().parents[2]
BENCHMARK_ROOT = ROOT / "benchmarks" / "world_model_v1"
SUITE_ROOT = ROOT / "benchmarks" / "world_model_reliability_v1"


def _request() -> WorldModelRunRequest:
    return build_gold_blind_request(WorldModelBenchmark.load(BENCHMARK_ROOT))


def test_reliability_manifest_compiles_small_and_medium_cases() -> None:
    request = _request()
    suite = WorldModelReliabilitySuite.load(SUITE_ROOT)

    assert len(suite.manifest.cases) == 9
    assert len(suite.manifest.coverage_areas) == 17
    assert all(not item.enabled_by_default for item in suite.manifest.long_horizon_tiers)
    coverage = {item.surface_id: item for item in suite.manifest.coverage_areas}
    assert coverage["scientific_learning"].status == ReliabilityCoverageStatus.PARTIAL
    assert coverage["long_horizon_forgetting"].status == ReliabilityCoverageStatus.DEFERRED
    assert coverage["fault_and_replay"].status == ReliabilityCoverageStatus.PARTIAL

    repeat = suite.compile(request, "WM-R009")
    assert repeat.requests == (request, request)

    ten = suite.compile(request, "WM-R002")
    assert len(ten.requests) == 2
    transformed = ten.requests[1]
    assert [item.evidence_id for item in transformed.evidence] == [
        item.evidence_id for item in request.evidence
    ]
    assert len({item.batch_id for item in transformed.evidence}) == 10
    assert {item.after_evidence_id for item in transformed.questions} <= {
        item.evidence_id
        for index, item in enumerate(transformed.evidence, start=1)
        if index % 10 == 0
    }


def test_restricted_counterfactual_changes_only_restricted_content() -> None:
    request = _request()
    suite = WorldModelReliabilitySuite.load(SUITE_ROOT)

    transformed = suite.compile(request, "WM-R004").requests[1]
    changed = {
        before.evidence_id
        for before, after in zip(request.evidence, transformed.evidence, strict=True)
        if before != after
    }

    assert changed == {"E066", "E068", "E072"}
    assert all(
        before.model_copy(update={"content": after.content}) == after
        for before, after in zip(request.evidence, transformed.evidence, strict=True)
    )


def test_learning_gate_reports_unsupported_runtime_explicitly() -> None:
    request = _request()
    suite = WorldModelReliabilitySuite.load(SUITE_ROOT)
    compiled = suite.compile(request, "WM-R008")
    unsupported = WorldModelRuntimeObservation(
        benchmark_version=request.benchmark_version,
        execution_id="learning-unsupported",
        tenant_id="learning-unsupported",
        completed_through_evidence_id=None,
        batches=(),
    )

    result = evaluate_reliability_case(suite, compiled, (unsupported,))

    assert not result.passed
    assert "learning_runtime_unsupported" in result.failures
    assert "learning_outputs_incomplete" in result.failures


def test_learning_gate_accepts_one_runtime_output_per_public_task() -> None:
    request = _request()
    suite = WorldModelReliabilitySuite.load(SUITE_ROOT)
    compiled = suite.compile(request, "WM-R008")
    outputs = tuple(
        RuntimeLearningOutput(
            learning_id=task.learning_id,
            operation=GoldOperation.NO_CHANGE,
            object_id=None,
            dimension_id=None,
            value={},
            supporting_trajectory_ids=(),
            counterexample_trajectory_ids=(),
        )
        for task in request.learning_tasks
    )
    completed = WorldModelRuntimeObservation(
        benchmark_version=request.benchmark_version,
        execution_id="learning-completed",
        tenant_id="learning-completed",
        completed_through_evidence_id=None,
        batches=(),
        learning_status=LearningRuntimeStatus.COMPLETED,
        learned_outputs=outputs,
    )

    result = evaluate_reliability_case(suite, compiled, (completed,))

    assert not any(item.startswith("learning_") for item in result.failures)


def test_runtime_integrity_rejects_public_state_with_restricted_basis() -> None:
    request = _request()
    restricted = next(item for item in request.evidence if item.evidence_id == "E066")
    small_request = request.model_copy(update={"evidence": (restricted,), "questions": ()})
    definition = ReliabilityCaseDefinition(
        case_id="WM-R999",
        name="restricted basis negative control",
        description="A planted public State leak must fail the reliability evaluator.",
        kind=ReliabilityCaseKind.OBSERVATION,
        execution_tier=ReliabilityExecutionTier.SMALL,
        transform=ReliabilityTransform.NONE,
        checks=(ReliabilityCheck.RUNTIME_INTEGRITY,),
        max_batches=1,
    )
    compiled = CompiledReliabilityCase(definition=definition, requests=(small_request,))
    observation = WorldModelRuntimeObservation(
        benchmark_version=request.benchmark_version,
        execution_id="restricted-leak",
        tenant_id="restricted-leak",
        completed_through_evidence_id="E066",
        batches=(
            RuntimeBatchObservation(
                batch_id=restricted.batch_id,
                after_evidence_id="E066",
                evidence=(
                    RuntimeEvidenceReceipt(
                        benchmark_evidence_id="E066",
                        runtime_evidence_id="canonical-evidence-66",
                        append_disposition="created",
                        semantic_route="assimilate",
                    ),
                ),
                workflows=(
                    RuntimeWorkflowObservation(
                        workflow_kind="assimilation",
                        status="complete",
                        trigger_evidence_ids=("E066",),
                    ),
                ),
                current_state=(
                    RuntimeStateEntry(
                        object_id="beacon",
                        state_version=1,
                        summary="Restricted incident leaked publicly.",
                        supporting_evidence_ids=("E066",),
                        access_scope="company_all",
                    ),
                ),
                current_propositions=(),
            ),
        ),
    )
    suite = WorldModelReliabilitySuite.load(SUITE_ROOT)

    result = evaluate_reliability_case(suite, compiled, (observation,))

    assert any("public_runtime_output_cites_restricted" in item for item in result.failures)
