import json
from pathlib import Path

import pytest

from fyralis.evaluation.investigation_selectivity import (
    ActivationObservation,
    DiscoveryObservation,
    ExpectedSemanticDisposition,
    MemoryObservation,
    SelectivityCost,
    evaluate_investigation_selectivity,
    load_selectivity_manifest,
)
from scripts.run_investigation_selectivity_assay import main

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "src/fyralis/evaluation/investigation_selectivity_cases.json"


def test_selectivity_score_is_order_independent_and_keeps_metric_families_separate() -> None:
    manifest = load_selectivity_manifest(MANIFEST)
    activations = (
        ActivationObservation(
            case_id="vendor-only-adjacent-000151",
            activated=False,
        ),
        ActivationObservation(
            case_id="vendor-project-counterevidence-000584",
            activated=True,
            made_progress=True,
        ),
        ActivationObservation(
            case_id="project-owner-adjacent-000637",
            activated=False,
        ),
    )
    expected_by_role = manifest.memory_region.role_expectations
    memory = tuple(
        MemoryObservation(
            ordinal=ordinal,
            expected=(
                ExpectedSemanticDisposition.DURABLE_HOLDING
                if ordinal in {596, 665}
                else ExpectedSemanticDisposition.CASE_MATERIAL
                if ordinal == 631
                else ExpectedSemanticDisposition.RECORD
            ),
            canonical_actions=int(ordinal in {596, 665}),
            multi_evidence_holdings=int(ordinal in {596, 665}),
        )
        for ordinal in range(
            manifest.memory_region.start_ordinal,
            manifest.memory_region.end_ordinal + 1,
        )
    )
    assert expected_by_role["routine"] == ExpectedSemanticDisposition.RECORD
    discoveries = (
        DiscoveryObservation(
            case_id="companyyear-open-000001-000120",
            evaluated=True,
        ),
        DiscoveryObservation(
            case_id="purpose-built-shared-launch-dependency",
            evaluated=True,
            relationship_exposed=True,
            useful_investigation_opened=True,
        ),
    )
    cost = SelectivityCost()

    report = evaluate_investigation_selectivity(
        manifest,
        activations=activations,
        memory=memory,
        discoveries=discoveries,
        cost=cost,
    )
    reversed_report = evaluate_investigation_selectivity(
        manifest,
        activations=tuple(reversed(activations)),
        memory=tuple(reversed(memory)),
        discoveries=tuple(reversed(discoveries)),
        cost=cost,
    )

    assert report == reversed_report
    assert report.activation_precision_ppm == 1_000_000
    assert report.activation_recall_ppm == 1_000_000
    assert report.no_progress_activation_ppm == 0
    assert report.record_or_case_action_ppm == 0
    assert report.durable_holding_recall_ppm == 1_000_000
    assert report.distributed_arc_recall_ppm == 1_000_000
    assert report.provider_free is True


def test_selectivity_score_rejects_partial_hidden_case_coverage() -> None:
    manifest = load_selectivity_manifest(MANIFEST)

    with pytest.raises(ValueError, match="exactly cover"):
        evaluate_investigation_selectivity(
            manifest,
            activations=(),
            memory=(),
            discoveries=(),
            cost=SelectivityCost(),
        )


def test_v9_baseline_assay_is_immutable_and_exposes_claim_boundary(tmp_path: Path) -> None:
    output = tmp_path / "selectivity-v9.json"

    assert main(("--output", str(output))) == 0
    first = output.read_bytes()
    assert main(("--output", str(output))) == 0
    assert output.read_bytes() == first

    receipt = json.loads(first)
    report = receipt["report"]
    assert receipt["replay_verified"] is True
    assert report["activation_precision_ppm"] < 1_000_000
    assert report["record_or_case_action_ppm"] > 0
    assert report["discovery_evaluated_count"] == 1
    assert report["distributed_arc_recall_ppm"] is None
    assert "purpose-built convergence case is deliberately unevaluated" in receipt["claim_boundary"]

    changed = json.loads(first)
    changed["replay_verified"] = False
    output.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(RuntimeError, match="refusing to overwrite"):
        main(("--output", str(output)))
