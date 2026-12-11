"""Small execution core. The caller persists reservations before contacting a provider."""

import hashlib
import json
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Protocol, cast

from pydantic import JsonValue, ValidationError

from fyralis.execution.context import ContextCapacityError, build_work_context, inspect_record
from fyralis.execution.contracts import (
    CompletionCheck,
    InvocationInputReference,
    WorkContext,
    WorkDecision,
    WorkFrame,
    WorkPlan,
    WorkPlanStep,
    WorkRecordRead,
    WorkWait,
    settle_result,
)
from fyralis.execution.decisions import decision_authorized, decision_prompt, decisions_completed
from fyralis.execution.handoffs import json_pointer, materialize_handoffs
from fyralis.execution.maintenance import reassess_maintenance
from fyralis.execution.preparation_contracts import PursuitBoundStep
from fyralis.foundation import Clock, PrincipalContext, SystemClock, can_read
from fyralis.tools import (
    ToolDescription,
    ToolDispatcher,
    ToolInvocation,
    ToolRef,
    ToolRejected,
    ToolResult,
    WriteConnectionPin,
    canonical_json,
    preserve_unresolved_readback,
)


class WorkModel(Protocol):
    def next(self, context: WorkContext) -> WorkDecision: ...


def pointer(value: object, path: str) -> object:
    return json_pointer(value, path)


def operation_id(work_id: str, command: str) -> str:
    prefix = "work:" + hashlib.sha256(work_id.encode()).hexdigest()[:20] + ":"
    return (
        command
        if command.startswith(prefix)
        else prefix + hashlib.sha256(command.encode()).hexdigest()
    )


def _prerequisite_keys(frame: WorkFrame, step_key: str | None) -> set[str]:
    if step_key is None:
        return set()
    dependencies = (
        {step.key: set(step.depends_on) for step in frame.plan_history[-1].steps}
        if frame.plan_history
        else {}
    )
    for requirement in frame.request.step_requirements:
        dependencies.setdefault(requirement.step_key, set()).update(requirement.depends_on)
    required = set(dependencies.get(step_key, ()))
    pending = list(required)
    while pending:
        missing = dependencies.get(pending.pop(), set()) - required
        pending.extend(missing)
        required.update(missing)
    return required


def _matches_check(frame: WorkFrame, result: ToolResult, check: CompletionCheck) -> bool:
    return bool(_check_witness(frame, result, check))


def verified_write_for_check(
    frame: WorkFrame,
    result: ToolResult,
    check: CompletionCheck,
) -> ToolInvocation | None:
    """Return the exact write this independent result verifies, when there is one."""
    witness = _check_witness(frame, result, check)
    return witness if isinstance(witness, ToolInvocation) else None


def _check_witness(
    frame: WorkFrame,
    result: ToolResult,
    check: CompletionCheck,
) -> bool | ToolInvocation:
    if (
        result.tool != check.tool
        or result.data_json is None
        or not check.resource_ids <= {resource.resource_id for resource in result.resources}
    ):
        return False
    try:
        data = json.loads(result.data_json)
        observed = pointer(data, check.pointer)
        if check.equals_json is not None and (
            canonical_json(observed) != canonical_json(json.loads(check.equals_json))
        ):
            return False
        if check.exact_write is None:
            return True
        read_targets = {
            (r.connection_id, r.resource_id)
            for r in result.resources
            if r.resource_id in check.resource_ids
        }
        receipts = {r.command_id: r for r in frame.results}
        invocation_ids = tuple(i.command_id for i in frame.invocations)
        read_order = invocation_ids.index(result.command_id)
        read = frame.invocations[read_order]
        for later in frame.invocations[read_order + 1 :]:
            if later.tool != read.tool or later.arguments_json != read.arguments_json:
                continue
            observed = receipts.get(later.command_id)
            if (
                observed is not None
                and observed.status == "completed"
                and observed.command_id not in frame.invalidated_commands
                and read_targets
                == {
                    (r.connection_id, r.resource_id)
                    for r in observed.resources
                    if r.resource_id in check.resource_ids
                }
            ):
                return False  # A newer observation of this exact lookup owns verification.
        revised = {
            receipt.prompt.action.command_id
            for receipt in frame.decision_receipts
            if receipt.choice == "revise"
        }
        approved = {
            receipt.prompt.action.command_id
            for receipt in frame.decision_receipts
            if receipt.choice == "approve"
        }
        discarded = revised - approved
        for order in range(len(frame.invocations) - 1, -1, -1):
            writer = frame.invocations[order]
            if writer.tool != check.exact_write.write_tool:
                continue
            saved = receipts.get(writer.command_id)
            if (
                saved is None
                and writer.command_id in discarded
                and (frame.pending is None or frame.pending.command_id != writer.command_id)
            ):
                # A proposal sent back for revision never superseded the confirmed effect.
                continue
            if (
                saved is None
                or saved.tool != writer.tool
                or saved.status != "completed"
                or saved.data_json is None
            ):
                return False  # An unresolved attempt has no confirmed destination receipt.
            write_targets = {
                (r.connection_id, r.resource_id)
                for r in saved.resources
                if r.role in {"target", "destination"}
            }
            if write_targets.isdisjoint(read_targets):
                continue
            if (
                read_targets != write_targets
                or order >= read_order
                or writer.command_id in frame.invalidated_commands
            ):
                return False
            expected = {
                "arguments": json.loads(writer.arguments_json),
                "result": json.loads(saved.data_json),
            }
            fields_match = all(
                canonical_json(pointer(data, field.readback_pointer))
                == canonical_json(pointer(expected[field.source], field.source_pointer))
                for field in check.exact_write.fields
            )
            return writer if fields_match else False
        return False
    except (KeyError, IndexError, TypeError, ValueError, StopIteration):
        return False


def _step_results(frame: WorkFrame, step_key: str) -> tuple[ToolResult, ...]:
    return tuple(
        result
        for result in frame.results
        if result.status == "completed"
        and result.command_id not in frame.invalidated_commands
        and frame.invocation_steps.get(result.command_id) == step_key
    )


def require_step_ready(
    frame: WorkFrame, step_key: str | None, *, poll_deferred_step: bool = False
) -> None:
    required = _prerequisite_keys(frame, step_key)
    waiting = required & frame.deferred_waits.keys()
    if step_key is not None and step_key in frame.deferred_waits and not poll_deferred_step:
        waiting.add(step_key)
    if waiting or (step_key is None and frame.deferred_waits):
        raise ToolRejected(
            "deferred_step_pending",
            "Continue only independent steps while the provider job is pending. "
            + ", ".join(sorted(waiting)),
        )
    if not required:
        return
    checks = {check.key: check for check in frame.request.checks}
    requirements = {
        requirement.step_key: requirement.readiness_checks
        for requirement in frame.request.step_requirements
    }
    missing_steps = set()
    for step in required:
        settled = _step_results(frame, step)
        if not settled or any(
            not any(_matches_check(frame, result, checks[key]) for result in settled)
            for key in requirements.get(step, ())
        ):
            missing_steps.add(step)
    if missing_steps:
        raise ToolRejected(
            "dependency_pending",
            "Finish the required earlier steps before this step: "
            + ", ".join(sorted(missing_steps)),
        )


