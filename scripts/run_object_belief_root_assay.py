#!/usr/bin/env python3
"""Repeat root reconciliation decisions with exact known-good preceding State."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    BeliefReconciliationModel,
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
)
from fyralis_evaluation.object_belief_reconciliation import (
    OBJECT_BELIEF_RECONCILIATION_SCORER_VERSION,
    ObjectBeliefReconciliationBenchmark,
    hydrate_historical_reconciliation_topics,
    run_closed_loop_shadow,
    score_isolated_reconciliation_response,
)

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "benchmarks" / "object_belief_reconciliation_v2"
BASELINE_RECEIPT = (
    ROOT
    / "artifacts"
    / "evaluation"
    / "object-belief-reconciliation-v2"
    / "runs"
    / "20260825T160615774984Z"
    / "receipt.json"
)
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / "object-belief-root-assay-v1"
DEFAULT_CASES = ("E007", "E012", "E014", "E018")
RENDERED_PROMPT_LIMIT = 100_000


class _ReplayCapture:
    def __init__(self, outputs: tuple[BeliefReconciliationOutput, ...]) -> None:
        self._outputs = outputs
        self.requests: list[BeliefReconciliationRequest] = []

    def reconcile_beliefs(self, request: BeliefReconciliationRequest) -> BeliefReconciliationOutput:
        ordinal = len(self.requests)
        if ordinal >= len(self._outputs):
            raise RuntimeError("baseline receipt contains too few responses")
        self.requests.append(request)
        return hydrate_historical_reconciliation_topics(request, self._outputs[ordinal])


class _RecordedResponseModel:
    def __init__(self, outputs: dict[str, BeliefReconciliationOutput]) -> None:
        self._outputs = outputs

    def reconcile_beliefs(self, request: BeliefReconciliationRequest) -> BeliefReconciliationOutput:
        output = self._outputs[request.trigger_evidence_handles[0].token.upper()]
        return hydrate_historical_reconciliation_topics(request, output)


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--provider-free", action="store_true")
    lane.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK)
    parser.add_argument("--baseline-receipt", type=Path, default=BASELINE_RECEIPT)
    parser.add_argument("--artifact-root", type=Path, default=ARTIFACT_ROOT)
    parser.add_argument("--cases", nargs="+", default=DEFAULT_CASES)
    parser.add_argument("--repetitions", type=int, default=10)
    parser.add_argument("--call-limit", type=int, default=40)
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
    if len(args.cases) != len(set(args.cases)):
        parser.error("--cases must be unique")
    planned_calls = args.repetitions * len(args.cases)
    if args.authorize_live and args.call_limit < planned_calls:
        parser.error("--call-limit must cover every planned live call")

    benchmark = ObjectBeliefReconciliationBenchmark.load(args.benchmark)
    case_ids = {item.evidence_id for item in benchmark.cases}
    unknown = tuple(item for item in args.cases if item not in case_ids)
    if unknown:
        parser.error(f"unknown benchmark cases: {','.join(unknown)}")
    requests, baseline_outputs = _reconstruct_known_good_requests(benchmark, args.baseline_receipt)
    request_by_id = {
        request.trigger_evidence_handles[0].token.upper(): request for request in requests
    }

    live = bool(args.authorize_live)
    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
    )
    baseline_by_id = {
        request.trigger_evidence_handles[0].token.upper(): output
        for request, output in zip(requests, baseline_outputs, strict=True)
    }
    model: BeliefReconciliationModel = provider if live else _RecordedResponseModel(baseline_by_id)
    calls: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []
    for repetition in range(1, args.repetitions + 1):
        for evidence_id in args.cases:
            request = request_by_id[evidence_id]
            prompt = provider.render_belief_reconciliation_prompt(request)
            if len(prompt) > RENDERED_PROMPT_LIMIT:
                raise RuntimeError(f"rendered reconciliation prompt too large: {len(prompt)}")
            started = datetime.now(UTC)
            call = {
                "ordinal": len(calls) + 1,
                "repetition": repetition,
                "evidence_id": evidence_id,
                "started_at": started.isoformat(),
                "rendered_prompt_characters": len(prompt),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            }
            try:
                output = model.reconcile_beliefs(request)
                observation = score_isolated_reconciliation_response(
                    benchmark,
                    evidence_id,
                    request,
                    output,
                )
            except Exception as error:
                call.update(
                    {
                        "succeeded": False,
                        "error_type": type(error).__name__,
                        "error_message": str(error),
                        "failure_category": getattr(error, "failure_category", None),
                    }
                )
                results.append(
                    {
                        "repetition": repetition,
                        "evidence_id": evidence_id,
                        "passed": False,
                        "failures": [f"terminal_{type(error).__name__}"],
                        "observation": None,
                    }
                )
            else:
                call.update(
                    {
                        "succeeded": True,
                        "response_characters": len(output.model_dump_json()),
                    }
                )
                results.append(
                    {
                        "repetition": repetition,
                        "evidence_id": evidence_id,
                        "passed": observation.passed,
                        "failures": list(observation.failures),
                        "observation": observation.model_dump(mode="json"),
                    }
                )
            calls.append(call)

    summary_by_case = {}
    for evidence_id in args.cases:
        case_results = [item for item in results if item["evidence_id"] == evidence_id]
        failure_counts = Counter(failure for item in case_results for failure in item["failures"])
        summary_by_case[evidence_id] = {
            "attempts": len(case_results),
            "passed": sum(bool(item["passed"]) for item in case_results),
            "failure_counts": dict(sorted(failure_counts.items())),
        }
    passed = len(results) == planned_calls and all(bool(item["passed"]) for item in results)
    payload = {
        "kind": "object-belief-root-assay-v1",
        "created_at": datetime.now(UTC).isoformat(),
        "lane": "live" if live else "provider_free",
        "commit": _git_output("rev-parse", "HEAD"),
        "git_status": _git_output("status", "--short"),
        "benchmark_version": benchmark.benchmark_version,
        "scorer_version": OBJECT_BELIEF_RECONCILIATION_SCORER_VERSION,
        "benchmark_manifest_sha256": _digest(args.benchmark / "manifest.json"),
        "baseline_receipt": str(args.baseline_receipt),
        "baseline_receipt_sha256": _digest(args.baseline_receipt),
        "cases": list(args.cases),
        "repetitions": args.repetitions,
        "planned_calls": planned_calls,
        "call_limit": args.call_limit if live else 0,
        "model": args.model if live else "contract-perfect-provider-free",
        "reasoning_effort": args.reasoning_effort if live else None,
        "calls": calls,
        "results": results,
        "summary_by_case": summary_by_case,
        "passed": passed,
    }
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    destination = args.artifact_root / "runs" / run_id
    destination.mkdir(parents=True, exist_ok=False)
    receipt = destination / "receipt.json"
    receipt.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "passed": passed,
                "lane": payload["lane"],
                "calls": len(calls),
                "summary_by_case": summary_by_case,
                "receipt": str(receipt),
            },
            sort_keys=True,
        )
    )
    return 0 if passed else 1


def _reconstruct_known_good_requests(
    benchmark: ObjectBeliefReconciliationBenchmark,
    receipt_path: Path,
) -> tuple[tuple[BeliefReconciliationRequest, ...], tuple[BeliefReconciliationOutput, ...]]:
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    reports = receipt.get("reports")
    if not isinstance(reports, list) or not reports:
        raise ValueError("baseline receipt has no reports")
    report = reports[0]
    if not isinstance(report, dict) or not report.get("passed"):
        raise ValueError("baseline receipt first report is not a known-good run")
    observations = report.get("observations")
    if not isinstance(observations, list) or len(observations) != len(benchmark.cases):
        raise ValueError("baseline receipt does not contain the complete benchmark")
    outputs = tuple(
        BeliefReconciliationOutput.model_validate_json(json.dumps(item["response"]))
        for item in observations
    )
    replay = _ReplayCapture(outputs)
    replay_report = run_closed_loop_shadow(benchmark, replay)
    if not replay_report.passed or len(replay.requests) != len(benchmark.cases):
        raise ValueError("baseline responses no longer replay as a known-good run")
    return tuple(replay.requests), outputs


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
