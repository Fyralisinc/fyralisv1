#!/usr/bin/env python3
"""Run every frozen conditional-scope request without an early semantic stop."""

from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.payload import digest
from scripts.run_capability_shaped_prompt_assay import (
    RENDERED_PROMPT_LIMIT,
    _append_jsonl,
    _call_record,
    _file_sha256,
    _write_json,
    _write_jsonl,
)
from scripts.run_conditional_scope_diagnostic import (
    CONTROL_ORDER,
    FROZEN_EXPECTATIONS,
    PHYSICAL_CALL_LIMIT,
    REQUEST_ORDER,
    SCORER_VERSION,
    VARIANT_GROUPS,
    _calls_succeeded,
    _outcome,
    _passed,
    build_requests,
)
from scripts.run_conditional_scope_diagnostic import (
    build_provider_free_receipt as build_stopped_provider_free_receipt,
)

ROOT = Path(__file__).resolve().parents[1]
FULL_DIAGNOSTIC_VERSION = "conditional-scope-diagnostic-v2"
SOURCE_PROVIDER_FREE_RECEIPT = (
    ROOT / "artifacts/evaluation/conditional-scope-diagnostic-v1/provider-free-preflight-v1.json"
)
SOURCE_PROVIDER_FREE_RECEIPT_SHA256 = (
    "7981173f797056475d7a1aad0026ed31fcb8e2a34bb27ffae4be21f24c18da62"
)
SOURCE_PROMPT_LOG = SOURCE_PROVIDER_FREE_RECEIPT.with_suffix(".prompts.jsonl")
SOURCE_PROMPT_LOG_SHA256 = "272062f318dc875d4f1f972f5c1add33b3ce7667877c8ea23dff6a32558955a4"

_RUNTIME_FILES = (
    "scripts/run_conditional_scope_full_diagnostic.py",
    "scripts/run_conditional_scope_diagnostic.py",
    "scripts/run_capability_shaped_prompt_assay.py",
    "scripts/run_delta_first_persistence_diagnostic.py",
    "src/fyralis/evaluation/model_adapter.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/types.py",
)


def _load_jsonl(path: Path) -> tuple[dict[str, Any], ...]:
    return tuple(
        cast(dict[str, Any], json.loads(line))
        for line in path.read_text(encoding="utf-8").splitlines()
    )


def build_provider_free_receipt() -> tuple[dict[str, object], tuple[dict[str, object], ...]]:
    if _file_sha256(SOURCE_PROVIDER_FREE_RECEIPT) != SOURCE_PROVIDER_FREE_RECEIPT_SHA256:
        raise RuntimeError("source provider-free receipt digest drifted")
    if _file_sha256(SOURCE_PROMPT_LOG) != SOURCE_PROMPT_LOG_SHA256:
        raise RuntimeError("source prompt log digest drifted")
    stopped_receipt, prompts = build_stopped_provider_free_receipt()
    source_prompts = _load_jsonl(SOURCE_PROMPT_LOG)
    prompt_identity = tuple(prompts) == source_prompts
    passed = bool(stopped_receipt["passed"]) and prompt_identity
    return (
        {
            "schema_version": 1,
            "kind": "conditional-scope-full-provider-free-preflight",
            "diagnostic_version": FULL_DIAGNOSTIC_VERSION,
            "scorer_version": SCORER_VERSION,
            "provider_free": True,
            "executed_provider_calls": 0,
            "physical_call_count_if_live": PHYSICAL_CALL_LIMIT,
            "physical_call_cap_if_live": PHYSICAL_CALL_LIMIT,
            "complete_all_requests": True,
            "continue_after_call_or_semantic_failure": True,
            "control_hard_stop": False,
            "retries": 0,
            "request_order": list(REQUEST_ORDER),
            "frozen_expectations": list(FROZEN_EXPECTATIONS),
            "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
            "source_provider_free_receipt": str(SOURCE_PROVIDER_FREE_RECEIPT.relative_to(ROOT)),
            "source_provider_free_receipt_sha256": _file_sha256(SOURCE_PROVIDER_FREE_RECEIPT),
            "source_prompt_log": str(SOURCE_PROMPT_LOG.relative_to(ROOT)),
            "source_prompt_log_sha256": _file_sha256(SOURCE_PROMPT_LOG),
            "source_provider_free_passed": stopped_receipt["passed"],
            "prompt_log_byte_identity": prompt_identity,
            "production_changes": False,
            "production_prompt_promoted": False,
            "fifty_signal_trajectory_executed": False,
            "semantic_conclusion": None,
            "passed": passed,
        },
        prompts,
    )


