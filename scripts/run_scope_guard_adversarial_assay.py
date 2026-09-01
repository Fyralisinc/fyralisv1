#!/usr/bin/env python3
"""Evaluate the scope-guarded candidate on all eight reviewer adversarial cases."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.semantic_loop import SemanticTurnRequest
from fyralis.semantic_loop.payload import digest, turn_request_digest
from scripts.run_capability_shaped_prompt_assay import (
    ADVERSARIAL_ORDER,
    RENDERED_PROMPT_LIMIT,
    _append_jsonl,
    _call_record,
    _file_sha256,
    _scorer_controls,
    _write_json,
    _write_jsonl,
    score_adversarial,
)
from scripts.run_capability_shaped_prompt_assay import (
    FROZEN_EXPECTATIONS as CAPABILITY_EXPECTATIONS,
)
from scripts.run_capability_shaped_prompt_assay import (
    build_requests as build_capability_requests,
)
from scripts.run_conditional_scope_diagnostic import SCOPED_ACTIVATION_AMENDMENT

ROOT = Path(__file__).resolve().parents[1]
ASSAY_VERSION = "scope-guard-adversarial-v1"
SCORER_VERSION = "scope-guard-adversarial-score-v1"
PHYSICAL_CALL_LIMIT = 8

SOURCE_SCOPE_RECEIPT = ROOT / "artifacts/evaluation/conditional-scope-diagnostic-v2/live-run-1.json"
SOURCE_SCOPE_RECEIPT_SHA256 = "2148b429563e05910d42b8e5f7e1d77cd7b9d5c2dde0634a9979416e2bc064a5"
REQUEST_ORDER = ADVERSARIAL_ORDER
FROZEN_EXPECTATIONS = tuple(
    item for item in CAPABILITY_EXPECTATIONS if item["test"] in REQUEST_ORDER
)

_RUNTIME_FILES = (
    "scripts/run_scope_guard_adversarial_assay.py",
    "scripts/run_conditional_scope_diagnostic.py",
    "scripts/run_capability_shaped_prompt_assay.py",
    "scripts/run_delta_first_persistence_diagnostic.py",
    "src/fyralis/evaluation/model_adapter.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/types.py",
)


def _guarded(request: SemanticTurnRequest) -> SemanticTurnRequest:
    instructions = (
        request.instructions.rstrip() + "\n\n" + SCOPED_ACTIVATION_AMENDMENT.rstrip() + "\n"
    )
    return request.model_copy(update={"instructions": instructions})


def build_requests() -> dict[str, SemanticTurnRequest]:
    source = build_capability_requests()
    return {name: _guarded(source[name]) for name in REQUEST_ORDER}


def _source_scope_control() -> dict[str, object]:
    receipt = cast(dict[str, Any], json.loads(SOURCE_SCOPE_RECEIPT.read_text(encoding="utf-8")))
    outcomes = cast(dict[str, Any], receipt["outcomes"])
    names = (
        "scoped_guard_ambiguous_1",
        "scoped_guard_ambiguous_2",
        "scoped_guard_active_1",
        "scoped_guard_active_2",
    )
    observations = [
        {
            "name": name,
            "request_digest": cast(dict[str, Any], outcomes[name])["request_digest"],
            "passed": cast(dict[str, Any], cast(dict[str, Any], outcomes[name])["score"])["passed"],
        }
        for name in names
    ]
    return {
        "source": str(SOURCE_SCOPE_RECEIPT.relative_to(ROOT)),
        "source_sha256": _file_sha256(SOURCE_SCOPE_RECEIPT),
        "classification": receipt["classification"],
        "observations": observations,
        "guarded_boundary_passed_four_of_four": all(item["passed"] for item in observations),
    }


def _request_preflight() -> tuple[list[dict[str, object]], tuple[dict[str, object], ...]]:
    source = build_capability_requests()
    requests = build_requests()
    if tuple(requests) != REQUEST_ORDER:
        raise RuntimeError("request order drifted")
    provider = CodexCliProvider(CodexCliConfig())
    rows: list[dict[str, object]] = []
    prompts: list[dict[str, object]] = []
    for name, request in requests.items():
        original = source[name]
        if request.model_dump(mode="json", exclude={"instructions"}) != original.model_dump(
            mode="json", exclude={"instructions"}
        ):
            raise RuntimeError(f"{name} changed beyond instructions")
        if request.instructions != (
            original.instructions.rstrip() + "\n\n" + SCOPED_ACTIVATION_AMENDMENT.rstrip() + "\n"
        ):
            raise RuntimeError(f"{name} scope guard composition drifted")
        prompt = provider.render_prompt(request)
        rows.append(
            {
                "name": name,
                "passed": len(prompt) <= RENDERED_PROMPT_LIMIT,
                "request_digest": turn_request_digest(request),
                "rendered_prompt_characters": len(prompt),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "instruction_characters": len(request.instructions),
                "instruction_sha256": hashlib.sha256(request.instructions.encode()).hexdigest(),
                "scope_guard_sha256": hashlib.sha256(
                    SCOPED_ACTIVATION_AMENDMENT.encode()
                ).hexdigest(),
                "allowed_tools": [item.value for item in request.allowed_tools],
                "object_state_target_handles": [
                    item.token for item in request.object_state_target_handles
                ],
                "mutable_proposition_handles": [
                    item.token for item in request.mutable_proposition_handles
                ],
                "output_schema": _strict_output_schema(request),
            }
        )
        prompts.append(
            {
                "name": name,
                "request_digest": turn_request_digest(request),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "rendered_prompt": prompt,
            }
        )
    return rows, tuple(prompts)


def build_provider_free_receipt() -> tuple[dict[str, object], tuple[dict[str, object], ...]]:
    if _file_sha256(SOURCE_SCOPE_RECEIPT) != SOURCE_SCOPE_RECEIPT_SHA256:
        raise RuntimeError("source scope receipt digest drifted")
    if len(REQUEST_ORDER) != PHYSICAL_CALL_LIMIT:
        raise RuntimeError("frozen call count drifted")
    source = _source_scope_control()
    preflight, prompts = _request_preflight()
    controls = _scorer_controls()
    passed = (
        bool(source["guarded_boundary_passed_four_of_four"])
        and all(bool(item["passed"]) for item in preflight)
        and all(bool(item["passed"]) for item in controls)
    )
    return (
        {
            "schema_version": 1,
            "kind": "scope-guard-adversarial-provider-free-preflight",
            "assay_version": ASSAY_VERSION,
            "scorer_version": SCORER_VERSION,
            "provider_free": True,
            "executed_provider_calls": 0,
            "physical_call_count_if_live": PHYSICAL_CALL_LIMIT,
            "physical_call_cap_if_live": PHYSICAL_CALL_LIMIT,
            "complete_all_requests": True,
            "continue_after_call_or_semantic_failure": True,
            "retries": 0,
            "source_scope_receipt": str(SOURCE_SCOPE_RECEIPT.relative_to(ROOT)),
            "source_scope_receipt_sha256": _file_sha256(SOURCE_SCOPE_RECEIPT),
            "source_scope_control": source,
            "scope_guard": SCOPED_ACTIVATION_AMENDMENT,
            "scope_guard_sha256": hashlib.sha256(SCOPED_ACTIVATION_AMENDMENT.encode()).hexdigest(),
            "frozen_expectations": list(FROZEN_EXPECTATIONS),
            "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
            "request_order": list(REQUEST_ORDER),
            "request_preflight": preflight,
            "scorer_controls": controls,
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


def _outcome(
    name: str,
    request: SemanticTurnRequest,
    adapter: EvaluationOnlyModelAdapter,
) -> dict[str, object]:
    try:
        response = adapter.deliberate(request)
        return {
            "request_digest": turn_request_digest(request),
            "response": response.model_dump(mode="json"),
            "score": score_adversarial(name, request, response),
            "error_type": None,
        }
    except Exception as error:
        return {
            "request_digest": turn_request_digest(request),
            "response": None,
            "score": None,
            "error_type": type(error).__name__,
            "error": str(error)[:1_000],
        }


def _passed(outcome: object) -> bool:
    score = cast(dict[str, Any], outcome).get("score")
    return isinstance(score, dict) and score.get("passed") is True


def classify(
    *, physical_calls: int, call_failures: Sequence[str], case_results: dict[str, bool]
) -> str:
    if physical_calls != PHYSICAL_CALL_LIMIT:
        return "FULL_RUN_INCOMPLETE"
    if call_failures:
        return "FULL_RUN_CALL_FAILURE"
    if all(case_results.values()):
        return "SCOPE_GUARD_ADVERSARIAL_PASS"
    return "SCOPE_GUARD_ADVERSARIAL_FAILED"


def _run_live(args: argparse.Namespace) -> int:
    manifest = _runtime_manifest()
    if manifest["git_dirty"]:
        raise RuntimeError("live assay requires committed, clean runtime bytes")
    provider_free, prompts = build_provider_free_receipt()
    if not provider_free["passed"]:
        raise RuntimeError("live assay requires a passing provider-free preflight")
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
    case_results = {name: _passed(outcomes[name]) for name in REQUEST_ORDER}
    classification = classify(
        physical_calls=len(adapter.records),
        call_failures=call_failures,
        case_results=case_results,
    )
    passed = classification == "SCOPE_GUARD_ADVERSARIAL_PASS"
    receipt = {
        "schema_version": 1,
        "kind": "scope-guard-adversarial-live-assay",
        "assay_version": ASSAY_VERSION,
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
        "retries": 0,
        "runtime_manifest": manifest,
        "frozen_expectations": list(FROZEN_EXPECTATIONS),
        "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
        "outcomes": outcomes,
        "call_failures": call_failures,
        "case_results": case_results,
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
