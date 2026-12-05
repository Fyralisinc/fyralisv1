"""Continue a saved, fully bound verification from its native Work receipts."""

import json
from typing import TYPE_CHECKING, Any, cast

from pydantic import ValidationError

from fyralis.execution import CompletionCheck, WorkConflict, WorkFrame, WorkRequest
from fyralis.execution import InvocationInputReference
from fyralis.execution import GoalPursuit, GoalVerificationContinuation, pursuit_digest
from fyralis.execution import json_pointer, materialize_handoffs
from fyralis.execution import (
    matches_completion_check as _matches_check,
    completion_satisfied,
    require_step_ready,
    settle_exact_checks,
)
from fyralis.foundation import PrincipalContext, PursuitDispatchDenied
from fyralis.foundation import declared_null_is_value
from fyralis.providers import current_pursuit_id
from fyralis.tools import ToolInvocation, ToolRejected, ToolResult, canonical_json

if TYPE_CHECKING:
    from fyralis.app.goal_pursuit import GoalPursuitCoordinator
    from fyralis.app.goal_work import GoalWorkService


def settle_saved_read(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    frame: WorkFrame,
) -> WorkFrame:
    """Settle a complete saved read under renewed scope, without dispatching."""
    step = frame.request.goal_step
    if (
        step is None
        or frame.status != "needs_attention"
        or frame.has_reservation
        or frame.phase not in {"idle", "model_reserved"}
        or frame.wait
        or frame.deferred_waits
        or not frame.plan_history
        or frame.plan_needs_revision
        or frame.decision_receipts
        or frame.request.maintenance is not None
        or any(r.status == "uncertain" for r in frame.results)
    ):
        raise WorkConflict("Saved read settlement requires a stopped, quiescent read plan")
    scope = frozenset(frame.request.tools)
    if any(invocation.tool not in scope for invocation in frame.invocations):
        raise WorkConflict("Saved read settlement cannot carry other operations")
    offered = {
        tool.tool: tool
        for tool in service.host.dispatcher.discover(p, refs=scope)
        if tool.effect == "read"
    }
    if set(offered) != scope:
        raise PermissionError("Saved Work is not entirely covered by current read authority")
    invocations = {item.command_id: item for item in frame.invocations}
    accepted = {}
    for result in frame.results:
        if result.status != "completed" or result.command_id in frame.invalidated_commands:
            continue
        invocation = invocations[result.command_id]
        if not service.host.dispatcher.result_is_current(
            p,
            invocation,
            result,
            resource_ids=frame.request.resource_ids,
        ):
            raise WorkConflict("The saved read is no longer current")
        source = offered[result.tool]
        schema = json.loads(source.output_schema_json)
        data = json.loads(result.data_json or "null")
        pointers = []
        for requirement in step.required_results:
            if (requirement.tool, requirement.connection_id) != (source.tool, source.connection_id):
                continue
            try:
                if (
                    declared_null_is_value(schema, requirement.pointer)
                    and json_pointer(data, requirement.pointer) is None
                ):
                    pointers.append(requirement.pointer)
            except (KeyError, TypeError, ValueError):
                continue
        if pointers:
            accepted[result.command_id] = tuple(dict.fromkeys(pointers))
    settled = settle_exact_checks(
        frame.model_copy(
            update={
                "status": "running",
                "phase": "idle",
                "accepted_nulls": accepted,
            }
        ),
        checked_read=True,
    )
    if settled.status != "completed":
        raise WorkConflict("The saved read does not satisfy the exact issued plan")
    return settled


