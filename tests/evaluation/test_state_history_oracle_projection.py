import json
from pathlib import Path

import pytest

from scripts.run_state_history_oracle_projection import build_receipt, main


def test_provider_free_state_history_oracle_projection_is_bounded_and_explicit() -> None:
    first = build_receipt()
    replay = build_receipt()

    assert first == replay
    assert first["passed"] is True
    assert first["provider_free"] is True
    assert first["semantic_attempts"] == 0
    assert first["executed_provider_calls"] == 0
    assert first["semantic_value_proven"] is False
    assert first["live_comparison_required"] is True
    assert first["automatic_history_selection_implemented"] is False
    assert first["case_count"] == 6
    assert first["arm_count"] == 4
    cases = first["cases"]
    assert isinstance(cases, list)
    assert {item["case_id"] for item in cases} == {
        "compressed_local_detail",
        "correction_stale_history",
        "multi_step_dependency",
        "counterexample",
        "already_represented",
        "restricted_history",
    }
    for case in cases:
        arms = {item["arm"]: item for item in case["arms"]}
        assert set(arms) == {
            "current",
            "exact_trajectory",
            "exact_evidence",
            "misleading_history",
        }
        assert arms["current"]["historical_state_count"] == 0
        assert arms["exact_evidence"]["historical_state_count"] == 0
        assert arms["current"]["model_evidence_handle_count"] == 1
        assert arms["exact_trajectory"]["model_evidence_handle_count"] == 1
        assert all(
            status == "historical_superseded_orientation_only"
            for arm in arms.values()
            for status in arm["history_statuses"]
        )
        assert max(item["added_prompt_characters"] for item in arms.values()) < 2_000
        assert all(item["forbidden_text_absent"] is True for item in arms.values())
        assert all(item["hidden_exact_evidence_absent"] is True for item in arms.values())

    restricted = next(item for item in cases if item["case_id"] == "restricted_history")
    assert all(item["historical_state_count"] == 0 for item in restricted["arms"])
    assert all(item["model_evidence_handle_count"] == 1 for item in restricted["arms"])


def test_state_history_oracle_projection_runner_writes_one_immutable_receipt(
    tmp_path: Path,
) -> None:
    output = tmp_path / "state-history-oracle.json"

    assert main(("--output", str(output))) == 0
    receipt = json.loads(output.read_text(encoding="utf-8"))
    assert receipt == build_receipt()

    with pytest.raises(SystemExit):
        main(("--output", str(output)))
