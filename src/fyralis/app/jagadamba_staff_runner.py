"""Local decision maker for exact, host-issued Jagadamba staff workflows."""

import json

from pydantic import JsonValue

from fyralis.app.staff_question_work import INPUT_PREFIX, READ, SEND, ReplySource, SentQuestion
from fyralis.execution import (
    InvocationInputReference,
    WorkDecision,
    WorkFrame,
    WorkPlan,
    WorkPlanStep,
    operation_id,
)
from fyralis.tools import ToolInvocation, ToolRejected, ToolResult, canonical_json


def _argument_name(pointer: str) -> str:
    name = pointer.removeprefix("/")
    if name == pointer or not name or "/" in name:
        raise ToolRejected(
            "preset_argument_shape", "Use a whole typed field in the installed method."
        )
    return name.replace("~1", "/").replace("~0", "~")


def _require_staff_reply(frame: WorkFrame, sent: ToolResult) -> None:
    question = SentQuestion.model_validate_json(sent.data_json or "null")
    for item in frame.inputs:
        if item.kind != "evidence" or not item.key.startswith(INPUT_PREFIX):
            continue
        reply = ReplySource.model_validate_json(item.content_json)
        if (reply.question_id, reply.recipient, reply.owner_id, reply.case_id) == (
            question.native_id,
            question.recipient,
            question.owner_id,
            question.case_id,
        ):
            return
    raise ToolRejected(
        "staff_reply_required", "Wait for the signed reply to the addressed question."
    )


def staff_workflow_decision(frame: WorkFrame) -> WorkDecision:
    """Choose the next fixed decision after the host verifies the native preparation."""
    request = frame.request
    if (
        not request.planning_required
        or request.maintenance is not None
        or request.goal_step is not None
        or not request.step_bindings
        or any(len(step.tools) != 1 for step in request.step_bindings)
    ):
        raise ToolRejected("preset_plan_shape", "Use the exact installed one-off staff method.")

    if not frame.plan_history or frame.plan_needs_revision:
        dependencies = {step.step_key: step.depends_on for step in request.step_requirements}
        for handoff in request.handoffs:
            previous = dependencies.get(handoff.target_step, ())
            dependencies[handoff.target_step] = tuple(
                dict.fromkeys((*previous, handoff.source_step))
            )
        return WorkDecision(
            kind="plan",
            plan=WorkPlan(
                version=frame.plan_history[-1].version + 1 if frame.plan_history else 1,
                reason="Follow the approved staff method and verify the saved result.",
                steps=tuple(
                    WorkPlanStep(
                        key=step.key,
                        action=step.tools[0].tool_id,
                        depends_on=dependencies.get(step.key, ()),
                    )
                    for step in request.step_bindings
                ),
                completion_keys=tuple(check.key for check in request.checks),
            ),
        )

    current = {
        frame.invocation_steps.get(result.command_id): result
        for result in frame.results
        if result.command_id not in frame.invalidated_commands
    }
    step = next(
        (
            step
            for step in request.step_bindings
            if (step.key not in current or current[step.key].status != "completed")
        ),
        None,
    )
    if step is None:
        return WorkDecision(
            kind="complete",
            evidence_commands=tuple(current[step.key].command_id for step in request.step_bindings),
        )

    prior = current.get(step.key)
    if prior is not None and (
        prior.status != "rejected"
        or prior.feedback is None
        or prior.feedback.code not in {"read_interrupted", "live_basis_changed"}
    ):
        raise ToolRejected(
            "preset_step_unsettled",
            "Review the saved result before running this staff method again.",
        )
    tool = step.tools[0]
    arguments: dict[str, JsonValue] = {
        _argument_name(rule.pointer): json.loads(rule.equals_json)
        for rule in request.argument_constraints
        if rule.step_key == step.key and rule.tool == tool
    }
    references = []
    for handoff in request.handoffs:
        if handoff.target_step != step.key or handoff.target_tool != tool:
            continue
        source = current.get(handoff.source_step)
        if source is None or source.tool != handoff.source_tool or source.status != "completed":
            raise ToolRejected(
                "preset_handoff_pending", "Refresh the fixed method's earlier result."
            )
        if tool == READ and source.tool == SEND and handoff.argument_pointer == "/question_id":
            _require_staff_reply(frame, source)
        arguments[_argument_name(handoff.argument_pointer)] = None
        references.append(
            InvocationInputReference(
                target_pointer=handoff.argument_pointer,
                source_command_id=source.command_id,
                output_pointer=handoff.output_pointer,
            )
        )
    return WorkDecision(
        kind="invoke",
        step_key=step.key,
        invocation=ToolInvocation(
            tool=tool,
            command_id=operation_id(
                request.command_id, f"staff-workflow:{step.key}:{frame.tool_calls}"
            ),
            arguments_json=canonical_json(arguments),
        ),
        input_references=tuple(references),
    )
