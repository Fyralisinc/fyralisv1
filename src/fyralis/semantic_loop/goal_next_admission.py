"""The same issued-reference gate applies to native and scripted providers."""

from fyralis.semantic_loop.goal_next import (
    GoalNextAction,
    GoalNextAnswer,
    GoalNextGoal,
    GoalNextQuestion,
)
from fyralis.semantic_loop.types import SemanticTurnRequest


def _action_is_read_only_inquiry(item: GoalNextAction) -> bool:
    statement = " ".join(item.statement.lower().split())
    intended_effect = " ".join(item.intended_effect.lower().split())
    rationale = " ".join(item.rationale.lower().split())
    constraints = " ".join(item.constraints.lower().split())
    explicit_read_only_inquiry = "read-only" in constraints and any(
        marker in " ".join((statement, intended_effect, rationale, constraints))
        for marker in (
            "question",
            "inquiry",
            "status determination",
            "establish the current status",
        )
    )
    status_discovery = any(
        marker in statement
        for marker in (
            "establish current status",
            "establish the current status",
            "determine current status",
            "determine the current status",
        )
    ) and any(
        marker in intended_effect for marker in ("resolve which", "determine which", "whether")
    )
    return explicit_read_only_inquiry or status_discovery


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
    if isinstance(item, GoalNextAction) and (
        (item.existing_work_state_version_id is None) != (item.existing_work_status is None)
    ):
        raise ValueError("Existing work reference and status must be supplied together")
    if (
        isinstance(item, (GoalNextAction, GoalNextGoal))
        and item.expectation is None
        and item.no_expectation_reason is None
    ):
        raise ValueError("goal_next_expectation_or_exemption_required")
    if isinstance(item, (GoalNextAction, GoalNextGoal)):
        condition_ids = {value.condition_id for value in turn.goal_next_context.gap_conditions}
        if condition_ids and (
            not item.target_condition_ids or not set(item.target_condition_ids) <= condition_ids
        ):
            raise ValueError("goal_next_condition_not_issued")
    objects = {o.handle for o in turn.context.resolved_objects}
    objects.update(s.object_handle for s in turn.object_local_states)
    objects.update(o.handle for r in turn.search_results for o in r.results.resolved_objects)
    if not set(item.basis_evidence) <= set(turn.model_evidence_handles):
        raise ValueError("goal_next_evidence_not_issued")
    if isinstance(item, GoalNextQuestion):
        if item.decision_request is not None:
            request = item.decision_request
            issued = {
                a.authority_binding_id: a for a in turn.goal_next_context.decision_authorities
            }
            authority = issued.get(request.authority_binding_id)
            if (
                item.purpose != "owner_choice"
                or authority is None
                or authority.required_scope != request.required_scope
            ):
                raise ValueError("goal_next_decision_authority_not_issued")
        inquiries = {q.investigation_id for q in turn.question_uncertainties if q.investigation_id}
        if (
            not set(item.focus_objects) <= objects
            or not set(item.reviewed_investigation_ids) <= inquiries
        ):
            raise ValueError("goal_next_inquiry_not_issued")
    elif isinstance(item, GoalNextAction):
        if item.execution is not None and item.execution not in turn.goal_next_context.execution_bindings:
            raise ValueError("goal_next_execution_not_issued")
        if _action_is_read_only_inquiry(item):
            raise ValueError("goal_next_action_is_read_only_inquiry")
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
