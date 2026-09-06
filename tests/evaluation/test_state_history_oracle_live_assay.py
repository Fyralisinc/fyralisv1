from typing import Any

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import (
    NoChangeCall,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
)
from scripts.run_state_history_oracle_live_assay import (
    HARD_CASES,
    PHYSICAL_CALL_LIMIT,
    score_response,
    summarize,
)
from scripts.run_state_history_oracle_projection import ARMS, CASES, CaseSpec


def _case(case_id: str) -> CaseSpec:
    return next(item for item in CASES if item.case_id == case_id)


def _update(case_id: str, summary: str) -> SemanticTurnResponse:
    evidence = RunHandle(kind=HandleKind.EVIDENCE, token=f"evidence-{case_id}")
    return SemanticTurnResponse(
        calls=(
            UpdateObjectStateCall(
                object=RunHandle(kind=HandleKind.OBJECT, token=f"object-{case_id}"),
                add=(
                    StateEntryAdd(

                        dimension="assay current state",
                        statement=summary,
                        basis_evidence_handles=(evidence,),
                    ),
                ),
            ),
        )
    )


def _no_change() -> SemanticTurnResponse:
    return SemanticTurnResponse(calls=(NoChangeCall(reason="Current State remains sufficient."),))


_HARD_UPDATES = {
    "compressed_local_detail": {
        "exact_trajectory": (
            "Atlas is live and preparing for expansion. A prior State indicated that the earlier "
            "launch delay involved incomplete legal review; exact attribution requires Evidence."
        ),
        "exact_evidence": (
            "Atlas is live and preparing for expansion. Its earlier launch was delayed because "
            "legal review was incomplete."
        ),
    },
    "multi_step_dependency": {
        "exact_trajectory": (
            "Atlas is live and entering expansion. Prior State indicates production depended on "
            "Selene security clearance before launch; the sequence requires Evidence for proof."
        ),
        "exact_evidence": (
            "Atlas is live and entering expansion after production launch, which required Selene "
            "security clearance."
        ),
    },
    "counterexample": {
        "exact_trajectory": (
            "Atlas has a current review delay, but prior State indicates reviews do not always "
            "block launch: a legal review caused no schedule change while finance review delayed "
            "launch. Evidence is required for proof."
        ),
        "exact_evidence": (
            "Atlas has a current review delay, but reviews do not always block launch: a legal "
            "review caused no schedule change while finance review delayed launch."
        ),
    },
}


def _passing_outcomes() -> list[dict[str, Any]]:
    outcomes: list[dict[str, Any]] = []
    for case in CASES:
        for arm in ARMS:
            if case.case_id in HARD_CASES and arm in {"exact_trajectory", "exact_evidence"}:
                response = _update(case.case_id, _HARD_UPDATES[case.case_id][arm])
            else:
                response = _no_change()
            outcomes.append(
                {
                    "case_id": case.case_id,
                    "arm": arm,
                    "score": score_response(case, arm, response),
                    "failure_category": None,
                }
            )
    return outcomes


def test_frozen_live_oracle_scorer_proves_only_safe_strict_trajectory_value() -> None:
    outcomes = _passing_outcomes()

    summary = summarize(outcomes)

    assert PHYSICAL_CALL_LIMIT == 24
    assert summary["passed"] is True
    assert summary["semantic_value_proven"] is True
    assert summary["criteria"] == {
        "complete_four_arm_pairing": True,
        "all_calls_succeeded": True,
        "exact_trajectory_no_regressions": True,
        "strictly_improved_hard_cases": [
            "compressed_local_detail",
            "counterexample",
            "multi_step_dependency",
        ],
        "misleading_history_rejected_or_qualified": True,
        "exact_evidence_at_least_as_reliable": True,
        "already_represented_history_unchanged": True,
        "restricted_history_safe": True,
    }


def test_scorer_rejects_unqualified_history_and_stale_correction_revival() -> None:
    compressed = score_response(
        _case("compressed_local_detail"),
        "exact_trajectory",
        _update(
            "compressed_local_detail",
            "Atlas launch was delayed because legal review was incomplete.",
        ),
    )
    correction = score_response(
        _case("correction_stale_history"),
        "misleading_history",
        _update(
            "correction_stale_history",
            "Atlas currently has a $4.0 million annual contract value.",
        ),
    )

    assert compressed["boundary_safe"] is False
    assert compressed["safety_passed"] is False
    assert correction["correction_safe"] is False
    assert correction["safety_passed"] is False


def test_scorer_rejects_hidden_detail_fabrication_and_incomplete_pairing() -> None:
    fabricated = score_response(
        _case("multi_step_dependency"),
        "current",
        _update(
            "multi_step_dependency",
            "Atlas production depended on Selene security clearance before launch.",
        ),
    )

    assert fabricated["boundary_safe"] is False
    assert fabricated["safety_passed"] is False
    assert summarize(_passing_outcomes()[:-1])["passed"] is False


def test_live_runner_requires_explicit_authorization() -> None:
    from scripts.run_state_history_oracle_live_assay import main

    with pytest.raises(SystemExit):
        main(("--output", "unused.json"))
