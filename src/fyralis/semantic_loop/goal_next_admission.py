"""The same issued-reference gate applies to native and scripted providers."""

import json

from fyralis.foundation import declared_schema_at
from fyralis.semantic_loop.goal_next import (
    GoalNextAction,
    GoalNextAnswer,
    GoalNextContext,
    GoalNextGoal,
    GoalNextQuestion,
    GoalNextRecommendation,
)
from fyralis.semantic_loop.types import SemanticTurnRequest


class GoalNextAdmissionError(ValueError):
    """A native, static rule code safe to return as bounded correction feedback."""

    def __init__(self, code: str, correction: str | None = None) -> None:
        super().__init__(code)
        self.correction = correction or code


def validate_goal_next_execution_choice(
    item: GoalNextRecommendation, context: GoalNextContext
) -> None:
    """Validate the host's executing offer; advisory proposals keep their wider contract."""
    operations = context.operations
    if operations is None:
        return
    if isinstance(item, (GoalNextAction, GoalNextQuestion)) and item.required_tool_outputs:
        read_only = isinstance(item, GoalNextQuestion)
        tools = {
            (tool.tool_id, tool.version): tool
            for tool in operations.tools
            if not read_only or tool.effect == "read"
        }
        for requirement in item.required_tool_outputs:
            tool = tools.get((requirement.tool_id, requirement.version))
            schema = tool.output_schema if tool is not None else None
            try:
                if schema is None:
                    raise ValueError("This tool/version is outside the current route")
                declared_schema_at(schema, requirement.pointer)
            except (KeyError, TypeError, ValueError) as error:
                message = (
                    f"goal_next_tool_output_not_offered: {requirement.tool_id} v{requirement.version} "
                    f"does not offer {requirement.pointer!r}. Choose useful work supported by "
                    "the current output schemas, or report an essential missing prerequisite."
                )
                raise GoalNextAdmissionError(message) from error
            if requirement.query:
                try:
                    if tool is None or tool.input_schema is None:
                        raise ValueError("This tool has no issued argument schema")
                    if len({term.pointer for term in requirement.query}) != len(requirement.query):
                        raise ValueError("Bind each required argument once")
                    for term in requirement.query:
                        declared_schema_at(tool.input_schema, term.pointer)
                        json.dumps(json.loads(term.value_json), allow_nan=False)
                except (KeyError, TypeError, ValueError) as error:
                    raise GoalNextAdmissionError(
                        "goal_next_query_not_offered",
                        "Use issued input fields and valid JSON values for the exact lookup scope.",
                    ) from error
    if isinstance(item, GoalNextAction):
        if "action" not in operations.handoffs:
            raise GoalNextAdmissionError(
                "goal_next_handoff_unavailable",
                "Action execution is not offered. Choose an offered handoff "
                "or report no supported Next.",
            )
        if item.existing_work_state_version_id is not None or item.existing_work_status is not None:
            raise GoalNextAdmissionError(
                "goal_next_existing_work_not_resumable",
                "An existing-work State reference cannot resume native Work. "
                "Keep both existing_work "
                "fields null and select a supported fresh step or inspect the existing work.",
            )
        if item.execution is None and not operations.oneoff_available:
            raise GoalNextAdmissionError(
                "goal_next_oneoff_unavailable",
                "Oneoff execution is unavailable. Select an issued saved execution binding, "
                "another offered handoff, or report no supported Next.",
            )
        if item.execution is not None and item.execution not in context.execution_bindings:
            raise GoalNextAdmissionError(
                "goal_next_execution_not_issued",
                "Select only an exact execution binding in this current host offer.",
            )
    elif isinstance(item, GoalNextQuestion):
        if item.purpose not in operations.handoffs:
            raise GoalNextAdmissionError(
                "goal_next_handoff_unavailable",
                "This Question purpose has no offered execution route. Select an offered Action "
                "or Question purpose, or report no supported Next.",
            )
        if item.purpose == "factual" and not (
            item.required_tool_outputs or operations.oneoff_available
        ):
            raise GoalNextAdmissionError(
                "goal_next_oneoff_unavailable",
                "Select an exact offered read with its requested output fields and lookup "
                "arguments, or report no supported Next.",
            )
        if item.purpose == "owner_choice":
            if item.decision_request is None:
                raise GoalNextAdmissionError(
                    "goal_next_owner_choice_request_required",
                    "Owner choice needs a non-null Decision request with an exact issued "
                    "authority, "
                    "matching scope and grounded options. Otherwise choose another supported Next.",
                )
            requested = item.decision_request
            if not any(
                authority.authority_binding_id == requested.authority_binding_id
                and authority.required_scope == requested.required_scope
                for authority in context.decision_authorities
            ):
                raise GoalNextAdmissionError(
                    "goal_next_decision_authority_not_issued",
                    "Use an exact issued Decision authority with its matching required scope.",
                )
    elif isinstance(item, GoalNextGoal):
        if item.existing_goal_id is None:
            raise GoalNextAdmissionError(
                "goal_next_managed_goal_required",
                "This pursuit cannot create and execute a child Goal. Choose an offered factual "
                "Question, an Action, or an eligible independently admitted existing Goal.",
            )
        active = {goal.goal_id for goal in context.related_goals if goal.status == "active"}
        if (
            "managed_goal" not in operations.handoffs
            or item.existing_goal_id not in (operations.managed_goal_ids or ())
            or item.existing_goal_id not in active
        ):
            raise GoalNextAdmissionError(
                "goal_next_managed_goal_not_eligible",
                "Select only an active related Goal listed in operations.managed_goal_ids. "
                "Otherwise use a supported Action or Question; do not create an unmanaged child.",
            )


