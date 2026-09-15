import json
import shutil
from pathlib import Path

import pytest

from fyralis.evaluation.object_belief_reconciliation import (
    ContractPerfectReconciliationModel,
    ExpectedBeliefEffectKind,
    ObjectBeliefReconciliationBenchmark,
    ShadowRunReport,
    _effect_failures,
    adjudicate_v3_shadow,
    adjudicate_v5_shadow,
    adjudicate_v6_shadow,
    load_v3_accepted_diagnostics,
    load_v4_accepted_diagnostics,
    load_v5_policy,
    load_v6_policy,
    meaning_fragments_present,
    run_bounded_recovery_shadow,
    run_closed_loop_shadow,
    run_expanded_recall_shadow,
    run_isolated_gold_context_shadow,
    score_isolated_reconciliation_response,
)
from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    ObjectLocalStateLifecycle,
    ReconciledBelief,
    ReconciledObject,
)

ROOT = Path(__file__).resolve().parents[2]
BENCHMARK = ROOT / "benchmarks" / "object_belief_reconciliation_v1"
BENCHMARK_V2 = ROOT / "benchmarks" / "object_belief_reconciliation_v2"
BENCHMARK_V3 = ROOT / "benchmarks" / "object_belief_reconciliation_v3"
BENCHMARK_V4 = ROOT / "benchmarks" / "object_belief_reconciliation_v4"
BENCHMARK_V5 = ROOT / "benchmarks" / "object_belief_reconciliation_v5"
BENCHMARK_V6 = ROOT / "benchmarks" / "object_belief_reconciliation_v6"


def test_frozen_reconciliation_benchmark_is_consistent() -> None:
    benchmark = ObjectBeliefReconciliationBenchmark.load(BENCHMARK)

    assert len(benchmark.cases) == 20
    assert len(benchmark.checkpoint.active_beliefs) == 6
    assert benchmark.cases[10].effects[0].owner == "orion"
    assert benchmark.cases[7].effects[0].effect == ExpectedBeliefEffectKind.SUPPORT


def test_frozen_reconciliation_benchmark_rejects_tampering(tmp_path: Path) -> None:
    copied = tmp_path / "benchmark"
    shutil.copytree(BENCHMARK, copied)
    path = copied / "checkpoint_020.json"
    value = json.loads(path.read_text())
    value["active_beliefs"] = []
    path.write_text(json.dumps(value))

    with pytest.raises(ValueError, match="freeze digest mismatch"):
        ObjectBeliefReconciliationBenchmark.load(copied)


def test_v2_changes_only_e019_retention_semantics() -> None:
    v1 = ObjectBeliefReconciliationBenchmark.load(BENCHMARK)
    v2 = ObjectBeliefReconciliationBenchmark.load(BENCHMARK_V2)

    changed = [
        (left, right) for left, right in zip(v1.cases, v2.cases, strict=True) if left != right
    ]
    assert len(changed) == 1
    left, right = changed[0]
    assert left.evidence_id == right.evidence_id == "E019"
    assert left.effects[0].retains_existing_meaning is False
    assert right.effects[0].retains_existing_meaning is True
    assert v1.checkpoint == v2.checkpoint


def test_frozen_v3_policy_pins_v2_and_equivalent_support_only(tmp_path: Path) -> None:
    accepted = load_v3_accepted_diagnostics(BENCHMARK_V3, BENCHMARK_V2)

    assert accepted == frozenset({"E018:unexpected_support:orion.operational_health"})

    copied = tmp_path / "benchmark"
    shutil.copytree(BENCHMARK_V3, copied)
    (copied / "policy.json").write_text("{}")
    with pytest.raises(ValueError, match="freeze digest mismatch"):
        load_v3_accepted_diagnostics(copied, BENCHMARK_V2)


def test_frozen_v4_policy_pins_narrow_external_basis_recall() -> None:
    accepted = load_v4_accepted_diagnostics(BENCHMARK_V4, BENCHMARK_V2, BENCHMARK_V3)

    assert accepted == frozenset({"E018:unexpected_support:orion.operational_health"})


def test_frozen_v5_policy_pins_one_meaning_equivalence() -> None:
    load_v5_policy(BENCHMARK_V5, BENCHMARK_V2, BENCHMARK_V4)


def test_frozen_v6_policy_pins_two_grammatical_forms() -> None:
    load_v6_policy(BENCHMARK_V6, BENCHMARK_V2, BENCHMARK_V4, BENCHMARK_V5)


def test_contract_perfect_closed_loop_reaches_exact_e020_state() -> None:
    benchmark = ObjectBeliefReconciliationBenchmark.load(BENCHMARK)

    report = run_closed_loop_shadow(benchmark, ContractPerfectReconciliationModel(benchmark))

    assert report.passed
    assert report.completed_cases == 20
    assert report.passed_cases == 20
    assert len(report.active_beliefs) == 6
    assert {item.logical_belief_id for item in report.active_beliefs} == {
        item.belief_id for item in benchmark.checkpoint.active_beliefs
    }
    operational = next(
        item
        for item in report.active_beliefs
        if item.logical_belief_id == "orion.operational_health"
    )
    assert operational.establishing_evidence_ids == ("E016", "E017")


