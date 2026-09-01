from fyralis.foundation import ObjectId, RunId
from fyralis.semantic_loop.learning import (
    LearningModelOutput,
    LearningModelRequest,
    LearningStateEntryVersion,
    LearningTrajectory,
    ShadowLearningProposal,
)
from fyralis.semantic_loop.object_states import ObjectLocalStateCloseDisposition
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    LearningSearchRound,
    LearningTrajectoryAssessment,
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


def _assessment(
    trajectory: LearningTrajectory, *roles: str
) -> LearningTrajectoryAssessment:
    return LearningTrajectoryAssessment.model_validate(
        {
            "trajectory_id": trajectory.trajectory_id,
            "population": "in_scope",
            "roles": roles,
            "out_of_scope_reason": None,
        }
    )


def test_eleven_basis_trajectories_and_one_neutral_cross_active_adapters() -> None:
    trajectories = tuple(_trajectory(ordinal) for ordinal in range(1, 13))
    assessments = (
        _assessment(trajectories[0], "basis", "falsification_test"),
        *tuple(_assessment(item, "basis") for item in trajectories[1:11]),
        _assessment(trajectories[11]),
    )

    scientific = LearningHypothesisOutput(
        decision="learned_belief",
        operation="add",
        owner_object_id=ObjectId("project-01"),
        dimension="cross-system status association",
        statement="Source context is conditionally associated with reported project status.",
        population_scope="Projects with contemporaneous reports from distinct systems.",
        condition="The report comes from a workflow-proximate system.",
        comparison="The report comes from an external or governance-facing system.",
        outcome="Workflow-proximate reports are more operationally specific.",
        trajectory_assessments=assessments,
        falsification_target="A comparable project with the opposite directional separation.",
        falsification_result="survived",
        predictive_or_interpretive_value=(
            "Source position is a useful but provisional reconciliation variable."
        ),
        reason="Eleven issued basis trajectories survived an explicit reversal test.",
    )
    basis_ids = tuple(
        item.trajectory_id for item in assessments if "basis" in item.roles
    )
    basis_entry_ids = tuple(item.entries[0].entry_version_id for item in trajectories[:11])

    legacy = LearningModelOutput(
        decision="transition",
        operation="add",
        owner_object_id=ObjectId("project-01"),
        dimension=scientific.dimension,
        statement=scientific.statement,
        basis_trajectory_ids=basis_ids,
        basis_entry_version_ids=basis_entry_ids,
        reason=scientific.reason,
    )
    proposal = ShadowLearningProposal(
        candidate_id="eleven-basis-candidate",
        owner_object_id=ObjectId("project-01"),
        dimension=scientific.dimension,
        statement=scientific.statement,
        basis_trajectory_ids=basis_ids,
        basis_entry_version_ids=basis_entry_ids,
        counterexample_review_digest="f" * 64,
    )

    assert len(scientific.trajectory_assessments) == 12
    assert len(legacy.basis_trajectory_ids) == 11
    assert len(proposal.basis_trajectory_ids) == 11
    assert scientific.trajectory_assessments[-1].roles == ()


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
        population_scope="Projects with cross-system status reports.",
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

    assert merged.trajectories == originals


def test_learned_close_keeps_model_facing_statement_null() -> None:
    first, second = _trajectory(1), _trajectory(2)

    output = LearningHypothesisOutput(
        decision="learned_belief",
        operation="close",
        owner_object_id=ObjectId("project-01"),
        dimension="cross-system status association",
        statement=None,
        target_entry_version_id="learned-entry-v1",
        population_scope="Projects with contemporaneous cross-system status reports.",
        condition="The prior source-status association remains applicable.",
        comparison="The newer observed population no longer exhibits that association.",
        outcome="The prior learned association is no longer current.",
        trajectory_assessments=(
            _assessment(first, "basis", "falsification_test"),
            _assessment(second, "basis"),
        ),
        falsification_target="A new independent episode that restores the association.",
        falsification_result="weakened",
        predictive_or_interpretive_value=(
            "Closing the belief prevents an obsolete source prior from guiding reconciliation."
        ),
        close_disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
        close_reason="The observed association no longer holds in the current population.",
        reason="New observed episodes invalidate the active learned association.",
    )

    assert output.operation == "close"
    assert output.statement is None
