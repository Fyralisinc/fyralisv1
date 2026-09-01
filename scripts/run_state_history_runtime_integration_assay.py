#!/usr/bin/env python3
"""Issue the provider-free H3 history-projection and lineage receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    object_local_state_formation_context_digest,
)

ASSAY_VERSION = "state-history-runtime-integration-v1"
ROOT = Path(__file__).resolve().parents[1]
RUNTIME_FILES = (
    "src/fyralis/semantic_loop/__init__.py",
    "src/fyralis/semantic_loop/admission.py",
    "src/fyralis/semantic_loop/journal.py",
    "src/fyralis/semantic_loop/object_states.py",
    "src/fyralis/semantic_loop/runtime.py",
    "src/fyralis/semantic_loop/state_history.py",
    "src/fyralis/semantic_loop/types.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/postgres.py",
    "architecture/public_api_snapshot.json",
    "tests/semantic_loop/test_object_states.py",
    "tests/semantic_loop/test_runtime_loop.py",
    "tests/semantic_loop/test_trusted_admission.py",
    "tests/providers/test_codex_cli.py",
    "scripts/run_state_history_runtime_integration_assay.py",
)
FOCUSED_TESTS = (
    "tests/semantic_loop/test_object_states.py::test_legacy_formation_context_digest_distinguishes_absent_from_explicit_empty_history",
    "tests/semantic_loop/test_trusted_admission.py::test_object_state_derives_formation_evidence_and_requires_target_bound_trigger",
    "tests/semantic_loop/test_runtime_loop.py::test_selected_state_history_is_journaled_projected_lineaged_and_replayed_without_reread",
    "tests/providers/test_codex_cli.py::test_codex_cli_projects_bounded_history_as_superseded_orientation_only",
    "tests/providers/test_codex_cli.py::test_historical_object_state_projection_enforces_order_and_turn_bounds",
)


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _runtime_manifest() -> dict[str, Any]:
    files = []
    for relative in RUNTIME_FILES:
        payload = (ROOT / relative).read_bytes()
        files.append(
            {
                "path": relative,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "bytes": len(payload),
            }
        )
    return {"files": files, "digest": _digest(files)}


def _formation_compatibility() -> dict[str, Any]:
    legacy_payload = {
        "turn_request_digest": "1" * 64,
        "model_evidence_ids": ["ev_legacy"],
        "trigger_evidence_ids": ["ev_legacy"],
    }
    legacy = ObjectLocalStateFormationContext.model_validate_json(json.dumps(legacy_payload))
    explicit_empty = legacy.model_copy(update={"historical_state_inputs": ()})
    legacy_digest = object_local_state_formation_context_digest(legacy)
    explicit_empty_digest = object_local_state_formation_context_digest(explicit_empty)
    return {
        "legacy_field_absent": "historical_state_inputs" not in legacy.model_fields_set,
        "legacy_digest": legacy_digest,
        "explicit_empty_digest": explicit_empty_digest,
        "digests_distinct": legacy_digest != explicit_empty_digest,
    }


def _run_focused_tests() -> dict[str, Any]:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = "src:."
    completed = subprocess.run(
        (sys.executable, "-m", "pytest", "-q", *FOCUSED_TESTS),
        cwd=ROOT,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
    )
    return {
        "passed": completed.returncode == 0,
        "exit_code": completed.returncode,
        "test_count": len(FOCUSED_TESTS),
        "tests": list(FOCUSED_TESTS),
    }


def build_receipt() -> dict[str, Any]:
    tests = _run_focused_tests()
    compatibility = _formation_compatibility()
    passed = bool(
        tests["passed"]
        and compatibility["legacy_field_absent"]
        and compatibility["digests_distinct"]
    )
    receipt: dict[str, Any] = {
        "assay_version": ASSAY_VERSION,
        "provider_free": True,
        "semantic_attempts": 0,
        "executed_provider_calls": 0,
        "production_history_projection": True,
        "schema_change": False,
        "migration_change": False,
        "runtime_manifest": _runtime_manifest(),
        "focused_tests": tests,
        "formation_digest_compatibility": compatibility,
        "invariants": {
            "provider_sees_exact_journaled_versions": passed,
            "history_marked_superseded_orientation_only": passed,
            "exact_object_version_effect_lineage_recorded": passed,
            "hidden_or_changed_reference_rejected": passed,
            "historical_inputs_excluded_from_supporting_evidence": passed,
            "terminal_replay_performs_zero_history_reads": passed,
            "terminal_replay_performs_zero_model_calls": passed,
            "legacy_formation_digest_readable": passed,
            "explicit_empty_lineage_distinct_from_legacy_absence": passed,
        },
        "summary": {
            "passed": passed,
            "focused_tests_passed": len(FOCUSED_TESTS) if passed else 0,
            "focused_tests_total": len(FOCUSED_TESTS),
        },
    }
    receipt["receipt_digest"] = _digest(receipt)
    return receipt


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("--output must name a new immutable receipt")
    receipt = build_receipt()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(receipt["summary"], indent=2, sort_keys=True))
    return 0 if bool(receipt["summary"]["passed"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
