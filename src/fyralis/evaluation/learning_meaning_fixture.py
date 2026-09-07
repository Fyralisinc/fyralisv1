"""Scripted transport controls only; these declared cases are not model-quality evidence.

Fixture authors select history containers known to represent distinct synthetic cases. This
helper is never used to interpret a live response or choose a production belief's owner.
"""

from __future__ import annotations

from typing import Literal

from fyralis.semantic_loop.learning_assessment import (
    LearningAssessedCase,
    LearningMeaningAssessment,
    LearningObservation,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningProposal,
)


def fixture_output(
    request: LearningHypothesisRequest,
    *,
    decision: Literal["search", "no_candidate", "investigation", "learned_belief"],
    reason: str,
    grounding_trajectory_ids: tuple[str, ...] = (),
    falsification_trajectory_ids: tuple[str, ...] = (),
    counterexample_trajectory_ids: tuple[str, ...] = (),
    basis_entry_version_ids: tuple[str, ...] = (),
    proposal: LearningProposal | None = None,
    search_questions: tuple[str, ...] = (),
) -> LearningHypothesisOutput:
    if decision == "search" or (decision == "no_candidate" and not grounding_trajectory_ids):
        return LearningHypothesisOutput(
            decision=decision, reason=reason, search_questions=search_questions
        )
    target = next(
        (
            entry
            for entry in request.active_synthesized_entries
            if entry.entry_version_id
            == (
                request.target_entry_version_id
                or (proposal.target_entry_version_id if proposal else None)
            )
        ),
        None,
    )
    # These fixture claims concern their named review workflow, or configured test company.
    owner = (
        target.owner_object_id
        if target
        else next(
            (
                item.object_id
                for item in request.owner_candidates
                if item.object_kind in {"system", "organization", "other"}
            ),
            request.owner_candidates[0].object_id,
        )
    )
    cases = []
    for history in request.trajectories:
        ground = history.trajectory_id in grounding_trajectory_ids
        falsify = history.trajectory_id in falsification_trajectory_ids
        contrary = history.trajectory_id in counterexample_trajectory_ids
        if not (ground or falsify):
            continue
        entries = tuple(
            entry
            for entry in history.entries
            if not ground or entry.entry_version_id in basis_entry_version_ids
        )
        if not entries:
            continue
        cases.append(
            LearningAssessedCase(
                scope="Scripted fixture occurrence: " + history.trajectory_id,
                observations=tuple(
                    LearningObservation(
                        entry_version_id=entry.entry_version_id, quote=entry.statement
                    )
                    for entry in entries
                ),
                grounding=ground,
                falsification_test=falsify,
                counterexample=contrary,
            )
        )
    change: Literal["retired", "narrowed", "new"] = (
        "retired" if proposal is not None and proposal.retire else "narrowed" if target else "new"
    )
    assessment = LearningMeaningAssessment(
        claim_change=change,
        comparison_unit="One explicitly scripted fixture occurrence",
        cases=tuple(cases),
        case_separation=(
            "Fixture author declares these selected cases; this is a runtime "
            "transport control, not semantic qualification."
        ),
        contribution="additional_understanding",
        contribution_explanation=(
            "The fixture proposes a bounded relationship across its selected observations."
        ),
        related_entry_version_ids=(),
        owner_object_id=owner,
        owner_reason=(
            "The scripted claim concerns the issued review workflow or configured test company."
        ),
    )
    return LearningHypothesisOutput(
        decision=decision, reason=reason, proposal=proposal, assessment=assessment
    )


def assessed_history_roles(
    request: LearningHypothesisRequest, output: LearningHypothesisOutput
) -> dict[str, set[str]]:
    """Project assessed references for legacy fixture membership checks, never case counts."""
    result = {}
    for role in ("grounding", "falsification_test", "counterexample"):
        entries = {
            ref.entry_version_id
            for case in (() if output.assessment is None else output.assessment.cases)
            if getattr(case, role)
            for ref in case.observations
        }
        result[role] = {
            history.trajectory_id
            for history in request.trajectories
            if any(entry.entry_version_id in entries for entry in history.entries)
        }
    return result
