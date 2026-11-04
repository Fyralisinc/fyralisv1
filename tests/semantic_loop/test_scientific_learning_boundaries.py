from fyralis.foundation import ObjectId, RunId
from fyralis.semantic_loop.learning import (
    LearningModelOutput,
    LearningModelRequest,
    LearningStateEntryVersion,
    LearningTrajectory,
    ShadowLearningProposal,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    LearningProposal,
    LearningSearchRound,
    PostgresScientificLearningLoop,
)


def _trajectory(ordinal: int) -> LearningTrajectory:
    return LearningTrajectory(
        trajectory_id=f"trajectory-{ordinal:02d}",
        episode_id=f"episode-{ordinal:02d}",
        access_scope_digest="0" * 64,
        entries=(
            LearningStateEntryVersion(
                object_id=ObjectId(f"project-{ordinal:02d}"),
                state_version=1,
                state_effect_digest=f"{ordinal:064x}",
                entry_version_id=f"entry-{ordinal:02d}-v1",
                dimension="current project status",
                statement=f"Project {ordinal:02d} has a current status.",
            ),
        ),
    )


def test_eleven_basis_trajectories_and_one_neutral_cross_active_adapters() -> None:
    trajectories = tuple(_trajectory(ordinal) for ordinal in range(1, 13))
    basis_ids = tuple(item.trajectory_id for item in trajectories[:11])

    scientific = LearningHypothesisOutput(
        decision="learned_belief",
        basis_entry_version_ids=tuple(
            item.entries[0].entry_version_id for item in trajectories[:11]
        ),
        grounding_trajectory_ids=basis_ids,
        falsification_trajectory_ids=(trajectories[0].trajectory_id,),
        proposal=LearningProposal(
            text="Source context is conditionally associated with reported project status.",
            dimension="cross-system status association",
        ),
        reason="Eleven issued basis trajectories survived an explicit reversal test.",
    )
    basis_entry_ids = tuple(item.entries[0].entry_version_id for item in trajectories[:11])

    legacy = LearningModelOutput(
        decision="transition",
        operation="add",
        owner_object_id=ObjectId("project-01"),
        dimension=scientific.proposal.dimension,
        statement=scientific.proposal.text,
        basis_trajectory_ids=basis_ids,
        basis_entry_version_ids=basis_entry_ids,
        reason=scientific.reason,
    )
    proposal = ShadowLearningProposal(
        candidate_id="eleven-basis-candidate",
        owner_object_id=ObjectId("project-01"),
        dimension=scientific.proposal.dimension,
        statement=scientific.proposal.text,
        basis_trajectory_ids=basis_ids,
        basis_entry_version_ids=basis_entry_ids,
        counterexample_review_digest="f" * 64,
    )

    assert len(scientific.grounding_trajectory_ids) == 11
    assert len(legacy.basis_trajectory_ids) == 11
    assert len(proposal.basis_trajectory_ids) == 11
    assert trajectories[-1].trajectory_id not in scientific.grounding_trajectory_ids


def test_legacy_learning_request_accepts_exactly_two_trajectories() -> None:
    request = LearningModelRequest(
        learning_run_id=RunId("two-trajectory-boundary"),
        trajectories=(_trajectory(1), _trajectory(2)),
        eligible_owner_ids_nearest_first=(ObjectId("project-01"),),
    )

    assert tuple(item.trajectory_id for item in request.trajectories) == (
        "trajectory-01",
        "trajectory-02",
    )


def test_search_merge_at_capacity_preserves_every_original_trajectory() -> None:
    originals = tuple(_trajectory(ordinal) for ordinal in range(1, 13))
    discovered = _trajectory(0)
    request = LearningHypothesisRequest(
        seed_id="full-search-context",
        hypothesis="Project status may vary systematically by source context.",
        why_useful="The pattern may improve future status reconciliation.",
        trajectories=originals,
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId("project-01"),
                object_name="Project 01",
                object_kind="project",
            ),
        ),
    )
    search = LearningSearchRound(
        ordinal=1,
        questions=("Is there a concrete reversal?",),
        trajectories=(discovered,),
        result_digest="e" * 64,
    )
    loop = object.__new__(PostgresScientificLearningLoop)

    merged = loop._merge_search_trajectories(request, search)

    assert merged.trajectories == (discovered, *originals)
    assert LearningHypothesisRequest.model_validate_json(merged.model_dump_json()) == merged


def test_learned_close_uses_a_compact_retirement_proposal() -> None:
    first, second = _trajectory(1), _trajectory(2)

    output = LearningHypothesisOutput(
        decision="learned_belief",
        basis_entry_version_ids=tuple(
            sorted({entry.entry_version_id for case in (first, second) for entry in case.entries})
        ),
        grounding_trajectory_ids=(first.trajectory_id, second.trajectory_id),
        falsification_trajectory_ids=(first.trajectory_id,),
        proposal=LearningProposal(
            text="The prior source-status association is no longer current.",
            dimension="cross-system status association",
            target_entry_version_id="learned-entry-v1",
            retire=True,
        ),
        reason="New observed episodes invalidate the active learned association.",
    )

    assert output.proposal is not None and output.proposal.retire
    assert output.proposal.target_entry_version_id == "learned-entry-v1"
