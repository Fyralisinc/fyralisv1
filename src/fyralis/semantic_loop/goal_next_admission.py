"""The same issued-reference gate applies to native and scripted providers."""

from fyralis.semantic_loop.goal_next import (
    GoalNextAction,
    GoalNextAnswer,
    GoalNextGoal,
    GoalNextQuestion,
)
from fyralis.semantic_loop.types import SemanticTurnRequest


def validate_goal_next(details: GoalNextAnswer | None, turn: SemanticTurnRequest) -> None:
    if turn.goal_next_context is None:
        if details is not None:
            raise ValueError("goal_next_not_enabled")
        return
    if details is None:
        raise ValueError("goal_next_required")
    item = details.recommendation
    if item is None:
        return
    if (
        isinstance(item, (GoalNextAction, GoalNextGoal))
        and item.expectation is None
        and item.no_expectation_reason is None
    ):
        raise ValueError("goal_next_expectation_or_exemption_required")
    objects = {o.handle for o in turn.context.resolved_objects}
    objects.update(s.object_handle for s in turn.object_local_states)
    objects.update(o.handle for r in turn.search_results for o in r.results.resolved_objects)
    if not set(item.basis_evidence) <= set(turn.model_evidence_handles):
        raise ValueError("goal_next_evidence_not_issued")
    if isinstance(item, GoalNextQuestion):
        inquiries = {q.investigation_id for q in turn.question_uncertainties if q.investigation_id}
        if (
            not set(item.focus_objects) <= objects
            or not set(item.reviewed_investigation_ids) <= inquiries
        ):
            raise ValueError("goal_next_inquiry_not_issued")
    elif isinstance(item, GoalNextAction):
        entries = {
            e.entry_version_id: e
            for s in turn.object_local_states
            for e in s.entries
            if e.entry_version_id is not None
        }
        capabilities = {key for key, value in entries.items() if value.capability is not None}
        if (
            not set(item.subject_handles) <= objects
            or not set(item.state_entry_version_ids) <= entries.keys()
            or not set(item.capability_entry_version_ids) <= capabilities
            or (
                item.existing_work_state_version_id is not None
                and item.existing_work_state_version_id not in entries
            )
        ):
            raise ValueError("goal_next_state_not_issued")
    elif isinstance(item, GoalNextGoal):
        goals = {g.goal_id for g in turn.goal_next_context.related_goals if g.status == "active"}
        if item.owner_handle not in objects or (
            item.existing_goal_id is not None and item.existing_goal_id not in goals
        ):
            raise ValueError("goal_next_goal_not_issued")
