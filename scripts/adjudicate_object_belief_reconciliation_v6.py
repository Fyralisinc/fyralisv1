#!/usr/bin/env python3
"""Adjudicate preserved bounded-recovery receipts under the frozen v6 policy."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fyralis_evaluation.object_belief_reconciliation import (
    ShadowRunReport,
    adjudicate_v6_shadow,
    load_v6_policy,
)

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "benchmarks" / "object_belief_reconciliation_v2"
RECALL_POLICY = ROOT / "benchmarks" / "object_belief_reconciliation_v4"
SUPERSEDED_POLICY = ROOT / "benchmarks" / "object_belief_reconciliation_v5"
POLICY = ROOT / "benchmarks" / "object_belief_reconciliation_v6"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / "object-belief-reconciliation-v6"


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", nargs="+", type=Path)
    parser.add_argument("--required-repetitions", type=int, default=3)
    parser.add_argument("--artifact-root", type=Path, default=ARTIFACT_ROOT)
    args = parser.parse_args(argv)
    if args.required_repetitions <= 0:
        parser.error("--required-repetitions must be positive")

    load_v6_policy(POLICY, BENCHMARK, RECALL_POLICY, SUPERSEDED_POLICY)
    sources: list[dict[str, Any]] = []
    qualifications: list[dict[str, Any]] = []
    model_identity: tuple[object, object] | None = None
    for receipt_path in args.receipts:
        raw = receipt_path.read_bytes()
        receipt = json.loads(raw)
        if receipt.get("lane") != "live" or receipt.get("arm") != "bounded_recovery":
            raise ValueError("v6 adjudication accepts only live bounded-recovery receipts")
        identity = (receipt.get("model"), receipt.get("reasoning_effort"))
        if model_identity is None:
            model_identity = identity
        elif identity != model_identity:
            raise ValueError("v6 adjudication receipts use different model configurations")
        reports = receipt.get("reports")
        if not isinstance(reports, list):
            raise ValueError("v6 adjudication receipt has no reports")
        sources.append(
            {
                "path": str(receipt_path),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "report_count": len(reports),
            }
        )
        for item in reports:
            report = ShadowRunReport.model_validate_json(json.dumps(item))
            qualifications.append(
                adjudicate_v6_shadow(report).model_dump(mode="json", exclude={"raw_report"})
            )

    passed = len(qualifications) == args.required_repetitions and all(
        bool(item["passed"]) for item in qualifications
    )
    payload = {
        "kind": "object-belief-reconciliation-v6-adjudication-v1",
        "created_at": datetime.now(UTC).isoformat(),
        "commit": _git_output("rev-parse", "HEAD"),
        "git_status": _git_output("status", "--short"),
        "policy_manifest_sha256": _digest(POLICY / "manifest.json"),
        "recall_manifest_sha256": _digest(RECALL_POLICY / "manifest.json"),
        "model": None if model_identity is None else model_identity[0],
        "reasoning_effort": None if model_identity is None else model_identity[1],
        "required_repetitions": args.required_repetitions,
        "sources": sources,
        "qualifications": qualifications,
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
                "repetitions": len(qualifications),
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