def _runtime_manifest() -> dict[str, object]:
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    dirty = bool(
        subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    return {
        "commit": commit,
        "git_dirty": dirty,
        "runtime_files": {name: _file_sha256(ROOT / name) for name in _RUNTIME_FILES},
    }


def classify_full_run(
    *,
    physical_calls: int,
    call_failures: Sequence[str],
    control_reproduced: bool,
    group_results: dict[str, bool],
) -> str:
    if physical_calls != PHYSICAL_CALL_LIMIT:
        return "FULL_RUN_INCOMPLETE"
    if call_failures:
        return "FULL_RUN_CALL_FAILURE"
    variants_passed = all(group_results.values())
    if control_reproduced and variants_passed:
        return "SCOPE_AMBIGUITY_LOCALIZED_AND_GUARD_SUPPORTED"
    if not control_reproduced and variants_passed:
        return "VARIANT_PATTERN_SUPPORTED_WITH_CONTROL_DRIFT"
    if control_reproduced:
        return "SCOPE_BOUNDARY_NOT_LOCALIZED"
    return "CONTROL_DRIFT_AND_MIXED_VARIANTS"


def _run_live(args: argparse.Namespace) -> int:
    manifest = _runtime_manifest()
    if manifest["git_dirty"]:
        raise RuntimeError("live diagnostic requires committed, clean runtime bytes")
    provider_free, prompts = build_provider_free_receipt()
    if not provider_free["passed"]:
        raise RuntimeError("live diagnostic requires a passing provider-free preflight")
    requests = build_requests()
    prompt_log = args.output.with_suffix(".prompts.jsonl")
    model_call_log = args.output.with_suffix(".model-calls.jsonl")
    _write_jsonl(prompt_log, prompts)
    adapter = EvaluationOnlyModelAdapter(
        CodexCliProvider(
            CodexCliConfig(
                model=args.model,
                reasoning_effort=args.reasoning_effort,
                timeout_seconds=args.timeout_seconds,
            )
        ),
        physical_call_limit=PHYSICAL_CALL_LIMIT,
        rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
        record_sink=lambda record: _append_jsonl(model_call_log, _call_record(record)),
    )
    outcomes: dict[str, object] = {}
    attempted_requests: list[str] = []
    for name in REQUEST_ORDER:
        attempted_requests.append(name)
        outcomes[name] = _outcome(name, requests[name], adapter)

    call_failures = [
        name
        for name in REQUEST_ORDER
        if cast(dict[str, Any], outcomes[name])["error_type"] is not None
    ]
    control_calls_succeeded = _calls_succeeded(outcomes, CONTROL_ORDER)
    control_reproduced = control_calls_succeeded and all(
        _passed(outcomes, name) for name in CONTROL_ORDER
    )
    group_results = {
        group: _calls_succeeded(outcomes, (f"{group}_1", f"{group}_2"))
        and all(_passed(outcomes, f"{group}_{repetition}") for repetition in (1, 2))
        for group in VARIANT_GROUPS
    }
    classification = classify_full_run(
        physical_calls=len(adapter.records),
        call_failures=call_failures,
        control_reproduced=control_reproduced,
        group_results=group_results,
    )
    passed = classification == "SCOPE_AMBIGUITY_LOCALIZED_AND_GUARD_SUPPORTED"
    receipt = {
        "schema_version": 1,
        "kind": "conditional-scope-full-live-diagnostic",
        "diagnostic_version": FULL_DIAGNOSTIC_VERSION,
        "scorer_version": SCORER_VERSION,
        "provider_free": False,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "physical_call_count_required": PHYSICAL_CALL_LIMIT,
        "physical_call_cap": PHYSICAL_CALL_LIMIT,
        "executed_provider_calls": len(adapter.records),
        "attempted_requests": attempted_requests,
        "complete_all_requests": len(attempted_requests) == len(REQUEST_ORDER),
        "continue_after_call_or_semantic_failure": True,
        "control_hard_stop": False,
        "retries": 0,
        "runtime_manifest": manifest,
        "frozen_expectations": list(FROZEN_EXPECTATIONS),
        "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
        "outcomes": outcomes,
        "call_failures": call_failures,
        "control_gate": {
            "calls_succeeded": control_calls_succeeded,
            "candidate_failure_reproduced_twice": control_reproduced,
            "stopped_execution": False,
        },
        "variant_groups_passed": group_results,
        "classification": classification,
        "production_changes": False,
        "production_prompt_promoted": False,
        "fifty_signal_trajectory_executed": False,
        "model_usage": adapter.usage.model_dump(mode="json"),
        "prompt_log": str(prompt_log.resolve()),
        "model_call_log": str(model_call_log.resolve()),
        "passed": passed,
        "created_at": datetime.now(UTC).isoformat(),
    }
    _write_json(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if passed else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=180)
    args = parser.parse_args(argv)
    prompt_log = args.output.with_suffix(".prompts.jsonl")
    model_call_log = args.output.with_suffix(".model-calls.jsonl")
    if args.output.exists() or prompt_log.exists() or model_call_log.exists():
        parser.error("output and derived logs must name new immutable paths")
    if args.provider_free:
        receipt, prompts = build_provider_free_receipt()
        _write_jsonl(prompt_log, prompts)
        _write_json(args.output, receipt)
        print(json.dumps(receipt, indent=2, sort_keys=True))
        return 0 if bool(receipt["passed"]) else 1
    return _run_live(args)


if __name__ == "__main__":
    raise SystemExit(main())