def select_verification(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    frame: WorkFrame,
    pursuit_id: str,
    *,
    exact_only: bool = False,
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
        verification_inputs(frame, step, result.command_id),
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
        (check.exact_write is not None and check.exact_write.write_tool == writer)
        or (not exact_only and check.pointer == "/verified" and check.equals_json == "true")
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


def verification_inputs(
    frame: WorkFrame,
    step: str,
    command_id: str,
) -> tuple[InvocationInputReference, ...]:
    return tuple(
        InvocationInputReference(
            target_pointer=handoff.argument_pointer,
            source_command_id=command_id,
            output_pointer=handoff.output_pointer,
        )
        for handoff in frame.request.handoffs
        if handoff.target_step == step
    )


def compiled_verification(
    service: "GoalWorkService",
    p: PrincipalContext,
    frame: WorkFrame,
) -> WorkFrame | None:
    """Reserve or revalidate the exact next read on its existing Work and allowance."""
    step = frame.request.goal_step
    pending = frame.pending
    if pending is not None:
        if not pending.command_id.startswith("verification:"):
            return None
        command = pending.command_id
        # Selection uses the issued plan before this reservation. Rebuild just
        # that view to recheck approval, provider account and exact arguments.
        basis = frame.model_copy(
            update={
                "phase": "idle",
                "pending": None,
                "invocations": tuple(i for i in frame.invocations if i.command_id != command),
                "invocation_steps": {
                    k: v for k, v in frame.invocation_steps.items() if k != command
                },
                "invocation_sources": {
                    k: v for k, v in frame.invocation_sources.items() if k != command
                },
            }
        )
    else:
        basis = frame
    try:
        if (
            step is None
            or frame.status != "running"
            or basis.phase != "idle"
            or basis.has_reservation
            or frame.wait
            or not any(
                check.exact_write is not None and check.key not in frame.verified_checks
                for check in frame.request.checks
            )
        ):
            if pending is None:
                return None
            raise WorkConflict("The exact verification reservation lost its issued step")
        if current_pursuit_id() != step.pursuit_id:
            raise WorkConflict("The exact verification requires its current Goal allowance")
        proof = select_verification(service, p, basis, step.pursuit_id, exact_only=True)
        invocation = proof.invocation
        inputs = verification_inputs(basis, proof.step_key, proof.approved_command_id)
        pursuit = service.pursuits.read(p, step.pursuit_id)
        if (
            pursuit.status != "active"
            or pursuit.phase != "execute"
            or pursuit.work_id != frame.request.command_id
            or pursuit.step != step
        ):
            raise PursuitDispatchDenied(
                "The exact verification is no longer active", reason="stopped"
            )
        if pursuit.allowance.unsettled:
            raise PursuitDispatchDenied(
                "Usage for an earlier model request is unsettled",
                reason="unsettled",
            )
        if pending is not None:
            if (
                pending != invocation
                or frame.active_step_key != proof.step_key
                or frame.invocation_steps.get(pending.command_id) != proof.step_key
                or frame.invocation_sources.get(pending.command_id) != inputs
                or pending not in frame.invocations
            ):
                raise WorkConflict("The exact verification reservation changed")
            return frame
        runner = service.host.work.runner
        runner.require_retry_ready(frame, invocation)
        try:
            runner.require_readback_capacity(p, frame, (invocation,))
        except ToolRejected as error:
            if error.feedback.code == "verification_allowance":
                raise PursuitDispatchDenied(error.feedback.message, reason="tool_limit") from None
            raise
    except PursuitDispatchDenied:
        raise
    except (WorkConflict, PermissionError, ToolRejected, ValueError):
        if pending is not None:
            raise ToolRejected(
                "verification_route_changed",
                "Refresh the current approval, account and source for this exact verification.",
            ) from None
        return None
    return frame.model_copy(
        update={
            "pending": invocation,
            "phase": "tool_reserved",
            "tool_calls": frame.tool_calls + 1,
            "invocations": (*frame.invocations, invocation),
            "active_step_key": proof.step_key,
            "invocation_steps": {**frame.invocation_steps, invocation.command_id: proof.step_key},
            "invocation_sources": {**frame.invocation_sources, invocation.command_id: inputs},
            "inspection_reads": (),
        }
    )


def with_verification_read(
    frame: WorkFrame,
    invocation: ToolInvocation,
    result: ToolResult,
    step_key: str,
) -> WorkFrame:
    return frame.model_copy(
        update={
            "invocations": (*frame.invocations, invocation),
            "results": (*frame.results, result),
            "invocation_steps": {**frame.invocation_steps, invocation.command_id: step_key},
        }
    )


def saved_verification_result(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    state: GoalPursuit,
) -> ToolResult | None:
    proof = state.verification
    assert proof is not None
    saved = service.pursuits.receipt(
        p,
        state.pursuit_id,
        proof.invocation.command_id,
        "verification_result",
    )
    if saved is None:
        return None
    try:
        return ToolResult.model_validate_json(canonical_json(saved))
    except ValidationError as error:
        raise WorkConflict("The saved verification result is invalid") from error


def verified_read_checks(
    frame: WorkFrame,
    proof: GoalVerificationContinuation,
    result: ToolResult,
) -> tuple[CompletionCheck, ...]:
    invocation = proof.invocation
    if result.command_id != invocation.command_id or result.tool != invocation.tool:
        raise WorkConflict("Verification receipt does not match the admitted read")
    if result.status != "completed":
        raise WorkConflict(
            result.feedback.message if result.feedback else "Verification requires attention"
        )
    verified = with_verification_read(frame, invocation, result, proof.step_key)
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
    return checks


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

    result = saved_verification_result(service, p, state)
    if result is None:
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
        guard()
    # Apply exactly the predecessor's completion rule to the independent result.
    checks = verified_read_checks(frame, proof, result)
    step = frame.request.goal_step.model_copy(
        update={
            "pursuit_id": state.pursuit_id,
            "approval_bindings": {},
            "required_results": tuple(
                req.model_copy(update={"producer_step": None})
                for req in frame.request.goal_step.required_results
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
