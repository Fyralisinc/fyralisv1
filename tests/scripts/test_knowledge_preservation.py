"""Preservation prompt isolation and frozen source-to-oracle fixture boundaries."""

import gzip
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from fyralis.semantic_loop import prompts
from fyralis.semantic_loop.types import RunMode
from scripts.run_world_model_prompt_comparison import load_module

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "benchmarks/knowledge_preservation_v1"


@pytest.mark.parametrize("mode", [RunMode.ASSIMILATE, RunMode.RECONCILE])
def test_candidate_preserves_reported_knowledge_without_changing_wire_or_question_policy(mode):
    baseline = load_module(CORPUS / "baseline-semantic-policy.py", "preservation_baseline_test")
    assert (CORPUS / "baseline-semantic-policy.py").read_bytes() == subprocess.check_output(
        ["git", "show", "d837c8ad:src/fyralis/semantic_loop/prompts.py"], cwd=ROOT
    )
    candidate = prompts.trusted_instructions(mode, state_only=True)
    old = baseline.trusted_instructions(mode, state_only=True)
    assert candidate.count("Maintain accumulated company understanding") == 1
    assert "Maintain accumulated company understanding" not in old
    assert "recording a reported lesson is not inferring or validating a general rule" in candidate
    assert "a distinct explanation or practice in the same signal" in candidate
    assert prompts.STATE_ONLY_PROTOCOL_VERSION == baseline.STATE_ONLY_PROTOCOL_VERSION
    assert prompts.trusted_instructions(RunMode.QUESTION) == baseline.trusted_instructions(
        RunMode.QUESTION
    )
    for case in json.loads((CORPUS / "scenarios.json").read_text())["cases"]:
        assert case["object"] not in candidate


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
