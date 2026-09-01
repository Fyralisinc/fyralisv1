#!/usr/bin/env python3
"""Run the frozen signal-semantics/plurality reconciliation gate."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fyralis.evaluation.consequential_reconciliation import (
    SCORER_VERSION as CONSEQUENTIAL_SCORER_VERSION,
)
from fyralis.evaluation.consequential_reconciliation import (
    SCORER_VERSION_V2 as CONSEQUENTIAL_SCORER_VERSION_V2,
)
from fyralis.evaluation.consequential_reconciliation import (
    ConsequentialReconciliationBenchmark,
    consequential_request,
    contract_perfect_consequential_output,
    score_consequential_output,
    score_consequential_output_v2,
)
from fyralis.evaluation.signal_semantics_plurality import (
    PLURALITY_SCORER_V2,
    PLURALITY_SCORER_V3,
    PLURALITY_SCORER_V4,
    SignalSemanticsPluralityBenchmark,
    contract_perfect_plurality_output,
    plurality_request,
    score_plurality_output_v2,
    score_plurality_output_v3,
    score_plurality_output_v4,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "benchmarks" / "signal_semantics_plurality_v1"
RENDERED_PROMPT_LIMIT = 45_000


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--provider-free", action="store_true")
    lane.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK)
    parser.add_argument("--artifact-root", type=Path)
    parser.add_argument("--cases", nargs="+")
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--call-limit", type=int, default=0)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    parser.add_argument(
        "--retain-invalid-response",
        action="store_true",
        help="retain an exact invalid response only in this synthetic evaluation artifact",
    )
    args = parser.parse_args(argv)
    if args.repetitions <= 0:
        parser.error("--repetitions must be positive")

    manifest = json.loads((args.benchmark / "manifest.json").read_text(encoding="utf-8"))
    benchmark: Any
    score_output: Any
    request_for: Any
    contract_perfect_output: Any
    if manifest.get("benchmark_version") in {
        "signal-semantics-plurality-v4",
        "signal-semantics-plurality-v5",
    }:
        benchmark = ConsequentialReconciliationBenchmark.load(args.benchmark)
        score_output = (
            score_consequential_output_v2
            if manifest.get("benchmark_version") == "signal-semantics-plurality-v5"
            else score_consequential_output
        )
        request_for = consequential_request
        contract_perfect_output = contract_perfect_consequential_output
        scorer_version = (
            CONSEQUENTIAL_SCORER_VERSION_V2
            if manifest.get("benchmark_version") == "signal-semantics-plurality-v5"
            else CONSEQUENTIAL_SCORER_VERSION
        )
    else:
        benchmark = SignalSemanticsPluralityBenchmark.load(args.benchmark)
        if benchmark.version == "source-authority-aggregation-v1":
            score_output = score_plurality_output_v4
        elif benchmark.version == "signal-semantics-plurality-v3":
            score_output = score_plurality_output_v3
        else:
            score_output = score_plurality_output_v2
        request_for = plurality_request
        contract_perfect_output = contract_perfect_plurality_output
        if benchmark.version == "source-authority-aggregation-v1":
            scorer_version = PLURALITY_SCORER_V4
        elif benchmark.version == "signal-semantics-plurality-v3":
            scorer_version = PLURALITY_SCORER_V3
        else:
            scorer_version = PLURALITY_SCORER_V2
    case_by_id = {case.case_id: case for case in benchmark.cases}
    if args.cases is None:
        selected_cases = benchmark.cases
    else:
        if len(args.cases) != len(set(args.cases)):
            parser.error("--cases must be unique")
        unknown = tuple(case_id for case_id in args.cases if case_id not in case_by_id)
        if unknown:
            parser.error(f"unknown benchmark cases: {','.join(unknown)}")
        selected_cases = tuple(case_by_id[case_id] for case_id in args.cases)
    planned_calls = len(selected_cases) * args.repetitions
    live = bool(args.authorize_live)
    if live and args.call_limit < planned_calls:
        parser.error("--call-limit must cover every planned live call")
    if live and _git_output("status", "--short"):
        parser.error("live plurality qualification requires committed clean bytes")

    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
    )
    git_status = _git_output("status", "--short") if live else "not_checked_provider_free"
    calls: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []
    for repetition in range(1, args.repetitions + 1):
        for case in selected_cases:
            request = request_for(case)
            prompt = provider.render_belief_reconciliation_prompt(request)
            schema = provider.render_belief_reconciliation_schema(request)
            schema_bytes = json.dumps(
                schema,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            ).encode()
            if len(prompt) > RENDERED_PROMPT_LIMIT:
                raise RuntimeError(f"rendered plurality prompt too large: {len(prompt)}")
            call: dict[str, Any] = {
                "ordinal": len(calls) + 1,
                "repetition": repetition,
                "case_id": case.case_id,
                "started_at": datetime.now(UTC).isoformat(),
                "rendered_prompt_characters": len(prompt),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "rendered_schema_sha256": hashlib.sha256(schema_bytes).hexdigest(),
            }
            try:
                output = (
                    provider.reconcile_beliefs(request) if live else contract_perfect_output(case)
                )
                score = score_output(case, output)
            except Exception as error:
                diagnostic_response = getattr(error, "diagnostic_response_bytes", None)
                call.update(
                    {
                        "succeeded": False,
                        "error_type": type(error).__name__,
                        "error_message": str(error),
                        "failure_category": getattr(error, "failure_category", None),
                    }
                )
                if args.retain_invalid_response and isinstance(diagnostic_response, bytes):
                    call.update(
                        {
                            "invalid_response_bytes": len(diagnostic_response),
                            "invalid_response_sha256": hashlib.sha256(
                                diagnostic_response
                            ).hexdigest(),
                            "invalid_response_base64": base64.b64encode(diagnostic_response).decode(
                                "ascii"
                            ),
                        }
                    )
                results.append(
                    {
                        "repetition": repetition,
                        "case_id": case.case_id,
                        "passed": False,
                        "errors": [f"terminal_{type(error).__name__}"],
                        "response": None,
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
                        "case_id": case.case_id,
                        "passed": score.passed,
                        "errors": list(score.errors),
                        "response": output.model_dump(mode="json"),
                    }
                )
            calls.append(call)

    summary_by_case: dict[str, dict[str, object]] = {}
    for case in selected_cases:
        selected = tuple(item for item in results if item["case_id"] == case.case_id)
        failures = Counter(error for item in selected for error in item["errors"])
        summary_by_case[case.case_id] = {
            "attempts": len(selected),
            "passed": sum(bool(item["passed"]) for item in selected),
            "failure_counts": dict(sorted(failures.items())),
        }
    passed = len(results) == planned_calls and all(bool(item["passed"]) for item in results)
    payload = {
        "kind": benchmark.version,
        "created_at": datetime.now(UTC).isoformat(),
        "lane": "live" if live else "provider_free",
        "commit": _git_output("rev-parse", "HEAD"),
        "git_status": git_status,
        "benchmark_version": benchmark.version,
        "benchmark_manifest_sha256": _digest(args.benchmark / "manifest.json"),
        "scorer_version": scorer_version,
        "cases": [case.case_id for case in selected_cases],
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
    artifact_root = (
        args.artifact_root
        if args.artifact_root is not None
        else ROOT / "artifacts" / "evaluation" / benchmark.version
    )
    destination = artifact_root / "runs" / run_id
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
