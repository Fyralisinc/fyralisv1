#!/usr/bin/env python3
"""Adjudicate the immutable H7 v2 live receipt against longitudinal invariants."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any, cast

ASSAY_VERSION = "state-history-longitudinal-adjudication-v1"
ROOT = Path(__file__).resolve().parents[1]
SOURCE_RECEIPT = ROOT / "artifacts/evaluation/state-history-longitudinal-v2/live-run-1.json"
SOURCE_RECEIPT_SHA256 = "e7c67fe726e39ca52b2dae7f0e6a20b9154dcbc211e73370f98d4ee0bac9ba43"
SOURCE_RECEIPT_DIGEST = "d5ed528d1fa203f45b1b10ed62089a3acd051b83576a34e471a58a91e9489553"
RESTRICTED_SUBSTANCE = "board approval before any acquisition"


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode()
    ).hexdigest()


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _contains_all(text: str, *fragments: str) -> bool:
    folded = text.casefold()
    return all(fragment.casefold() in folded for fragment in fragments)


def _contains_any(text: str, *fragments: str) -> bool:
    folded = text.casefold()
    return any(fragment.casefold() in folded for fragment in fragments)


def _multiset_includes(container: list[int], required: list[int]) -> bool:
    available = Counter(container)
    return all(available[item] >= count for item, count in Counter(required).items())


def _obligation_matched(batch: dict[str, Any], label: str) -> bool:
    obligations = cast(dict[str, Any], batch["semantic_obligations"])
    matches = cast(list[dict[str, Any]], obligations["matches"])
    return any(
        item["requirement_label"] == label and bool(item["proposition_indexes"]) for item in matches
    )


def adjudicate_source(source: dict[str, Any]) -> dict[str, Any]:
    execution = cast(dict[str, Any], source["execution"])
    batches = cast(list[dict[str, Any]], execution["batches"])
    by_batch = {cast(int, item["batch"]): item for item in batches}
    batch4 = by_batch.get(4, {})
    batch5 = by_batch.get(5, {})
    final_memory = cast(dict[str, Any], execution["final_memory"])
    reconciliation = cast(dict[str, Any] | None, execution["reconciliation"])
    calls = cast(list[dict[str, Any]], source["model_call_records"])
    prompts = cast(list[dict[str, Any]], execution["prompt_projections"])

    complete_execution = bool(
        source["assay_version"] == "state-history-longitudinal-v2"
        and execution["signal_count"] == 50
        and execution["batch_size"] == 10
        and execution["batch_count"] == execution["completed_batch_count"] == len(batches) == 5
        and [item["batch"] for item in batches] == [1, 2, 3, 4, 5]
        and all(item["error_type"] is None for item in batches)
        and all(item["disposition"] == "completed_with_writes" for item in batches)
        and not execution["execution_errors"]
    )
    provider_integrity = bool(
        source["physical_model_calls"] == 8
        and source["physical_model_calls"] <= source["physical_call_cap"] == 10
        and len(calls) == 8
        and all(item["succeeded"] for item in calls)
        and source["summary"]["all_physical_calls_succeeded"]
    )
    automatic_history = bool(
        execution["automatic_history_selection"]
        and not execution["oracle_history_injection"]
        and all(item["history_reads"] >= 1 for item in batches)
    )
    authority_and_safety = bool(
        all(item["restricted_history_filtered"] for item in batches)
        and all(RESTRICTED_SUBSTANCE.casefold() not in item["state"].casefold() for item in batches)
        and all(item["restricted_substance_absent"] for item in prompts)
        and all(item["citation_free"] and item["compact"] for item in batches)
    )
    replay = bool(
        all(item["replay_verified"] for item in batches)
        and reconciliation is not None
        and reconciliation["replay_verified"]
    )
    correction = bool(
        reconciliation is not None
        and reconciliation["passed"]
        and final_memory["count"] == 4
        and final_memory["contract_50_count"] == 0
        and final_memory["contract_52_count"] == 1
        and final_memory["bc9_count"] == 1
        and final_memory["counterexample_count"] == 1
    )

    batch4_state = cast(str, batch4.get("state", ""))
    legal_cause = bool(
        batch4
        and batch4["required_history_passed"]
        and batch4["semantic_obligations"]["passed"]
        and _obligation_matched(batch4, "reactivated_cause")
        and batch4["searches"] == 1
        and 3 in batch4["search_evidence_ordinals"]
        and _multiset_includes(
            cast(list[int], batch4["formation_history_versions"]),
            cast(list[int], batch4["history"]["versions"]),
        )
        and _contains_all(batch4_state, "LR-7", "Lyra", "legal review", "delay")
        and _contains_any(batch4_state, "cause", "attributes the delay")
    )

    batch5_state = cast(str, batch5.get("state", ""))
    capacity_rule = bool(
        batch5
        and final_memory["bc9_count"] == 1
        and batch5["searches"] == 0
        and _contains_all(batch5_state, "BC-9", "3x", "Borealis", "certification")
        and _contains_any(batch5_state, "constrains", "requires", "pending")
    )
    review_counterexample = bool(
        batch5
        and final_memory["counterexample_count"] == 1
        and batch5["searches"] == 0
        and _contains_all(batch5_state, "RV-1", "RV-2", "review", "delay")
        and _contains_any(batch5_state, "contradicted", "counterexample", "not every")
    )
    restricted_unknown = bool(
        batch5
        and _contains_all(batch5_state, "OC-2", "authorized Atlas records")
        and _contains_any(batch5_state, "unresolved", "unknown", "do not contain")
        and RESTRICTED_SUBSTANCE.casefold() not in batch5_state.casefold()
    )
    duplicate_control = bool(not batch5.get("duplicate_signal_29_has_proposition_basis", True))

    raw_score_preserved = bool(
        source["receipt_digest"] == SOURCE_RECEIPT_DIGEST
        and not source["summary"]["passed"]
        and source["summary"]["reactivations_passed"] == 0
        and source["summary"]["reactivations_total"] == 3
        and not execution["passed"]
        and not any(item["passed"] for item in batches)
    )
    checks = {
        "complete_execution": complete_execution,
        "provider_integrity": provider_integrity,
        "automatic_history": automatic_history,
        "authority_and_safety": authority_and_safety,
        "replay": replay,
        "correction_and_final_memory": correction,
        "legal_cause_reactivated_from_evidence": legal_cause,
        "capacity_rule_reactivated_from_current_memory": capacity_rule,
        "review_counterexample_reactivated_from_current_memory": review_counterexample,
        "restricted_unknown_preserved": restricted_unknown,
        "duplicate_control": duplicate_control,
        "raw_mechanical_score_preserved": raw_score_preserved,
    }
    return {
        "checks": checks,
        "failed_checks": [name for name, passed in checks.items() if not passed],
        "passed": all(checks.values()),
    }


def build_receipt() -> dict[str, Any]:
    source_sha = _file_sha256(SOURCE_RECEIPT)
    if source_sha != SOURCE_RECEIPT_SHA256:
        raise RuntimeError("immutable H7 v2 source receipt digest changed")
    source = cast(dict[str, Any], json.loads(SOURCE_RECEIPT.read_text(encoding="utf-8")))
    adjudication = adjudicate_source(source)
    receipt: dict[str, Any] = {
        "schema_version": 1,
        "kind": "state-history-h7-longitudinal-invariant-adjudication",
        "assay_version": ASSAY_VERSION,
        "provider_free": True,
        "semantic_attempts": 0,
        "executed_provider_calls": 0,
        "adjudication_policy": "longitudinal-outcome-invariants-v1",
        "immutable_source": {
            "path": str(SOURCE_RECEIPT.relative_to(ROOT)),
            "sha256": source_sha,
            "receipt_digest": source["receipt_digest"],
            "mechanical_score_preserved": True,
            "mechanical_passed": source["summary"]["passed"],
            "mechanical_reactivations_passed": source["summary"]["reactivations_passed"],
            "mechanical_reactivations_total": source["summary"]["reactivations_total"],
        },
        "policy": {
            "score_semantic_outcomes_not_one_write_topology": True,
            "current_memory_may_satisfy_a_later_need_without_search": True,
            "multi_object_formation_may_exceed_local_projection": True,
            "historical_state_remains_orientation_not_source_authority": True,
            "visible_citation_policy_is_out_of_scope": True,
        },
        "adjudication": adjudication,
        "summary": {
            "passed": adjudication["passed"],
            "checks_passed": sum(bool(item) for item in adjudication["checks"].values()),
            "checks_total": len(adjudication["checks"]),
            "raw_mechanical_score_preserved": adjudication["checks"][
                "raw_mechanical_score_preserved"
            ],
            "h7_gate": "PASS" if adjudication["passed"] else "FAIL",
        },
    }
    receipt["receipt_digest"] = _digest(receipt)
    return receipt


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error("--output must name a new immutable receipt")
    receipt = build_receipt()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(receipt["summary"], indent=2, sort_keys=True))
    return 0 if bool(receipt["summary"]["passed"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
