from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "entity_resolution_promotion_v1"


def test_promotion_contract_fixture_is_frozen_and_complete() -> None:
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    assert {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        for name in sorted(manifest["files"])
    } == manifest["files"]

    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
    assert len(cases) == manifest["case_count"] == 10
    assert [item["case_id"] for item in cases] == [
        f"CSEP{index:03d}" for index in range(1, 11)
    ]
    assert {item["legacy_v3_decision"] for item in cases} == {
        "ambiguous",
        "promote_new_object",
    }
    assert cases[0]["normalized_name"] == cases[9]["normalized_name"]
    assert sorted(cases[0]["roots"]) == sorted(cases[9]["roots"])
    assert sorted(cases[0]["source_families"]) == sorted(cases[9]["source_families"])
