"""Preservation prompt isolation and frozen source-to-oracle fixture boundaries."""

import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "benchmarks/knowledge_preservation_v1"


def test_frozen_geometry_and_separation_of_expectations_from_native_sources():
    spec = json.loads((CORPUS / "scenarios.json").read_text())
    geometry = json.loads((CORPUS / "trajectory.json").read_text())
    records = [
        json.loads(x)
        for x in gzip.decompress((CORPUS / "runtime/signals.jsonl.gz").read_bytes()).splitlines()
    ]
    native = gzip.decompress((CORPUS / "runtime/native_records.jsonl.gz").read_bytes()).decode()
    assert len(spec["cases"]) == 12 and len(spec["controls"]) == 8
    assert len(records) == 82
    assert [r["ordinal"] for r in records if r["role"] == "revision"] == [41, 62]
    cursor = 1
    for stage in geometry["stages"]:
        stage_records = [r for r in records if cursor <= r["ordinal"] < stage["next_ordinal"]]
        assert sum(r["role"] != "revision" for r in stage_records) == 20
        cursor = stage["next_ordinal"]
    assert (
        geometry["scenario_sha256"]
        == hashlib.sha256((CORPUS / "scenarios.json").read_bytes()).hexdigest()
    )
    for case in spec["cases"]:
        for expected in case["required_meanings"]:
            assert expected not in native
    assert "required_meanings" not in native and "rubric" not in native
    assert all(r["occurred_at"] == r["arrived_at"] for r in records)
