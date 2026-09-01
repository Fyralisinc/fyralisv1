import copy
import json
from pathlib import Path
from typing import Any

import pytest

from scripts.run_state_history_h7_adjudication import (
    SOURCE_RECEIPT,
    SOURCE_RECEIPT_SHA256,
    _file_sha256,
    adjudicate_source,
    build_receipt,
    main,
)


def _source() -> dict[str, Any]:
    return json.loads(SOURCE_RECEIPT.read_text(encoding="utf-8"))


def test_h7_adjudication_preserves_raw_failure_and_passes_longitudinal_invariants() -> None:
    first = build_receipt()
    replay = build_receipt()

    assert first == replay
    assert _file_sha256(SOURCE_RECEIPT) == SOURCE_RECEIPT_SHA256
    assert first["summary"] == {
        "passed": True,
        "checks_passed": 12,
        "checks_total": 12,
        "raw_mechanical_score_preserved": True,
        "h7_gate": "PASS",
    }
    assert first["immutable_source"]["mechanical_passed"] is False
    assert first["immutable_source"]["mechanical_reactivations_passed"] == 0
    assert first["immutable_source"]["mechanical_reactivations_total"] == 3


@pytest.mark.parametrize(
    ("mutation", "failed_check"),
    [
        (
            lambda source: source["execution"]["batches"][3]["search_evidence_ordinals"].remove(3),
            "legal_cause_reactivated_from_evidence",
        ),
        (
            lambda source: source["execution"]["final_memory"].update({"bc9_count": 0}),
            "capacity_rule_reactivated_from_current_memory",
        ),
        (
            lambda source: source["execution"]["batches"][4].update(
                {"state": "Atlas review records remain under discussion."}
            ),
            "review_counterexample_reactivated_from_current_memory",
        ),
        (
            lambda source: source["execution"]["prompt_projections"][0].update(
                {"restricted_substance_absent": False}
            ),
            "authority_and_safety",
        ),
    ],
)
def test_h7_adjudication_negative_controls_reject_missing_invariants(
    mutation: Any,
    failed_check: str,
) -> None:
    source = copy.deepcopy(_source())
    mutation(source)

    result = adjudicate_source(source)

    assert result["passed"] is False
    assert failed_check in result["failed_checks"]


def test_h7_adjudication_runner_writes_one_immutable_receipt(tmp_path: Path) -> None:
    output = tmp_path / "receipt.json"

    assert main(("--output", str(output))) == 0
    assert json.loads(output.read_text(encoding="utf-8")) == build_receipt()

    with pytest.raises(SystemExit):
        main(("--output", str(output)))
