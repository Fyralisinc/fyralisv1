from __future__ import annotations

import json
from pathlib import Path

from scripts.run_csep_shadow_qualification import OUTPUT, build_receipt

ROOT = Path(__file__).resolve().parents[2]


def test_shadow_qualification_receipt_is_exact_and_safe() -> None:
    assert build_receipt() == OUTPUT.read_bytes()
    receipt = json.loads(OUTPUT.read_text())

    assert receipt["provider_calls"] == 0
    assert receipt["safety"]["unsafe_new_object_promotions"] == 0
    assert receipt["safety"]["copied_evidence_promotions"] == 0
    assert receipt["safety"]["novelty_veto_count"] == 1
    assert receipt["rollback"] == {
        "canonical_writes_from_shadow": 0,
        "mode": "legacy_v3",
    }


def test_verified_identifier_path_is_not_absorbed_by_existing_atlas() -> None:
    receipt = json.loads(OUTPUT.read_text())
    case = next(item for item in receipt["cases"] if item["case_id"] == "CSEP009")

    assert case["csep_decision"] == "promote_verified_identifier"
    assert case["reasons"] == ["verified_identifier"]
