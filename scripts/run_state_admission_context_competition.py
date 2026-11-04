#!/usr/bin/env python3
"""Diagnose whether mixed batch context destabilizes consequential State admission."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, cast

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import BeliefReconciliationOutput, BeliefReconciliationRequest
from fyralis_evaluation.companyyear_bundle import write_atomic_json
from fyralis_evaluation.state_admission_context_competition import (
    NEWSROOM_EVIDENCE_ID,
    PROPOSAL_EVIDENCE_ID,
    StateAdmissionFixture,
    contract_perfect_output,
    merge_outputs,
    score_state_admission,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = ROOT / "benchmarks" / "state_admission_context_competition_v1"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / "state-admission-context-competition-v1"


class _Reconciler(Protocol):
    def reconcile_beliefs(
        self, request: BeliefReconciliationRequest
    ) -> BeliefReconciliationOutput: ...

    def render_belief_reconciliation_prompt(self, request: BeliefReconciliationRequest) -> str: ...


class _ReferenceReconciler:
    def reconcile_beliefs(self, request: BeliefReconciliationRequest) -> BeliefReconciliationOutput:
        return contract_perfect_output(request)

    def render_belief_reconciliation_prompt(self, request: BeliefReconciliationRequest) -> str:
        return request.model_dump_json()


class _CallRecorder:
    def __init__(self, delegate: _Reconciler, *, live: bool, limit: int) -> None:
        self.delegate = delegate
        self.live = live
        self.limit = limit
        self.records: list[dict[str, Any]] = []

    def call(
        self,
        request: BeliefReconciliationRequest,
        *,
        condition: str,
        repetition: int,
        partition: int | None = None,
    ) -> BeliefReconciliationOutput:
        physical_calls = sum(1 for item in self.records if item["physical_model_call"])
        if self.live and physical_calls >= self.limit:
            raise RuntimeError("state-admission assay physical-call cap exhausted")
        prompt = self.delegate.render_belief_reconciliation_prompt(request)
        started = time.perf_counter()
        record: dict[str, Any] = {
            "ordinal": len(self.records) + 1,
            "condition": condition,
            "repetition": repetition,
            "partition": partition,
            "physical_model_call": self.live,
            "request_digest": hashlib.sha256(request.model_dump_json().encode()).hexdigest(),
            "prompt_digest": hashlib.sha256(prompt.encode()).hexdigest(),
            "prompt_characters": len(prompt),
            "evidence_count": len(request.evidence),
            "source_count": len(request.sources),
            "source_coverage_complete": (
                {item.handle for item in request.sources}
                == {item.source_handle for item in request.evidence}
            ),
        }
        try:
            output = self.delegate.reconcile_beliefs(request)
        except Exception as error:
            record.update(
                {
                    "succeeded": False,
                    "latency_milliseconds": round((time.perf_counter() - started) * 1_000),
                    "error_type": type(error).__name__,
                    "failure_category": getattr(error, "failure_category", None),
                    "error": str(error),
                }
            )
            diagnostic = getattr(error, "diagnostic_response_bytes", None)
            if isinstance(diagnostic, bytes):
                record["diagnostic_response_sha256"] = hashlib.sha256(diagnostic).hexdigest()
                record["diagnostic_response"] = diagnostic.decode("utf-8", errors="replace")
            self.records.append(record)
            raise
        record.update(
            {
                "succeeded": True,
                "latency_milliseconds": round((time.perf_counter() - started) * 1_000),
                "output": output.model_dump(mode="json"),
            }
        )
        self.records.append(record)
        return output


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--primary-repetitions", type=int, default=5)
    parser.add_argument("--followup-repetitions", type=int, default=2)
    parser.add_argument(
        "--conditions",
        nargs="+",
        choices=(
            "proposal_alone",
            "newsroom_alone",
            "proposal_and_newsroom",
            "full_original_order",
        ),
        help="Run only the named primary conditions; defaults to all four.",
    )
    parser.add_argument(
        "--no-conditional-followup",
        action="store_true",
        help="Do not add reverse-order or Object-connected calls after a mixed-only failure.",
    )
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    args = parser.parse_args(argv)
    if args.primary_repetitions <= 0 or args.followup_repetitions <= 0:
        parser.error("repetition counts must be positive")

    live = bool(args.authorize_live)
    git_revision, git_dirty = _git_state()
    if live and git_dirty:
        raise RuntimeError("live state-admission assay requires committed clean bytes")
    fixture = StateAdmissionFixture.load(FIXTURE_ROOT)
    partitions = fixture.connected_partitions()
    if args.conditions is not None and len(args.conditions) != len(set(args.conditions)):
        parser.error("--conditions must be unique")
    delegate: _Reconciler = (
        cast(
            _Reconciler,
            CodexCliProvider(
                CodexCliConfig(
                    model=args.model,
                    reasoning_effort=args.reasoning_effort,
                    timeout_seconds=args.timeout_seconds,
                )
            ),
        )
        if live
        else _ReferenceReconciler()
    )
    all_conditions = (
        ("proposal_alone", (PROPOSAL_EVIDENCE_ID,), False),
        ("newsroom_alone", (NEWSROOM_EVIDENCE_ID,), False),
        ("proposal_and_newsroom", (PROPOSAL_EVIDENCE_ID, NEWSROOM_EVIDENCE_ID), False),
        ("full_original_order", fixture.evidence_ids, False),
    )
    selected_names = (
        {item[0] for item in all_conditions} if args.conditions is None else set(args.conditions)
    )
    conditions = tuple(item for item in all_conditions if item[0] in selected_names)
    followup_call_cap = (
        0 if args.no_conditional_followup else args.followup_repetitions * (1 + len(partitions))
    )
    physical_call_cap = len(conditions) * args.primary_repetitions + followup_call_cap
    recorder = _CallRecorder(delegate, live=live, limit=physical_call_cap)
    run_id = (
        ("live" if live else "provider-free") + "-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run_dir = ARTIFACT_ROOT / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    results: list[dict[str, Any]] = []
    execution_errors = 0
    for condition, evidence_ids, reverse in conditions:
        for repetition in range(1, args.primary_repetitions + 1):
            result, failed = _run_condition(
                recorder,
                fixture.request(evidence_ids, reverse=reverse),
                condition=condition,
                repetition=repetition,
            )
            results.append(result)
            execution_errors += int(failed)

    isolated_pass = all(
        item["passed"]
        for item in results
        if item["condition"] in {"proposal_alone", "newsroom_alone"}
    )
    mixed_failure = any(
        not item["passed"]
        for item in results
        if item["condition"] in {"proposal_and_newsroom", "full_original_order"}
    )
    followup_ran = (
        not args.no_conditional_followup
        and isolated_pass
        and mixed_failure
        and execution_errors == 0
    )
    if followup_ran:
        for repetition in range(1, args.followup_repetitions + 1):
            result, failed = _run_condition(
                recorder,
                fixture.request(fixture.evidence_ids, reverse=True),
                condition="full_reverse_order",
                repetition=repetition,
            )
            results.append(result)
            execution_errors += int(failed)
            result, failed = _run_partitioned_condition(
                recorder,
                fixture,
                partitions,
                repetition=repetition,
            )
            results.append(result)
            execution_errors += int(failed)

    conclusion = _conclusion(results, isolated_pass=isolated_pass, mixed_failure=mixed_failure)
    receipt = {
        "schema_version": 1,
        "kind": "state-admission-context-competition-v1",
        "completed": execution_errors == 0,
        "provider_free": not live,
        "fixture_digest": fixture.digest,
        "git_revision": git_revision,
        "git_dirty": git_dirty,
        "model": args.model if live else "contract-perfect-reference",
        "reasoning_effort": args.reasoning_effort if live else None,
        "primary_repetitions": args.primary_repetitions,
        "followup_repetitions": args.followup_repetitions,
        "conditions": [item[0] for item in conditions],
        "conditional_followup_allowed": not args.no_conditional_followup,
        "followup_ran": followup_ran,
        "physical_call_cap": physical_call_cap if live else 0,
        "physical_model_calls": sum(1 for item in recorder.records if item["physical_model_call"]),
        "conclusion": conclusion,
        "condition_summary": _condition_summary(results),
        "results": results,
        "calls": recorder.records,
        "created_at": datetime.now(UTC),
    }
    receipt_path = run_dir / "receipt.json"
    write_atomic_json(receipt_path, receipt)
    print(
        json.dumps(
            {
                "completed": receipt["completed"],
                "conclusion": conclusion,
                "condition_summary": receipt["condition_summary"],
                "physical_model_calls": receipt["physical_model_calls"],
                "receipt": str(receipt_path),
            }
        )
    )
    return 0 if execution_errors == 0 else 1


def _run_condition(
    recorder: _CallRecorder,
    request: BeliefReconciliationRequest,
    *,
    condition: str,
    repetition: int,
) -> tuple[dict[str, Any], bool]:
    try:
        output = recorder.call(request, condition=condition, repetition=repetition)
    except Exception as error:
        return (
            {
                "condition": condition,
                "repetition": repetition,
                "passed": False,
                "errors": [f"execution:{type(error).__name__}"],
            },
            True,
        )
    score = score_state_admission(request, output)
    return (
        {
            "condition": condition,
            "repetition": repetition,
            "passed": score.passed,
            "errors": list(score.errors),
        },
        False,
    )


def _run_partitioned_condition(
    recorder: _CallRecorder,
    fixture: StateAdmissionFixture,
    partitions: tuple[tuple[str, ...], ...],
    *,
    repetition: int,
) -> tuple[dict[str, Any], bool]:
    outputs: list[BeliefReconciliationOutput] = []
    try:
        for ordinal, evidence_ids in enumerate(partitions, start=1):
            request = fixture.request(evidence_ids)
            outputs.append(
                recorder.call(
                    request,
                    condition="object_connected_partitions",
                    repetition=repetition,
                    partition=ordinal,
                )
            )
        full_request = fixture.request(fixture.evidence_ids)
        score = score_state_admission(full_request, merge_outputs(tuple(outputs)))
    except Exception as error:
        return (
            {
                "condition": "object_connected_partitions",
                "repetition": repetition,
                "passed": False,
                "errors": [f"execution:{type(error).__name__}"],
            },
            True,
        )
    return (
        {
            "condition": "object_connected_partitions",
            "repetition": repetition,
            "passed": score.passed,
            "errors": list(score.errors),
            "partition_count": len(partitions),
            "partition_sizes": [len(item) for item in partitions],
        },
        False,
    )


def _condition_summary(results: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    for item in results:
        condition = cast(str, item["condition"])
        counts = summary.setdefault(condition, {"passed": 0, "total": 0})
        counts["total"] += 1
        counts["passed"] += int(bool(item["passed"]))
    return summary


def _conclusion(results: list[dict[str, Any]], *, isolated_pass: bool, mixed_failure: bool) -> str:
    if not isolated_pass:
        return "semantic_rule_failure"
    if not mixed_failure:
        return "failure_not_reproduced"
    partitioned = [item for item in results if item["condition"] == "object_connected_partitions"]
    if partitioned and all(item["passed"] for item in partitioned):
        return "context_competition_supported"
    return "mixed_context_failure_not_repaired_by_partitioning"


def _git_state() -> tuple[str, bool]:
    revision = subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    dirty = bool(
        subprocess.run(
            ("git", "status", "--porcelain"),
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    return revision, dirty


if __name__ == "__main__":
    raise SystemExit(main())
