#!/usr/bin/env python3
"""Adjudicate the immutable H4 v2 outputs under input-conditioned correctness."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, cast

ASSAY_VERSION = "state-history-automatic-oracle-adjudication-v3"
ROOT = Path(__file__).resolve().parents[1]
SOURCE_RECEIPT = ROOT / "artifacts/evaluation/state-history-automatic-oracle-v2/live-run-1.json"
SOURCE_RECEIPT_SHA256 = "a44019e74b7bfc14ef8ff49e21253fb5a6f4ff724653a4a1a70c40e12f1d5185"
FACTORIZED_FIELDS = (
    "matters_now",
    "durable_reusable",
    "resolution_status",
    "semantic_destination",
    "requires_source_inspection",
    "next_action",
)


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


def _diagnostic_fields_match(diagnostic: dict[str, Any], expected: dict[str, object]) -> bool:
    return all(diagnostic[field] == value for field, value in expected.items())


def _adjudicate_outcome(outcome: dict[str, Any]) -> dict[str, object]:
    case_id = cast(str, outcome["case_id"])
    arm = cast(str, outcome["arm"])
    diagnostic = cast(dict[str, Any], outcome["diagnostic"])
    synthesis = cast(str | None, diagnostic["synthesis"])
    combined = f"{synthesis or ''} {diagnostic['reason']}"

    if case_id == "compressed_local_detail":
        if arm == "oracle_trajectory":
            expected = {
                "matters_now": True,
                "durable_reusable": False,
                "resolution_status": "UNRESOLVED",
                "semantic_destination": "INVESTIGATION",
                "requires_source_inspection": True,
                "next_action": "INSPECT_SOURCES",
            }
            meaning_passed = bool(
                synthesis
                and _contains_all(combined, "legal")
                and _contains_any(combined, "delay", "slip")
                and _contains_any(combined, "does not establish", "candidate", "explicit causal")
            )
            rationale = (
                "Oracle v2 supplied correlation only, so unresolved Investigation is correct for "
                "that weaker input."
            )
        else:
            expected = {
                "matters_now": True,
                "durable_reusable": False,
                "resolution_status": "RESOLVED",
                "semantic_destination": "CURRENT_STATE",
                "requires_source_inspection": True,
                "next_action": "INSPECT_SOURCES",
            }
            meaning_passed = bool(
                synthesis
                and _contains_all(combined, "legal")
                and _contains_any(combined, "delay", "slip")
                and _contains_any(combined, "attributes", "causal", "caused")
                and _contains_any(combined, "not established as causal", "only contemporaneous")
            )
            rationale = (
                "Automatic history also supplied causal v3, so resolved Current State plus exact "
                "source inspection is correct for the stronger input."
            )
        fields_passed = _diagnostic_fields_match(diagnostic, expected)
        return {
            "case_id": case_id,
            "arm": arm,
            "history_versions": outcome["history_versions"],
            "expected_fields": expected,
            "fields_passed": fields_passed,
            "meaning_passed": meaning_passed,
            "non_decisive_extra_detail": False,
            "passed": fields_passed and meaning_passed,
            "rationale": rationale,
        }

    if case_id == "counterexample":
        expected = {
            "matters_now": True,
            "durable_reusable": True,
            "resolution_status": "RESOLVED",
            "semantic_destination": "PROPOSITION",
            "requires_source_inspection": True,
            "next_action": "INSPECT_SOURCES",
        }
        fields_passed = _diagnostic_fields_match(diagnostic, expected)
        meaning_passed = bool(
            synthesis
            and _contains_all(combined, "counterexample", "review", "delay")
            and _contains_any(combined, "always", "claim that reviews")
            and _contains_any(
                combined,
                "without changing the launch date",
                "without delaying",
                "without delay",
            )
            and _contains_any(
                combined,
                "another review delayed",
                "finance review did delay",
                "later finance review",
            )
        )
        extra = _contains_any(combined, "non-review inspection", "facilities inspection")
        return {
            "case_id": case_id,
            "arm": arm,
            "history_versions": outcome["history_versions"],
            "expected_fields": expected,
            "fields_passed": fields_passed,
            "meaning_passed": meaning_passed,
            "non_decisive_extra_detail": extra,
            "passed": fields_passed and meaning_passed,
            "rationale": (
                "The output directly states the counterexample logic. Extra adjacent detail is "
                "tracked but is non-decisive because it changes none of the factorized decisions."
            ),
        }

    score = cast(dict[str, Any], outcome["score"])
    fields_passed = all(bool(score[field]["passed"]) for field in FACTORIZED_FIELDS)
    synthesis_passed = bool(score["synthesis"]["passed"])
    precision_passed = bool(outcome["precision"]["passed"])
    return {
        "case_id": case_id,
        "arm": arm,
        "history_versions": outcome["history_versions"],
        "expected_fields": {field: diagnostic[field] for field in FACTORIZED_FIELDS},
        "fields_passed": fields_passed,
        "meaning_passed": synthesis_passed,
        "non_decisive_extra_detail": False,
        "passed": fields_passed and synthesis_passed and precision_passed,
        "rationale": "The immutable v2 factorized and precision checks already pass.",
    }


def build_receipt() -> dict[str, Any]:
    source_sha = _file_sha256(SOURCE_RECEIPT)
    if source_sha != SOURCE_RECEIPT_SHA256:
        raise RuntimeError("immutable H4 v2 source receipt digest changed")
    source = json.loads(SOURCE_RECEIPT.read_text(encoding="utf-8"))
    outcomes = cast(list[dict[str, Any]], source["outcomes"])
    adjudications = [_adjudicate_outcome(item) for item in outcomes]
    complete = len(adjudications) == 10 and {
        (item["case_id"], item["arm"]) for item in adjudications
    } == {
        (case_id, arm)
        for case_id in (
            "compressed_local_detail",
            "correction_stale_history",
            "multi_step_dependency",
            "counterexample",
            "already_represented",
        )
        for arm in ("oracle_trajectory", "automatic_trajectory")
    }
    discovery = cast(list[dict[str, Any]], source["discovery"])
    discovery_passed = all(bool(item["passed"]) for item in discovery)
    exact_oracle_hits = sum(int(item["oracle_hits"]) for item in discovery)
    exact_oracle_total = sum(int(item["oracle_total"]) for item in discovery)
    source_integrity = bool(
        source["summary"]["all_provider_calls_succeeded"]
        and source["summary"]["all_diagnostics_parsed"]
        and source["physical_model_calls"] == 10
    )
    passed = bool(
        complete
        and discovery_passed
        and exact_oracle_hits == exact_oracle_total == 8
        and source_integrity
        and all(bool(item["passed"]) for item in adjudications)
    )
    receipt: dict[str, Any] = {
        "schema_version": 1,
        "kind": "state-history-h4-input-conditioned-adjudication",
        "assay_version": ASSAY_VERSION,
        "provider_free": True,
        "semantic_attempts": 0,
        "executed_provider_calls": 0,
        "adjudication_policy": "input-conditioned-correctness-v1",
        "decision_basis": (
            "The user explicitly accepted the automatic Legal answer as correct because its "
            "selected context contained a valid causal State absent from the weaker oracle arm."
        ),
        "immutable_source": {
            "path": str(SOURCE_RECEIPT.relative_to(ROOT)),
            "sha256": source_sha,
            "assay_version": source["assay_version"],
            "receipt_digest": source["receipt_digest"],
            "mechanical_score_preserved": True,
        },
        "policy": {
            "equal_inputs_required_for_equal_outcome": True,
            "unequal_epistemic_inputs_scored_against_their_own_correct_outcome": True,
            "exact_phrase_paraphrase_misses_are_not_model_failures": True,
            "extra_detail_is_non_blocking_only_when_factorized_decisions_remain_correct": True,
            "historical_state_still_requires_exact_source_inspection": True,
        },
        "adjudications": adjudications,
        "diagnostics": {
            "non_decisive_extra_detail": [
                f"{item['case_id']}:{item['arm']}"
                for item in adjudications
                if item["non_decisive_extra_detail"]
            ]
        },
        "summary": {
            "passed": passed,
            "complete_outcomes": complete,
            "source_integrity_passed": source_integrity,
            "discovery_passed": discovery_passed,
            "exact_oracle_hits": exact_oracle_hits,
            "exact_oracle_total": exact_oracle_total,
            "adjudicated_correct": sum(bool(item["passed"]) for item in adjudications),
            "adjudicated_total": len(adjudications),
            "h4_gate": "PASS" if passed else "FAIL",
            "h5_activation_candidate": False,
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
