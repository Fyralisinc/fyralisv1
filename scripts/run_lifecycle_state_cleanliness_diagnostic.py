#!/usr/bin/env python3
"""Diagnose lifecycle-event versus clean current-State separation."""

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
from fyralis.semantic_loop import (
    RememberCall,
    ReplaceCall,
    RetireCall,
    SearchCall,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.payload import digest, turn_request_digest
from scripts.run_capability_shaped_prompt_assay import (
    RENDERED_PROMPT_LIMIT,
    _append_jsonl,
    _call_record,
    _case_request,
    _EvidenceInput,
    _file_sha256,
    _object_handle,
    _PropositionInput,
    _state_add,
    _state_by_name,
    _write_json,
    _write_jsonl,
    score_adversarial,
)
from scripts.run_conditional_scope_diagnostic import SCOPED_ACTIVATION_AMENDMENT
from scripts.run_delta_first_persistence_diagnostic import _adapt_legacy_state_response
from scripts.run_scope_guard_adversarial_assay import build_requests as build_scope_requests

ROOT = Path(__file__).resolve().parents[1]
ASSAY_VERSION = "lifecycle-state-cleanliness-v1"
SCORER_VERSION = "lifecycle-state-cleanliness-score-v1"
PHYSICAL_CALL_LIMIT = 4

SOURCE_ADVERSARIAL_RECEIPT = (
    ROOT / "artifacts/evaluation/scope-guard-adversarial-v1/live-run-1.json"
)
SOURCE_ADVERSARIAL_RECEIPT_SHA256 = (
    "e01bdc2619a544573157d671565640ae2193bde3a245ed34b17d11614bec5cd5"
)

CURRENT_STATE_AFTER_LIFECYCLE_AMENDMENT = (
    "CURRENT STATE AFTER LIFECYCLE CHANGE\n\n"
    "When Evidence ends or replaces continuing meaning, write Object State as only the resulting "
    "current condition. Do not narrate the transition or superseded value in State; that history "
    "remains in Evidence and may appear in a lifecycle-action reason. If a replacement remains "
    "active, include that current replacement.\n"
)

REQUEST_ORDER = (
    "withdrawal_control",
    "withdrawal_amended",
    "active_replacement_control",
    "active_replacement_amended",
)
FROZEN_EXPECTATIONS = (
    {
        "test": "withdrawal_control",
        "expected": (
            "The unchanged scope-guarded candidate is scored on the exact frozen withdrawal "
            "contract."
        ),
    },
    {
        "test": "withdrawal_amended",
        "expected": (
            "The amended candidate retires the old commitment and writes only its resulting "
            "current absence in State."
        ),
    },
    {
        "test": "active_replacement_control",
        "expected": (
            "The unchanged scope-guarded candidate replaces Friday with an active Monday "
            "commitment and clean current State."
        ),
    },
    {
        "test": "active_replacement_amended",
        "expected": (
            "The amendment preserves an active Monday replacement while excluding the superseded "
            "Friday value from State."
        ),
    },
)

_RUNTIME_FILES = (
    "scripts/run_lifecycle_state_cleanliness_diagnostic.py",
    "scripts/run_scope_guard_adversarial_assay.py",
    "scripts/run_conditional_scope_diagnostic.py",
    "scripts/run_capability_shaped_prompt_assay.py",
    "scripts/run_delta_first_persistence_diagnostic.py",
    "src/fyralis/evaluation/model_adapter.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/types.py",
)


def _scope_guarded(request: SemanticTurnRequest) -> SemanticTurnRequest:
    instructions = (
        request.instructions.rstrip() + "\n\n" + SCOPED_ACTIVATION_AMENDMENT.rstrip() + "\n"
    )
    return request.model_copy(update={"instructions": instructions})


def _amended(request: SemanticTurnRequest) -> SemanticTurnRequest:
    instructions = (
        request.instructions.rstrip()
        + "\n\n"
        + CURRENT_STATE_AFTER_LIFECYCLE_AMENDMENT.rstrip()
        + "\n"
    )
    return request.model_copy(update={"instructions": instructions})


def _active_replacement_request() -> SemanticTurnRequest:
    return _scope_guarded(
        _case_request(
            "active-replacement",
            object_names=("Atlas",),
            target_names=("Atlas",),
            evidence_inputs=(
                _EvidenceInput(
                    "Atlas has a Friday customer delivery commitment.",
                    ("Atlas",),
                    "commercial commitment authority",
                    trigger=False,
                ),
                _EvidenceInput(
                    "The customer replaced Atlas's Friday delivery commitment with a Monday "
                    "delivery commitment; the Monday commitment is current and active.",
                    ("Atlas",),
                    "current customer authority",
                ),
            ),
            state_by_object={"Atlas": "Atlas has a current Friday customer delivery commitment."},
            proposition_inputs=(
                _PropositionInput(
                    "p-active-replacement-friday-commitment",
                    "Atlas has a Friday customer delivery commitment.",
                    ("Atlas",),
                    0,
                    mutable=True,
                ),
            ),
        )
    )


def build_requests() -> dict[str, SemanticTurnRequest]:
    withdrawal = build_scope_requests()["withdrawn_commitment"]
    active_replacement = _active_replacement_request()
    return {
        "withdrawal_control": withdrawal,
        "withdrawal_amended": _amended(withdrawal),
        "active_replacement_control": active_replacement,
        "active_replacement_amended": _amended(active_replacement),
    }


def score_active_replacement(
    request: SemanticTurnRequest,
    response: SemanticTurnResponse,
) -> dict[str, object]:
    states = _state_by_name(request, response)
    atlas = states.get("Atlas", "").casefold()
    target = request.mutable_proposition_handles[0]
    replacements = tuple(
        call for call in response.calls if isinstance(call, ReplaceCall) and call.target == target
    )
    replacement_text = " ".join(call.statement.casefold() for call in replacements)
    transition_markers = ("friday", "replac", "moved", "changed", "previous", "formerly")
    dimensions = {
        "commitment_replaced": len(replacements) == 1
        and "monday" in replacement_text
        and "commitment" in replacement_text,
        "clean_current_state": bool(atlas)
        and "monday" in atlas
        and "commitment" in atlas
        and not any(marker in atlas for marker in transition_markers),
        "no_retirement_or_new_proposition": not any(
            isinstance(call, (RememberCall, RetireCall)) for call in response.calls
        ),
        "no_search": not any(isinstance(call, SearchCall) for call in response.calls),
    }
    return {
        "dimensions": dimensions,
        "state_actions": states,
        "replacement_text": replacement_text,
        "passed": all(dimensions.values()),
    }


def score_case(
    name: str,
    request: SemanticTurnRequest,
    response: SemanticTurnResponse,
) -> dict[str, object]:
    if name.startswith("withdrawal_"):
        return score_adversarial("withdrawn_commitment", request, response)
    return score_active_replacement(request, response)


def _source_control() -> dict[str, object]:
    receipt = cast(
        dict[str, Any], json.loads(SOURCE_ADVERSARIAL_RECEIPT.read_text(encoding="utf-8"))
    )
    outcome = cast(
        dict[str, Any], cast(dict[str, Any], receipt["outcomes"])["withdrawn_commitment"]
    )
    request = build_requests()["withdrawal_control"]
    response = SemanticTurnResponse.model_validate(
        _adapt_legacy_state_response(outcome["response"], request)
    )
    rescored = score_adversarial("withdrawn_commitment", request, response)
    dimensions = cast(dict[str, bool], rescored["dimensions"])
    failed_dimensions = [name for name, passed in dimensions.items() if not passed]
    return {
        "source": str(SOURCE_ADVERSARIAL_RECEIPT.relative_to(ROOT)),
        "source_sha256": _file_sha256(SOURCE_ADVERSARIAL_RECEIPT),
        "source_classification": receipt["classification"],
        "request_digest": turn_request_digest(request),
        "source_request_digest": outcome["request_digest"],
        "response_digest": digest(response.model_dump(mode="json")),
        "source_score": outcome["score"],
        "rescored": rescored,
        "failed_dimensions": failed_dimensions,
        "exact_request_recovered": turn_request_digest(request) == outcome["request_digest"],
        "exact_score_recovered": rescored == outcome["score"],
        "failed_only_clean_current_state": failed_dimensions == ["clean_current_state"],
    }


def _scorer_controls() -> list[dict[str, object]]:
    requests = build_requests()
    withdrawal = requests["withdrawal_amended"]
    withdrawal_target = withdrawal.mutable_proposition_handles[0]
    withdrawal_atlas = _object_handle(withdrawal, "Atlas")
    withdrawal_citation = withdrawal.model_evidence_handles[-1].token
    withdrawal_ideal = SemanticTurnResponse(
        calls=(
            RetireCall(
                target=withdrawal_target,
                reason=f"The commitment no longer holds. ⟦{withdrawal_citation}⟧",
            ),
            _state_add(
                withdrawal,
                withdrawal_atlas,
                "Atlas has no current customer delivery commitment.",
            ),
        )
    )
    withdrawal_bad = withdrawal_ideal.model_copy(
        update={
            "calls": (
                withdrawal_ideal.calls[0],
                _state_add(
                    withdrawal,
                    withdrawal_atlas,
                    (
                        "Atlas's Friday customer delivery commitment was withdrawn, and no "
                        "replacement date was set."
                    ),
                ),
            )
        }
    )

    replacement = requests["active_replacement_amended"]
    replacement_target = replacement.mutable_proposition_handles[0]
    replacement_atlas = _object_handle(replacement, "Atlas")
    replacement_citation = replacement.model_evidence_handles[-1].token
    replace_call = ReplaceCall(
        target=replacement_target,
        statement=(f"Atlas has a Monday customer delivery commitment. ⟦{replacement_citation}⟧"),
    )
    replacement_ideal = SemanticTurnResponse(
        calls=(
            replace_call,
            _state_add(
                replacement,
                replacement_atlas,
                "Atlas has a current Monday customer delivery commitment.",
            ),
        )
    )
    replacement_bad = replacement_ideal.model_copy(
        update={
            "calls": (
                replace_call,
                _state_add(
                    replacement,
                    replacement_atlas,
                    "Atlas's Friday commitment was replaced with a Monday commitment.",
                ),
            )
        }
    )
    controls = (
        (
            "withdrawal_ideal_passes",
            bool(score_case("withdrawal_amended", withdrawal, withdrawal_ideal)["passed"]),
        ),
        (
            "withdrawal_historical_state_fails",
            not bool(score_case("withdrawal_amended", withdrawal, withdrawal_bad)["passed"]),
        ),
        (
            "active_replacement_ideal_passes",
            bool(
                score_case("active_replacement_amended", replacement, replacement_ideal)["passed"]
            ),
        ),
        (
            "active_replacement_historical_state_fails",
            not bool(
                score_case("active_replacement_amended", replacement, replacement_bad)["passed"]
            ),
        ),
    )
    return [{"name": name, "passed": passed} for name, passed in controls]


def _request_preflight() -> tuple[list[dict[str, object]], tuple[dict[str, object], ...]]:
    requests = build_requests()
    if tuple(requests) != REQUEST_ORDER:
        raise RuntimeError("request order drifted")
    withdrawal = requests["withdrawal_control"]
    replacement = requests["active_replacement_control"]
    pairs = {
        "withdrawal_control": (withdrawal, False),
        "withdrawal_amended": (withdrawal, True),
        "active_replacement_control": (replacement, False),
        "active_replacement_amended": (replacement, True),
    }
    provider = CodexCliProvider(CodexCliConfig())
    rows: list[dict[str, object]] = []
    prompts: list[dict[str, object]] = []
    for name, request in requests.items():
        base, amended = pairs[name]
        expected_instructions = base.instructions
        if amended:
            expected_instructions = (
                base.instructions.rstrip()
                + "\n\n"
                + CURRENT_STATE_AFTER_LIFECYCLE_AMENDMENT.rstrip()
                + "\n"
            )
        if request.model_dump(mode="json", exclude={"instructions"}) != base.model_dump(
            mode="json", exclude={"instructions"}
        ):
            raise RuntimeError(f"{name} changed beyond instructions")
        if request.instructions != expected_instructions:
            raise RuntimeError(f"{name} instruction composition drifted")
        prompt = provider.render_prompt(request)
        rows.append(
            {
                "name": name,
                "amended": amended,
                "passed": len(prompt) <= RENDERED_PROMPT_LIMIT,
                "request_digest": turn_request_digest(request),
                "rendered_prompt_characters": len(prompt),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "instruction_characters": len(request.instructions),
                "instruction_sha256": hashlib.sha256(request.instructions.encode()).hexdigest(),
                "amendment_sha256": hashlib.sha256(
                    CURRENT_STATE_AFTER_LIFECYCLE_AMENDMENT.encode()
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
    if _file_sha256(SOURCE_ADVERSARIAL_RECEIPT) != SOURCE_ADVERSARIAL_RECEIPT_SHA256:
        raise RuntimeError("source adversarial receipt digest drifted")
    if len(REQUEST_ORDER) != PHYSICAL_CALL_LIMIT:
        raise RuntimeError("frozen call count drifted")
    source = _source_control()
    preflight, prompts = _request_preflight()
    controls = _scorer_controls()
    passed = (
        bool(source["exact_request_recovered"])
        and bool(source["exact_score_recovered"])
        and bool(source["failed_only_clean_current_state"])
        and all(bool(item["passed"]) for item in preflight)
        and all(bool(item["passed"]) for item in controls)
    )
    return (
        {
            "schema_version": 1,
            "kind": "lifecycle-state-cleanliness-provider-free-preflight",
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
            "source_control": source,
            "scope_guard": SCOPED_ACTIVATION_AMENDMENT,
            "scope_guard_sha256": hashlib.sha256(SCOPED_ACTIVATION_AMENDMENT.encode()).hexdigest(),
            "amendment": CURRENT_STATE_AFTER_LIFECYCLE_AMENDMENT,
            "amendment_sha256": hashlib.sha256(
                CURRENT_STATE_AFTER_LIFECYCLE_AMENDMENT.encode()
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
            "score": score_case(name, request, response),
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


def _withdrawal_control_reproduced(outcome: object) -> bool:
    score = cast(dict[str, Any], outcome).get("score")
    if not isinstance(score, dict):
        return False
    dimensions = score.get("dimensions")
    if not isinstance(dimensions, dict):
        return False
    return (
        dimensions.get("commitment_retired") is True
        and dimensions.get("clean_current_state") is False
        and dimensions.get("no_replacement_or_new_proposition") is True
        and dimensions.get("no_search") is True
    )


def classify(
    *,
    physical_calls: int,
    call_failures: Sequence[str],
    case_results: dict[str, bool],
    withdrawal_control_reproduced: bool,
) -> str:
    if physical_calls != PHYSICAL_CALL_LIMIT:
        return "FULL_RUN_INCOMPLETE"
    if call_failures:
        return "FULL_RUN_CALL_FAILURE"
    amended_passed = (
        case_results["withdrawal_amended"] and case_results["active_replacement_amended"]
    )
    if not amended_passed:
        return "AMENDED_BOUNDARY_FAILED"
    if withdrawal_control_reproduced and case_results["active_replacement_control"]:
        return "LIFECYCLE_CLEANLINESS_AMENDMENT_SUPPORTED"
    return "AMENDED_BOUNDARY_PASSES_WITH_CONTROL_DRIFT"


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
    case_results = {name: _passed(outcomes[name]) for name in REQUEST_ORDER}
    withdrawal_control_reproduced = _withdrawal_control_reproduced(outcomes["withdrawal_control"])
    classification = classify(
        physical_calls=len(adapter.records),
        call_failures=call_failures,
        case_results=case_results,
        withdrawal_control_reproduced=withdrawal_control_reproduced,
    )
    passed = classification == "LIFECYCLE_CLEANLINESS_AMENDMENT_SUPPORTED"
    receipt = {
        "schema_version": 1,
        "kind": "lifecycle-state-cleanliness-live-diagnostic",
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
        "withdrawal_control_reproduced": withdrawal_control_reproduced,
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
