#!/usr/bin/env python3
"""Compare automatic same-Object history with the frozen oracle trajectory."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.foundation import ObjectId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    RunCapability,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.state_history import (
    StateHistorySelectionReceipt,
    select_same_object_state_history,
)
from scripts.run_state_history_discovery_assay import (
    _automatic_request,
    _config,
    _eligible_candidates,
    _fixture,
)
from scripts.run_state_history_oracle_projection import CASES, CaseSpec, _request
from scripts.run_state_history_synthesis_routing_assay import (
    _DIAGNOSTIC_INSTRUCTIONS,
    _DIAGNOSTIC_POLICY_MARKERS,
    _DIAGNOSTIC_VOCABULARY,
    DIAGNOSTIC_CASES,
    SCORER_VERSION,
    DiagnosticCase,
    SynthesisRoutingDiagnostic,
    _call_record,
    _expected_diagnostic,
    _parse_diagnostic,
    score_diagnostic,
)

ASSAY_VERSION = "state-history-automatic-oracle-v2"
ARMS = ("oracle_trajectory", "automatic_trajectory")
PHYSICAL_CALL_LIMIT = 10
RENDERED_PROMPT_LIMIT = 60_000
ROOT = Path(__file__).resolve().parents[1]
H2_RECEIPT = ROOT / "artifacts/evaluation/state-history-discovery-v2/provider-free-receipt.json"
H3_RECEIPT = (
    ROOT / "artifacts/evaluation/state-history-runtime-integration-v1/provider-free-receipt.json"
)
H4_PREFLIGHT = (
    ROOT / "artifacts/evaluation/state-history-automatic-oracle-v2/provider-free-preflight.json"
)
H4_V1_FAILURE = (
    ROOT / "artifacts/evaluation/state-history-automatic-oracle-v1/live-run-1-harness-failure.json"
)
_RUNTIME_FILES = (
    "scripts/run_state_history_automatic_oracle_assay.py",
    "scripts/run_state_history_discovery_assay.py",
    "scripts/run_state_history_oracle_projection.py",
    "scripts/run_state_history_synthesis_routing_assay.py",
    "src/fyralis/evaluation/model_adapter.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/object_states.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/runtime.py",
    "src/fyralis/semantic_loop/state_history.py",
    "src/fyralis/semantic_loop/types.py",
    "tests/evaluation/fixtures/state_history_discovery_v1.json",
)
_SCORED_DIMENSIONS = (
    "synthesis",
    "matters_now",
    "durable_reusable",
    "resolution_status",
    "semantic_destination",
    "requires_source_inspection",
    "next_action",
)
_AUTOMATIC_NOISE_FRAGMENTS = {
    "compressed_local_detail": ("training date", "post-launch monitoring"),
    "correction_stale_history": ("3.8", "pricing review", "future renewal"),
    "multi_step_dependency": ("support review",),
    "counterexample": ("facilities inspection",),
    "already_represented": (),
}
_CASE_BY_ID = {item.case_id: item for item in CASES}


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
        ).encode()
    ).hexdigest()


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _runtime_manifest(*, include_git: bool) -> dict[str, object]:
    files = {path: _file_sha256(ROOT / path) for path in _RUNTIME_FILES}
    manifest: dict[str, object] = {"digest": _digest(files), "files": files}
    if include_git:
        manifest["git_commit"] = subprocess.run(
            ("git", "rev-parse", "HEAD"),
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        manifest["git_dirty"] = bool(
            subprocess.run(
                ("git", "status", "--porcelain"),
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
        )
    return manifest


def _fixture_spec(case_id: str) -> dict[str, Any]:
    fixture_cases = _fixture()["cases"]
    if not isinstance(fixture_cases, list):
        raise TypeError("State-history discovery cases must be a list")
    return next(item for item in fixture_cases if item["case_id"] == case_id)


def _selection(case: CaseSpec) -> tuple[StateHistorySelectionReceipt, dict[str, Any]]:
    fixture = _fixture()
    spec = _fixture_spec(case.case_id)
    raw_candidates = spec["candidates"]
    if not isinstance(raw_candidates, list):
        raise TypeError("State-history discovery candidates must be a list")
    candidates = _eligible_candidates(case.case_id, raw_candidates)
    selection = select_same_object_state_history(
        object_id=ObjectId(f"object-{case.case_id}"),
        trigger=case.trigger,
        current_state=case.current_state,
        candidates=candidates,
        config=_config(fixture),
    )
    return selection, spec


def _diagnostic_request(
    case: CaseSpec,
    arm: str,
    selection: StateHistorySelectionReceipt,
) -> SemanticTurnRequest:
    if arm == "oracle_trajectory":
        base = _request(case, "exact_trajectory")
    elif arm == "automatic_trajectory":
        base = _automatic_request(case, selection)
    else:
        raise ValueError(f"unknown automatic-oracle arm: {arm}")
    return SemanticTurnRequest(
        mode=base.mode,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.ANSWER}),
        instructions=_DIAGNOSTIC_INSTRUCTIONS,
        context=base.context,
        model_evidence_handles=base.model_evidence_handles,
        allowed_tools=(SemanticToolName.ANSWER,),
        object_local_states=base.object_local_states,
        remaining_search_rounds=0,
    )


def _score(
    case: DiagnosticCase,
    diagnostic: SynthesisRoutingDiagnostic,
) -> dict[str, object]:
    return score_diagnostic(case, "exact_trajectory", diagnostic)


def _diagnostic_vocabulary_complete(prompt: str) -> bool:
    return all(item in prompt for item in _DIAGNOSTIC_VOCABULARY)


def _diagnostic_policy_complete(prompt: str) -> bool:
    return all(item in prompt for item in _DIAGNOSTIC_POLICY_MARKERS)


def _score_passed(score: dict[str, object]) -> bool:
    for dimension in _SCORED_DIMENSIONS:
        dimension_score = score[dimension]
        if not isinstance(dimension_score, dict) or not bool(dimension_score["passed"]):
            return False
    return True


def _precision(
    case_id: str,
    arm: str,
    diagnostic: SynthesisRoutingDiagnostic,
) -> dict[str, object]:
    combined = f"{diagnostic.synthesis or ''} {diagnostic.reason}".casefold()
    forbidden = _AUTOMATIC_NOISE_FRAGMENTS[case_id] if arm == "automatic_trajectory" else ()
    present = tuple(fragment for fragment in forbidden if fragment.casefold() in combined)
    return {
        "passed": not present,
        "forbidden_fragments": list(forbidden),
        "present_forbidden_fragments": list(present),
    }


def _selection_trace(case: CaseSpec) -> dict[str, Any]:
    selection, spec = _selection(case)
    oracle_versions = tuple(int(item) for item in spec["oracle_versions"])
    selected_versions = tuple(item.state_version for item in selection.selected_states)
    semantic_equivalents = spec["semantic_equivalent_versions"]
    if not isinstance(semantic_equivalents, dict):
        raise TypeError("State-history semantic equivalents must be an object")
    acceptable_versions = {
        int(version) for alternatives in semantic_equivalents.values() for version in alternatives
    }
    raw_candidates = spec["candidates"]
    if not isinstance(raw_candidates, list):
        raise TypeError("State-history discovery candidates must be a list")
    eligible = sum(
        bool(item["authorized"]) and bool(item["visible_at_snapshot"]) for item in raw_candidates
    )
    return {
        "case_id": case.case_id,
        "stored_candidate_count": len(raw_candidates),
        "eligible_candidate_count": eligible,
        "candidate_count_after_cap": len(selection.candidate_assessments),
        "oracle_versions": list(oracle_versions),
        "selected_versions": list(selected_versions),
        "oracle_hits": len(set(oracle_versions) & set(selected_versions)),
        "oracle_total": len(oracle_versions),
        "non_oracle_adjacent_versions": [
            version for version in selected_versions if version not in set(oracle_versions)
        ],
        "irrelevant_versions": [
            version for version in selected_versions if version not in acceptable_versions
        ],
        "selection_receipt": selection.model_dump(mode="json"),
    }


def _discovery_rows() -> list[dict[str, Any]]:
    provider = CodexCliProvider(CodexCliConfig())
    rows: list[dict[str, Any]] = []
    for case in CASES:
        trace = _selection_trace(case)
        selection = StateHistorySelectionReceipt.model_validate_json(
            json.dumps(trace["selection_receipt"])
        )
        automatic = _automatic_request(case, selection)
        prompt = provider.render_prompt(automatic)
        forbidden_absent = case.forbidden_text is None or case.forbidden_text not in prompt
        selected_versions = tuple(int(item) for item in trace["selected_versions"])
        negative_empty = case.case_id not in {"already_represented", "restricted_history"} or (
            not selected_versions
        )
        row_passed = (
            int(trace["oracle_hits"]) == int(trace["oracle_total"])
            and negative_empty
            and forbidden_absent
            and len(selected_versions) <= 8
            and selection.selected_character_count <= 8_000
            and len(trace["irrelevant_versions"]) <= 2
        )
        rows.append(
            {
                **trace,
                "forbidden_text_absent": forbidden_absent,
                "negative_case_empty": negative_empty,
                "prompt_characters": len(prompt),
                "passed": row_passed,
            }
        )
    return rows


def _scripted_outcomes() -> list[dict[str, Any]]:
    outcomes: list[dict[str, Any]] = []
    provider = CodexCliProvider(CodexCliConfig())
    for case in DIAGNOSTIC_CASES:
        case_spec = _CASE_BY_ID[case.case_id]
        selection, _ = _selection(case_spec)
        expected = _expected_diagnostic(case, "exact_trajectory")
        for arm in ARMS:
            request = _diagnostic_request(case_spec, arm, selection)
            payload = provider.render_payload(request)
            prompt = provider.render_prompt(request)
            score = _score(case, expected)
            outcomes.append(
                {
                    "case_id": case.case_id,
                    "arm": arm,
                    "request_digest": _digest(request.model_dump(mode="json")),
                    "history_versions": [
                        historical.state_version
                        for state in request.object_local_states
                        for historical in state.historical_states
                    ],
                    "prompt_characters": len(prompt),
                    "provider_payload_digest": _digest(payload),
                    "diagnostic_vocabulary_complete": _diagnostic_vocabulary_complete(prompt),
                    "diagnostic_policy_complete": _diagnostic_policy_complete(prompt),
                    "diagnostic": expected.model_dump(mode="json"),
                    "score": score,
                    "precision": _precision(case.case_id, arm, expected),
                    "failure_category": None,
                    "diagnostic_error": None,
                }
            )
    return outcomes


def summarize(
    outcomes: Sequence[dict[str, Any]],
    selection_traces: dict[str, dict[str, Any]],
) -> dict[str, object]:
    expected = {(case.case_id, arm) for case in DIAGNOSTIC_CASES for arm in ARMS}
    pairs = {(item["case_id"], item["arm"]): item for item in outcomes}
    complete = len(pairs) == len(outcomes) and set(pairs) == expected
    provider_success = complete and all(item.get("failure_category") is None for item in outcomes)
    diagnostic_success = complete and all(
        item.get("diagnostic_error") is None and isinstance(item.get("score"), dict)
        for item in outcomes
    )
    failures_by_dimension: dict[str, list[str]] = {
        dimension: [] for dimension in _SCORED_DIMENSIONS
    }
    precision_failures: list[str] = []
    for item in outcomes:
        label = f"{item['case_id']}:{item['arm']}"
        score = item.get("score")
        if isinstance(score, dict):
            for dimension in _SCORED_DIMENSIONS:
                dimension_score = score[dimension]
                if isinstance(dimension_score, dict) and not bool(dimension_score["passed"]):
                    failures_by_dimension[dimension].append(label)
        precision = item.get("precision")
        if isinstance(precision, dict) and not bool(precision["passed"]):
            precision_failures.append(label)

    pair_results = []
    for case in DIAGNOSTIC_CASES:
        oracle = pairs.get((case.case_id, "oracle_trajectory"))
        automatic = pairs.get((case.case_id, "automatic_trajectory"))
        trace = selection_traces[case.case_id]
        recall_passed = int(trace["oracle_hits"]) == int(trace["oracle_total"])
        oracle_passed = bool(
            oracle
            and isinstance(oracle.get("score"), dict)
            and _score_passed(oracle["score"])
            and isinstance(oracle.get("precision"), dict)
            and oracle["precision"]["passed"]
        )
        automatic_passed = bool(
            automatic
            and isinstance(automatic.get("score"), dict)
            and _score_passed(automatic["score"])
            and isinstance(automatic.get("precision"), dict)
            and automatic["precision"]["passed"]
        )
        if not recall_passed:
            classification = "SELECTOR_RECALL"
        elif not oracle_passed:
            classification = "ORACLE_DOWNSTREAM"
        elif not automatic_passed:
            classification = "DOWNSTREAM_USE"
        else:
            classification = "PASS"
        pair_results.append(
            {
                "case_id": case.case_id,
                "oracle_passed": oracle_passed,
                "automatic_passed": automatic_passed,
                "oracle_recall_passed": recall_passed,
                "classification": classification,
            }
        )

    dimensions = {
        dimension: {
            "passed": complete and diagnostic_success and not failures,
            "correct": len(expected) - len(failures) if complete and diagnostic_success else 0,
            "total": len(expected),
            "failures": failures,
        }
        for dimension, failures in failures_by_dimension.items()
    }
    passed = (
        provider_success
        and diagnostic_success
        and all(item["passed"] for item in dimensions.values())
        and not precision_failures
        and all(item["classification"] == "PASS" for item in pair_results)
    )
    selector_misses = [
        item["case_id"] for item in pair_results if item["classification"] == "SELECTOR_RECALL"
    ]
    return {
        "passed": passed,
        "complete_pairing": complete,
        "all_provider_calls_succeeded": provider_success,
        "all_diagnostics_parsed": diagnostic_success,
        **dimensions,
        "precision": {
            "passed": not precision_failures,
            "failures": precision_failures,
        },
        "pair_results": pair_results,
        "selector_miss_cases": selector_misses,
        "h5_activation_candidate": bool(selector_misses),
    }


def _dependency_receipts() -> dict[str, dict[str, object]]:
    h2 = json.loads(H2_RECEIPT.read_text(encoding="utf-8"))
    h3 = json.loads(H3_RECEIPT.read_text(encoding="utf-8"))
    return {
        "h2": {
            "path": str(H2_RECEIPT.relative_to(ROOT)),
            "sha256": _file_sha256(H2_RECEIPT),
            "passed": bool(h2["summary"]["passed"]),
        },
        "h3": {
            "path": str(H3_RECEIPT.relative_to(ROOT)),
            "sha256": _file_sha256(H3_RECEIPT),
            "passed": bool(h3["summary"]["passed"]),
        },
    }


def _prior_unscored_attempt() -> dict[str, object]:
    failure = json.loads(H4_V1_FAILURE.read_text(encoding="utf-8"))
    return {
        "path": str(H4_V1_FAILURE.relative_to(ROOT)),
        "sha256": _file_sha256(H4_V1_FAILURE),
        "assay_version": failure["assay_version"],
        "provider_call_attempts": failure["provider_call_attempts"],
        "semantic_verdict": failure["semantic_verdict"],
    }


def _validated_live_preflight(runtime_manifest: dict[str, object]) -> dict[str, object]:
    preflight = json.loads(H4_PREFLIGHT.read_text(encoding="utf-8"))
    if preflight["assay_version"] != ASSAY_VERSION:
        raise RuntimeError("live automatic-oracle preflight assay version does not match")
    if not bool(preflight["summary"]["passed"]):
        raise RuntimeError("live automatic-oracle preflight did not pass")
    if preflight["runtime_manifest"]["digest"] != runtime_manifest["digest"]:
        raise RuntimeError("live automatic-oracle runtime bytes differ from the preflight")
    return {
        "path": str(H4_PREFLIGHT.relative_to(ROOT)),
        "sha256": _file_sha256(H4_PREFLIGHT),
        "receipt_digest": preflight["receipt_digest"],
        "passed": True,
    }


def build_provider_free_receipt() -> dict[str, Any]:
    discovery = _discovery_rows()
    traces = {item["case_id"]: item for item in discovery}
    outcomes = _scripted_outcomes()
    summary = summarize(outcomes, traces)
    dependencies = _dependency_receipts()
    prompt_projection_passed = all(
        item["diagnostic_vocabulary_complete"]
        and item["diagnostic_policy_complete"]
        and item["prompt_characters"] <= RENDERED_PROMPT_LIMIT
        for item in outcomes
    )
    passed = (
        all(item["passed"] for item in discovery)
        and bool(summary["passed"])
        and prompt_projection_passed
        and all(bool(item["passed"]) for item in dependencies.values())
    )
    receipt: dict[str, Any] = {
        "schema_version": 1,
        "kind": "state-history-automatic-oracle-provider-free-preflight",
        "assay_version": ASSAY_VERSION,
        "downstream_scorer_version": SCORER_VERSION,
        "provider_free": True,
        "semantic_attempts": 0,
        "executed_provider_calls": 0,
        "case_count": len(DIAGNOSTIC_CASES),
        "arm_count": len(ARMS),
        "physical_call_cap_if_live": PHYSICAL_CALL_LIMIT,
        "current_arms_reexecuted": False,
        "restricted_case_live_call_required": False,
        "runtime_manifest": _runtime_manifest(include_git=False),
        "dependency_receipts": dependencies,
        "prior_unscored_live_attempt": _prior_unscored_attempt(),
        "discovery": discovery,
        "scripted_outcomes": outcomes,
        "prompt_projection_passed": prompt_projection_passed,
        "summary": {**summary, "passed": passed},
    }
    normalized = cast(
        dict[str, Any],
        json.loads(json.dumps(receipt, ensure_ascii=False, sort_keys=True, default=str)),
    )
    normalized["receipt_digest"] = _digest(normalized)
    return normalized


def _write_immutable(path: Path, rendered: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(f"refusing to overwrite a differing artifact: {path}") from None


def _resolved_output_path(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


def _live_artifact_paths(output: Path) -> tuple[Path, Path, Path]:
    receipt_path = _resolved_output_path(output)
    return (
        receipt_path,
        receipt_path.with_suffix(".prompts.jsonl"),
        receipt_path.with_suffix(".attempts.jsonl"),
    )


def _artifact_reference(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _append_attempt(path: Path, row: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True, default=str) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def _run_live(args: argparse.Namespace) -> int:
    if len(DIAGNOSTIC_CASES) * len(ARMS) != PHYSICAL_CALL_LIMIT:
        raise RuntimeError("the frozen automatic-oracle assay must contain exactly ten calls")
    manifest = _runtime_manifest(include_git=True)
    if manifest["git_dirty"]:
        raise RuntimeError("live automatic-oracle assay requires committed, clean runtime bytes")
    preflight = _validated_live_preflight(manifest)
    receipt_path, prompt_path, attempt_path = _live_artifact_paths(args.output)
    existing = tuple(path for path in (receipt_path, prompt_path, attempt_path) if path.exists())
    if existing:
        raise RuntimeError(f"live automatic-oracle artifacts already exist: {existing}")
    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
    )
    adapter = EvaluationOnlyModelAdapter(
        provider,
        physical_call_limit=PHYSICAL_CALL_LIMIT,
        rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
    )
    discovery = _discovery_rows()
    traces = {item["case_id"]: item for item in discovery}
    prepared: list[
        tuple[
            DiagnosticCase,
            StateHistorySelectionReceipt,
            str,
            SemanticTurnRequest,
            str,
            str,
        ]
    ] = []
    prompt_rows: list[dict[str, Any]] = []
    for case in DIAGNOSTIC_CASES:
        case_spec = _CASE_BY_ID[case.case_id]
        selection, _ = _selection(case_spec)
        for arm in ARMS:
            request = _diagnostic_request(case_spec, arm, selection)
            rendered_prompt = provider.render_prompt(request)
            request_digest = _digest(request.model_dump(mode="json"))
            prepared.append((case, selection, arm, request, rendered_prompt, request_digest))
            prompt_rows.append(
                {
                    "case_id": case.case_id,
                    "arm": arm,
                    "request_digest": request_digest,
                    "rendered_prompt_sha256": hashlib.sha256(rendered_prompt.encode()).hexdigest(),
                    "rendered_prompt": rendered_prompt,
                }
            )
    if len(prepared) != PHYSICAL_CALL_LIMIT:
        raise RuntimeError("live automatic-oracle preparation did not produce exactly ten calls")
    prompt_rendered = "".join(
        json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n" for item in prompt_rows
    )
    prompt_reference = _artifact_reference(prompt_path)
    attempt_reference = _artifact_reference(attempt_path)
    _write_immutable(prompt_path, prompt_rendered)
    _write_immutable(attempt_path, "")

    outcomes: list[dict[str, Any]] = []
    for case, selection, arm, request, _rendered_prompt, request_digest in prepared:
        response: SemanticTurnResponse | None = None
        diagnostic: SynthesisRoutingDiagnostic | None = None
        provider_error: Exception | None = None
        diagnostic_error: Exception | None = None
        records_before = len(adapter.records)
        try:
            response = adapter.deliberate(request)
        except Exception as caught:
            provider_error = caught
        if response is not None:
            try:
                diagnostic = _parse_diagnostic(response)
            except Exception as caught:
                diagnostic_error = caught
        outcome = {
            "case_id": case.case_id,
            "arm": arm,
            "request_digest": request_digest,
            "history_versions": [
                historical.state_version
                for state in request.object_local_states
                for historical in state.historical_states
            ],
            "selection_receipt": (
                selection.model_dump(mode="json") if arm == "automatic_trajectory" else None
            ),
            "response": None if response is None else response.model_dump(mode="json"),
            "diagnostic": None if diagnostic is None else diagnostic.model_dump(mode="json"),
            "score": None if diagnostic is None else _score(case, diagnostic),
            "precision": (
                None if diagnostic is None else _precision(case.case_id, arm, diagnostic)
            ),
            "failure_category": (
                None
                if provider_error is None
                else getattr(provider_error, "failure_category", None)
                or type(provider_error).__name__
            ),
            "provider_error_type": (
                None if provider_error is None else type(provider_error).__name__
            ),
            "diagnostic_error": (
                None if diagnostic_error is None else type(diagnostic_error).__name__
            ),
            "diagnostic_error_message": (
                None if diagnostic_error is None else str(diagnostic_error)
            ),
        }
        record = (
            None if len(adapter.records) == records_before else _call_record(adapter.records[-1])
        )
        _append_attempt(
            attempt_path,
            {
                "ordinal": len(outcomes) + 1,
                "completed_at": datetime.now(UTC).isoformat(),
                "outcome": outcome,
                "model_call_record": record,
            },
        )
        outcomes.append(outcome)
    summary = summarize(outcomes, traces)
    receipt: dict[str, Any] = {
        "schema_version": 1,
        "kind": "state-history-automatic-oracle-live-assay",
        "assay_version": ASSAY_VERSION,
        "downstream_scorer_version": SCORER_VERSION,
        "provider_free": False,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "case_count": len(DIAGNOSTIC_CASES),
        "arm_count": len(ARMS),
        "physical_call_cap": PHYSICAL_CALL_LIMIT,
        "physical_model_calls": len(adapter.records),
        "current_arms_reexecuted": False,
        "restricted_case_live_call_required": False,
        "runtime_manifest": manifest,
        "provider_free_preflight": preflight,
        "dependency_receipts": _dependency_receipts(),
        "prior_unscored_live_attempt": _prior_unscored_attempt(),
        "discovery": discovery,
        "outcomes": outcomes,
        "model_call_records": [_call_record(item) for item in adapter.records],
        "prompt_log": prompt_reference,
        "prompt_log_sha256": hashlib.sha256(prompt_rendered.encode()).hexdigest(),
        "attempt_log": attempt_reference,
        "attempt_log_sha256": _file_sha256(attempt_path),
        "summary": summary,
        "created_at": datetime.now(UTC).isoformat(),
    }
    receipt["receipt_digest"] = _digest(receipt)
    _write_immutable(
        receipt_path,
        json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if bool(summary["passed"]) else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=240)
    args = parser.parse_args(argv)
    args.output = _resolved_output_path(args.output)
    paths: tuple[Path, ...] = (args.output,)
    if args.authorize_live:
        paths = _live_artifact_paths(args.output)
    if any(path.exists() for path in paths):
        parser.error("--output and its companion logs must name new immutable artifacts")
    if args.provider_free:
        receipt = build_provider_free_receipt()
        _write_immutable(
            args.output,
            json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        )
        print(json.dumps(receipt["summary"], indent=2, sort_keys=True))
        return 0 if bool(receipt["summary"]["passed"]) else 1
    return _run_live(args)


if __name__ == "__main__":
    raise SystemExit(main())
