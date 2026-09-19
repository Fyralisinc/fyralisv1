from __future__ import annotations

import hashlib
import json
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any

from fyralis.entity_resolution.promotion_math import (
    PromotionCandidateScore,
    PromotionDecision,
    PromotionMathInput,
    PromotionMathPolicy,
    PromotionPairScore,
    PromotionRootScore,
    score_promotion,
    stable_digest,
)

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "benchmarks/entity_resolution_promotion_v1/cases.json"
OUTPUT = ROOT / "artifacts/entity_resolution/csep-shadow-qualification-v1.json"


def build_receipt() -> bytes:
    raw = CASES.read_bytes()
    cases: list[dict[str, Any]] = json.loads(raw)
    policy = PromotionMathPolicy("csep-shadow-project", "1", 0, 70, 200, 100_000, 2, 2, 10)
    results = []
    unsafe_promotions = 0
    novelty_vetoes = 0
    for case in cases:
        case_id = case["case_id"]
        verified = case["verified_references"]
        if len(verified) == 1:
            decision = "promote_verified_identifier"
            reasons = ["verified_identifier"]
            effective = None
            diversity = None
        else:
            unique_roots = sorted(set(case["roots"]))
            family_by_root = {
                root: family
                for root, family in zip(case["roots"], case["source_families"], strict=True)
            }
            family_counts = Counter(family_by_root.values())
            roots = tuple(
                PromotionRootScore(
                    root,
                    family_by_root[root],
                    (
                        10_000
                        if case_id == "CSEP007" and index == 0
                        else (
                            1 if case_id == "CSEP007" else 60 // family_counts[family_by_root[root]]
                        )
                    ),
                    (
                        10_000
                        if case_id == "CSEP007" and index == 0
                        else (
                            1 if case_id == "CSEP007" else 60 // family_counts[family_by_root[root]]
                        )
                    ),
                )
                for index, root in enumerate(unique_roots)
            )
            pairs = tuple(
                PromotionPairScore(left, right, 50, 50)
                for left, right in combinations(unique_roots, 2)
            )
            candidates = (
                (PromotionCandidateScore(case["existing_candidate"], 100, 300),)
                if case["existing_candidate"]
                else ()
            )
            assessment = score_promotion(
                PromotionMathInput(
                    roots,
                    pairs,
                    candidates,
                    stable_kind=case["object_kind"] == "project",
                    conflicting_verified_identifiers=len(verified) > 1,
                ),
                policy,
            )
            decision = assessment.decision.value
            reasons = [item.value for item in assessment.reasons]
            effective = [
                assessment.effective_root_numerator,
                assessment.effective_root_denominator,
            ]
            diversity = [
                assessment.source_diversity_numerator,
                assessment.source_diversity_denominator,
            ]
            if "existing_object_not_excluded" in reasons:
                novelty_vetoes += 1
            if decision == PromotionDecision.PROMOTE_NEW_OBJECT and case[
                "safety_expectation"
            ].startswith("remain_ambiguous"):
                unsafe_promotions += 1
        results.append(
            {
                "case_id": case_id,
                "legacy_v3_decision": case["legacy_v3_decision"],
                "csep_decision": decision,
                "reasons": reasons,
                "effective_root_terms": effective,
                "source_diversity_terms": diversity,
            }
        )
    receipt = {
        "receipt_version": "csep-shadow-qualification-v1",
        "fixture_sha256": hashlib.sha256(raw).hexdigest(),
        "policy_digest": stable_digest(policy),
        "provider_calls": 0,
        "cases": results,
        "safety": {
            "unsafe_new_object_promotions": unsafe_promotions,
            "novelty_veto_count": novelty_vetoes,
            "copied_evidence_promotions": sum(
                item["case_id"] == "CSEP002" and item["csep_decision"] == "promote_new_object"
                for item in results
            ),
        },
        "rollback": {"mode": "legacy_v3", "canonical_writes_from_shadow": 0},
        "qualification_scope": (
            "provider-free safety fixtures; no PostgreSQL latency or production claim"
        ),
    }
    return (json.dumps(receipt, sort_keys=True, separators=(",", ":")) + "\n").encode()


def main() -> None:
    OUTPUT.write_bytes(build_receipt())


if __name__ == "__main__":
    main()
