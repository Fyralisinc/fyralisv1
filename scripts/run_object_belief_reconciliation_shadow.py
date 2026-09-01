#!/usr/bin/env python3
"""Run the frozen E001-E020 Object-belief reconciliation shadow gate."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fyralis.evaluation.object_belief_reconciliation import (
    OBJECT_BELIEF_RECONCILIATION_SCORER_VERSION,
    ContractPerfectReconciliationModel,
    ObjectBeliefReconciliationBenchmark,
    ShadowRunReport,
    ShadowSemanticQualification,
    adjudicate_v3_shadow,
    adjudicate_v5_shadow,
    adjudicate_v6_shadow,
    load_v3_accepted_diagnostics,
    load_v4_accepted_diagnostics,
    load_v5_policy,
    load_v6_policy,
    run_bounded_recovery_shadow,
    run_closed_loop_shadow,
    run_expanded_recall_shadow,
    run_isolated_gold_context_shadow,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    BeliefReconciliationModel,
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
)

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "benchmarks" / "object_belief_reconciliation_v2"
BENCHMARK_V3 = ROOT / "benchmarks" / "object_belief_reconciliation_v3"
BENCHMARK_V4 = ROOT / "benchmarks" / "object_belief_reconciliation_v4"
BENCHMARK_V5 = ROOT / "benchmarks" / "object_belief_reconciliation_v5"
BENCHMARK_V6 = ROOT / "benchmarks" / "object_belief_reconciliation_v6"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / "object-belief-reconciliation-v2"
RENDERED_PROMPT_LIMIT = 100_000


class _RecordingReconciliationModel:
    def __init__(
        self,
        delegate: CodexCliProvider,
        *,
        call_limit: int,
    ) -> None:
        self._delegate = delegate
        self._call_limit = call_limit
        self.records: list[dict[str, Any]] = []

    def reconcile_beliefs(self, request: BeliefReconciliationRequest) -> BeliefReconciliationOutput:
        if len(self.records) >= self._call_limit:
            raise RuntimeError("reconciliation physical-call limit exhausted")
        prompt = self._delegate.render_belief_reconciliation_prompt(request)
        if len(prompt) > RENDERED_PROMPT_LIMIT:
            raise RuntimeError(f"rendered reconciliation prompt too large: {len(prompt)}")
        started = datetime.now(UTC)
        try:
            output = self._delegate.reconcile_beliefs(request)
        except Exception as error:
            self.records.append(
                {
                    "ordinal": len(self.records) + 1,
                    "started_at": started.isoformat(),
                    "rendered_prompt_characters": len(prompt),
                    "succeeded": False,
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                    "failure_category": getattr(error, "failure_category", None),
                }
            )
            raise
        self.records.append(
            {
                "ordinal": len(self.records) + 1,
                "started_at": started.isoformat(),
                "rendered_prompt_characters": len(prompt),
                "response_characters": len(output.model_dump_json()),
                "succeeded": True,
            }
        )
        return output


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--provider-free", action="store_true")
    lane.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK)
    parser.add_argument("--artifact-root", type=Path, default=ARTIFACT_ROOT)
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument(
        "--arm",
        choices=(
            "bounded_recovery",
            "closed_loop",
            "expanded_recall",
            "isolated_gold_context",
        ),
        default="closed_loop",
    )
    parser.add_argument(
        "--qualification-policy",
        choices=("exact", "v3", "v4", "v5", "v6"),
        default="exact",
    )
    parser.add_argument("--v3-policy", type=Path, default=BENCHMARK_V3)
    parser.add_argument("--v4-policy", type=Path, default=BENCHMARK_V4)
    parser.add_argument("--v5-policy", type=Path, default=BENCHMARK_V5)
    parser.add_argument("--v6-policy", type=Path, default=BENCHMARK_V6)
    parser.add_argument("--call-limit", type=int, default=80)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    args = parser.parse_args(argv)
    if args.repetitions <= 0:
        parser.error("--repetitions must be positive")
    if args.call_limit < 0:
        parser.error("--call-limit must be nonnegative")

    benchmark = ObjectBeliefReconciliationBenchmark.load(args.benchmark)
    if args.qualification_policy == "v3":
        load_v3_accepted_diagnostics(args.v3_policy, args.benchmark)
    elif args.qualification_policy == "v4":
        load_v4_accepted_diagnostics(args.v4_policy, args.benchmark, args.v3_policy)
    elif args.qualification_policy == "v5":
        load_v5_policy(args.v5_policy, args.benchmark, args.v4_policy)
    elif args.qualification_policy == "v6":
        load_v6_policy(args.v6_policy, args.benchmark, args.v4_policy, args.v5_policy)
    live = bool(args.authorize_live)
    recorder: _RecordingReconciliationModel | None = None
    if live:
        recorder = _RecordingReconciliationModel(
            CodexCliProvider(
                CodexCliConfig(
                    model=args.model,
                    reasoning_effort=args.reasoning_effort,
                    timeout_seconds=args.timeout_seconds,
                )
            ),
            call_limit=args.call_limit,
        )
        model: BeliefReconciliationModel = recorder
    else:
        model = ContractPerfectReconciliationModel(benchmark)

    reports: list[ShadowRunReport] = []
    qualifications: list[ShadowSemanticQualification] = []
    adjudicator = {
        "v5": adjudicate_v5_shadow,
        "v6": adjudicate_v6_shadow,
    }.get(args.qualification_policy, adjudicate_v3_shadow)
    runner = {
        "bounded_recovery": run_bounded_recovery_shadow,
        "closed_loop": run_closed_loop_shadow,
        "expanded_recall": run_expanded_recall_shadow,
        "isolated_gold_context": run_isolated_gold_context_shadow,
    }[args.arm]
    for _ in range(args.repetitions):
        reports.append(runner(benchmark, model))
        qualifications.append(adjudicator(reports[-1]))
        passed = (
            reports[-1].passed
            if args.qualification_policy == "exact"
            else qualifications[-1].passed
        )
        if not passed:
            break

    payload = {
        "kind": "object-belief-reconciliation-shadow-v1",
        "created_at": datetime.now(UTC).isoformat(),
        "lane": "live" if live else "provider_free",
        "arm": args.arm,
        "qualification_policy": args.qualification_policy,
        "commit": _git_output("rev-parse", "HEAD"),
        "git_status": _git_output("status", "--short"),
        "benchmark_version": benchmark.benchmark_version,
        "scorer_version": OBJECT_BELIEF_RECONCILIATION_SCORER_VERSION,
        "benchmark_manifest_sha256": _digest(args.benchmark / "manifest.json"),
        "qualification_manifest_sha256": (
            _digest(
                (
                    args.v3_policy
                    if args.qualification_policy == "v3"
                    else (
                        args.v4_policy
                        if args.qualification_policy == "v4"
                        else (
                            args.v5_policy if args.qualification_policy == "v5" else args.v6_policy
                        )
                    )
                )
                / "manifest.json"
            )
            if args.qualification_policy in {"v3", "v4", "v5", "v6"}
            else None
        ),
        "model": args.model if live else "contract-perfect-provider-free",
        "reasoning_effort": args.reasoning_effort if live else None,
        "call_limit": args.call_limit if live else 0,
        "calls": [] if recorder is None else recorder.records,
        "reports": [item.model_dump(mode="json") for item in reports],
        "qualifications": [item.model_dump(mode="json") for item in qualifications],
        "passed": len(reports) == args.repetitions
        and all(
            report.passed if args.qualification_policy == "exact" else qualification.passed
            for report, qualification in zip(reports, qualifications, strict=True)
        ),
    }
    call_count = 0 if recorder is None else len(recorder.records)
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    destination = args.artifact_root / "runs" / run_id
    destination.mkdir(parents=True, exist_ok=False)
    receipt = destination / "receipt.json"
    receipt.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    summary = {
        "passed": payload["passed"],
        "lane": payload["lane"],
        "completed_repetitions": len(reports),
        "calls": call_count,
        "receipt": str(receipt),
    }
    print(json.dumps(summary, sort_keys=True))
    return 0 if payload["passed"] else 1


def _git_output(*arguments: str) -> str:
    completed = subprocess.run(
        ("git", *arguments),
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
