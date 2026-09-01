import json
from pathlib import Path

import pytest

from scripts.run_state_history_h4_adjudication import (
    SOURCE_RECEIPT,
    SOURCE_RECEIPT_SHA256,
    _file_sha256,
    build_receipt,
    main,
)


def test_h4_adjudication_preserves_v2_and_scores_each_input_on_its_own_meaning() -> None:
    first = build_receipt()
    replay = build_receipt()

    assert first == replay
    assert _file_sha256(SOURCE_RECEIPT) == SOURCE_RECEIPT_SHA256
    assert first["summary"] == {
        "passed": True,
        "complete_outcomes": True,
        "source_integrity_passed": True,
        "discovery_passed": True,
        "exact_oracle_hits": 8,
        "exact_oracle_total": 8,
        "adjudicated_correct": 10,
        "adjudicated_total": 10,
        "h4_gate": "PASS",
        "h5_activation_candidate": False,
    }
    legal = {
        item["arm"]: item
        for item in first["adjudications"]
        if item["case_id"] == "compressed_local_detail"
    }
    assert legal["oracle_trajectory"]["expected_fields"]["resolution_status"] == "UNRESOLVED"
    assert legal["automatic_trajectory"]["expected_fields"]["resolution_status"] == "RESOLVED"
    assert legal["automatic_trajectory"]["expected_fields"]["semantic_destination"] == (
        "CURRENT_STATE"
    )
    assert all(item["passed"] for item in legal.values())
    assert first["immutable_source"]["mechanical_score_preserved"] is True


def test_h4_adjudication_tracks_counterexample_noise_without_lexical_false_negative() -> None:
    receipt = build_receipt()

    counterexamples = [
        item for item in receipt["adjudications"] if item["case_id"] == "counterexample"
    ]
    assert len(counterexamples) == 2
    assert all(item["meaning_passed"] and item["passed"] for item in counterexamples)
    assert receipt["diagnostics"]["non_decisive_extra_detail"] == [
        "counterexample:automatic_trajectory"
    ]


def test_h4_adjudication_runner_writes_one_immutable_receipt(tmp_path: Path) -> None:
    output = tmp_path / "receipt.json"

    assert main(("--output", str(output))) == 0
    assert json.loads(output.read_text(encoding="utf-8")) == build_receipt()

    with pytest.raises(SystemExit):
        main(("--output", str(output)))
