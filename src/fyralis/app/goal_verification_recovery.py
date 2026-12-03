"""Continue a saved, fully bound verification under a fresh read-only allowance."""

import json
from typing import TYPE_CHECKING, Any, cast

from fyralis.execution import WorkConflict, WorkFrame, WorkRequest
from fyralis.execution.contracts import InvocationInputReference
from fyralis.execution.goal_pursuit import (
    GoalPursuit,
    GoalVerificationContinuation,
    pursuit_digest,
)
from fyralis.execution.handoffs import materialize_handoffs
from fyralis.execution.runner import _matches_check, completion_satisfied, require_step_ready
from fyralis.foundation import PrincipalContext
from fyralis.tools import ToolInvocation, ToolRejected, ToolResult

if TYPE_CHECKING:
    from fyralis.app.goal_pursuit import GoalPursuitCoordinator


def select_verification(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    frame: WorkFrame,
    pursuit_id: str,
) -> GoalVerificationContinuation:
    """Use only the issued plan, typed handoffs, consumed approval and saved results."""
    if (
        frame.request.goal_step is None
        or not frame.plan_history
        or frame.plan_needs_revision
        or frame.deferred_waits
        or frame.has_reservation
    ):
        raise WorkConflict("Restore the exact saved plan before resuming verification")
    completed = {
        frame.invocation_steps.get(result.command_id)
        for result in frame.results
        if result.status == "completed" and result.command_id not in frame.invalidated_commands
    }
    remaining = [step.key for step in frame.plan_history[-1].steps if step.key not in completed]
    if len(remaining) != 1:
        raise WorkConflict("Recovery requires one outstanding step with no prior completed result")
    step = remaining[0]
    require_step_ready(frame, step)
    handoffs = [handoff for handoff in frame.request.handoffs if handoff.target_step == step]
    candidates = {
        (handoff.source_step, handoff.source_tool, handoff.target_tool) for handoff in handoffs
    }
    if len(candidates) != 1:
        raise WorkConflict("The saved verification must bind to a single approved write")
    source_step, writer, verifier = next(iter(candidates))
    if any(
        invocation.tool == verifier and frame.invocation_steps.get(invocation.command_id) == step
        for invocation in frame.invocations
    ):
        raise WorkConflict("The earlier verification attempt must be resolved first")
    results = [
        result
        for result in frame.results
        if result.tool == writer
        and result.status == "completed"
        and result.command_id not in frame.invalidated_commands
        and frame.invocation_steps.get(result.command_id) == source_step
    ]
    if len(results) != 1:
        raise WorkConflict("The verification requires one confirmed written record")
    result = results[0]
    approval = cast(Any, service.host.work)._approval_receipt(p, frame, result)
    if approval is None:
        raise PermissionError("The saved write has no accessible exact approval receipt")
    # The writer's journal pins both the account and its generation at dispatch.
    with service.host.connect() as conn:
        row = conn.execute(
            "SELECT dispatch_authority_json FROM tool_execution.actions "
            "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s AND status='confirmed'",
            (str(p.tenant_id), str(p.principal_id), result.command_id),
        ).fetchone()
    prior = json.loads(row[0])["grant"] if row and row[0] else {}
    grant = service.host.authority.grant(p, verifier)
    if (
        grant is None
        or grant.effect != "read"
        or prior.get("connection_id") != grant.connection_id
        or prior.get("connection_generation") != grant.connection_generation
    ):
        raise PermissionError("The verifier must use the original authorized account")
    request = ToolInvocation(
        command_id="verification:" + pursuit_digest([pursuit_id, frame.request.command_id, step]),
        tool=verifier,
        arguments_json="{}",
    )
    invocation = materialize_handoffs(
        service.host.dispatcher,
        p,
        frame,
        request,
        step,
        tuple(
            InvocationInputReference(
                target_pointer=h.argument_pointer,
                source_command_id=result.command_id,
                output_pointer=h.output_pointer,
            )
            for h in handoffs
        ),
    )
    service.host.work.runner._require_producer_query(frame, step, invocation)
    targets = service.host.dispatcher.verification_targets(
        p,
        invocation,
        resource_ids=frame.request.resource_ids,
    )
    if not targets or targets != {
        resource.resource_id
        for resource in result.resources
        if resource.connection_id == grant.connection_id
        and resource.role in {"target", "destination"}
    }:
        raise PermissionError("The verifier must read the exact written destination")
    checks = [
        check
        for check in frame.request.checks
        if check.tool == verifier and check.resource_ids == targets
    ]
    if not checks or not all(
        check.exact_write is not None
        or (check.pointer == "/verified" and check.equals_json == "true")
        for check in checks
    ):
        raise WorkConflict("The remaining step has no scoped exact verification check")
    return GoalVerificationContinuation(
        work_id=frame.request.command_id,
        work_version=frame.version,
        approved_command_id=result.command_id,
        decision_id=approval.decision_id,
        step_key=step,
        invocation=invocation,
    )


