"""Resolve authorized native Work checks for assessment and Goal closure."""

import json
from typing import TYPE_CHECKING

from fyralis.evidence import Evidence
from fyralis.execution import WorkFrame, WorkNotFound
from fyralis.execution import GoalPursuit
from fyralis.execution import json_pointer
from fyralis.execution import verified_write_for_check
from fyralis.foundation import EvidenceId, PrincipalContext
from fyralis.semantic_loop import GoalSuccessCriterion, GoalWorkProof, GoalWorkReadProof
from fyralis.tools import ToolInvocation, ToolRejected, ToolResult, canonical_json

if TYPE_CHECKING:
    from fyralis.app.goal_pursuit import GoalPursuitCoordinator


def is_work_verification(original: Evidence) -> bool:
    candidate = original.candidate
    return (
        candidate.author_locator == "fyralis:native-work-result:v1"
        and str(candidate.source_instance_id).startswith("goal-work-results:")
        and json.loads(candidate.content).get("record_role") == "native_verification"
    )


def current_assessment_inputs(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    state: GoalPursuit,
    ids: tuple[EvidenceId, ...],
) -> tuple[tuple[Evidence, ...], dict[EvidenceId, ToolInvocation]]:
    originals = service.runtime.evidence.get_many(p.tenant_id, tuple(dict.fromkeys(ids)), p)
    by_id = {item.evidence_id: item for item in originals}
    if not set(ids) <= by_id.keys():
        raise PermissionError("Goal assessment original is inaccessible")
    verified = verified_native_results(service, p, state, originals)
    lookups = {
        identifier: next(
            invocation
            for invocation in frame.invocations
            if invocation.command_id == result.command_id
        )
        for identifier, (frame, result) in verified.items()
    }
    selected = tuple(
        by_id[identifier]
        for identifier in dict.fromkeys(ids)
        if not is_work_verification(by_id[identifier]) or identifier in lookups
    )
    return selected, lookups


def verified_native_results(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    state: GoalPursuit,
    observations: tuple[Evidence, ...],
) -> dict[EvidenceId, tuple[WorkFrame, ToolResult]]:
    from fyralis.app.goal_work import observation_source

    candidates = tuple(item for item in observations if is_work_verification(item))
    if not candidates:
        return {}
    runs = {
        run.pursuit_id
        for run in service.pursuits.read_lineage(p, state.pursuit_id)
        if run.admission_number <= state.admission_number
    }
    read_tools = {binding.ref for binding in service.host.bindings if binding.effect == "read"}
    frames: dict[str, WorkFrame] = {}
    verified = {}
    for original in candidates:
        try:
            candidate = original.candidate
            payload = json.loads(candidate.content)
            work_id = payload["work_id"]
            if candidate.source_instance_id != observation_source(work_id):
                continue
            if work_id not in frames:
                frames[work_id] = service.host.work.read_saved(p, work_id)
            frame = frames[work_id]
            step = frame.request.goal_step
            if (
                frame.status != "completed"
                or step is None
                or (step.goal_id, step.goal_version) != (state.goal_id, state.goal_version)
                or step.pursuit_id not in runs
            ):
                continue
            result = next(
                item
                for item in frame.results
                if item.command_id == candidate.source_item_key
                and item.command_id in frame.completion_commands
                and item.command_id not in frame.invalidated_commands
                and item.status == "completed"
                and item.tool in read_tools
            )
            if payload["result"] == result.model_dump(mode="json") and service.observations_current(
                p, frame, (original.evidence_id,)
            ):
                verified[original.evidence_id] = (frame, result)
        except (
            KeyError,
            TypeError,
            ValueError,
            StopIteration,
            PermissionError,
            WorkNotFound,
            ToolRejected,
        ):
            continue
    return verified


