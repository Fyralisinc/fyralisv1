import copy
import json
from pathlib import Path

import pytest

from scripts.run_state_history_automatic_oracle_assay import (
    ARMS,
    PHYSICAL_CALL_LIMIT,
    ROOT,
    _discovery_rows,
    _live_artifact_paths,
    _resolved_output_path,
    _scripted_outcomes,
    build_provider_free_receipt,
    main,
    summarize,
)


def test_provider_free_automatic_oracle_gate_separates_discovery_context_and_downstream() -> None:
    first = build_provider_free_receipt()
    replay = build_provider_free_receipt()

    assert first == replay
    assert first["summary"]["passed"] is True
    assert first["provider_free"] is True
    assert first["semantic_attempts"] == 0
    assert first["executed_provider_calls"] == 0
    assert first["case_count"] == 5
    assert first["arm_count"] == 2
    assert first["physical_call_cap_if_live"] == PHYSICAL_CALL_LIMIT == 10
    assert first["current_arms_reexecuted"] is False
    assert first["restricted_case_live_call_required"] is False
    assert all(item["passed"] for item in first["dependency_receipts"].values())

    discovery = {item["case_id"]: item for item in first["discovery"]}
    assert {case_id: item["selected_versions"] for case_id, item in discovery.items()} == {
        "compressed_local_detail": [1, 2, 3, 4],
        "correction_stale_history": [3, 4, 5, 6],
        "multi_step_dependency": [5, 6, 7, 8],
        "counterexample": [8, 9, 10],
        "already_represented": [],
        "restricted_history": [],
    }
    assert all(item["passed"] for item in discovery.values())
    assert discovery["restricted_history"]["forbidden_text_absent"] is True
    assert discovery["already_represented"]["negative_case_empty"] is True

    outcomes = first["scripted_outcomes"]
    assert len(outcomes) == 10
    for case_id in (
        "compressed_local_detail",
        "correction_stale_history",
        "multi_step_dependency",
        "counterexample",
        "already_represented",
    ):
        arms = {item["arm"]: item for item in outcomes if item["case_id"] == case_id}
        assert set(arms) == set(ARMS)
        assert all(item["diagnostic_vocabulary_complete"] for item in arms.values())
        assert all(item["diagnostic_policy_complete"] for item in arms.values())
        assert all(item["precision"]["passed"] for item in arms.values())
    summary = first["summary"]
    for dimension in (
        "synthesis",
        "matters_now",
        "durable_reusable",
        "resolution_status",
        "semantic_destination",
        "requires_source_inspection",
        "next_action",
    ):
        assert summary[dimension]["correct"] == 10
        assert summary[dimension]["total"] == 10
    assert summary["selector_miss_cases"] == []
    assert summary["h5_activation_candidate"] is False


def test_summary_localizes_selector_recall_downstream_use_and_precision_noise() -> None:
    base = _scripted_outcomes()
    traces = {item["case_id"]: item for item in _discovery_rows()}

    selector_miss = copy.deepcopy(traces)
    selector_miss["compressed_local_detail"]["oracle_hits"] = 0
    selection_summary = summarize(base, selector_miss)
    assert selection_summary["pair_results"][0]["classification"] == "SELECTOR_RECALL"
    assert selection_summary["h5_activation_candidate"] is True

    downstream = copy.deepcopy(base)
    automatic = next(
        item
        for item in downstream
        if item["case_id"] == "compressed_local_detail" and item["arm"] == "automatic_trajectory"
    )
    automatic["score"]["synthesis"]["passed"] = False
    downstream_summary = summarize(downstream, traces)
    assert downstream_summary["pair_results"][0]["classification"] == "DOWNSTREAM_USE"
    assert downstream_summary["h5_activation_candidate"] is False

    noisy = copy.deepcopy(base)
    automatic = next(
        item
        for item in noisy
        if item["case_id"] == "compressed_local_detail" and item["arm"] == "automatic_trajectory"
    )
    automatic["precision"]["passed"] = False
    automatic["precision"]["present_forbidden_fragments"] = ["training date"]
    noisy_summary = summarize(noisy, traces)
    assert noisy_summary["pair_results"][0]["classification"] == "DOWNSTREAM_USE"
    assert noisy_summary["precision"]["passed"] is False


def test_provider_free_runner_writes_one_immutable_receipt(tmp_path: Path) -> None:
    output = tmp_path / "state-history-automatic-oracle.json"

    assert main(("--provider-free", "--output", str(output))) == 0
    assert json.loads(output.read_text(encoding="utf-8")) == build_provider_free_receipt()

    with pytest.raises(SystemExit):
        main(("--provider-free", "--output", str(output)))


def test_relative_live_artifact_paths_are_resolved_before_calls() -> None:
    relative = Path("artifacts/evaluation/state-history-automatic-oracle-v2/live-run-1.json")

    receipt, prompts, attempts = _live_artifact_paths(relative)

    assert _resolved_output_path(relative) == ROOT / relative
    assert receipt == ROOT / relative
    assert prompts == ROOT / relative.with_suffix(".prompts.jsonl")
    assert attempts == ROOT / relative.with_suffix(".attempts.jsonl")


def test_live_runner_rejects_existing_companion_log_before_calls(tmp_path: Path) -> None:
    output = tmp_path / "live-run.json"
    output.with_suffix(".attempts.jsonl").write_text("partial evidence\n", encoding="utf-8")

    with pytest.raises(SystemExit):
        main(("--authorize-live", "--output", str(output)))