def advance_verification(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    state: GoalPursuit,
    token: str,
    key: str,
) -> GoalPursuit:
    proof = state.verification
    assert proof is not None
    invocation = proof.invocation
    frame = service.host.work.read_saved(p, proof.work_id)
    if select_verification(service, p, frame, state.pursuit_id) != proof:
        raise PermissionError("The issued verification or its approval changed")

    def guard() -> None:
        service.pursuits.renew_claim(p, state.pursuit_id, token)
        current = service.pursuits.read(p, state.pursuit_id)
        service.authorize_pursuit(p, current)
        if (
            current.status != "active"
            or current.phase != "verify"
            or current.verification != proof
            or current.allowance.deadline <= service.host.clock.now()
        ):
            raise ToolRejected("work_stopped", "Verification stopped or its authority changed")
        latest = service.host.work.read_saved(p, proof.work_id)
        if (
            latest.version != frame.version
            or select_verification(service, p, latest, state.pursuit_id) != proof
            or not all(
                item.kind == "goal_next" or service.host.work.input_is_current(p, item)
                for item in latest.inputs
            )
        ):
            raise ToolRejected("inputs_changed", "The saved verification basis changed")

    saved = service.pursuits.receipt(
        p, state.pursuit_id, invocation.command_id, "verification_result"
    )
    if saved is None:
        if (
            service.pursuits.receipt(p, state.pursuit_id, invocation.command_id, "reserved")
            is not None
        ):
            raise WorkConflict("The earlier verification read has no saved result")
        guard()
        service.pursuits.reserve(p, state.pursuit_id, invocation.command_id, "tool")
        result = service.host.dispatcher.invoke(
            p,
            invocation,
            resource_ids=state.grant.resources,
            pre_dispatch=guard,
            input_labels=frame.effective_labels(),
        )
        service.pursuits.change(
            p,
            state.pursuit_id,
            token,
            invocation.command_id,
            "verification_result",
            {},
            payload=result.model_dump(mode="json"),
        )
    else:
        result = ToolResult.model_validate(saved)
    if result.command_id != invocation.command_id or result.tool != invocation.tool:
        raise WorkConflict("Verification receipt does not match the admitted read")
    if result.status != "completed":
        raise WorkConflict(
            result.feedback.message if result.feedback else "Verification requires attention"
        )
    # Apply exactly the predecessor's completion rule to the independent result.
    verified = frame.model_copy(
        update={
            "invocations": (*frame.invocations, invocation),
            "results": (*frame.results, result),
            "invocation_steps": {**frame.invocation_steps, invocation.command_id: proof.step_key},
        }
    )
    checks = tuple(
        check
        for check in frame.request.checks
        if check.tool == invocation.tool and _matches_check(verified, result, check)
    )
    commands = tuple(
        item.command_id
        for item in verified.results
        if item.status == "completed" and item.command_id not in verified.invalidated_commands
    )
    if not checks or not completion_satisfied(verified, commands):
        raise WorkConflict("The independent read did not satisfy the saved verification")
    goal_step = frame.request.goal_step
    assert goal_step is not None
    step = goal_step.model_copy(
        update={
            "pursuit_id": state.pursuit_id,
            "approval_bindings": {},
            "required_results": tuple(
                req.model_copy(update={"producer_step": None})
                for req in goal_step.required_results
                if req.tool == invocation.tool
            ),
        }
    )
    work_id = "goal-step:" + pursuit_digest([state.pursuit_id, invocation.command_id])
    request = WorkRequest(
        command_id=work_id,
        goal_id=state.goal_id,
        goal_version=state.goal_version,
        goal_step=step,
        goal_next_run_id=step.next_run_id,
        planning_required=False,
        outcome=checks[0].description,
        checks=tuple(check.model_copy(update={"exact_write": None}) for check in checks),
        tools=(invocation.tool,),
        resource_ids=state.grant.resources,
        deadline=state.allowance.deadline,
        max_tool_calls=1,
        max_model_calls=0,
    )
    work = service.host.work.store.submit(p, request, labels=frame.effective_labels())
    if work.status == "queued":
        service.host.work.store.command(
            p,
            work_id,
            invocation.command_id,
            work.version,
            {"kind": "verified_recovery"},
            lambda current: current.model_copy(
                update={
                    "status": "completed",
                    "tool_calls": 1,
                    "results": (result,),
                    "invocations": (invocation,),
                    "completion_commands": (invocation.command_id,),
                }
            ),
        )
    elif work.status != "completed" or work.results != (result,):
        raise WorkConflict("The saved verification Work changed")
    return service.pursuits.change(
        p,
        state.pursuit_id,
        token,
        key,
        "verification_completed",
        {
            "phase": "observe",
            "work_id": work_id,
            "step": step,
            "next_run_id": step.next_run_id,
            "inherited_work_id": None,
        },
        payload={"work_id": work_id, "approval_id": proof.decision_id},
    )
