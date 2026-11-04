#!/usr/bin/env python3
"""Adjudicate the immutable v2 demo canary after the negation-scoring correction."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, cast

from fyralis_evaluation.company_demo_live_canary_v2 import adjudicate_v2_live_receipt
from fyralis_evaluation.companyyear_bundle import write_immutable_json

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (
    ROOT
    / "artifacts"
    / "evaluation"
    / "company-demo-live-canary-v2"
    / "runs"
    / "live-20260821T054042Z"
    / "failed-receipt.json"
)
SOURCE_SHA256 = "1ce390f82bd3443d2b48dd6bb02a9156180c935e33162bcd256089c3f4737c39"


def build_receipt(source: Path = SOURCE) -> dict[str, object]:
    raw = source.read_bytes()
    source_sha = hashlib.sha256(raw).hexdigest()
    if source_sha != SOURCE_SHA256:
        raise RuntimeError("immutable company-demo v2 source receipt digest changed")
    source_receipt = cast(dict[str, Any], json.loads(raw))
    adjudication = adjudicate_v2_live_receipt(source_receipt, source_sha)
    return {
        **adjudication,
        "provider_free": True,
        "executed_provider_calls": 0,
        "immutable_source": {
            "path": str(source.relative_to(ROOT)),
            "sha256": source_sha,
            "receipt_digest": "68d6c61a0dc95f61b2a0277218811feb49c3b68b68bcabdbea32fb02037e8475",
            "mechanical_score_preserved": True,
        },
        "correction": {
            "old_rule": "any remains-pending substring failed closure",
            "observed_text": "no incident remediation remains pending",
            "new_rule": "explicitly negated pending clauses are settled",
        },
    }


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error("--output must name a new immutable receipt")
    receipt = build_receipt()
    digest = hashlib.sha256(
        json.dumps(receipt, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()
    write_immutable_json(output, receipt, digest)
    print(
        json.dumps(
            {
                "passed": receipt["passed"],
                "classification": receipt["classification"],
                "failed_invariants": receipt["failed_invariants"],
                "receipt_digest": digest,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if receipt["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