def settle_deferred_waits(frame: WorkFrame) -> WorkFrame:
    """Sleep on a provider job only after the independent ready steps have run."""
    if (
        not frame.deferred_waits
        or frame.status not in {"queued", "running"}
        or frame.phase != "idle"
        or frame.plan_needs_revision
        or not frame.plan_history
    ):
        return frame
    checks = {check.key: check for check in frame.request.checks}
    requirements = {
        requirement.step_key: requirement.readiness_checks
        for requirement in frame.request.step_requirements
    }
    for step in frame.plan_history[-1].steps:
        try:
            require_step_ready(frame, step.key)
        except ToolRejected:
            continue
        settled = _step_results(frame, step.key)
        # A contrary but complete observation is still work done. Its predicate remains
        # mandatory for the downstream step, which may change after the job settles.
        if not settled or any(
            not any(
                result.tool == checks[key].tool
                and result.data_json is not None
                and checks[key].resource_ids <= {r.resource_id for r in result.resources}
                for result in settled
            )
            for key in requirements.get(step.key, ())
        ):
            return frame
    step_key, wait = min(frame.deferred_waits.items(), key=lambda item: item[1].expires_at)
    return frame.model_copy(update={"status": "waiting", "wait": wait, "active_step_key": step_key})


def _required_goal_results(
    frame: WorkFrame, verified: dict[str, str]
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    required = frame.request.goal_step.required_results if frame.request.goal_step else ()
    if not required:
        return (), ()
    exact = {check.tool for check in frame.request.checks if check.exact_write is not None}
    credited = set(verified.values())
    candidates = [
        result
        for result in reversed(frame.results)
        if result.data_json is not None
        and result.status == "completed"
        and result.command_id not in frame.invalidated_commands
        and (result.tool not in exact or result.command_id in credited)
    ]
    commands = []
    missing = []
    for requirement in required:
        producer = None
        if requirement.producer_step is not None:
            producer = next(
                (
                    invocation
                    for invocation in reversed(frame.invocations)
                    if invocation.tool == requirement.tool
                    and frame.invocation_steps.get(invocation.command_id)
                    == requirement.producer_step
                ),
                None,
            )
        for result in candidates:
            if result.tool != requirement.tool:
                continue
            if requirement.producer_step is not None and (
                producer is None
                or result.command_id != producer.command_id
                or not _query_matches(producer, requirement.query)
            ):
                continue
            if requirement.resource_ids and (
                not result.resources
                or any(
                    resource.connection_id != requirement.connection_id
                    or resource.resource_id not in requirement.resource_ids
                    for resource in result.resources
                )
            ):
                continue
            try:
                require_step_ready(frame, frame.invocation_steps.get(result.command_id))
                assert result.data_json is not None
                value = json_pointer(json.loads(result.data_json), requirement.pointer)
                if (
                    value is None
                    and requirement.producer_step is not None
                    and not requirement.null_is_value
                    and requirement.pointer not in frame.accepted_nulls.get(result.command_id, ())
                ):
                    continue
            except (KeyError, TypeError, ValueError, ToolRejected):
                continue
            commands.append(result.command_id)
            break
        else:
            missing.append(f"{requirement.tool.tool_id} {requirement.pointer or '/'}")
    return tuple(dict.fromkeys(commands)), tuple(missing)


def _query_matches(invocation: ToolInvocation, query: dict[str, JsonValue]) -> bool:
    if not query:
        return True
    try:
        arguments = json.loads(invocation.arguments_json)
        return all(
            canonical_json(json_pointer(arguments, pointer)) == canonical_json(value)
            for pointer, value in query.items()
        )
    except (KeyError, IndexError, TypeError, ValueError):
        return False


def _completed_checks(frame: WorkFrame, commands: tuple[str, ...]) -> dict[str, str] | None:
    issued = set(commands)
    if frame.deferred_waits or not decisions_completed(frame) or len(issued) != len(commands):
        return None
    invalidated = set(frame.invalidated_commands)
    selected = [
        r
        for r in frame.results
        if r.command_id in issued and r.status == "completed" and r.command_id not in invalidated
    ]
    if len(selected) != len(commands):
        return None
    try:
        for step in {frame.invocation_steps.get(result.command_id) for result in selected}:
            require_step_ready(frame, step)
    except ToolRejected:
        return None
    verified = {}
    for check in frame.request.checks:
        match = next(
            (result for result in reversed(selected) if _matches_check(frame, result, check)), None
        )
        if match is None:
            return None
        verified[check.key] = match.command_id
    return verified


def completion_satisfied(frame: WorkFrame, commands: tuple[str, ...]) -> bool:
    verified = _completed_checks(frame, commands)
    return verified is not None and not _required_goal_results(frame, verified)[1]


def settle_exact_checks(frame: WorkFrame, *, checked_read: bool = False) -> WorkFrame:
    """Preserve exact readback credit without spending a model or dispatching a tool."""
    exact = tuple(check for check in frame.request.checks if check.exact_write is not None)
    if (not exact and not checked_read) or not frame.results:
        return frame
    eligible = []
    issued = {invocation.command_id: index for index, invocation in enumerate(frame.invocations)}
    results = (
        sorted(frame.results, key=lambda result: issued.get(result.command_id, -1))
        if checked_read
        else frame.results
    )
    for result in results:
        if result.status != "completed" or result.command_id in frame.invalidated_commands:
            continue
        try:
            require_step_ready(frame, frame.invocation_steps.get(result.command_id))
        except ToolRejected:
            continue
        eligible.append(result)

    verified = {}
    for check in frame.request.checks:
        match = next(
            (result for result in reversed(eligible) if _matches_check(frame, result, check)), None
        )
        if match is not None:
            verified[check.key] = match.command_id
    credit = {check.key: verified[check.key] for check in exact if check.key in verified}
    if credit != frame.verified_checks:
        frame = frame.model_copy(update={"verified_checks": credit})
    if (
        frame.request.goal_step is None
        or frame.request.maintenance is not None
        or frame.status not in {"queued", "running"}
        or frame.phase != "idle"
        or frame.has_reservation
        or frame.wait is not None
        or frame.deferred_waits
        or frame.plan_needs_revision
        or not frame.plan_history
        or len(verified) != len(frame.request.checks)
        or not decisions_completed(frame)
        or not {step.key for step in frame.plan_history[-1].steps}
        <= {frame.invocation_steps.get(result.command_id) for result in eligible}
    ):
        return frame
    required, missing = _required_goal_results(frame, verified)
    if missing:
        return frame
    return frame.model_copy(
        update={
            "status": "completed",
            "completion_commands": tuple(dict.fromkeys((*verified.values(), *required))),
        }
    )


class WorkRunner:
    def __init__(self, dispatcher: ToolDispatcher, model: WorkModel, *, clock: Clock | None = None):
        self.dispatcher, self.model, self.clock = dispatcher, model, clock or SystemClock()
        self.issued_decision: (
            Callable[[PrincipalContext, WorkFrame], WorkDecision | None] | None
        ) = None
        self.action_decision: Callable[[PrincipalContext, WorkFrame], WorkWait | None] | None = None
        self.is_deferred_wait: Callable[[WorkFrame, WorkWait, str], bool] = lambda *_: False
        self.settle_deferred_status: Callable[[WorkFrame, ToolResult], WorkFrame] = (
            lambda frame, _: frame
        )
        self.resolve_external_wait: Callable[
            [PrincipalContext, WorkFrame, WorkWait], WorkWait | None
        ] = lambda *_: None

    def _check(self, principal: PrincipalContext, frame: WorkFrame) -> None:
        if frame.status not in {"queued", "running"} or frame.request.deadline <= self.clock.now():
            raise ToolRejected("work_stopped", "Resume eligible work under its current limits.")
        if any(not can_read(label, principal) for label in frame.effective_labels()):
            raise ToolRejected("work_access_changed", "Restore access to the work inputs.")

    def reserve_model(self, principal: PrincipalContext, frame: WorkFrame) -> WorkFrame:
        self._check(principal, frame)
        if frame.phase != "idle" or frame.has_reservation:
            raise ValueError("Resolve the existing reservation first")
        if frame.model_calls >= frame.request.max_model_calls:
            return frame.model_copy(
                update={
                    "status": "needs_attention",
                    "messages": (
                        *frame.messages,
                        "Model allowance exhausted; no further contact was made.",
                    ),
                }
            )
        reserved = frame.model_copy(
            update={
                "status": "running",
                "phase": "model_reserved",
                "model_calls": frame.model_calls + 1,
            }
        )
        try:
            self.context(principal, reserved)
        except ContextCapacityError as error:
            return frame.model_copy(
                update={
                    "status": "needs_attention",
                    "messages": (*frame.messages, str(error)),
                }
            )
        return reserved

    def _catalog(
        self, principal: PrincipalContext, frame: WorkFrame
    ) -> tuple[ToolDescription, ...]:
        catalog = self.dispatcher.discover(principal, refs=frozenset(frame.request.tools))
        if frame.request.resource_ids is None:
            return catalog
        return tuple(
            tool.model_copy(update={"resource_ids": tuple(sorted(resources))})
            for tool in catalog
            if (resources := frame.request.resource_ids.intersection(tool.resource_ids))
        )

    def _prepare_invocation(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        step_key: str | None,
        requested: ToolInvocation,
        input_references: tuple[InvocationInputReference, ...],
    ) -> tuple[ToolInvocation, tuple[InvocationInputReference, ...]]:
        self.require_retry_ready(frame, requested)
        work_id = frame.request.command_id
        invocation = requested.model_copy(
            update={
                "command_id": operation_id(work_id, requested.command_id),
                "corrects_command_id": (
                    operation_id(work_id, requested.corrects_command_id)
                    if requested.corrects_command_id
                    else None
                ),
            }
        )
        references = tuple(
            ref.model_copy(
                update={"source_command_id": operation_id(work_id, ref.source_command_id)}
            )
            for ref in input_references
        )
        if frame.request.step_bindings or frame.request.argument_constraints or references:
            invocation = materialize_handoffs(
                self.dispatcher, principal, frame, invocation, step_key, references
            )
        self._require_producer_query(frame, step_key, invocation)
        self._require_verifier(principal, frame, invocation)
        self.require_readback_capacity(principal, frame, (invocation,))
        return invocation, references

    @staticmethod
    def _require_producer_query(
        frame: WorkFrame, step_key: str | None, invocation: ToolInvocation
    ) -> None:
        goal = frame.request.goal_step
        if goal is not None:
            for requirement in goal.required_results:
                if (
                    requirement.tool == invocation.tool
                    and requirement.producer_step == step_key
                    and not _query_matches(invocation, requirement.query)
                ):
                    raise ToolRejected(
                        "producer_query_changed",
                        "Use the exact lookup values adopted for this Goal result.",
                        fields=tuple(requirement.query),
                    )

    def require_readback_capacity(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        operations: tuple[ToolInvocation | None, ...],
    ) -> int:
        """Keep pending verification reachable when independent work is also ready."""
        from fyralis.foundation import allowance_view

        confirmed = {
            (
                result.tool,
                frozenset(
                    resource.resource_id
                    for resource in result.resources
                    if resource.role in {"target", "destination"}
                ),
            )
            for result in frame.results
            if result.status in {"completed", "uncertain"}
        }
        readbacks = {
            (check.tool, check.resource_ids)
            for check in frame.request.checks
            if check.exact_write is not None
            and check.key not in frame.verified_checks
            and (check.exact_write.write_tool, check.resource_ids) in confirmed
        }
        if not readbacks:
            return 0
        scope = allowance_view()
        remaining = min(
            frame.request.max_tool_calls - frame.tool_calls,
            scope.tool_calls_remaining if scope is not None else frame.request.max_tool_calls,
        )
        for operation in operations:
            if operation is None or not any(route[0] == operation.tool for route in readbacks):
                continue
            resources = self.dispatcher.verification_targets(
                principal,
                operation,
                resource_ids=frame.request.resource_ids,
            )
            readbacks.discard((operation.tool, resources))
        needed = len(operations) + len(readbacks)
        if remaining < needed:
            raise ToolRejected(
                "verification_allowance",
                "Use the remaining tool capacity for the independent readback of the saved write.",
            )
        return len(readbacks)

    def _require_verifier(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        invocation: ToolInvocation,
        *,
        pursuit_reserved: bool = False,
        additional_calls: int = 0,
    ) -> int:
        checks = tuple(
            c
            for c in frame.request.checks
            if c.exact_write is not None and c.exact_write.write_tool == invocation.tool
        )
        if not checks:
            return 0
        targets = self.dispatcher.write_targets(
            principal, invocation, resource_ids=frame.request.resource_ids
        )
        tools = {tool.tool: tool for tool in self._catalog(principal, frame)}
        write_tool = tools.get(invocation.tool)
        current = tuple(c for c in checks if c.resource_ids == targets)
        if (
            not current
            or write_tool is None
            or any(
                (reader := tools.get(check.tool)) is None
                or reader.connection_id != write_tool.connection_id
                or not check.resource_ids <= set(reader.resource_ids) & set(write_tool.resource_ids)
                for check in current
            )
        ):
            raise ToolRejected(
                "verification_route_unavailable",
                "Restore access to the exact readback for this write before requesting approval.",
            )
        from fyralis.foundation import allowance_view

        scope = allowance_view()
        readbacks = len({(check.tool, check.resource_ids) for check in current})
        if frame.request.max_tool_calls - frame.tool_calls < readbacks + (
            frame.pending != invocation
        ) + additional_calls or (
            scope is not None
            and scope.tool_calls_remaining < readbacks + (not pursuit_reserved) + additional_calls
        ):
            raise ToolRejected(
                "verification_allowance",
                "This write needs enough remaining tool capacity to complete its independent readback.",
            )
        return readbacks

    def require_retry_ready(self, frame: WorkFrame, invocation: ToolInvocation) -> None:
        # Provider pacing applies to the installed operation. Changing the command
        # ID, step or arguments cannot bypass a recently recorded retry window.
        retry_at = self._read_retry_at(frame, invocation.tool)
        if retry_at is not None and self.clock.now() < retry_at:
            raise ToolRejected(
                "retry_too_soon",
                f"Continue independent work or retry this read at or after {retry_at.isoformat()}.",
            )

    @staticmethod
    def _read_retry_at(frame: WorkFrame, tool: ToolRef) -> datetime | None:
        return max(
            (
                result.feedback.retry_not_before
                for result in frame.results
                if result.tool == tool
                and result.feedback is not None
                and result.feedback.retry_not_before is not None
            ),
            default=None,
        )

    def retry_sleep_until(self, principal: PrincipalContext, frame: WorkFrame) -> datetime | None:
        """Sleep when every offered operation is throttled and completion still needs a read."""
        now = self.clock.now()
        if (
            frame.phase != "idle"
            or frame.has_reservation
            or frame.status not in {"queued", "running"}
            or not any(
                result.feedback and result.feedback.retry_not_before for result in frame.results
            )
            or completion_satisfied(
                frame,
                tuple(
                    result.command_id
                    for result in frame.results
                    if result.status == "completed"
                    and result.command_id not in frame.invalidated_commands
                ),
            )
        ):
            return None
        offered = self._catalog(principal, frame)
        dates = []
        for tool in offered:
            retry = self._read_retry_at(frame, tool.tool)
            if tool.effect != "read" or retry is None or retry <= now:
                return None
            dates.append(retry)
        return min(dates, default=None)

    def _reserve_parallel_reads(
        self, principal: PrincipalContext, frame: WorkFrame, decision: WorkDecision
    ) -> dict[str, object]:
        from fyralis.foundation import allowance_view

        reads = decision.parallel_reads
        current = frame.plan_history[-1]
        plan_keys = {step.key for step in current.steps}
        read_keys = {item.step_key for item in reads}
        catalog = {tool.tool: tool.effect for tool in self._catalog(principal, frame)}
        guarded_steps = {
            step for rule in frame.request.decision_requirements for step in rule.guarded_steps
        }
        capacity = allowance_view()
        if len(reads) > frame.request.max_tool_calls - frame.tool_calls or (
            capacity is not None and len(reads) > capacity.tool_calls_remaining
        ):
            raise ToolRejected(
                "parallel_limit", "Choose only reads within the remaining tool allowance."
            )
        invocations: list[ToolInvocation] = []
        steps = dict(frame.invocation_steps)
        sources = dict(frame.invocation_sources)
        used = {result.command_id for result in frame.results}
        for read in reads:
            if read.step_key not in plan_keys or read.step_key in guarded_steps:
                raise ToolRejected(
                    "parallel_step", "Choose independent read steps from the current plan."
                )
            if _prerequisite_keys(frame, read.step_key) & read_keys:
                raise ToolRejected(
                    "parallel_dependency", "Dependent steps need separate dispatches."
                )
            if catalog.get(read.invocation.tool) != "read" or read.invocation.corrects_command_id:
                raise ToolRejected(
                    "parallel_effect", "Use the serial path for writes or action corrections."
                )
            require_step_ready(frame, read.step_key)
            invocation, references = self._prepare_invocation(
                principal, frame, read.step_key, read.invocation, read.input_references
            )
            self._reject_repeated_read(frame, read.step_key, invocation)
            if invocation.command_id in used:
                raise ToolRejected(
                    "parallel_identity", "Use separate command identities for new reads."
                )
            used.add(invocation.command_id)
            invocations.append(invocation)
            steps[invocation.command_id] = read.step_key
            sources[invocation.command_id] = references
        self.require_readback_capacity(principal, frame, tuple(invocations))
        return {
            "phase": "tool_reserved",
            "pending_reads": tuple(invocations),
            "tool_calls": frame.tool_calls + len(invocations),
            "active_step_key": reads[-1].step_key,
            "invocations": (*frame.invocations, *invocations),
            "invocation_steps": steps,
            "invocation_sources": sources,
        }

    @staticmethod
    def _reject_repeated_read(
        frame: WorkFrame, step: str | None, invocation: ToolInvocation
    ) -> None:
        prior = next(
            (
                item
                for item in reversed(frame.invocations)
                if item.tool == invocation.tool
                and frame.invocation_steps.get(item.command_id) == step
            ),
            None,
        )
        if prior is None or prior.arguments_json != invocation.arguments_json:
            return
        result = next((item for item in frame.results if item.command_id == prior.command_id), None)
        if (
            result is not None
            and result.status == "rejected"
            and result.feedback is not None
            and result.feedback.code in {"invalid_arguments", "invalid_payload"}
        ):
            raise ToolRejected(
                "repeated_invalid_input",
                f"{invocation.tool.tool_id} repeated an invalid input. {result.feedback.message}",
            )

    def context(self, principal: PrincipalContext, frame: WorkFrame) -> WorkContext:
        from fyralis.foundation import allowance_view

        catalog = self._catalog(principal, frame)
        rejected = {r.command_id for r in frame.results if r.status == "rejected"}
        available = {tool.tool for tool in catalog}
        return build_work_context(
            frame,
            catalog,
            pursuit_allowance=allowance_view(),
            correctable_commands=self.dispatcher.correctable_commands(
                principal,
                tuple(
                    invocation
                    for invocation in frame.invocations
                    if invocation.command_id in rejected and invocation.tool in available
                ),
            ),
        )

    def decide_issued(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        guard: Callable[[], None],
    ) -> WorkFrame | None:
        """Advance a host-issued fixed plan before reserving a model call."""
        if self.issued_decision is not None and frame.phase == "idle" and not frame.has_reservation:
            try:
                decision = self.issued_decision(principal, frame)
                if decision is not None:
                    self._check(principal, frame)
                    guard()
                    decision = WorkDecision.model_validate_json(decision.model_dump_json())
            except ToolRejected as error:
                return frame.model_copy(
                    update={
                        "status": "needs_attention",
                        "messages": (*frame.messages, error.feedback.message),
                    }
                )
            if decision is not None:
                decided = self._apply_decision(principal, frame, decision, guard)
                if decided.status == frame.status and decided.messages != frame.messages:
                    return decided.model_copy(update={"status": "needs_attention"})
                return decided

        request = frame.request
        if (
            request.goal_step is None
            or not request.planning_required
            or not request.step_bindings
            or request.handoffs
            or request.maintenance is not None
            or frame.phase != "idle"
            or frame.wait
            or frame.deferred_waits
            or frame.plan_needs_revision
            or frame.invalidated_commands
            or any(result.status != "completed" for result in frame.results)
            or any(
                not isinstance(step, PursuitBoundStep) or len(step.tools) != 1
                for step in request.step_bindings
            )
        ):
            return None

        catalog = {description.tool: description for description in self._catalog(principal, frame)}
        dependencies = {r.step_key: r.depends_on for r in request.step_requirements}
        plan_steps = []
        calls = {}
        for step in request.step_bindings:
            description = catalog.get(step.tools[0])
            if description is None:
                return None
            schema = json.loads(description.input_schema_json)
            constraints = {
                rule.pointer: json.loads(rule.equals_json)
                for rule in request.argument_constraints
                if rule.step_key == step.key
            }
            properties = schema.get("properties", {})
            pointers = {
                "/" + name.replace("~", "~0").replace("/", "~1"): name for name in properties
            }
            if schema.get("type") != "object" or constraints.keys() != pointers.keys():
                return None
            calls[step.key] = ToolInvocation(
                tool=description.tool,
                command_id=operation_id(request.command_id, "issued:" + step.key),
                arguments_json=canonical_json(
                    {name: constraints[path] for path, name in pointers.items()}
                ),
            )
            plan_steps.append(
                WorkPlanStep(
                    key=step.key,
                    action=description.description,
                    depends_on=dependencies.get(step.key, ()),
                )
            )

        if not frame.plan_history:
            return self._apply_decision(
                principal,
                frame,
                WorkDecision(
                    kind="plan",
                    plan=WorkPlan(
                        version=1,
                        reason="Follow the admitted steps and fixed inputs.",
                        steps=tuple(plan_steps),
                        completion_keys=tuple(check.key for check in request.checks),
                    ),
                ),
                guard,
            )
        if tuple((step.key, step.depends_on) for step in frame.plan_history[-1].steps) != tuple(
            (step.key, step.depends_on) for step in plan_steps
        ):
            return None
        for planned_step in plan_steps:
            if _step_results(frame, planned_step.key):
                continue
            try:
                require_step_ready(frame, planned_step.key)
            except ToolRejected:
                return None
            decided = self._apply_decision(
                principal,
                frame,
                WorkDecision(
                    kind="invoke",
                    step_key=planned_step.key,
                    invocation=calls[planned_step.key],
                ),
                guard,
            )
            return decided if decided.has_reservation or decided.status != frame.status else None
        complete = settle_exact_checks(frame, checked_read=True)
        if complete.status != "completed":
            return None
        try:
            guard()
        except ToolRejected:
            return None
        return complete

    def decide(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        guard: Callable[[], None] = lambda: None,
    ) -> WorkFrame:
        self._check(principal, frame)
        if frame.phase != "model_reserved":
            raise ValueError("Persist a model reservation before deciding")
        try:
            guard()
            from fyralis.foundation import model_call

            def next_decision() -> WorkDecision:
                issued = self.context(principal, frame)
                return self.model.next(issued)

            decision = model_call(next_decision)
            decision = WorkDecision.model_validate_json(decision.model_dump_json())
        except ContextCapacityError as error:
            return frame.model_copy(
                update={
                    "status": "needs_attention",
                    "phase": "idle",
                    "messages": (*frame.messages, str(error)),
                }
            )
        except ValidationError:
            # Correction is a new, durably charged model step under the original allowance.
            # Never echo raw output, which may contain restricted source text or credentials.
            return frame.model_copy(
                update={
                    "phase": "idle",
                    "messages": (
                        *frame.messages,
                        "Invalid work decision. Follow the issued response schema, choose "
                        "exactly one decision kind and include only that kind's fields. "
                        "Only invoke and wait have a top-level step_key; complete does not carry step_key. "
                        "Preserve the original request, current plan and tool authority.",
                    ),
                }
            )
        except ToolRejected:
            return frame.model_copy(
                update={
                    "phase": "idle",
                    "status": "needs_attention",
                    "messages": (
                        *frame.messages,
                        "Work authority or sources changed before model contact.",
                    ),
                }
            )
        return self._apply_decision(principal, frame, decision, guard)

    def _apply_decision(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        decision: WorkDecision,
        guard: Callable[[], None],
    ) -> WorkFrame:
        changes: dict[str, object] = {"phase": "idle"}
        try:
            # A source may advance while reasoning, including a final completion decision.
            # Dispatch has the same guard again; planning/completion cannot skip this edge.
            if decision.kind != "invoke":
                guard()
        except ToolRejected:
            return frame.model_copy(
                update={
                    "phase": "idle",
                    "plan_needs_revision": frame.request.planning_required,
                    "messages": (
                        *frame.messages,
                        "Work authority, ownership or source inputs changed during reasoning. "
                        "Refresh current inputs before continuing.",
                    ),
                }
            )
        active_plan = frame.plan_history[-1] if frame.plan_history else None
        evidence_commands = tuple(
            operation_id(frame.request.command_id, command)
            for command in decision.evidence_commands
        )
        if decision.kind == "plan":
            assert decision.plan is not None
            expected_version = active_plan.version + 1 if active_plan else 1
            if (
                active_plan is not None
                and frame.active_step_key is None
                and not frame.plan_needs_revision
            ):
                changes["messages"] = (
                    *frame.messages,
                    "The current plan is already saved. Continue with kind=invoke or kind=wait "
                    "using a step_key from that plan, or kind=complete with verified evidence. "
                    "Do not submit another plan before executing a step unless current inputs "
                    "or the request require revision.",
                )
            elif (
                decision.plan.version != expected_version
                or set(decision.plan.completion_keys)
                != {check.key for check in frame.request.checks}
                or (
                    frame.request.step_bindings
                    and not {s.key for s in decision.plan.steps}
                    <= {s.key for s in frame.request.step_bindings}
                )
                or not frame.deferred_waits.keys() <= {s.key for s in decision.plan.steps}
            ):
                changes["messages"] = (
                    *frame.messages,
                    "Plan must use the next version and exactly the original completion keys. "
                    + "Required version="
                    + str(expected_version)
                    + "; completion_keys="
                    + canonical_json([check.key for check in frame.request.checks])
                    + (
                        "; every plan step key and dependency must reuse an issued step key: "
                        + canonical_json([step.key for step in frame.request.step_bindings])
                        if frame.request.step_bindings
                        else ""
                    )
                    + ". Preserve the requested outcome, authority and limits.",
                )
            else:
                changes.update(
                    plan_history=(*frame.plan_history, decision.plan),
                    plan_needs_revision=False,
                    active_step_key=None,
                )
        elif (
            frame.request.planning_required
            and (active_plan is None or frame.plan_needs_revision)
            and decision.kind != "inspect"
        ):
            changes["messages"] = (
                *frame.messages,
                "Persist a current small plan before invoking tools, waiting or completing. "
                "Return kind=plan with ordered steps, dependencies, unknowns and exactly "
                "the original completion keys. Planning uses the existing model allowance.",
            )
        elif (
            frame.request.planning_required
            and decision.kind in {"invoke", "wait"}
            and (
                active_plan is None
                or decision.step_key not in {step.key for step in active_plan.steps}
            )
        ):
            changes["messages"] = (*frame.messages, "Choose a step_key from the current plan.")
        elif decision.kind == "invoke_parallel":
            try:
                if active_plan is None or frame.plan_needs_revision:
                    raise ToolRejected(
                        "plan_required", "Persist independent reads in the current plan."
                    )
                changes.update(self._reserve_parallel_reads(principal, frame, decision))
                changes["inspection_reads"] = ()
            except (ToolRejected, PermissionError, ValueError) as error:
                changes["messages"] = (*frame.messages, "Correct the parallel reads: " + str(error))
                if isinstance(error, ToolRejected) and error.feedback.code in {
                    "repeated_invalid_input",
                    "named_artifact_missing",
                }:
                    changes["status"] = "needs_attention"
        elif decision.kind == "invoke":
            assert decision.invocation is not None
            try:
                require_step_ready(frame, decision.step_key)
                invocation, references = self._prepare_invocation(
                    principal,
                    frame,
                    decision.step_key,
                    decision.invocation,
                    decision.input_references,
                )
                write_connection = self.dispatcher.write_connection(principal, invocation.tool)
                if write_connection is None:
                    self._reject_repeated_read(frame, decision.step_key, invocation)
            except (ToolRejected, PermissionError, ValueError) as error:
                feedback = "Correct the typed step input: " + str(error)
                if isinstance(error, ToolRejected) and error.feedback.code in {
                    "argument_type_invalid",
                    "producer_query_changed",
                }:
                    attempted = decision.invocation
                    fingerprint = hashlib.sha256(
                        canonical_json(
                            [
                                decision.step_key,
                                attempted.tool.model_dump(mode="json"),
                                attempted.arguments_json,
                                error.feedback.code,
                            ]
                        ).encode()
                    ).hexdigest()[:16]
                    feedback += " Rejected input " + fingerprint + "."
                    if frame.messages and frame.messages[-1] == feedback:
                        return frame.model_copy(
                            update={
                                "phase": "idle",
                                "status": "needs_attention",
                                "messages": (
                                    *frame.messages,
                                    "The same rejected input was repeated. " + feedback,
                                ),
                            }
                        )
                return frame.model_copy(
                    update={
                        "phase": "idle",
                        "status": (
                            "needs_attention"
                            if isinstance(error, ToolRejected)
                            and error.feedback.code
                            in {
                                "repeated_invalid_input",
                                "named_artifact_missing",
                            }
                            else frame.status
                        ),
                        "messages": (*frame.messages, feedback),
                    }
                )
            if invocation.tool not in {t.tool for t in self._catalog(principal, frame)}:
                changes["messages"] = (*frame.messages, "Discover a permitted work tool.")
            elif any(r.command_id == invocation.command_id for r in frame.results):
                feedback = (
                    f"Command {invocation.command_id} already has a saved result. "
                    "Inspect that result and continue remaining work. Use a fresh command "
                    "only for a new or corrected operation."
                )
                if frame.messages and frame.messages[-1] == feedback:
                    changes["status"] = "needs_attention"
                else:
                    changes["messages"] = (*frame.messages, feedback)
            elif frame.tool_calls >= frame.request.max_tool_calls:
                changes.update(
                    status="needs_attention",
                    messages=(*frame.messages, "Tool allowance exhausted; no dispatch was made."),
                )
            else:
                changes.update(
                    pending=invocation,
                    phase="tool_reserved",
                    tool_calls=frame.tool_calls + 1,
                    invocations=(*frame.invocations, invocation),
                    active_step_key=decision.step_key,
                    inspection_reads=(),
                )
                if write_connection is not None:
                    changes["write_connection_pins"] = {
                        **frame.write_connection_pins,
                        invocation.command_id: WriteConnectionPin.from_connection(write_connection),
                    }
                if decision.step_key is not None:
                    changes.update(
                        invocation_steps={
                            **frame.invocation_steps,
                            invocation.command_id: decision.step_key,
                        },
                        invocation_sources={
                            **frame.invocation_sources,
                            invocation.command_id: references,
                        },
                    )
        elif decision.kind == "inspect":
            assert decision.inspection is not None
            from fyralis.foundation import reserve_tool

            request = decision.inspection
            if (
                isinstance(request, WorkRecordRead)
                and request.key not in frame.invalidated_commands
                and (
                    request in frame.inspection_reads
                    or (
                        frame.inspection is not None
                        and frame.inspection.feedback is None
                        and frame.inspection.request == request
                    )
                )
                and inspect_record(frame, self._catalog(principal, frame), request).feedback is None
            ):
                feedback = (
                    "That exact page is already visible. Use it to make the pending decision."
                )
                if frame.messages and frame.messages[-1] == feedback:
                    changes["status"] = "needs_attention"
                else:
                    changes["messages"] = (*frame.messages, feedback)
            elif frame.tool_calls >= frame.request.max_tool_calls:
                changes.update(
                    status="needs_attention",
                    messages=(
                        *frame.messages,
                        "Tool allowance exhausted; no original-record read was made.",
                    ),
                )
            else:
                try:
                    self.require_readback_capacity(principal, frame, (None,))
                except ToolRejected as error:
                    return frame.model_copy(
                        update={
                            "phase": "idle",
                            "messages": (*frame.messages, str(error)),
                        }
                    )
                inspection = inspect_record(frame, self._catalog(principal, frame), request)
                selected = frame.inspection_reads
                previous = frame.inspection
                if (
                    previous is not None
                    and previous.feedback is None
                    and isinstance(previous.request, WorkRecordRead)
                    and previous.request not in selected
                ):
                    selected = (*selected, previous.request)
                if isinstance(request, WorkRecordRead) and inspection.feedback is None:
                    selected = (*[read for read in selected if read != request], request)
                    try:
                        self.context(
                            principal,
                            frame.model_copy(
                                update={
                                    "inspection": inspection,
                                    "inspection_reads": selected,
                                }
                            ),
                        )
                    except ContextCapacityError as error:
                        return frame.model_copy(
                            update={
                                "status": "needs_attention",
                                "phase": "idle",
                                "messages": (*frame.messages, str(error)),
                            }
                        )
                reserve_tool("inspect:" + frame.request.command_id + ":" + str(frame.model_calls))
                changes.update(
                    inspection=inspection,
                    tool_calls=frame.tool_calls + 1,
                    inspection_reads=selected,
                )
        elif decision.kind == "wait":
            assert decision.wait is not None
            try:
                require_step_ready(frame, decision.step_key)
                deferred = (
                    active_plan is not None
                    and decision.step_key is not None
                    and any(step.key == decision.step_key for step in active_plan.steps)
                    and self.is_deferred_wait(frame, decision.wait, decision.step_key)
                )
            except ToolRejected as error:
                return frame.model_copy(
                    update={
                        "phase": "idle",
                        "messages": (*frame.messages, str(error)),
                    }
                )
            if not self.clock.now() < decision.wait.expires_at <= frame.request.deadline:
                changes["messages"] = (*frame.messages, "Choose a wait inside the work deadline.")
            elif deferred:
                assert decision.step_key is not None
                if any(wait.key == decision.wait.key for wait in frame.deferred_waits.values()):
                    changes["messages"] = (*frame.messages, "Choose a distinct provider wait key.")
                else:
                    changes["deferred_waits"] = {
                        **frame.deferred_waits,
                        decision.step_key: decision.wait,
                    }
            elif (
                decision.wait.reason == "human_decision"
                and decision.wait.native_decision_id is None
                and any(
                    decision.step_key in rule.guarded_steps
                    for rule in frame.request.decision_requirements
                )
            ):
                feedback = (
                    "Propose the exact admitted action with kind=invoke for this guarded step. "
                    "Work will ask the requester to approve the action before dispatch."
                )
                changes["messages"] = (*frame.messages, feedback)
                if frame.messages and frame.messages[-1] == feedback:
                    changes["status"] = "needs_attention"
            elif frame.request.goal_step is not None and decision.wait.reason == "external_event":
                wait = self.resolve_external_wait(principal, frame, decision.wait)
                if wait is None:
                    feedback = (
                        "A confirmed request and an authorized reply route are required before "
                        "waiting. Use the saved outgoing command, do independent work, or explain "
                        "the missing prerequisite."
                    )
                    changes["messages"] = (*frame.messages, feedback)
                    if frame.messages and frame.messages[-1] == feedback:
                        changes["status"] = "needs_attention"
                else:
                    changes.update(status="waiting", wait=wait, active_step_key=decision.step_key)
            else:
                changes.update(
                    status="waiting", wait=decision.wait, active_step_key=decision.step_key
                )
        elif (verified := _completed_checks(frame, evidence_commands)) is not None:
            required_commands, missing = _required_goal_results(frame, verified)
            if missing:
                return frame.model_copy(
                    update={
                        "phase": "idle",
                        "messages": (
                            *frame.messages,
                            "Obtain the required Goal Next result: " + ", ".join(missing),
                        ),
                    }
                )
            exact_tools = {
                check.tool for check in frame.request.checks if check.exact_write is not None
            }
            native_checks = {
                check.key: verified[check.key]
                for check in frame.request.checks
                if check.tool in exact_tools
            }
            credited = set(verified.values())
            unverified = {
                r.command_id
                for r in frame.results
                if r.tool in exact_tools and r.command_id not in credited
            }
            changes.update(
                status="completed",
                completion_commands=tuple(
                    command
                    for command in dict.fromkeys((*evidence_commands, *required_commands))
                    if command not in unverified
                ),
                verified_checks=native_checks,
            )
        else:
            changes["messages"] = (
                *frame.messages,
                "Completion evidence does not meet every check.",
            )
        if changes.get("status") == "completed" and frame.request.maintenance is not None:
            mandate = frame.request.maintenance
            # A condition may age out while the completion decision is in flight.
            outcome = reassess_maintenance(frame, self.clock.now())
            if outcome.condition != "ready":
                changes.update(
                    status="needs_attention",
                    outcome=outcome,
                    completion_commands=frame.completion_commands,
                    verified_checks=frame.verified_checks,
                    messages=(
                        *frame.messages,
                        "Current complete observations do not establish the maintained condition.",
                    ),
                )
            else:
                changes.update(
                    status="waiting",
                    wait=WorkWait(
                        key="maintained:" + str(frame.version),
                        reason="external_event",
                        question="Maintaining the condition until the mandate ends.",
                        expires_at=min(
                            mandate.ends_at,
                            *(
                                o.observed_at + timedelta(seconds=mandate.fresh_for_seconds)
                                for o in outcome.observations
                            ),
                        ),
                    ),
                )
        return frame.model_copy(update=changes)

    def resume_rejected_destination(
        self, principal: PrincipalContext, frame: WorkFrame
    ) -> WorkFrame:
        """An explicit resume may retry a pre-dispatch denial, retaining its history.

        Never invalidate an action that reached the effect owner. The next attempt
        still reserves its own tool allowance and rechecks authority and labels.
        """
        if frame.has_reservation:
            return frame
        denied = {
            result.command_id
            for result in frame.results
            if result.command_id not in frame.invalidated_commands
            and result.status == "rejected"
            and result.feedback is not None
            and result.feedback.code == "destination_denied"
            and not self.dispatcher.has_saved_action(principal, result.command_id)
        }
        return self.invalidate_observations(frame, denied) if denied else frame

    def resume_write_connection(self, principal: PrincipalContext, frame: WorkFrame) -> WorkFrame:
        identifier = frame.pending.command_id if frame.pending else frame.write_connection_hold
        pin = frame.write_connection_pins.get(identifier) if identifier else None
        if (pin is None and frame.write_connection_hold is None) or any(
            result.command_id == identifier and result.status == "uncertain"
            for result in frame.results
        ):
            return frame
        invocation = next(i for i in frame.invocations if i.command_id == identifier)
        connection = self.dispatcher.write_connection(principal, invocation.tool, pin, resume=True)
        if connection is None:
            raise ToolRejected("write_connector_unavailable", "Restore the original write tool.")
        if (
            frame.pending is not None
            and (pin is None or connection.generation != pin.generation)
            and self.dispatcher.has_saved_action(principal, invocation.command_id)
        ):
            raise ToolRejected(
                "connector_write_reconcile_required",
                "Reconcile the exact saved action before resuming under the current connection.",
            )
        self.dispatcher.write_targets(
            principal,
            invocation,
            resource_ids=frame.request.resource_ids,
        )
        return frame.model_copy(
            update={
                "write_connection_hold": None,
                "write_connection_pins": {
                    **frame.write_connection_pins,
                    invocation.command_id: WriteConnectionPin.from_connection(connection),
                },
            }
        )

    def dispatch(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        guard: Callable[[], None] = lambda: None,
        *,
        parallel_read: bool = False,
        recheck_observations: Callable[[], bool] | None = None,
    ) -> WorkFrame:
        self._check(principal, frame)
        if frame.phase != "tool_reserved" or frame.pending is None:
            raise ValueError("Persist the tool reservation before dispatch")
        if frame.request.planning_required and (
            not frame.plan_history or frame.plan_needs_revision
        ):
            raise ToolRejected("plan_required", "Persist a current small plan before dispatch.")
        uncertain = any(
            r.command_id == frame.pending.command_id and r.status == "uncertain"
            for r in frame.results
        )

        pin = frame.write_connection_pins.get(frame.pending.command_id)
        connection = None

        def connection_hold(message: str) -> WorkFrame:
            return frame.model_copy(
                update={
                    "status": "needs_attention",
                    "messages": (*frame.messages, message),
                    "write_connection_hold": cast(ToolInvocation, frame.pending).command_id,
                }
            )

        if not uncertain:
            try:
                connection = self.dispatcher.write_connection(principal, frame.pending.tool, pin)
            except ToolRejected as error:
                return connection_hold(error.feedback.message)
            # Older in-flight writes have no record of the account shown at reservation.
            if pin is None and connection is not None:
                return connection_hold(
                    f"Review the pending write to {connection.provider} account "
                    f"{connection.actor_id} ({connection.connection_id}) before resuming."
                )
            if (
                pin is not None
                and connection is not None
                and connection.generation != pin.generation
                and self.dispatcher.has_saved_action(principal, frame.pending.command_id)
            ):
                return connection_hold(
                    "Reconcile the exact saved action before resuming under the current connection."
                )

        def check_decisions() -> None:
            for rule in frame.request.decision_requirements:
                if frame.active_step_key in rule.guarded_steps:
                    prompt = decision_prompt(frame, rule, self.clock.now())
                    if prompt is None or not decision_authorized(frame, prompt):
                        raise ToolRejected(
                            "decision_required",
                            "Accept the exact current result and action before delivery.",
                        )

        if not uncertain:
            require_step_ready(frame, frame.active_step_key)
            try:
                self._require_verifier(principal, frame, frame.pending)
            except ToolRejected as error:
                return frame.model_copy(
                    update={
                        "status": "needs_attention",
                        "messages": (*frame.messages, str(error)),
                    }
                )
            if self.action_decision is not None:
                wait = self.action_decision(principal, frame)
                if wait is not None:
                    if parallel_read:
                        raise ToolRejected(
                            "decision_required", "Use a serial step for this required approval."
                        )
                    return frame.model_copy(update={"status": "waiting", "wait": wait})
            for rule in frame.request.decision_requirements:
                if frame.active_step_key not in rule.guarded_steps:
                    continue
                prompt = decision_prompt(frame, rule, self.clock.now())
                if prompt is None:
                    return frame.model_copy(
                        update={
                            "status": "needs_attention",
                            "messages": (
                                *frame.messages,
                                "The required decision has no current result basis or has expired. Revise the result or stop this Work.",
                            ),
                        }
                    )
                if not decision_authorized(frame, prompt):
                    return frame.model_copy(
                        update={
                            "status": "waiting",
                            "wait": WorkWait(
                                key="decision:" + prompt.basis_digest[:48],
                                reason="human_decision",
                                question=rule.question,
                                expires_at=prompt.expires_at,
                                decision=prompt,
                            ),
                        }
                    )

        def checked_guard() -> None:
            guard()
            assert frame.pending is not None
            self.require_retry_ready(frame, frame.pending)
            if not uncertain:
                require_step_ready(frame, frame.active_step_key)
                self._require_producer_query(frame, frame.active_step_key, frame.pending)
                self._require_verifier(principal, frame, frame.pending, pursuit_reserved=True)
                check_decisions()
                if (
                    self.action_decision is not None
                    and self.action_decision(principal, frame) is not None
                ):
                    raise ToolRejected(
                        "decision_required", "Obtain the exact current native Decision."
                    )
            if (
                frame.request.step_bindings
                or frame.request.argument_constraints
                or frame.invocation_sources.get(frame.pending.command_id)
            ):
                checked = materialize_handoffs(
                    self.dispatcher,
                    principal,
                    frame,
                    frame.pending,
                    frame.invocation_steps.get(frame.pending.command_id),
                    frame.invocation_sources.get(frame.pending.command_id, ()),
                )
                if checked != frame.pending:
                    raise ToolRejected("handoff_changed", "Refresh the affected typed arguments.")

        def check_observations() -> None:
            if recheck_observations is None:
                if not self.live_observations(frame):
                    return
                raise ToolRejected(
                    "live_basis_check_required",
                    "Use the Work execution path to recheck live evidence before delivery.",
                )
            if recheck_observations():
                checked_guard()

        from fyralis.foundation import reserve_tool

        reserve_tool(frame.pending.command_id)
        result = self.dispatcher.invoke(
            principal,
            frame.pending,
            reconcile=uncertain,
            input_labels=frame.effective_labels(),
            pre_dispatch=checked_guard,
            pre_write=check_observations,
            resource_ids=frame.request.resource_ids,
            expected_connection=connection,
        )
        if result.feedback is not None and result.feedback.code == "work_write_connection_changed":
            return connection_hold(result.feedback.message)
        if uncertain:
            result = preserve_unresolved_readback(result)
        # Parallel reads are settled once on the leased frame in WorkService.
        settled = (
            settle_result(frame, result)
            if parallel_read
            else self.settle_tool_result(frame, result)
        )
        if result.status == "uncertain":
            return settled.model_copy(update={"status": "needs_attention"})
        if result.feedback is not None and result.feedback.code == "write_disconnected_before_send":
            return settled.model_copy(
                update={
                    "status": "needs_attention",
                    "phase": "idle",
                    "pending": None,
                    "write_connection_hold": result.command_id,
                    "messages": (*frame.messages, result.feedback.message),
                }
            )
        return settled.model_copy(update={"phase": "idle", "pending": None})

    def live_observations(self, frame: WorkFrame) -> tuple[tuple[ToolInvocation, ToolResult], ...]:
        invocations = {item.command_id: item for item in frame.invocations}
        latest: dict[tuple[ToolRef, str], tuple[ToolInvocation, ToolResult]] = {}
        for result in frame.results:
            if result.status != "completed":
                continue
            invocation = invocations.get(result.command_id)
            if invocation is not None:
                key = self.dispatcher.live_observation_key(invocation)
                if key is not None:
                    latest[key] = invocation, result
        return tuple(latest.values())

    def settle_tool_result(self, frame: WorkFrame, result: ToolResult) -> WorkFrame:
        settled = settle_result(frame, result)
        if result.status != "completed":
            return settled
        invocation = next((i for i in frame.invocations if i.command_id == result.command_id), None)
        key = self.dispatcher.live_observation_key(invocation) if invocation is not None else None
        if key is None:
            return self.settle_deferred_status(settled, result)
        # A new snapshot replaces an earlier snapshot in the same step. A separate
        # before/after step can still cite its own observation as historical evidence.
        step = frame.invocation_steps.get(result.command_id)
        active = {
            item.command_id
            for item in frame.results
            if item.status == "completed" and item.command_id not in frame.invalidated_commands
        }
        previous = {
            item.command_id
            for item in frame.invocations
            if item.command_id != result.command_id
            and item.command_id in active
            and frame.invocation_steps.get(item.command_id) == step
            and self.dispatcher.live_observation_key(item) == key
        }
        if previous:
            settled = self.invalidate_observations(settled, previous)
        return self.settle_deferred_status(settled, result)

    @staticmethod
    def invalidate_observations(frame: WorkFrame, stale_commands: set[str]) -> WorkFrame:
        stale = set(frame.invalidated_commands) | stale_commands
        while True:
            dependent = {
                command
                for command, refs in frame.invocation_sources.items()
                if any(ref.source_command_id in stale for ref in refs)
            } - stale
            if not dependent:
                break
            stale.update(dependent)
        invalid = tuple(result.command_id for result in frame.results if result.command_id in stale)
        return frame.model_copy(update={"invalidated_commands": invalid})

    def dispatch_parallel_read(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        invocation: ToolInvocation,
        guard: Callable[[], None],
    ) -> ToolResult:
        if invocation not in frame.pending_reads or frame.pending is not None:
            raise ValueError("Parallel dispatch requires a durable read reservation")
        step = frame.invocation_steps.get(invocation.command_id)
        if any(step in rule.guarded_steps for rule in frame.request.decision_requirements):
            raise ToolRejected("decision_required", "Use a serial step for this required approval.")

        def read_guard() -> None:
            guard()
            if not any(
                tool.tool == invocation.tool and tool.effect == "read"
                for tool in self._catalog(principal, frame)
            ):
                raise ToolRejected(
                    "parallel_effect", "This operation is no longer an authorized read."
                )

        read_guard()
        dispatched = self.dispatch(
            principal,
            frame.model_copy(
                update={"pending": invocation, "pending_reads": (), "active_step_key": step}
            ),
            read_guard,
            parallel_read=True,
        )
        return next(
            result for result in dispatched.results if result.command_id == invocation.command_id
        )