def test_contract_perfect_isolated_gold_context_scores_every_case() -> None:
    benchmark = ObjectBeliefReconciliationBenchmark.load(BENCHMARK_V2)

    report = run_isolated_gold_context_shadow(
        benchmark,
        ContractPerfectReconciliationModel(benchmark),
    )

    assert report.passed
    assert report.completed_cases == report.passed_cases == 20


def test_contract_perfect_expanded_recall_reaches_exact_e020_state() -> None:
    benchmark = ObjectBeliefReconciliationBenchmark.load(BENCHMARK_V2)
    delegate = ContractPerfectReconciliationModel(benchmark)

    class CapturingModel:
        def __init__(self) -> None:
            self.requests: list[BeliefReconciliationRequest] = []

        def reconcile_beliefs(
            self, request: BeliefReconciliationRequest
        ) -> BeliefReconciliationOutput:
            self.requests.append(request)
            return delegate.reconcile_beliefs(request)

    model = CapturingModel()
    report = run_expanded_recall_shadow(benchmark, model)
    provider = CodexCliProvider(CodexCliConfig())
    prompt_sizes = [
        len(provider.render_belief_reconciliation_prompt(request)) for request in model.requests
    ]

    assert report.passed
    assert report.completed_cases == report.passed_cases == 20
    assert max(len(request.evidence) for request in model.requests) == 8
    # Keep this bounded eight-Evidence fixture compact with the shared State meaning policy.
    # The frozen pre-alignment renderer already exceeded the former 28k budget (30,821).
    assert max(prompt_sizes) < 36_000


def test_contract_perfect_bounded_recovery_reaches_exact_e020_state() -> None:
    benchmark = ObjectBeliefReconciliationBenchmark.load(BENCHMARK_V2)

    report = run_bounded_recovery_shadow(
        benchmark,
        ContractPerfectReconciliationModel(benchmark),
    )

    assert report.passed
    assert report.completed_cases == report.passed_cases == 20


def test_expanded_recall_surfaces_misplaced_one_hop_episode_and_its_basis() -> None:
    benchmark = ObjectBeliefReconciliationBenchmark.load(BENCHMARK_V2)
    delegate = ContractPerfectReconciliationModel(benchmark)

    class MisplacingModel:
        captured: BeliefReconciliationRequest | None = None

        def reconcile_beliefs(
            self, request: BeliefReconciliationRequest
        ) -> BeliefReconciliationOutput:
            evidence_id = request.trigger_evidence_handles[0].token.upper()
            if evidence_id == "E012":
                acme = next(
                    item for item in request.objects if item.canonical_name == "Acme Industries"
                )
                return BeliefReconciliationOutput(
                    objects=(
                        ReconciledObject(
                            object=acme.object,
                            beliefs=(
                                ReconciledBelief(
                                    belief=None,

                                    topic="expansion dependency",
                                    lifecycle=ObjectLocalStateLifecycle.EPISODIC,
                                    statement=(
                                        "Acme Industries' expansion is blocked until Orion is live."
                                    ),
                                    basis_evidence_handles=request.trigger_evidence_handles,
                                ),
                            ),
                        ),
                    )
                )
            if evidence_id == "E014":
                self.captured = request
                raise RuntimeError("stop after capturing recovery context")
            return delegate.reconcile_beliefs(request)

    model = MisplacingModel()
    report = run_bounded_recovery_shadow(benchmark, model)

    assert report.completed_cases == 14
    assert model.captured is not None
    acme = next(item for item in model.captured.objects if item.canonical_name == "Acme Industries")
    assert acme.write_scope == "referenced_close_only"
    assert [item.topic for item in acme.beliefs] == ["expansion dependency"]
    visible_evidence = {item.handle.token for item in model.captured.evidence}
    assert {"e012", "e014"} <= visible_evidence
    assert acme.beliefs[0].basis_evidence_handles[0].token == "e012"


