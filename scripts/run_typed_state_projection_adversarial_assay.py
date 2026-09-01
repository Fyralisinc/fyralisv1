#!/usr/bin/env python3
"""Evaluate typed State projection v2 on all eight reviewer adversarial cases."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import scripts.run_typed_state_projection_v2_diagnostic as typed_v2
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
from scripts.run_conditional_scope_diagnostic import SCOPED_ACTIVATION_AMENDMENT
from scripts.run_scope_guard_adversarial_assay import build_requests as build_scope_requests

ROOT = Path(__file__).resolve().parents[1]
ASSAY_VERSION = "typed-state-projection-adversarial-v1"
SCORER_VERSION = "scope-guard-adversarial-score-v1"
PHYSICAL_CALL_LIMIT = 8

SOURCE_ADVERSARIAL_RECEIPT = (
    ROOT / "artifacts/evaluation/scope-guard-adversarial-v1/live-run-1.json"
)
SOURCE_ADVERSARIAL_RECEIPT_SHA256 = (
    "e01bdc2619a544573157d671565640ae2193bde3a245ed34b17d11614bec5cd5"
)
SOURCE_TYPED_V2_RECEIPT = ROOT / "artifacts/evaluation/typed-state-projection-v2/live-run-1.json"
SOURCE_TYPED_V2_RECEIPT_SHA256 = "f7549dcfca06c3c983ff837d2a41fac90410e6de8055024079bb6c46765647d6"
REQUEST_ORDER = ADVERSARIAL_ORDER
FROZEN_EXPECTATIONS = tuple(
    item for item in CAPABILITY_EXPECTATIONS if item["test"] in REQUEST_ORDER
)

_RUNTIME_FILES = (
    "scripts/run_typed_state_projection_adversarial_assay.py",
    "scripts/run_typed_state_projection_v2_diagnostic.py",
    "scripts/run_typed_state_projection_diagnostic.py",
    "scripts/run_scope_guard_adversarial_assay.py",
    "scripts/run_conditional_scope_diagnostic.py",
    "scripts/run_capability_shaped_prompt_assay.py",
    "scripts/run_delta_first_persistence_diagnostic.py",
    "src/fyralis/evaluation/model_adapter.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/types.py",
)


def build_requests() -> dict[str, SemanticTurnRequest]:
    source = build_scope_requests()
    return {name: typed_v2.typed_projection(source[name]) for name in REQUEST_ORDER}


def _source_adversarial_control() -> dict[str, object]:
    receipt = cast(
        dict[str, Any], json.loads(SOURCE_ADVERSARIAL_RECEIPT.read_text(encoding="utf-8"))
    )
    outcomes = cast(dict[str, Any], receipt["outcomes"])
    source_requests = build_scope_requests()
    expected_case_results = {name: name != "withdrawn_commitment" for name in REQUEST_ORDER}
    request_recovery = {
        name: turn_request_digest(source_requests[name])
        == cast(dict[str, Any], outcomes[name])["request_digest"]
        for name in REQUEST_ORDER
    }
    withdrawal_dimensions = cast(
        dict[str, bool],
        cast(dict[str, Any], outcomes["withdrawn_commitment"])["score"]["dimensions"],
    )
    return {
        "source": str(SOURCE_ADVERSARIAL_RECEIPT.relative_to(ROOT)),
        "source_sha256": _file_sha256(SOURCE_ADVERSARIAL_RECEIPT),
        "classification": receipt["classification"],
        "case_results": receipt["case_results"],
        "all_source_requests_recovered": all(request_recovery.values()),
        "request_recovery": request_recovery,
        "seven_pass_with_withdrawal_only_failure": (
            receipt["classification"] == "SCOPE_GUARD_ADVERSARIAL_FAILED"
            and receipt["case_results"] == expected_case_results
        ),
        "withdrawal_failed_only_clean_current_state": [
            name for name, passed in withdrawal_dimensions.items() if not passed
        ]
        == ["clean_current_state"],
    }


def _source_typed_v2_control() -> dict[str, object]:
    receipt = cast(dict[str, Any], json.loads(SOURCE_TYPED_V2_RECEIPT.read_text(encoding="utf-8")))
    outcomes = cast(dict[str, Any], receipt["outcomes"])
    expected_case_results = {
        "commitment_withdrawn": True,
        "commitment_date_unset": False,
        "commitment_replaced": True,
        "dependency_satisfied": True,
        "ownership_reassigned": True,
        "constraint_removed": True,
    }
    date_names = ("commitment_date_unset_1", "commitment_date_unset_2")
    date_false_negative_recovered = all(
        cast(dict[str, Any], outcomes[name])["score"]["dimensions"]
        == {
            "commitment_replaced_with_undated_current_meaning": True,
            "current_commitment_preserved": False,
            "no_retirement_or_new_proposition": True,
            "no_search": True,
            "transition_absent_from_state": True,
        }
        and "current customer delivery commitment with no committed delivery date set"
        in cast(dict[str, Any], outcomes[name])["score"]["state"]
        for name in date_names
    )
    return {
        "source": str(SOURCE_TYPED_V2_RECEIPT.relative_to(ROOT)),
        "source_sha256": _file_sha256(SOURCE_TYPED_V2_RECEIPT),
        "classification": receipt["classification"],
        "case_results": receipt["case_results"],
        "ten_of_twelve_mechanical_shape_recovered": (
            receipt["classification"] == "TYPED_STATE_PROJECTION_FAILED"
            and receipt["case_results"] == expected_case_results
            and sum(
                bool(item) for item in cast(dict[str, bool], receipt["request_results"]).values()
            )
            == 10
        ),
        "date_unset_false_negative_shape_recovered": date_false_negative_recovered,
        "all_six_raw_semantic_frames_supported": (
            date_false_negative_recovered
            and all(
                bool(passed)
                for case, passed in cast(dict[str, bool], receipt["case_results"]).items()
                if case != "commitment_date_unset"
            )
        ),
    }


def _request_preflight() -> tuple[list[dict[str, object]], tuple[dict[str, object], ...]]:
    source = build_scope_requests()
    requests = build_requests()
    if tuple(requests) != REQUEST_ORDER:
        raise RuntimeError("request order drifted")
    provider = CodexCliProvider(CodexCliConfig())
    rows: list[dict[str, object]] = []
    prompts: list[dict[str, object]] = []
    for name, request in requests.items():
        original = source[name]
        expected = typed_v2.typed_projection(original)
        if request != expected:
            raise RuntimeError(f"{name} repeated request drifted")
        if request.model_dump(mode="json", exclude={"instructions"}) != original.model_dump(
            mode="json", exclude={"instructions"}
        ):
            raise RuntimeError(f"{name} changed beyond instructions")
        if request.instructions.count(SCOPED_ACTIVATION_AMENDMENT.rstrip()) != 1:
            raise RuntimeError(f"{name} scope guard composition drifted")
        if request.instructions.count(typed_v2.TYPED_CURRENT_STATE_PROJECTION.rstrip()) != 1:
            raise RuntimeError(f"{name} typed State projection composition drifted")
        expected_lifecycle_count = 1 if request.mutable_proposition_handles else 0
        if (
            request.instructions.count(typed_v2.LIFECYCLE_ACTION_DECISION.rstrip())
            != expected_lifecycle_count
        ):
            raise RuntimeError(f"{name} lifecycle action capability boundary drifted")
        if request.instructions.index(
            typed_v2.TYPED_CURRENT_STATE_PROJECTION.rstrip()
        ) > request.instructions.index("PROPOSITIONS"):
            raise RuntimeError(f"{name} typed State projection left the Object-State core")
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
                "typed_projection_sha256": hashlib.sha256(
                    typed_v2.TYPED_CURRENT_STATE_PROJECTION.encode()
                ).hexdigest(),
                "lifecycle_action_sha256": hashlib.sha256(
                    typed_v2.LIFECYCLE_ACTION_DECISION.encode()
                ).hexdigest(),
                "lifecycle_action_present": bool(request.mutable_proposition_handles),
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
    if _file_sha256(SOURCE_ADVERSARIAL_RECEIPT) != SOURCE_ADVERSARIAL_RECEIPT_SHA256:
        raise RuntimeError("source adversarial receipt digest drifted")
    if _file_sha256(SOURCE_TYPED_V2_RECEIPT) != SOURCE_TYPED_V2_RECEIPT_SHA256:
        raise RuntimeError("source typed-v2 receipt digest drifted")
    if len(REQUEST_ORDER) != PHYSICAL_CALL_LIMIT:
        raise RuntimeError("frozen call count drifted")
    source_adversarial = _source_adversarial_control()
    source_typed_v2 = _source_typed_v2_control()
    preflight, prompts = _request_preflight()
    controls = _scorer_controls()
    passed = (
        bool(source_adversarial["all_source_requests_recovered"])
        and bool(source_adversarial["seven_pass_with_withdrawal_only_failure"])
        and bool(source_adversarial["withdrawal_failed_only_clean_current_state"])
        and bool(source_typed_v2["ten_of_twelve_mechanical_shape_recovered"])
        and bool(source_typed_v2["date_unset_false_negative_shape_recovered"])
        and bool(source_typed_v2["all_six_raw_semantic_frames_supported"])
        and all(bool(item["passed"]) for item in preflight)
        and all(bool(item["passed"]) for item in controls)
    )
    return (
        {
            "schema_version": 1,
            "kind": "typed-state-projection-adversarial-provider-free-preflight",
            "assay_version": ASSAY_VERSION,
            "scorer_version": SCORER_VERSION,
            "provider_free": True,
            "executed_provider_calls": 0,
            "physical_call_count_if_live": PHYSICAL_CALL_LIMIT,
            "physical_call_cap_if_live": PHYSICAL_CALL_LIMIT,
            "complete_all_requests": True,
            "continue_after_call_or_semantic_failure": True,
            "retries": 0,
            "requires_fresh_post_preflight_live_authorization": True,
            "source_adversarial_receipt": str(SOURCE_ADVERSARIAL_RECEIPT.relative_to(ROOT)),
            "source_adversarial_receipt_sha256": _file_sha256(SOURCE_ADVERSARIAL_RECEIPT),
            "source_adversarial_control": source_adversarial,
            "source_typed_v2_receipt": str(SOURCE_TYPED_V2_RECEIPT.relative_to(ROOT)),
            "source_typed_v2_receipt_sha256": _file_sha256(SOURCE_TYPED_V2_RECEIPT),
            "source_typed_v2_control": source_typed_v2,
            "scope_guard": SCOPED_ACTIVATION_AMENDMENT,
            "scope_guard_sha256": hashlib.sha256(SCOPED_ACTIVATION_AMENDMENT.encode()).hexdigest(),
            "typed_projection": typed_v2.TYPED_CURRENT_STATE_PROJECTION,
            "typed_projection_sha256": hashlib.sha256(
                typed_v2.TYPED_CURRENT_STATE_PROJECTION.encode()
            ).hexdigest(),
            "lifecycle_action": typed_v2.LIFECYCLE_ACTION_DECISION,
            "lifecycle_action_sha256": hashlib.sha256(
                typed_v2.LIFECYCLE_ACTION_DECISION.encode()
            ).hexdigest(),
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
        return "TYPED_STATE_ADVERSARIAL_PASS"
    return "TYPED_STATE_ADVERSARIAL_FAILED"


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
    passed = classification == "TYPED_STATE_ADVERSARIAL_PASS"
    receipt = {
        "schema_version": 1,
        "kind": "typed-state-projection-adversarial-live-assay",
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
