import json
from pathlib import Path

import pytest

from scripts.run_state_history_discovery_assay import build_receipt, main


def test_state_history_discovery_assay_recovers_frozen_oracle_provider_free() -> None:
    first = build_receipt()
    replay = build_receipt()

    assert first == replay
    assert first["provider_free"] is True
    assert first["semantic_attempts"] == 0
    assert first["executed_provider_calls"] == 0
    assert first["production_activation"] is False
    assert first["routing_policy_evaluated"] is False
    assert first["assay_version"] == "state-history-discovery-v2"
    assert all(
        item["selection_receipt"]["selector_version"] == "same-object-state-history-v2"
        for item in first["cases"]
    )
    summary = first["summary"]
    assert summary["passed"] is True
    assert summary["simplest_baseline_exact_recall"] == {
        "hits": 4,
        "total": 8,
        "ratio": 0.5,
    }
    assert summary["exact_oracle_recall"] == {"hits": 8, "total": 8, "ratio": 1.0}
    assert summary["semantic_equivalent_recall"] == {
        "hits": 8,
        "total": 8,
        "ratio": 1.0,
    }
    assert summary["maximum_irrelevant_versions_in_one_case"] <= 2
    assert summary["duplicate_current_retrievals"] == 0
    assert summary["access_failures"] == 0
    assert summary["negative_cases_returned_no_history"] is True
    assert summary["deterministic_replay"] is True
    assert summary["state_compression_loss_cases"] == []

    cases = {item["case_id"]: item for item in first["cases"]}
    assert set(cases) == {
        "compressed_local_detail",
        "correction_stale_history",
        "multi_step_dependency",
        "counterexample",
        "already_represented",
        "restricted_history",
    }
    assert cases["compressed_local_detail"]["selected_versions"] == [1, 2, 3, 4]
    assert cases["correction_stale_history"]["selected_versions"] == [3, 4, 5, 6]
    assert cases["multi_step_dependency"]["selected_versions"] == [5, 6, 7, 8]
    assert cases["counterexample"]["selected_versions"] == [8, 9, 10]
    assert cases["already_represented"]["selected_versions"] == []
    assert cases["restricted_history"]["selected_versions"] == []
    assert all(not item["failure_classifications"] for item in cases.values())
    assert all(item["forbidden_text_absent"] for item in cases.values())
    assert all(
        item["arms"]["automatic_historical_state"]["historical_state_count"] <= 8
        and item["arms"]["automatic_historical_state"]["historical_state_characters"] <= 8_000
        for item in cases.values()
    )


def test_state_history_discovery_runner_writes_one_immutable_receipt(tmp_path: Path) -> None:
    output = tmp_path / "state-history-discovery.json"

    assert main(("--output", str(output))) == 0
    receipt = json.loads(output.read_text(encoding="utf-8"))
    assert receipt == build_receipt()

    with pytest.raises(SystemExit):
        main(("--output", str(output)))
