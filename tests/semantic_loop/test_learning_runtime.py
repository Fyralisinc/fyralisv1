import pytest

from fyralis.foundation import ObjectId, RunId
from fyralis.semantic_loop.learning import (
    LearningModelOutput,
    LearningModelRequest,
    LearningStateEntryVersion,
    LearningTrajectory,
    ShadowLearningProposal,
    ShadowLearningReceipt,
)


def test_learning_model_output_canonicalizes_set_like_references() -> None:
    output = LearningModelOutput(
        decision="transition",
        operation="add",
        dimension="qualified pattern",
        statement="A qualified pattern.",
        owner_object_id=ObjectId("workflow"),
        basis_trajectory_ids=("trajectory-z", "trajectory-a"),
        basis_entry_version_ids=("entry-z", "entry-a"),
        counterexample_trajectory_ids=("trajectory-y", "trajectory-b"),
        reason="Two independent episodes support the pattern.",
    )

    assert output.basis_trajectory_ids == ("trajectory-a", "trajectory-z")
    assert output.basis_entry_version_ids == ("entry-a", "entry-z")
    assert output.counterexample_trajectory_ids == ("trajectory-b", "trajectory-y")


def test_learning_model_output_still_rejects_duplicate_references() -> None:
    with pytest.raises(ValueError, match="references must be unique"):
        LearningModelOutput(
            decision="transition",
            operation="add",
            dimension="qualified pattern",
            statement="A qualified pattern.",
            owner_object_id=ObjectId("workflow"),
            basis_trajectory_ids=("trajectory-a", "trajectory-a"),
            basis_entry_version_ids=("entry-a", "entry-b"),
            reason="Two independent episodes support the pattern.",
        )


def test_learning_contract_accepts_two_trajectories_and_twelve_basis_episodes() -> None:
    trajectories = tuple(
        LearningTrajectory(
            trajectory_id=f"trajectory-{ordinal:02d}",
            episode_id=f"episode-{ordinal:02d}",
            access_scope_digest="0" * 64,
            entries=(
                LearningStateEntryVersion(
                    object_id=ObjectId(f"project-{ordinal:02d}"),
                    state_version=1,
                    state_effect_digest=f"{ordinal:064x}",
                    entry_version_id=f"entry-{ordinal:02d}-v1",
                    dimension="current state",
                    statement=f"Project {ordinal} State.",
                ),
            ),
        )
        for ordinal in range(1, 13)
    )

    request = LearningModelRequest(
        learning_run_id=RunId("learning-two-trajectory-contract"),
        trajectories=trajectories[:2],
        eligible_owner_ids_nearest_first=(ObjectId("workflow"),),
    )
    output = LearningModelOutput(
        decision="transition",
        operation="add",
        dimension="qualified pattern",
        statement="A qualified pattern across twelve independent episodes.",
        owner_object_id=ObjectId("workflow"),
        basis_trajectory_ids=tuple(item.trajectory_id for item in trajectories),
        basis_entry_version_ids=tuple(item.entries[0].entry_version_id for item in trajectories),
        reason="All twelve independent episodes support the bounded pattern.",
    )

    assert len(request.trajectories) == 2
    assert len(output.basis_trajectory_ids) == 12
    assert (
        "maxItems"
        not in (ShadowLearningProposal.model_json_schema()["properties"]["basis_trajectory_ids"])
    )
    assert (
        "maximum"
        not in (
            ShadowLearningReceipt.model_json_schema()["properties"]["independent_episode_count"][
                "anyOf"
            ][0]
        )
    )
