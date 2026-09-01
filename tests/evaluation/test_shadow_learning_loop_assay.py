import json
from pathlib import Path

import pytest

from scripts.run_shadow_learning_loop_assay import build_receipt, main


def test_shadow_learning_loop_assay_passes_without_calls_or_writes() -> None:
    first = build_receipt()
    replay = build_receipt()

    assert first == replay
    assert first["provider_free"] is True
    assert first["semantic_attempts"] == 0
    assert first["executed_provider_calls"] == 0
    assert first["canonical_state_writes"] == 0
    assert first["production_activation"] is False
    assert first["summary"] == {
        "passed": True,
        "case_count": 8,
        "oracle_matches": 8,
        "expected_candidates": 2,
        "actual_candidates": 2,
        "false_positive_count": 0,
        "false_negative_count": 0,
        "repeated_wording_same_episode_rejected": True,
        "wrong_company_owner_rejected": True,
        "missing_counterexample_search_rejected": True,
        "ignored_counterexample_rejected": True,
        "duplicate_on_natural_owner_rejected": True,
        "unrelated_bad_entry_did_not_block": True,
        "deterministic_replay": True,
    }
    assert all(item["shadow_receipt"]["would_write"] is False for item in first["cases"])


def test_shadow_learning_loop_runner_writes_one_immutable_receipt(tmp_path: Path) -> None:
    output = tmp_path / "provider-free-receipt.json"

    assert main(("--output", str(output))) == 0
    assert json.loads(output.read_text(encoding="utf-8")) == build_receipt()

    with pytest.raises(SystemExit, match="refusing to overwrite"):
        main(("--output", str(output)))
