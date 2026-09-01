#!/usr/bin/env python3
"""Qualify E014 recovery from the preserved wrong-owner E012 State."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict

from fyralis.evaluation.object_belief_reconciliation import (
    ObjectBeliefReconciliationBenchmark,
    hydrate_historical_reconciliation_topics,
    run_bounded_recovery_shadow,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    compile_reconciliation,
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
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / "object-belief-external-recovery-v1"


class ExpectedHandles(TypedDict):
    orion_object: str
    execution_belief: str
    close_beliefs: list[str]
    external_object: str


class _ReplayCapture:
    def __init__(self, outputs: tuple[BeliefReconciliationOutput, ...]) -> None:
        self._outputs = outputs
        self.requests: list[BeliefReconciliationRequest] = []

    def reconcile_beliefs(self, request: BeliefReconciliationRequest) -> BeliefReconciliationOutput:
        ordinal = len(self.requests)
        self.requests.append(request)
        return hydrate_historical_reconciliation_topics(request, self._outputs[ordinal])


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--provider-free", action="store_true")
    lane.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--repetitions", type=int, default=10)
    parser.add_argument("--call-limit", type=int, default=10)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    parser.add_argument("--artifact-root", type=Path, default=ARTIFACT_ROOT)
    args = parser.parse_args(argv)
    if args.repetitions <= 0:
        parser.error("--repetitions must be positive")
    if args.authorize_live and args.call_limit < args.repetitions:
        parser.error("--call-limit must cover every planned live call")

    benchmark = ObjectBeliefReconciliationBenchmark.load(BENCHMARK)
    request = _recovery_request(benchmark)
    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
    )
    prompt = provider.render_belief_reconciliation_prompt(request)
    expected = _expected_handles(request)
    results: list[dict[str, Any]] = []
    calls: list[dict[str, Any]] = []
    for repetition in range(1, args.repetitions + 1):
        started = datetime.now(UTC)
        try:
            output = (
                provider.reconcile_beliefs(request)
                if args.authorize_live
                else _provider_free_output(request, expected)
            )
            failures = _recovery_failures(request, output, expected)
        except Exception as error:
            calls.append(
                {
                    "repetition": repetition,
                    "started_at": started.isoformat(),
                    "succeeded": False,
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                    "failure_category": getattr(error, "failure_category", None),
                }
            )
            results.append(
                {
                    "repetition": repetition,
                    "passed": False,
                    "failures": [f"terminal_{type(error).__name__}"],
                    "response": None,
                }
            )
            continue
        calls.append(
            {
                "repetition": repetition,
                "started_at": started.isoformat(),
                "succeeded": True,
                "response_characters": len(output.model_dump_json()),
            }
        )
        results.append(
            {
                "repetition": repetition,
                "passed": not failures,
                "failures": failures,
                "response": output.model_dump(mode="json"),
            }
        )

    failure_counts = Counter(failure for item in results for failure in item["failures"])
    passed = len(results) == args.repetitions and all(bool(item["passed"]) for item in results)
    payload = {
        "kind": "object-belief-external-recovery-v1",
        "created_at": datetime.now(UTC).isoformat(),
        "lane": "live" if args.authorize_live else "provider_free",
        "commit": _git_output("rev-parse", "HEAD"),
        "git_status": _git_output("status", "--short"),
        "model": args.model if args.authorize_live else "contract-perfect-provider-free",
        "reasoning_effort": args.reasoning_effort if args.authorize_live else None,
        "baseline_receipt": str(BASELINE_RECEIPT),
        "baseline_receipt_sha256": _digest(BASELINE_RECEIPT),
        "rendered_prompt_characters": len(prompt),
        "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "expected_handles": expected,
        "calls": calls,
        "results": results,
        "summary": {
            "attempts": len(results),
            "passed": sum(bool(item["passed"]) for item in results),
            "failure_counts": dict(sorted(failure_counts.items())),
        },
        "passed": passed,
    }
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    destination = args.artifact_root / "runs" / run_id
    destination.mkdir(parents=True, exist_ok=False)
    receipt = destination / "receipt.json"
    receipt.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"passed": passed, "summary": payload["summary"], "receipt": str(receipt)}))
    return 0 if passed else 1


def _recovery_request(
    benchmark: ObjectBeliefReconciliationBenchmark,
) -> BeliefReconciliationRequest:
    receipt = json.loads(BASELINE_RECEIPT.read_text())
    observations = receipt["reports"][1]["observations"]
    outputs = tuple(
        BeliefReconciliationOutput.model_validate_json(json.dumps(item["response"]))
        for item in observations
    )
    replay = _ReplayCapture(outputs)
    run_bounded_recovery_shadow(benchmark, replay)
    request = next(
        item for item in replay.requests if item.trigger_evidence_handles[0].token == "e014"
    )
    external = tuple(
        item for item in request.objects if item.write_scope == "referenced_close_only"
    )
    if len(external) != 1 or not external[0].beliefs:
        raise ValueError("preserved failure did not reconstruct one external recovery belief")
    return request


def _expected_handles(request: BeliefReconciliationRequest) -> ExpectedHandles:
    orion = next(item for item in request.objects if item.canonical_name == "Orion")
    external = next(item for item in request.objects if item.write_scope == "referenced_close_only")
    execution = next(item for item in orion.beliefs if item.topic == "execution status")
    direct_close = tuple(
        item.belief.token for item in orion.beliefs if item.lifecycle.value == "episodic"
    )
    return {
        "orion_object": orion.object.token,
        "execution_belief": execution.belief.token,
        "close_beliefs": sorted((*direct_close, external.beliefs[0].belief.token)),
        "external_object": external.object.token,
    }


def _provider_free_output(
    request: BeliefReconciliationRequest,
    expected: ExpectedHandles,
) -> BeliefReconciliationOutput:
    from fyralis.semantic_loop import (  # local to keep the live runner surface small
        ObjectLocalStateCloseDisposition,
        ReconciledBelief,
        ReconciledObject,
        RemovedBelief,
    )

    by_token = {item.belief.token: item for obj in request.objects for item in obj.beliefs}
    objects = {item.object.token: item for item in request.objects}
    trigger = request.trigger_evidence_handles
    orion = objects[expected["orion_object"]]
    external = objects[expected["external_object"]]
    return BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=orion.object,
                beliefs=(
                    ReconciledBelief(
                        belief=by_token[expected["execution_belief"]].belief,
                        topic=by_token[expected["execution_belief"]].topic,
                        lifecycle=None,
                        statement="Orion is live in production.",
                        basis_evidence_handles=trigger,
                    ),
                ),
                remove=tuple(
                    RemovedBelief(
                        belief=by_token[token].belief,
                        disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                        reason="The production deployment completed.",
                        basis_evidence_handles=trigger,
                    )
                    for token in expected["close_beliefs"]
                    if token in {item.belief.token for item in orion.beliefs}
                ),
            ),
            ReconciledObject(
                object=external.object,
                remove=(
                    RemovedBelief(
                        belief=external.beliefs[0].belief,
                        disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                        reason="Orion is now live in production.",
                        basis_evidence_handles=trigger,
                    ),
                ),
            ),
        )
    )


def _recovery_failures(
    request: BeliefReconciliationRequest,
    output: BeliefReconciliationOutput,
    expected: ExpectedHandles,
) -> list[str]:
    compile_reconciliation(request, output)
    failures: list[str] = []
    beliefs = tuple(item for obj in output.objects for item in obj.beliefs)
    removals = {item.belief.token for obj in output.objects for item in obj.remove}
    expected_close = set(expected["close_beliefs"])
    execution = tuple(
        item
        for item in beliefs
        if item.belief is not None and item.belief.token == expected["execution_belief"]
    )
    if len(execution) != 1:
        failures.append("missing_execution_revision")
    elif not all(
        fragment in execution[0].statement.casefold()
        for fragment in ("orion", "live", "production")
    ):
        failures.append("wrong_execution_meaning")
    if any(item.belief is None for item in beliefs):
        failures.append("unexpected_add")
    if removals != expected_close:
        failures.append("wrong_closure_set")
    return failures


def _git_output(*arguments: str) -> str:
    completed = subprocess.run(
        ("git", *arguments), cwd=ROOT, check=True, capture_output=True, text=True
    )
    return completed.stdout.strip()


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
