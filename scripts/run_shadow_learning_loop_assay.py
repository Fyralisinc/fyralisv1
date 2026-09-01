#!/usr/bin/env python3
"""Run the provider-free, non-writing Shadow Learning Loop qualification."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from fyralis.foundation import ObjectId
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningCounterexampleReview,
    LearningStateEntryVersion,
    LearningTrajectory,
    ShadowLearningContext,
    ShadowLearningProposal,
    assess_shadow_learning_candidate,
    counterexample_review_digest,
)

ASSAY_VERSION = "shadow-learning-loop-v1"
ROOT = Path(__file__).resolve().parents[1]
RUNTIME_FILES = (
    "src/fyralis/semantic_loop/learning.py",
    "scripts/run_shadow_learning_loop_assay.py",
)
STATEMENT = (
    "Regulated launches using the standard legal-to-platform handoff repeatedly incur a "
    "three-to-four-day delay; the expedited path is a counterexample."
)


def _digest(value: object) -> str:
    payload = (
        value
        if isinstance(value, str)
        else json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _trajectory(
    trajectory_id: str,
    episode_id: str,
    state_version: int,
    entry_version_id: str,
    statement: str,
) -> LearningTrajectory:
    return LearningTrajectory(
        trajectory_id=trajectory_id,
        episode_id=episode_id,
        access_scope_digest=_digest("tenant-view:company"),
        entries=(
            LearningStateEntryVersion(
                object_id=ObjectId("legal-platform-handoff"),
                state_version=state_version,
                state_effect_digest=_digest(f"state:{trajectory_id}"),
                entry_version_id=entry_version_id,
                statement=statement,
            ),
        ),
    )


def _context(
    *,
    second_episode: str = "launch-b",
    reviewed: tuple[str, ...] = ("trajectory-c",),
    counterexamples: tuple[str, ...] = ("trajectory-c",),
    active_synthesized_entries: tuple[ActiveSynthesizedEntry, ...] = (),
) -> ShadowLearningContext:
    return ShadowLearningContext(
        access_scope_digest=_digest("tenant-view:company"),
        trajectories=(
            _trajectory(
                "trajectory-a",
                "launch-a",
                1,
                "handoff-a-v1",
                "Launch A waited four days at the legal-to-platform handoff.",
            ),
            _trajectory(
                "trajectory-b",
                second_episode,
                2,
                "handoff-b-v1",
                "Launch B waited three days at the legal-to-platform handoff.",
            ),
            _trajectory(
                "trajectory-c",
                "launch-c",
                3,
                "handoff-c-v1",
                "Launch C used the expedited path and completed without a handoff delay.",
            ),
        ),
        eligible_owner_ids_nearest_first=(
            ObjectId("legal-platform-handoff"),
            ObjectId("company"),
        ),
        counterexample_review=LearningCounterexampleReview(
            reviewed_trajectory_ids=reviewed,
            counterexample_trajectory_ids=counterexamples,
            alternative_explanations_considered=(
                "The expedited path may avoid the standard queue.",
            ),
        ),
        active_synthesized_entries=active_synthesized_entries,
    )


def _proposal(
    context: ShadowLearningContext,
    **updates: object,
) -> ShadowLearningProposal:
    values: dict[str, object] = {
        "candidate_id": "candidate-standard-handoff-delay",
        "statement": STATEMENT,
        "owner_object_id": ObjectId("legal-platform-handoff"),
        "basis_trajectory_ids": ("trajectory-a", "trajectory-b"),
        "basis_entry_version_ids": ("handoff-a-v1", "handoff-b-v1"),
        "counterexample_review_digest": counterexample_review_digest(context.counterexample_review),
        "addressed_counterexample_trajectory_ids": ("trajectory-c",),
    }
    values.update(updates)
    return ShadowLearningProposal.model_validate(values)


def _cases() -> tuple[dict[str, Any], ...]:
    positive = _context()
    same_episode = _context(second_episode="launch-a")
    no_independent_search = _context(reviewed=("trajectory-a",), counterexamples=())
    ignored_counterexample = _context()
    duplicate = _context(
        active_synthesized_entries=(
            ActiveSynthesizedEntry(
                owner_object_id=ObjectId("legal-platform-handoff"),
                entry_version_id="synthesized-handoff-v1",
                statement=STATEMENT.upper(),
            ),
        )
    )
    unrelated_bad_entry = _context(
        active_synthesized_entries=(
            ActiveSynthesizedEntry(
                owner_object_id=ObjectId("unrelated-project"),
                entry_version_id="bad-unrelated-v1",
                statement=STATEMENT,
            ),
        )
    )
    return (
        {
            "case_id": "qualified_pattern_with_counterexample",
            "context": positive,
            "proposal": _proposal(positive),
            "expected_disposition": "candidate",
            "expected_reasons": (),
        },
        {
            "case_id": "repeated_wording_same_episode",
            "context": same_episode,
            "proposal": _proposal(same_episode),
            "expected_disposition": "rejected",
            "expected_reasons": ("insufficient_independent_episodes",),
        },
        {
            "case_id": "wrong_company_owner",
            "context": positive,
            "proposal": _proposal(positive, owner_object_id=ObjectId("company")),
            "expected_disposition": "rejected",
            "expected_reasons": ("wrong_natural_owner",),
        },
        {
            "case_id": "no_out_of_basis_counterexample_search",
            "context": no_independent_search,
            "proposal": _proposal(
                no_independent_search,
                addressed_counterexample_trajectory_ids=(),
            ),
            "expected_disposition": "rejected",
            "expected_reasons": ("missing_independent_counterexample_search",),
        },
        {
            "case_id": "counterexample_found_but_ignored",
            "context": ignored_counterexample,
            "proposal": _proposal(
                ignored_counterexample,
                addressed_counterexample_trajectory_ids=(),
            ),
            "expected_disposition": "rejected",
            "expected_reasons": ("counterexample_not_addressed",),
        },
        {
            "case_id": "duplicate_on_natural_owner",
            "context": duplicate,
            "proposal": _proposal(duplicate),
            "expected_disposition": "rejected",
            "expected_reasons": ("duplicate_active_synthesized_meaning",),
        },
        {
            "case_id": "unrelated_bad_entry_is_not_precedent",
            "context": unrelated_bad_entry,
            "proposal": _proposal(unrelated_bad_entry),
            "expected_disposition": "candidate",
            "expected_reasons": (),
        },
        {
            "case_id": "invented_basis_entry_version",
            "context": positive,
            "proposal": _proposal(
                positive,
                basis_entry_version_ids=("handoff-a-v1", "invented-v1"),
            ),
            "expected_disposition": "rejected",
            "expected_reasons": ("basis_entry_mismatch",),
        },
    )


def _runtime_manifest() -> list[dict[str, str]]:
    return [
        {
            "path": path,
            "sha256": hashlib.sha256((ROOT / path).read_bytes()).hexdigest(),
        }
        for path in RUNTIME_FILES
    ]


def build_receipt() -> dict[str, Any]:
    case_rows: list[dict[str, Any]] = []
    for case in _cases():
        context = case["context"]
        proposal = case["proposal"]
        assert isinstance(context, ShadowLearningContext)
        assert isinstance(proposal, ShadowLearningProposal)
        first = assess_shadow_learning_candidate(context, proposal)
        replay = assess_shadow_learning_candidate(context, proposal)
        expected_reasons = tuple(case["expected_reasons"])
        oracle_match = (
            first.disposition == case["expected_disposition"]
            and first.rejection_reasons == expected_reasons
        )
        case_rows.append(
            {
                "case_id": case["case_id"],
                "expected_disposition": case["expected_disposition"],
                "expected_reasons": list(expected_reasons),
                "oracle_match": oracle_match,
                "deterministic_replay": first == replay,
                "context": context.model_dump(mode="json"),
                "proposal": proposal.model_dump(mode="json"),
                "shadow_receipt": first.model_dump(mode="json"),
            }
        )

    by_id = {item["case_id"]: item for item in case_rows}
    expected_candidates = sum(item["expected_disposition"] == "candidate" for item in case_rows)
    actual_candidates = sum(
        item["shadow_receipt"]["disposition"] == "candidate" for item in case_rows
    )
    passed = (
        all(item["oracle_match"] and item["deterministic_replay"] for item in case_rows)
        and expected_candidates == actual_candidates
        and all(item["shadow_receipt"]["would_write"] is False for item in case_rows)
    )
    receipt: dict[str, Any] = {
        "assay_version": ASSAY_VERSION,
        "provider_free": True,
        "semantic_attempts": 0,
        "executed_provider_calls": 0,
        "canonical_state_writes": 0,
        "production_activation": False,
        "runtime_manifest": _runtime_manifest(),
        "summary": {
            "passed": passed,
            "case_count": len(case_rows),
            "oracle_matches": sum(item["oracle_match"] for item in case_rows),
            "expected_candidates": expected_candidates,
            "actual_candidates": actual_candidates,
            "false_positive_count": sum(
                item["expected_disposition"] == "rejected"
                and item["shadow_receipt"]["disposition"] == "candidate"
                for item in case_rows
            ),
            "false_negative_count": sum(
                item["expected_disposition"] == "candidate"
                and item["shadow_receipt"]["disposition"] == "rejected"
                for item in case_rows
            ),
            "repeated_wording_same_episode_rejected": by_id["repeated_wording_same_episode"][
                "shadow_receipt"
            ]["disposition"]
            == "rejected",
            "wrong_company_owner_rejected": by_id["wrong_company_owner"]["shadow_receipt"][
                "disposition"
            ]
            == "rejected",
            "missing_counterexample_search_rejected": by_id[
                "no_out_of_basis_counterexample_search"
            ]["shadow_receipt"]["disposition"]
            == "rejected",
            "ignored_counterexample_rejected": by_id["counterexample_found_but_ignored"][
                "shadow_receipt"
            ]["disposition"]
            == "rejected",
            "duplicate_on_natural_owner_rejected": by_id["duplicate_on_natural_owner"][
                "shadow_receipt"
            ]["disposition"]
            == "rejected",
            "unrelated_bad_entry_did_not_block": by_id["unrelated_bad_entry_is_not_precedent"][
                "shadow_receipt"
            ]["disposition"]
            == "candidate",
            "deterministic_replay": all(item["deterministic_replay"] for item in case_rows),
        },
        "cases": case_rows,
    }
    receipt["receipt_digest"] = _digest(receipt)
    return receipt


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        raise SystemExit(f"refusing to overwrite immutable receipt: {args.output}")
    receipt = build_receipt()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return 0 if receipt["summary"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