def test_v3_accepts_only_the_frozen_equivalent_e018_support_diagnostic() -> None:
    benchmark = ObjectBeliefReconciliationBenchmark.load(BENCHMARK_V2)
    delegate = ContractPerfectReconciliationModel(benchmark)

    class SupportingModel:
        def reconcile_beliefs(
            self, request: BeliefReconciliationRequest
        ) -> BeliefReconciliationOutput:
            output = delegate.reconcile_beliefs(request)
            if request.trigger_evidence_handles[0].token.upper() != "E018":
                return output
            orion = next(item for item in request.objects if item.canonical_name == "Orion")
            operational = next(item for item in orion.beliefs if item.topic == "operational health")
            result = output.objects[0]
            return output.model_copy(
                update={
                    "objects": (
                        result.model_copy(
                            update={
                                "beliefs": (
                                    *result.beliefs,
                                    ReconciledBelief(
                                        belief=operational.belief,
                                        topic=operational.topic,
                                        lifecycle=None,
                                        statement=operational.statement,
                                        basis_evidence_handles=request.trigger_evidence_handles,
                                    ),
                                )
                            }
                        ),
                    )
                }
            )

    raw = run_closed_loop_shadow(benchmark, SupportingModel())
    qualified = adjudicate_v3_shadow(raw)

    assert not raw.passed
    assert qualified.passed
    assert qualified.hard_failures == ()
    assert qualified.accepted_diagnostics == ("E018:unexpected_support:orion.operational_health",)


def test_v5_accepts_not_applicable_as_dormant_only_with_full_e004_meaning() -> None:
    benchmark = ObjectBeliefReconciliationBenchmark.load(BENCHMARK_V2)
    delegate = ContractPerfectReconciliationModel(benchmark)

    class EquivalentModel:
        def reconcile_beliefs(
            self, request: BeliefReconciliationRequest
        ) -> BeliefReconciliationOutput:
            if request.trigger_evidence_handles[0].token.upper() != "E004":
                return delegate.reconcile_beliefs(request)
            cp9 = next(item for item in request.objects if item.canonical_name == "CP-9")
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=cp9.object,
                        beliefs=(
                            ReconciledBelief(
                                belief=None,

                                topic="applicability status",
                                lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                                statement=(
                                    "CP-9 is not currently applicable because no Acme EMEA "
                                    "expansion is active."
                                ),
                                basis_evidence_handles=request.trigger_evidence_handles,
                            ),
                        ),
                    ),
                )
            )

    raw = run_bounded_recovery_shadow(benchmark, EquivalentModel())
    qualified = adjudicate_v5_shadow(raw)

    assert raw.failures == ("E004:missing_meaning:cp9.applicability_status",)
    assert qualified.passed
    assert qualified.hard_failures == ()


def test_v6_adjudicates_preserved_currently_inapplicable_live_response() -> None:
    receipt_path = (
        ROOT
        / "artifacts"
        / "evaluation"
        / "object-belief-reconciliation-v2"
        / "runs"
        / "20260825T182329522052Z"
        / "receipt.json"
    )
    receipt = json.loads(receipt_path.read_text())
    report = ShadowRunReport.model_validate_json(json.dumps(receipt["reports"][1]))

    qualified = adjudicate_v6_shadow(report)

    assert qualified.passed
    assert qualified.hard_failures == ()
    assert qualified.accepted_diagnostics == ("E004:missing_meaning:cp9.applicability_status",)


def test_exact_prompt_context_can_be_scored_without_replaying_prior_cases() -> None:
    benchmark = ObjectBeliefReconciliationBenchmark.load(BENCHMARK_V2)
    delegate = ContractPerfectReconciliationModel(benchmark)

    class CapturingModel:
        def __init__(self) -> None:
            self.requests: list[BeliefReconciliationRequest] = []
            self.outputs: list[BeliefReconciliationOutput] = []

        def reconcile_beliefs(
            self, request: BeliefReconciliationRequest
        ) -> BeliefReconciliationOutput:
            output = delegate.reconcile_beliefs(request)
            self.requests.append(request)
            self.outputs.append(output)
            return output

    model = CapturingModel()
    report = run_isolated_gold_context_shadow(benchmark, model)
    observation = score_isolated_reconciliation_response(
        benchmark,
        "E007",
        model.requests[6],
        model.outputs[6],
    )

    assert report.passed
    assert observation.passed
    assert observation.failures == ()


def test_topic_label_wording_does_not_override_correct_owner_and_meaning() -> None:
    benchmark = ObjectBeliefReconciliationBenchmark.load(BENCHMARK)
    expected = benchmark.cases[0].effects[0]
    belief = ReconciledBelief(
        belief=None,

        topic="workflow_stage",
        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
        statement="Orion is queued for production preparation.",
        basis_evidence_handles=(RunHandle(kind=HandleKind.EVIDENCE, token="e001"),),
    )

    assert (
        _effect_failures(
            expected,
            ExpectedBeliefEffectKind.ADD,
            "orion",
            belief,
        )
        == []
    )


def test_meaning_fragments_allow_intervening_legal_name_tokens() -> None:
    assert meaning_fragments_present(
        "No Acme Industries EMEA expansion is active, so CP-9 is dormant.",
        ("Acme EMEA expansion", "CP-9", "dormant"),
    )
    assert meaning_fragments_present(
        "Orion breaches its current API error-budget threshold.",
        ("Orion", "error budget", "breached"),
    )
