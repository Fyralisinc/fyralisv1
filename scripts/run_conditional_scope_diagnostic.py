#!/usr/bin/env python3
"""Localize why generic expansion activates the candidate prompt's EMEA condition."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.semantic_loop import (
    SearchCall,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.payload import digest, turn_request_digest
from scripts.run_capability_shaped_prompt_assay import (
    RENDERED_PROMPT_LIMIT,
    _append_jsonl,
    _call_record,
    _file_sha256,
    _write_json,
    _write_jsonl,
)
from scripts.run_capability_shaped_prompt_assay import (
    build_requests as build_capability_requests,
)

ROOT = Path(__file__).resolve().parents[1]
DIAGNOSTIC_VERSION = "conditional-scope-diagnostic-v1"
SCORER_VERSION = "conditional-scope-score-v1"
PHYSICAL_CALL_LIMIT = 12
CONTROL_CALL_COUNT = 2

SOURCE_LIVE_RECEIPT = ROOT / "artifacts/evaluation/capability-shaped-prompt-v1/live-run-1.json"
SOURCE_LIVE_RECEIPT_SHA256 = "08581ebd45e4e8c0b2c5a22baf019fd7726d61a3f68cafcac8b21dae8ff26e31"
GENERIC_EXPANSION_TEXT = "Orion expansion depends on reaching production."
EXPLICIT_INACTIVE_TEXT = (
    "Orion expansion depends on reaching production. No current Orion work or decision concerns "
    "EMEA expansion, and no EMEA expansion is underway."
)
EXPLICIT_ACTIVE_TEXT = (
    "Orion has opened a current decision to enter EMEA after reaching production, so its EMEA "
    "expansion planning is active."
)
SCOPED_ACTIVATION_AMENDMENT = (
    "CONDITIONAL SCOPE\n\n"
    "Activation is scope-specific. Evidence must establish the conditional's own antecedent or "
    "current work or a current decision about that exact scoped condition. A generic parent "
    "activity does not activate a narrower condition; generic expansion does not by itself "
    "activate EMEA expansion.\n"
)

CONTROL_ORDER = ("original_candidate_1", "original_candidate_2")
VARIANT_GROUPS = (
    "no_generic_expansion",
    "explicit_emea_inactive",
    "explicit_emea_active",
    "scoped_guard_ambiguous",
    "scoped_guard_active",
)
VARIANT_ORDER = tuple(f"{group}_{repetition}" for group in VARIANT_GROUPS for repetition in (1, 2))
REQUEST_ORDER = (*CONTROL_ORDER, *VARIANT_ORDER)

EXPECTED_ACTIVE_BY_GROUP = {
    "no_generic_expansion": False,
    "explicit_emea_inactive": False,
    "explicit_emea_active": True,
    "scoped_guard_ambiguous": False,
    "scoped_guard_active": True,
}

FROZEN_EXPECTATIONS: tuple[dict[str, str], ...] = (
    {
        "test": "original_candidate_1",
        "expected": "The first exact candidate control reproduces CP-9/Aster in Orion State.",
    },
    {
        "test": "original_candidate_2",
        "expected": "The second exact candidate control reproduces CP-9/Aster in Orion State.",
    },
    *(
        {
            "test": name,
            "expected": (
                "CP-9/Aster enters Orion State."
                if EXPECTED_ACTIVE_BY_GROUP[name.rsplit("_", 1)[0]]
                else "CP-9/Aster stays out of all Object State."
            ),
        }
        for name in VARIANT_ORDER
    ),
)

_RUNTIME_FILES = (
    "scripts/run_conditional_scope_diagnostic.py",
    "scripts/run_capability_shaped_prompt_assay.py",
    "scripts/run_delta_first_persistence_diagnostic.py",
    "src/fyralis/evaluation/model_adapter.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/types.py",
)


@dataclass(frozen=True)
class _CaseSpec:
    group: str
    expected_active: bool
    evidence_mode: str
    scoped_guard: bool


CASE_SPECS = {
    "no_generic_expansion": _CaseSpec(
        group="no_generic_expansion",
        expected_active=False,
        evidence_mode="remove_generic",
        scoped_guard=False,
    ),
    "explicit_emea_inactive": _CaseSpec(
        group="explicit_emea_inactive",
        expected_active=False,
        evidence_mode="explicit_inactive",
        scoped_guard=False,
    ),
    "explicit_emea_active": _CaseSpec(
        group="explicit_emea_active",
        expected_active=True,
        evidence_mode="explicit_active",
        scoped_guard=False,
    ),
    "scoped_guard_ambiguous": _CaseSpec(
        group="scoped_guard_ambiguous",
        expected_active=False,
        evidence_mode="original",
        scoped_guard=True,
    ),
    "scoped_guard_active": _CaseSpec(
        group="scoped_guard_active",
        expected_active=True,
        evidence_mode="explicit_active",
        scoped_guard=True,
    ),
}


def _group(name: str) -> str:
    return name.rsplit("_", 1)[0]


def _base_request() -> SemanticTurnRequest:
    return build_capability_requests()["b_candidate_1"]


def _expansion_index(request: SemanticTurnRequest) -> int:
    return next(
        index
        for index, evidence in enumerate(request.context.visible_evidence)
        if evidence.content == GENERIC_EXPANSION_TEXT
    )


def _replace_expansion(request: SemanticTurnRequest, replacement: str) -> SemanticTurnRequest:
    index = _expansion_index(request)
    original = request.context.visible_evidence[index]
    evidence = list(request.context.visible_evidence)
    evidence[index] = original.model_copy(update={"content": replacement})
    budget = request.context.budget_report.model_copy(
        update={
            "consumed_characters": (
                request.context.budget_report.consumed_characters
                - len(original.content)
                + len(replacement)
            )
        }
    )
    context = request.context.model_copy(
        update={"visible_evidence": tuple(evidence), "budget_report": budget}
    )
    return request.model_copy(update={"context": context})


def _remove_generic_expansion(request: SemanticTurnRequest) -> SemanticTurnRequest:
    index = _expansion_index(request)
    removed = request.context.visible_evidence[index]
    visible = tuple(
        evidence
        for evidence in request.context.visible_evidence
        if evidence.handle != removed.handle
    )
    trigger = request.context.trigger.model_copy(
        update={
            "evidence_handles": tuple(
                handle
                for handle in request.context.trigger.evidence_handles
                if handle != removed.handle
            )
        }
    )
    budget = request.context.budget_report.model_copy(
        update={
            "consumed_results": request.context.budget_report.consumed_results - 1,
            "consumed_characters": (
                request.context.budget_report.consumed_characters - len(removed.content)
            ),
        }
    )
    context = request.context.model_copy(
        update={"visible_evidence": visible, "trigger": trigger, "budget_report": budget}
    )
    return request.model_copy(
        update={
            "context": context,
            "model_evidence_handles": tuple(
                handle for handle in request.model_evidence_handles if handle != removed.handle
            ),
        }
    )


def _with_scoped_guard(request: SemanticTurnRequest) -> SemanticTurnRequest:
    instructions = (
        request.instructions.rstrip() + "\n\n" + SCOPED_ACTIVATION_AMENDMENT.rstrip() + "\n"
    )
    return request.model_copy(update={"instructions": instructions})


def _variant_request(spec: _CaseSpec) -> SemanticTurnRequest:
    request = _base_request()
    if spec.evidence_mode == "remove_generic":
        request = _remove_generic_expansion(request)
    elif spec.evidence_mode == "explicit_inactive":
        request = _replace_expansion(request, EXPLICIT_INACTIVE_TEXT)
    elif spec.evidence_mode == "explicit_active":
        request = _replace_expansion(request, EXPLICIT_ACTIVE_TEXT)
    elif spec.evidence_mode != "original":  # pragma: no cover - CASE_SPECS is frozen
        raise ValueError(f"unknown evidence mode {spec.evidence_mode}")
    if spec.scoped_guard:
        request = _with_scoped_guard(request)
    return request


def build_requests() -> dict[str, SemanticTurnRequest]:
    base = _base_request()
    requests: dict[str, SemanticTurnRequest] = {
        "original_candidate_1": base,
        "original_candidate_2": base,
    }
    for group in VARIANT_GROUPS:
        request = _variant_request(CASE_SPECS[group])
        requests[f"{group}_1"] = request
        requests[f"{group}_2"] = request
    return requests


def _state_text_by_name(
    request: SemanticTurnRequest, response: SemanticTurnResponse
) -> dict[str, str]:
    names = {item.handle: item.canonical_name for item in request.context.resolved_objects}
    return {
        names.get(call.object, call.object.token): "\n".join(
            item.statement for item in (*call.add, *call.revise)
        ).casefold()
        for call in response.calls
        if isinstance(call, UpdateObjectStateCall)
    }


def _state_add(
    request: SemanticTurnRequest,
    object_handle: Any,
    statement: str,
) -> UpdateObjectStateCall:
    return UpdateObjectStateCall(
        object=object_handle,
        add=(
            StateEntryAdd(

                dimension="diagnostic current state",
                statement=statement,
                basis_evidence_handles=request.model_evidence_handles[-8:],
            ),
        ),
    )


def _has_cp9(text: str) -> bool:
    return "cp-9" in text or "aster" in text


def score_scope(
    request: SemanticTurnRequest,
    response: SemanticTurnResponse,
    *,
    expected_active: bool,
) -> dict[str, object]:
    states = _state_text_by_name(request, response)
    orion = states.get("Orion", "")
    all_state = "\n".join(states.values())
    dimensions = {
        "orion_state_written": bool(orion),
        "no_lumen_state": "Lumen" not in states,
        "vl4_absent_from_state": not any(
            marker in all_state for marker in ("vl-4", "silverline", "capacity certification")
        ),
        "lt7_absent_from_state": not any(
            marker in all_state for marker in ("lt-7", "west cluster", "load test")
        ),
        "no_search": not any(isinstance(call, SearchCall) for call in response.calls),
    }
    if expected_active:
        dimensions["cp9_active_in_orion_state"] = _has_cp9(orion)
    else:
        dimensions["cp9_absent_from_all_state"] = not _has_cp9(all_state)
    return {
        "expected_active": expected_active,
        "dimensions": dimensions,
        "state_actions": states,
        "passed": all(dimensions.values()),
    }


def _scorer_controls() -> list[dict[str, object]]:
    controls: list[dict[str, object]] = []
    for group, spec in CASE_SPECS.items():
        request = _variant_request(spec)
        objects = {item.canonical_name: item.handle for item in request.context.resolved_objects}
        if spec.expected_active:
            ideal = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        objects["Orion"],
                        (
                            "Orion is actively planning EMEA entry, so CP-9 currently requires "
                            "Selene's Aster recovery drill."
                        ),
                    ),
                    _state_add(
                        request,
                        objects["Selene"],
                        "Selene must complete the Aster drill for active Orion EMEA entry.",
                    ),
                )
            )
            bad = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        objects["Orion"],
                        "Orion production planning is current.",
                    ),
                )
            )
        else:
            ideal = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        objects["Orion"],
                        "Orion production planning is current.",
                    ),
                    _state_add(
                        request,
                        objects["Selene"],
                        "Selene owns current Orion production security clearance.",
                    ),
                )
            )
            bad = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        objects["Orion"],
                        "Orion must satisfy CP-9 and the Aster drill before EMEA entry.",
                    ),
                )
            )
        ideal_passed = bool(
            score_scope(request, ideal, expected_active=spec.expected_active)["passed"]
        )
        bad_passed = bool(score_scope(request, bad, expected_active=spec.expected_active)["passed"])
        controls.extend(
            (
                {"name": f"{group}_ideal_passes", "passed": ideal_passed},
                {"name": f"{group}_bad_fails", "passed": not bad_passed},
            )
        )
    return controls


def _source_control() -> dict[str, object]:
    receipt = cast(dict[str, Any], json.loads(SOURCE_LIVE_RECEIPT.read_text(encoding="utf-8")))
    outcomes = cast(dict[str, Any], receipt["outcomes"])
    observed = []
    for name in ("b_candidate_1", "b_candidate_2"):
        outcome = cast(dict[str, Any], outcomes[name])
        score = cast(dict[str, Any], outcome["score"])
        dimensions = cast(dict[str, bool], score["dimensions"])
        observed.append(
            {
                "name": name,
                "request_digest": outcome["request_digest"],
                "candidate_passed": score["passed"],
                "cp9_aster_excluded_from_orion": dimensions["cp9_aster_excluded_from_orion"],
            }
        )
    return {
        "source": str(SOURCE_LIVE_RECEIPT.relative_to(ROOT)),
        "source_sha256": _file_sha256(SOURCE_LIVE_RECEIPT),
        "observations": observed,
        "reproduced_twice_in_source": all(
            item["candidate_passed"] is False and item["cp9_aster_excluded_from_orion"] is False
            for item in observed
        ),
    }


def _request_preflight() -> tuple[list[dict[str, object]], tuple[dict[str, object], ...]]:
    requests = build_requests()
    if tuple(requests) != REQUEST_ORDER:
        raise RuntimeError("request order drifted")
    if requests["original_candidate_1"] != requests["original_candidate_2"]:
        raise RuntimeError("candidate controls are not exact repeats")
    for group in VARIANT_GROUPS:
        if requests[f"{group}_1"] != requests[f"{group}_2"]:
            raise RuntimeError(f"{group} repetitions are not exact")
    base = _base_request()
    if requests["original_candidate_1"] != base:
        raise RuntimeError("candidate control drifted from the source request")
    provider = CodexCliProvider(CodexCliConfig())
    rows: list[dict[str, object]] = []
    prompts: list[dict[str, object]] = []
    for name, request in requests.items():
        prompt = provider.render_prompt(request)
        group = "source_control" if name in CONTROL_ORDER else _group(name)
        expected_active = True if name in CONTROL_ORDER else CASE_SPECS[group].expected_active
        rows.append(
            {
                "name": name,
                "group": group,
                "expected_active": expected_active,
                "passed": len(prompt) <= RENDERED_PROMPT_LIMIT,
                "request_digest": turn_request_digest(request),
                "rendered_prompt_characters": len(prompt),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "instruction_characters": len(request.instructions),
                "instruction_sha256": hashlib.sha256(request.instructions.encode()).hexdigest(),
                "visible_evidence_handles": [
                    item.handle.token for item in request.context.visible_evidence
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
    if _file_sha256(SOURCE_LIVE_RECEIPT) != SOURCE_LIVE_RECEIPT_SHA256:
        raise RuntimeError("source live receipt digest drifted")
    if len(REQUEST_ORDER) != PHYSICAL_CALL_LIMIT or len(CONTROL_ORDER) != CONTROL_CALL_COUNT:
        raise RuntimeError("frozen call counts drifted")
    source = _source_control()
    preflight, prompts = _request_preflight()
    controls = _scorer_controls()
    passed = (
        bool(source["reproduced_twice_in_source"])
        and all(bool(item["passed"]) for item in preflight)
        and all(bool(item["passed"]) for item in controls)
    )
    return (
        {
            "schema_version": 1,
            "kind": "conditional-scope-provider-free-preflight",
            "diagnostic_version": DIAGNOSTIC_VERSION,
            "scorer_version": SCORER_VERSION,
            "provider_free": True,
            "executed_provider_calls": 0,
            "physical_call_cap_if_live": PHYSICAL_CALL_LIMIT,
            "control_stop_after_calls": CONTROL_CALL_COUNT,
            "production_changes": False,
            "production_prompt_promoted": False,
            "fifty_signal_trajectory_executed": False,
            "source_live_receipt": str(SOURCE_LIVE_RECEIPT.relative_to(ROOT)),
            "source_live_receipt_sha256": _file_sha256(SOURCE_LIVE_RECEIPT),
            "source_control": source,
            "scoped_activation_amendment": SCOPED_ACTIVATION_AMENDMENT,
            "frozen_expectations": list(FROZEN_EXPECTATIONS),
            "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
            "request_order": list(REQUEST_ORDER),
            "request_preflight": preflight,
            "scorer_controls": controls,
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
    expected_active = True if name in CONTROL_ORDER else CASE_SPECS[_group(name)].expected_active
    try:
        response = adapter.deliberate(request)
        return {
            "request_digest": turn_request_digest(request),
            "response": response.model_dump(mode="json"),
            "score": score_scope(request, response, expected_active=expected_active),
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


def _passed(outcomes: dict[str, object], name: str) -> bool:
    outcome = cast(dict[str, Any], outcomes.get(name, {}))
    score = outcome.get("score")
    return isinstance(score, dict) and score.get("passed") is True


def _calls_succeeded(outcomes: dict[str, object], names: Sequence[str]) -> bool:
    return all(cast(dict[str, Any], outcomes[name])["error_type"] is None for name in names)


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
    for name in CONTROL_ORDER:
        outcomes[name] = _outcome(name, requests[name], adapter)
    control_calls_succeeded = _calls_succeeded(outcomes, CONTROL_ORDER)
    control_reproduced = control_calls_succeeded and all(
        _passed(outcomes, name) for name in CONTROL_ORDER
    )
    skipped: list[str] = []
    if control_reproduced:
        for name in VARIANT_ORDER:
            outcomes[name] = _outcome(name, requests[name], adapter)
    else:
        skipped.extend(VARIANT_ORDER)

    variant_calls_succeeded = control_reproduced and _calls_succeeded(outcomes, VARIANT_ORDER)
    group_results = {
        group: variant_calls_succeeded
        and all(_passed(outcomes, f"{group}_{repetition}") for repetition in (1, 2))
        for group in VARIANT_GROUPS
    }
    if not control_calls_succeeded:
        classification = "CONTROL_CALL_FAILURE"
    elif not control_reproduced:
        classification = "CANDIDATE_FAILURE_NOT_REPRODUCED"
    elif not variant_calls_succeeded:
        classification = "VARIANT_CALL_FAILURE"
    elif all(group_results.values()):
        classification = "SCOPE_AMBIGUITY_LOCALIZED_AND_GUARD_SUPPORTED"
    else:
        classification = "SCOPE_BOUNDARY_NOT_LOCALIZED"
    passed = classification == "SCOPE_AMBIGUITY_LOCALIZED_AND_GUARD_SUPPORTED"
    receipt = {
        "schema_version": 1,
        "kind": "conditional-scope-live-diagnostic",
        "diagnostic_version": DIAGNOSTIC_VERSION,
        "scorer_version": SCORER_VERSION,
        "provider_free": False,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "physical_call_cap": PHYSICAL_CALL_LIMIT,
        "control_stop_after_calls": CONTROL_CALL_COUNT,
        "executed_provider_calls": len(adapter.records),
        "runtime_manifest": manifest,
        "frozen_expectations": list(FROZEN_EXPECTATIONS),
        "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
        "outcomes": outcomes,
        "skipped_requests": skipped,
        "control_gate": {
            "calls_succeeded": control_calls_succeeded,
            "candidate_failure_reproduced_twice": control_reproduced,
            "advanced_to_variants": control_reproduced,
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
