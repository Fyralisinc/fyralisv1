#!/usr/bin/env python3
"""Qualify declarative belief semantics separately from deterministic State compilation."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _belief_reconciliation_output_schema
from fyralis.providers.codex_transport import CodexCliProviderError, _run_process
from fyralis.semantic_loop import BeliefReconciliationOutput, BeliefReconciliationRequest
from fyralis.semantic_loop.payload import digest
from fyralis_evaluation.semantic_reconciliation import (
    SemanticReconciliationBenchmark,
    SemanticReconciliationFixture,
    build_semantic_reconciliation_fixture,
    ideal_semantic_output,
    score_compilation,
    score_semantic_output,
)
from fyralis_evaluation.strict_schema import strict_schema_errors

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK_ROOT = ROOT / "benchmarks" / "semantic_reconciliation_v6"
ASSAY_VERSION = "semantic-reconciliation-live-v6"
SCORER_VERSION = "semantic-reconciliation-split-score-v6"
REPETITIONS = 2
CASE_COUNT = 18
PHYSICAL_CALL_CAP = CASE_COUNT * REPETITIONS
REPAIR_CASE_IDS = (
    "SR14_CLOSE_AND_ENDURING_STATUS",
    "SR15_EXPECTATION_DOES_NOT_CLOSE",
)
REPAIR_REPETITIONS = 3
REPAIR_PHYSICAL_CALL_CAP = len(REPAIR_CASE_IDS) * REPAIR_REPETITIONS
RENDERED_PROMPT_LIMIT = 100_000

_RUNTIME_FILES = (
    "benchmarks/semantic_reconciliation_v6/cases.jsonl",
    "benchmarks/semantic_reconciliation_v6/manifest.json",
    "benchmarks/semantic_reconciliation_v6/policy.json",
    "scripts/run_semantic_reconciliation_qualification.py",
    "fyralis_evaluation/semantic_reconciliation.py",
    "fyralis_evaluation/strict_schema.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/belief_reconciliation.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/tools.py",
)


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _benchmark() -> SemanticReconciliationBenchmark:
    return SemanticReconciliationBenchmark.load(BENCHMARK_ROOT)


def _semantic_transport_payload(
    output: BeliefReconciliationOutput,
    request: BeliefReconciliationRequest,
) -> dict[str, object]:
    if output.search_questions:
        return {
            "response": {
                "kind": "search",
                "search_questions": list(output.search_questions),
            }
        }
    issued_answers = {
        belief.belief: belief.statement for item in request.objects for belief in item.beliefs
    }
    issued_results = {item.object: item for item in output.objects}
    wire_objects: list[dict[str, object]] = []
    for requested_object in request.objects:
        result = issued_results.get(requested_object.object)
        returned_beliefs = () if result is None else result.beliefs
        returned_removals = () if result is None else result.remove
        decided_existing = {
            belief.belief for belief in returned_beliefs if belief.belief is not None
        } | {removal.belief for removal in returned_removals}
        belief_rows: list[dict[str, object]] = [
            {
                "belief": None if belief.belief is None else belief.belief.token,
                "decision": "current",
                "stable_question": belief.topic if belief.belief is None else None,
                "current_answer": (
                    None
                    if belief.belief is not None
                    and belief.statement == issued_answers[belief.belief]
                    else belief.statement
                ),
                "retains_existing_meaning": belief.retains_existing_meaning,
                "admission_path": belief.admission_path,
                "consequence": belief.consequence,
                "basis_evidence_handles": [
                    handle.token for handle in belief.basis_evidence_handles
                ],
            }
            for belief in returned_beliefs
        ]
        belief_rows.extend(
            {
                "belief": belief.belief.token,
                "decision": "unaffected",
                "stable_question": None,
                "current_answer": None,
                "retains_existing_meaning": False,
                "admission_path": None,
                "consequence": None,
                "basis_evidence_handles": [],
            }
            for belief in requested_object.beliefs
            if belief.belief not in decided_existing
        )
        removal_rows = [
            {
                "belief": removal.belief.token,
                "disposition": removal.disposition.value,
                "reason": removal.reason,
                "basis_evidence_handles": [
                    handle.token for handle in removal.basis_evidence_handles
                ],
            }
            for removal in returned_removals
        ]
        if belief_rows or removal_rows:
            wire_objects.append(
                {
                    "object": requested_object.object.token,
                    "beliefs": belief_rows,
                    "remove": removal_rows,
                }
            )
    return {
        "response": {
            "kind": "finalize",
            "objects": wire_objects,
            "open_investigations": [],
            "investigation_decisions": [],
            "no_change_evidence_handles": [
                handle.token for handle in output.no_change_evidence_handles
            ],
        }
    }


def round_trip_ideal_semantic_output(
    fixture: SemanticReconciliationFixture,
) -> tuple[BeliefReconciliationOutput, dict[str, object], dict[str, object]]:
    ideal = ideal_semantic_output(fixture)
    wire = _semantic_transport_payload(ideal, fixture.request)
    schema = _belief_reconciliation_output_schema(fixture.request)
    errors = strict_schema_errors(wire, schema)
    if errors:
        raise RuntimeError(
            "ideal semantic response is unreachable through strict schema: " + "; ".join(errors)
        )

    def runner(
        command: tuple[str, ...],
        prompt: str,
        workspace: Path,
        timeout: float,
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        response_path = Path(command[command.index("--output-last-message") + 1])
        response_path.write_text(json.dumps(wire), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    return provider.reconcile_beliefs(fixture.request), wire, schema


def _runtime_manifest() -> dict[str, object]:
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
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
    files = {name: _file_sha256(ROOT / name) for name in _RUNTIME_FILES}
    return {
        "commit": commit,
        "git_dirty": dirty,
        "runtime_files": files,
        "runtime_digest": digest(files),
    }


def build_provider_free_receipt() -> tuple[dict[str, object], tuple[dict[str, object], ...]]:
    benchmark = _benchmark()
    provider = CodexCliProvider(CodexCliConfig())
    rows: list[dict[str, object]] = []
    prompts: list[dict[str, object]] = []
    for case in benchmark.cases:
        fixture = build_semantic_reconciliation_fixture(case)
        ideal = ideal_semantic_output(fixture)
        round_tripped, wire, schema = round_trip_ideal_semantic_output(fixture)
        prompt = provider.render_belief_reconciliation_prompt(fixture.request)
        semantic_score = score_semantic_output(fixture, round_tripped)
        compiler_score = score_compilation(fixture, round_tripped)
        exact = round_tripped == ideal
        row = {
            "case_id": case.case_id,
            "passed": (
                bool(semantic_score["passed"])
                and bool(compiler_score["passed"])
                and len(prompt) <= RENDERED_PROMPT_LIMIT
            ),
            "transport_schema_and_parser_passed": True,
            "transport_round_trip_exact": exact,
            "transport_payload_sha256": digest(wire),
            "output_schema_sha256": digest(schema),
            "rendered_prompt_characters": len(prompt),
            "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "request_sha256": digest(fixture.request.model_dump(mode="json")),
            "semantic_score": semantic_score,
            "compiler_score": compiler_score,
        }
        rows.append(row)
        prompts.append(
            {
                "case_id": case.case_id,
                "request_sha256": row["request_sha256"],
                "rendered_prompt_sha256": row["rendered_prompt_sha256"],
                "rendered_prompt": prompt,
            }
        )
    runtime = _runtime_manifest()
    passed = len(rows) == CASE_COUNT and all(bool(item["passed"]) for item in rows)
    return (
        {
            "schema_version": 1,
            "kind": "semantic-reconciliation-provider-free-preflight",
            "assay_version": ASSAY_VERSION,
            "scorer_version": SCORER_VERSION,
            "classification": (
                "SEMANTIC_RECONCILIATION_PROVIDER_FREE_PASSED"
                if passed
                else "SEMANTIC_RECONCILIATION_PROVIDER_FREE_FAILED"
            ),
            "provider_free": True,
            "executed_provider_calls": 0,
            "case_count": CASE_COUNT,
            "repetitions_if_live": REPETITIONS,
            "physical_call_cap_if_live": PHYSICAL_CALL_CAP,
            "repair_case_ids": list(REPAIR_CASE_IDS),
            "repair_repetitions_if_live": REPAIR_REPETITIONS,
            "repair_physical_call_cap_if_live": REPAIR_PHYSICAL_CALL_CAP,
            "no_retries_if_live": True,
            "benchmark_manifest_sha256": _file_sha256(BENCHMARK_ROOT / "manifest.json"),
            "runtime_manifest": runtime,
            "request_preflight": rows,
            "transport_passed_cases": sum(
                bool(item["transport_schema_and_parser_passed"]) for item in rows
            ),
            "semantic_passed_cases": sum(
                bool(cast(dict[str, object], item["semantic_score"])["passed"]) for item in rows
            ),
            "compiler_passed_cases": sum(
                bool(cast(dict[str, object], item["compiler_score"])["passed"]) for item in rows
            ),
            "passed": passed,
            "created_at": datetime.now(UTC).isoformat(),
        },
        tuple(prompts),
    )


class _RecordingRunner:
    def __init__(self) -> None:
        self.records: list[dict[str, object]] = []

    def __call__(
        self,
        command: tuple[str, ...],
        prompt: str,
        workspace: Path,
        timeout: float,
    ) -> subprocess.CompletedProcess[str]:
        schema_path = Path(command[command.index("--output-schema") + 1])
        response_path = Path(command[command.index("--output-last-message") + 1])
        record: dict[str, object] = {
            "prompt": prompt,
            "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "output_schema": json.loads(schema_path.read_text()),
            "output_schema_sha256": _file_sha256(schema_path),
        }
        try:
            completed = _run_process(command, prompt, workspace, timeout)
        finally:
            record["response"] = (
                None if not response_path.exists() else response_path.read_text(errors="replace")
            )
            self.records.append(record)
        return completed


def _live_outcome(
    fixture: SemanticReconciliationFixture,
    repetition: int,
    provider: CodexCliProvider,
) -> dict[str, object]:
    try:
        output = provider.reconcile_beliefs(fixture.request)
        semantic_score = score_semantic_output(fixture, output)
        compiler_score = score_compilation(fixture, output)
        return {
            "case_id": fixture.case.case_id,
            "repetition": repetition,
            "response": output.model_dump(mode="json"),
            "semantic_score": semantic_score,
            "compiler_score": compiler_score,
            "passed": bool(semantic_score["passed"]) and bool(compiler_score["passed"]),
            "error_type": None,
        }
    except Exception as error:
        return {
            "case_id": fixture.case.case_id,
            "repetition": repetition,
            "response": None,
            "semantic_score": None,
            "compiler_score": None,
            "passed": False,
            "error_type": type(error).__name__,
            "failure_category": (
                error.failure_category if isinstance(error, CodexCliProviderError) else None
            ),
            "error": str(error)[:1_000],
        }


def _run_live(args: argparse.Namespace) -> int:
    runtime = _runtime_manifest()
    if runtime["git_dirty"]:
        raise RuntimeError(
            "live semantic reconciliation qualification requires committed clean bytes"
        )
    preflight = _load_json(args.preflight)
    if not preflight.get("passed") or preflight.get("executed_provider_calls") != 0:
        raise RuntimeError("live qualification requires a passing zero-call preflight")
    if preflight.get("assay_version") != ASSAY_VERSION:
        raise RuntimeError("provider-free preflight assay version does not match")
    prior_runtime = cast(dict[str, Any], preflight.get("runtime_manifest", {}))
    if prior_runtime.get("runtime_digest") != runtime["runtime_digest"]:
        raise RuntimeError("provider-free preflight runtime bytes do not match live runtime bytes")

    benchmark = _benchmark()
    repair_gate = args.command == "live-repair"
    selected_case_ids = (
        set(REPAIR_CASE_IDS) if repair_gate else {item.case_id for item in benchmark.cases}
    )
    fixtures = tuple(
        build_semantic_reconciliation_fixture(item)
        for item in benchmark.cases
        if item.case_id in selected_case_ids
    )
    repetitions = REPAIR_REPETITIONS if repair_gate else REPETITIONS
    physical_call_cap = REPAIR_PHYSICAL_CALL_CAP if repair_gate else PHYSICAL_CALL_CAP
    recorder = _RecordingRunner()
    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        ),
        runner=recorder,
    )
    outcomes: list[dict[str, object]] = []
    stop_reason = None
    for repetition in range(1, repetitions + 1):
        for fixture in fixtures:
            if len(recorder.records) >= physical_call_cap:
                raise RuntimeError("semantic reconciliation physical-call cap would be exceeded")
            outcome = _live_outcome(fixture, repetition, provider)
            outcomes.append(outcome)
            if outcome["error_type"] is not None:
                stop_reason = "provider_or_protocol_failure"
                break
        if stop_reason is not None:
            break

    executed = len(recorder.records)
    passed = (
        stop_reason is None
        and executed == physical_call_cap
        and len(outcomes) == physical_call_cap
        and all(bool(item["passed"]) for item in outcomes)
    )
    receipt = {
        "schema_version": 1,
        "kind": (
            "semantic-reconciliation-live-repair-qualification"
            if repair_gate
            else "semantic-reconciliation-live-qualification"
        ),
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "classification": (
            (
                "SEMANTIC_RECONCILIATION_LIVE_REPAIR_GATE_PASSED"
                if passed
                else "SEMANTIC_RECONCILIATION_LIVE_REPAIR_GATE_FAILED"
            )
            if repair_gate
            else (
                "SEMANTIC_RECONCILIATION_LIVE_GATE_PASSED"
                if passed
                else "SEMANTIC_RECONCILIATION_LIVE_GATE_FAILED"
            )
        ),
        "provider_free": False,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "case_count": len(fixtures),
        "case_ids": [fixture.case.case_id for fixture in fixtures],
        "repetitions": repetitions,
        "physical_call_cap": physical_call_cap,
        "executed_provider_calls": executed,
        "no_retries": True,
        "stop_reason": stop_reason,
        "runtime_manifest": runtime,
        "provider_free_preflight": str(args.preflight),
        "provider_free_preflight_sha256": _file_sha256(args.preflight),
        "transport_successful_attempts": sum(item["error_type"] is None for item in outcomes),
        "semantic_passed_attempts": sum(
            bool(cast(dict[str, object], item["semantic_score"])["passed"])
            for item in outcomes
            if item["semantic_score"] is not None
        ),
        "compiler_passed_attempts": sum(
            bool(cast(dict[str, object], item["compiler_score"])["passed"])
            for item in outcomes
            if item["compiler_score"] is not None
        ),
        "outcomes": outcomes,
        "passed": passed,
        "world_model_100_event_authorized_by_this_receipt": passed and not repair_gate,
        "production_changes": False,
        "created_at": datetime.now(UTC).isoformat(),
    }
    _write_json(args.output, receipt)
    _write_jsonl(args.output.with_suffix(".model-calls.jsonl"), recorder.records)
    return 0 if passed else 1


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True, default=str) + "\n")


def _write_jsonl(path: Path, values: Sequence[object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        for value in values:
            stream.write(json.dumps(value, sort_keys=True, default=str) + "\n")


def _load_json(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(path.read_text()))


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    provider_free = subparsers.add_parser("provider-free")
    provider_free.add_argument("--output", type=Path, required=True)
    for command in ("live-repair", "live"):
        live = subparsers.add_parser(command)
        live.add_argument("--preflight", type=Path, required=True)
        live.add_argument("--output", type=Path, required=True)
        live.add_argument("--model", default="gpt-5.6-sol")
        live.add_argument("--reasoning-effort", default="medium")
        live.add_argument("--timeout-seconds", type=float, default=180.0)
    args = parser.parse_args()
    if args.command == "provider-free":
        receipt, prompts = build_provider_free_receipt()
        _write_json(args.output, receipt)
        _write_jsonl(args.output.with_suffix(".prompts.jsonl"), prompts)
        return 0 if receipt["passed"] else 1
    return _run_live(args)


if __name__ == "__main__":
    raise SystemExit(main())