def _action_is_read_only_inquiry(item: GoalNextAction) -> bool:
    statement = " ".join(item.statement.lower().split())
    intended_effect = " ".join(item.intended_effect.lower().split())
    rationale = " ".join(item.rationale.lower().split())
    constraints = " ".join(item.constraints.lower().split())
    exemption = " ".join((item.no_expectation_reason or "").lower().split())
    explicit_read_only_inquiry = "read-only" in constraints and any(
        marker in " ".join((statement, intended_effect, rationale, constraints, exemption))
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
            raise GoalNextAdmissionError("goal_next_not_enabled")
        return
    if details is None:
        raise GoalNextAdmissionError("goal_next_required")
    item = details.recommendation
    if item is None:
        return
    validate_goal_next_execution_choice(item, turn.goal_next_context)
    if isinstance(item, GoalNextAction) and (
        (item.existing_work_state_version_id is None) != (item.existing_work_status is None)
    ):
        raise GoalNextAdmissionError("Existing work reference and status must be supplied together")
    if (
        isinstance(item, (GoalNextAction, GoalNextGoal))
        and item.expectation is None
        and item.no_expectation_reason is None
    ):
        raise GoalNextAdmissionError("goal_next_expectation_or_exemption_required")
    if isinstance(item, (GoalNextAction, GoalNextGoal)):
        condition_ids = {value.condition_id for value in turn.goal_next_context.gap_conditions}
        if condition_ids and (
            not item.target_condition_ids or not set(item.target_condition_ids) <= condition_ids
        ):
            raise GoalNextAdmissionError("goal_next_condition_not_issued")
    objects = {o.handle for o in turn.context.resolved_objects}
    objects.update(s.object_handle for s in turn.object_local_states)
    objects.update(o.handle for r in turn.search_results for o in r.results.resolved_objects)
    if not set(item.basis_evidence) <= set(turn.model_evidence_handles):
        raise GoalNextAdmissionError("goal_next_evidence_not_issued")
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
                raise GoalNextAdmissionError("goal_next_decision_authority_not_issued")
        inquiries = {q.investigation_id for q in turn.question_uncertainties if q.investigation_id}
        if (
            not set(item.focus_objects) <= objects
            or not set(item.reviewed_investigation_ids) <= inquiries
        ):
            raise GoalNextAdmissionError("goal_next_inquiry_not_issued")
    elif isinstance(item, GoalNextAction):
        if (
            item.execution is not None
            and item.execution not in turn.goal_next_context.execution_bindings
        ):
            raise GoalNextAdmissionError("goal_next_execution_not_issued")
        if (
            item.execution not in turn.goal_next_context.execution_bindings
            and _action_is_read_only_inquiry(item)
        ):
            raise GoalNextAdmissionError("goal_next_action_is_read_only_inquiry")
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
            raise GoalNextAdmissionError("goal_next_state_not_issued")
    elif isinstance(item, GoalNextGoal):
        goals = {g.goal_id for g in turn.goal_next_context.related_goals if g.status == "active"}
        if item.owner_handle not in objects or (
            item.existing_goal_id is not None and item.existing_goal_id not in goals
        ):
            raise GoalNextAdmissionError("goal_next_goal_not_issued")
    if (
        isinstance(item, (GoalNextAction, GoalNextGoal))
        and turn.goal_next_context.operations is not None
        and item.expectation is None
    ):
        raise GoalNextAdmissionError("goal_next_pursuit_expectation_required")