def work_criterion_witness(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    state: GoalPursuit,
    criterion: GoalSuccessCriterion,
    observations: tuple[Evidence, ...],
    verified: dict[EvidenceId, tuple[WorkFrame, ToolResult]],
) -> Evidence | None:
    proof = criterion.work_proof
    assert proof is not None
    for original in observations:
        pair = verified.get(original.evidence_id)
        if pair is None:
            continue
        frame, result = pair
        if {(item.connection_id, item.resource_id) for item in result.resources} != {
            (proof.connection_id, proof.resource_id)
        }:
            continue
        try:
            if criterion.requires_current_state:
                lookup = next(
                    item for item in frame.invocations if item.command_id == result.command_id
                )
                if not service.host.dispatcher.result_is_current(
                    p,
                    lookup,
                    result,
                    require_source_freshness=True,
                ):
                    continue
            if isinstance(proof, GoalWorkReadProof):
                if criterion.occurred_by is not None and result.observed_at > criterion.occurred_by:
                    continue
                if (result.tool.tool_id, result.tool.version) != (
                    proof.read_tool_id,
                    proof.read_tool_version,
                ):
                    continue
                data = json.loads(result.data_json or "null")
                if all(
                    canonical_json(json_pointer(data, path)) == canonical_json(expected)
                    for path, expected in proof.fields.items()
                ):
                    return original
            elif _matches_approved_effect(service, p, state, criterion, proof, frame, result):
                return original
        except (
            KeyError,
            IndexError,
            TypeError,
            ValueError,
            StopIteration,
            PermissionError,
            WorkNotFound,
            ToolRejected,
        ):
            continue
    return None


def _matches_approved_effect(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    state: GoalPursuit,
    criterion: GoalSuccessCriterion,
    proof: GoalWorkProof,
    frame: WorkFrame,
    result: ToolResult,
) -> bool:
    from fyralis.app.goal_verification_recovery import with_verification_read

    comparison = approval_frame = frame
    step = frame.request.goal_step
    assert step is not None
    run = (
        state if step.pursuit_id == state.pursuit_id else service.pursuits.read(p, step.pursuit_id)
    )
    recovery = run.verification
    if recovery is not None and run.work_id == frame.request.command_id:
        # The verification-only successor owns the read. The prior approved Work
        # still owns the actual writer and the frozen comparison rule.
        if (
            run.predecessor_id is None
            or frame.invocations != (recovery.invocation,)
            or result.command_id != recovery.invocation.command_id
            or service.pursuits.receipt(p, run.pursuit_id, result.command_id, "verification_result")
            != result.model_dump(mode="json")
        ):
            return False
        predecessor = service.pursuits.read(p, run.predecessor_id)
        if predecessor.work_id != recovery.work_id:
            return False
        approval_frame = service.host.work.read_saved(p, recovery.work_id)
        if (
            approval_frame.version != recovery.work_version
            or approval_frame.request.goal_step != predecessor.step
        ):
            return False
        comparison = with_verification_read(
            approval_frame, recovery.invocation, result, recovery.step_key
        )

    for check in comparison.request.checks:
        writer = verified_write_for_check(comparison, result, check)
        if (
            writer is None
            or (writer.tool.tool_id, writer.tool.version)
            != (proof.write_tool_id, proof.write_tool_version)
            or (comparison is frame and frame.verified_checks.get(check.key) != result.command_id)
        ):
            continue
        args = json.loads(writer.arguments_json)
        if set(args) != set(proof.arguments) | set(proof.learned_arguments) or any(
            canonical_json(args[key]) != canonical_json(value)
            for key, value in proof.arguments.items()
        ):
            continue
        approval_step = approval_frame.request.goal_step
        if proof.learned_arguments and (
            approval_step is None or criterion.key not in approval_step.criterion_keys
        ):
            continue
        written = next(
            item for item in approval_frame.results if item.command_id == writer.command_id
        )
        # The committed write result is an upper bound on when the effect occurred.
        # A later independent read proves its identity, without moving that bound.
        if criterion.occurred_by is not None and written.observed_at > criterion.occurred_by:
            continue
        if service._approval_receipt(p, approval_frame, written) is not None:
            return True
    return False
