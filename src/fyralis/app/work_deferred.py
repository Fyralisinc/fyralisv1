"""Bounded native polling for an installed provider job and its original Work wait."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from pydantic import Field

from fyralis.execution.contracts import InvocationInputReference, WorkFrame, WorkWait, settle_result
from fyralis.execution.handoffs import materialize_handoffs
from fyralis.execution.runner import (
    _prerequisite_keys,
    operation_id,
    require_step_ready,
    settle_deferred_waits,
)
from fyralis.execution.store import WorkConflict
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ToolFeedback, ToolInvocation, ToolRef, ToolRejected, ToolResult

if TYPE_CHECKING:
    from fyralis.app.company_work_installation import CompanyWorkInstallation


@dataclass(frozen=True)
class DeferredJobRoute:
    """An installed start operation and its read-only, same-account status operation."""

    start: ToolRef
    poll: ToolRef
    interval_seconds: int = 30

    def __post_init__(self) -> None:
        if self.start == self.poll or not 30 <= self.interval_seconds <= 3600:
            raise ValueError(
                "Deferred jobs require distinct operations and a bounded poll interval"
            )


class DeferredJobHandle(Contract):
    resource_id: str = Field(min_length=1, max_length=200)
    job_id: str = Field(min_length=1, max_length=200)


def deferred_poll_id(work_id: str, tool_calls: int) -> str:
    return operation_id(work_id, "deferred-poll:" + str(tool_calls))


def _handle(result: ToolResult) -> DeferredJobHandle:
    data = json.loads(result.data_json or "null")
    return DeferredJobHandle(resource_id=data["resource_id"], job_id=data["job_id"])


class DeferredJobIntake:
    def __init__(self, host: "CompanyWorkInstallation", routes: tuple[DeferredJobRoute, ...]):
        self.host = host
        self.routes = {route.start: route for route in routes}
        bindings = {binding.ref: binding for binding in host.bindings}
        if len(self.routes) != len(routes) or any(
            route.start not in bindings
            or route.poll not in bindings
            or bindings[route.poll].effect != "read"
            or bindings[route.start].connection_id != bindings[route.poll].connection_id
            for route in routes
        ):
            raise ValueError("Install each deferred job with one exact same-account status reader")
        self.connections = {route.start: bindings[route.start].connection_id for route in routes}

    def _same_target(self, origin: ToolRef, result: ToolResult, handle: DeferredJobHandle) -> bool:
        return any(
            r.resource_id == handle.resource_id and r.connection_id == self.connections[origin]
            for r in result.resources
        )

    def _status(self, origin: ToolRef, result: ToolResult, handle: DeferredJobHandle) -> str | None:
        if result.status != "completed":
            return None
        try:
            state = json.loads(result.data_json or "null")["status"]
            if (
                isinstance(state, str)
                and state in ("pending", "completed", "failed")
                and _handle(result) == handle
                and self._same_target(origin, result, handle)
            ):
                return state
        except (KeyError, TypeError, ValueError):
            pass
        return None

    def _origin(self, frame: WorkFrame, wait: WorkWait) -> ToolResult | None:
        if wait.reason != "external_event" or wait.originating_action_id is None:
            return None
        return next(
            (
                result
                for result in frame.results
                if result.command_id == wait.originating_action_id and result.tool in self.routes
            ),
            None,
        )

    def is_deferred_wait(self, frame: WorkFrame, wait: WorkWait, step_key: str) -> bool:
        origin = self._origin(frame, wait)
        if origin is None:
            return False
        route = self.routes[origin.tool]
        if (
            origin.status != "completed"
            or origin.command_id in frame.invalidated_commands
            or route.poll not in frame.request.tools
            or (
                frame.request.step_bindings
                and not any(
                    step.key == step_key and route.poll in step.tools
                    for step in frame.request.step_bindings
                )
            )
        ):
            raise ToolRejected(
                "deferred_wait_origin",
                "Wait on the exact confirmed job and its admitted poll step.",
            )
        return True

    def outside_approval_basis(self, frame: WorkFrame, result: ToolResult) -> bool:
        """Only an installed, parallel poll issued after the proposed action is separate."""
        pending = frame.pending
        if pending is None or result.tool not in {route.poll for route in self.routes.values()}:
            return False
        commands = [invocation.command_id for invocation in frame.invocations]
        return (
            result.command_id in commands
            and pending.command_id in commands
            and commands.index(result.command_id) > commands.index(pending.command_id)
            and self._independent(frame, frame.invocation_steps.get(result.command_id))
        )

    @staticmethod
    def _independent(frame: WorkFrame, poll_step: str | None) -> bool:
        guarded = frame.active_step_key
        if guarded is None or poll_step is None or frame.plan_needs_revision:
            return False
        if guarded == poll_step or poll_step in _prerequisite_keys(frame, guarded):
            return False
        if guarded in _prerequisite_keys(frame, poll_step):
            return False
        if any(
            poll_step in rule.basis_steps and guarded in rule.guarded_steps
            for rule in frame.request.decision_requirements
        ):
            return False
        return not any(
            (handoff.source_step == poll_step and handoff.target_step == guarded)
            or (handoff.source_step == guarded and handoff.target_step == poll_step)
            for handoff in frame.request.handoffs
        )

    def _permits_poll(self, frame: WorkFrame, wait: WorkWait, poll_step: str | None) -> bool:
        if poll_step is not None and frame.deferred_waits.get(poll_step) == wait:
            return frame.status in {"queued", "running"} or (
                frame.status == "waiting"
                and frame.wait is not None
                and (frame.wait.reason == "external_event" or self._independent(frame, poll_step))
            )
        return frame.status == "waiting" and frame.wait == wait

    def poll(self, principal: PrincipalContext, work_id: str) -> bool:
        """Return whether an external wait belongs to an installed deferred job route."""
        work = self.host.work
        frame = work.store.read(principal, work_id)
        for poll_step, wait in frame.deferred_waits.items():
            current = work.store.read(principal, work_id)
            if current.deferred_waits.get(poll_step) == wait:
                self._poll(principal, current, wait, poll_step)
        current_wait = frame.wait
        if current_wait is None:
            return False
        if current_wait in frame.deferred_waits.values():
            return True
        return self._poll(principal, frame, current_wait, frame.active_step_key)

    def _poll(
        self, principal: PrincipalContext, frame: WorkFrame, wait: WorkWait, poll_step: str | None
    ) -> bool:
        work = self.host.work
        work_id = frame.request.command_id
        origin = self._origin(frame, wait)
        if origin is None:
            return False
        route = self.routes[origin.tool]
        step = frame.request.goal_step
        goal = self.host.goal_completion

        def goal_owns() -> bool:
            if step is None:
                return True
            if goal is None:
                return False
            state = goal.pursuits.read(principal, step.pursuit_id)
            if not goal.pursuits.owns_reply_poll(state, step, work_id):
                return False
            goal.authorize_pursuit(principal, state)
            return True

        def wait_current(current: WorkFrame) -> bool:
            return (
                self._permits_poll(current, wait, poll_step)
                and (
                    current.phase == "idle"
                    or (
                        current.phase == "tool_reserved"
                        and current.pending is not None
                        and current.status == "waiting"
                        and current.wait is not None
                        and current.wait.reason == "human_decision"
                    )
                )
                and origin.command_id not in current.invalidated_commands
                and self.host.clock.now() < min(current.request.deadline, wait.expires_at)
                and work.authorize(principal, current.request)
            )

        if (
            not wait_current(frame)
            or origin.status != "completed"
            or route.poll not in frame.request.tools
            or not goal_owns()
        ):
            return True
        # This read reauthorizes the start result and the surrounding Work context.
        frame = work.read(principal, work_id)
        if not wait_current(frame) or not work._context_is_current(principal, frame):
            return True
        try:
            handle = _handle(origin)
        except (KeyError, TypeError, ValueError):
            return True
        if not self._same_target(origin.tool, origin, handle):
            return True

        # Recover the authorized saved result before considering another provider contact.
        with work.store.connect() as conn:
            prior = conn.execute(
                "SELECT command_id,intent_json FROM tool_execution.work_commands "
                "WHERE (tenant_id,principal_id,work_id)=(%s,%s,%s) "
                "AND intent_json::jsonb->>'kind'='deferred_poll' "
                "AND intent_json::jsonb->>'origin'=%s AND intent_json::jsonb->>'wait_key'=%s "
                "ORDER BY (intent_json::jsonb->>'version')::int DESC LIMIT 1",
                (*work.store.key(principal, work_id), origin.command_id, wait.key),
            ).fetchone()
        if prior is not None:
            saved = next((r for r in frame.results if r.command_id == prior[0]), None)
            state = self._status(origin.tool, saved, handle) if saved is not None else None
            if state in {"completed", "failed"}:
                self._wake(principal, frame, wait, poll_step, goal_owns, state, prior[0])
                return True
            if self.host.clock.now() < datetime.fromisoformat(
                json.loads(prior[1])["at"]
            ) + timedelta(seconds=route.interval_seconds):
                return True
        if frame.tool_calls >= frame.request.max_tool_calls or not any(
            handle.resource_id in description.resource_ids
            for description in self.host.dispatcher.discover(
                principal, refs=frozenset({route.poll})
            )
        ):
            return True
        approval_readbacks = 0
        if frame.wait is not None and frame.wait.reason == "human_decision" and frame.pending:
            try:
                destinations = self.host.dispatcher.write_targets(
                    principal, frame.pending, resource_ids=frame.request.resource_ids
                )
                approval_readbacks = work.runner._require_verifier(
                    principal, frame, frame.pending, additional_calls=1
                )
            except (ToolRejected, PermissionError):
                return True
            if handle.resource_id in destinations:
                return True

        poll = ToolInvocation(
            command_id=deferred_poll_id(work_id, frame.tool_calls),
            tool=route.poll,
            arguments_json=handle.model_dump_json(),
        )
        references = tuple(
            InvocationInputReference(
                source_command_id=origin.command_id,
                output_pointer=handoff.output_pointer,
                target_pointer=handoff.argument_pointer,
            )
            for handoff in frame.request.handoffs
            if handoff.target_tool == route.poll and handoff.target_step == poll_step
        )

        def check_binding(current: WorkFrame) -> None:
            require_step_ready(current, poll_step, poll_deferred_step=True)
            work.runner.require_retry_ready(current, poll)
            if current.request.step_bindings:
                checked = materialize_handoffs(
                    self.host.dispatcher, principal, current, poll, poll_step, references
                )
                if DeferredJobHandle.model_validate_json(checked.arguments_json) != handle:
                    raise ToolRejected("deferred_job_changed", "The installed job handle changed")
            work.runner._require_producer_query(current, poll_step, poll)

        def reserve(current: WorkFrame) -> WorkFrame:
            if not wait_current(current):
                raise WorkConflict("The original deferred job wait changed")
            return current.model_copy(
                update={
                    "tool_calls": current.tool_calls + 1,
                    "invocations": (*current.invocations, poll),
                }
            )

        try:
            check_binding(frame)
            verification_calls = work.runner.require_readback_capacity(principal, frame, (poll,))
            if (
                frame.request.max_tool_calls - frame.tool_calls
                <= approval_readbacks + verification_calls
            ):
                return True
        except (ToolRejected, PermissionError, ValueError):
            return True
        try:
            now = self.host.clock.now()
            lease_until = now + work.lease_duration
            with work.store.connect() as conn:
                if step is not None and (
                    goal is None
                    or not goal.pursuits.reserve_reply_poll(
                        conn,
                        principal,
                        step,
                        work_id,
                        poll.command_id,
                        keep_tool_calls=approval_readbacks + verification_calls,
                    )
                ):
                    return True
                row = work.store._load(conn, principal, work_id, lock=True)
                if row["version"] != frame.version or (
                    row["lease_until"] is not None and row["lease_until"] > now
                ):
                    raise WorkConflict("Deferred poll was already reserved or the wait changed")
                reserved = work.store.command(
                    principal,
                    work_id,
                    poll.command_id,
                    frame.version,
                    {
                        "kind": "deferred_poll",
                        "origin": origin.command_id,
                        "wait_key": wait.key,
                        "at": now.isoformat(),
                    },
                    reserve,
                    _connection=conn,
                    _lease_until=lease_until,
                )
        except WorkConflict:
            return True

        def guard() -> None:
            current = work.read(principal, work_id)
            if (
                not wait_current(current)
                or current.version != reserved.version
                or self.host.clock.now() >= lease_until
                or not goal_owns()
                or not work._context_is_current(principal, current)
            ):
                raise ToolRejected("wait_changed", "The deferred job wait is no longer authorized")
            check_binding(current)

        result = self.host.dispatcher.invoke(
            principal,
            poll,
            input_labels=reserved.effective_labels(),
            pre_dispatch=guard,
            resource_ids=frame.request.resource_ids,
        )
        state = self._status(origin.tool, result, handle)
        if result.status == "completed" and state is None:
            # Payloads for a different provider job never become visible as receipts.
            result = result.model_copy(
                update={
                    "status": "rejected",
                    "data_json": None,
                    "feedback": ToolFeedback(
                        code="deferred_result_mismatch",
                        message="The provider result did not match the original job.",
                    ),
                }
            )
        with work.store.connect() as conn:
            row = work.store._load(conn, principal, work_id, lock=True)
            latest = row["frame"]
            if (
                latest.version != reserved.version
                or not wait_current(latest)
                or (self.host.clock.now() >= lease_until)
            ):
                # A late read may never replace an already-admitted plan or use its lease.
                return True
            updated = settle_result(latest, result)
            if state == "completed" and poll_step is not None:
                updated = updated.model_copy(
                    update={
                        "invocation_steps": {
                            **updated.invocation_steps,
                            poll.command_id: poll_step,
                        },
                        "invocation_sources": {
                            **updated.invocation_sources,
                            poll.command_id: references,
                        },
                    }
                )
            elif state in {"pending", "failed"}:
                # Provider status snapshots can inform the plan but cannot satisfy checks.
                updated = updated.model_copy(
                    update={
                        "invalidated_commands": (*updated.invalidated_commands, poll.command_id),
                    }
                )
            updated = work.store._write(conn, principal, row, updated, "deferred_poll_result")
        if state in {"completed", "failed"}:
            self._wake(principal, updated, wait, poll_step, goal_owns, state, poll.command_id)
        return True

    def _wake(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        wait: WorkWait,
        poll_step: str | None,
        goal_owns: Callable[[], bool],
        state: str,
        poll_id: str,
    ) -> None:
        work = self.host.work
        if not goal_owns() or not work._context_is_current(principal, frame):
            return
        work_id = frame.request.command_id

        def resume(current: WorkFrame) -> WorkFrame:
            if (
                not self._permits_poll(current, wait, poll_step)
                or self.host.clock.now() >= min(wait.expires_at, current.request.deadline)
                or not work.authorize(principal, current.request)
            ):
                raise WorkConflict("The exact deferred wait no longer permits resumption")
            still_waiting = current.status == "waiting" and current.wait != wait
            return settle_deferred_waits(
                current.model_copy(
                    update={
                        "status": "waiting" if still_waiting else "queued",
                        "wait": current.wait if still_waiting else None,
                        "deferred_waits": {
                            step: held
                            for step, held in current.deferred_waits.items()
                            if step != poll_step or held != wait
                        },
                        "plan_needs_revision": current.plan_needs_revision
                        or (state == "failed" and current.request.planning_required),
                        "messages": (
                            *current.messages,
                            f"Provider job {state}. Review its saved status.",
                        ),
                    }
                )
            )

        try:
            with work.store.connect() as conn:
                step = frame.request.goal_step
                goal = self.host.goal_completion
                if step is not None:
                    if goal is None:
                        return
                    owner, _, _ = goal.pursuits._load(conn, principal, step.pursuit_id, lock=True)
                    if not goal.pursuits.owns_reply_poll(owner, step, work_id):
                        return
                row = work.store._load(conn, principal, work_id, lock=True)
                if row["lease_until"] is not None and row["lease_until"] > self.host.clock.now():
                    return
                work.store.command(
                    principal,
                    work_id,
                    operation_id(work_id, "deferred-resume:" + poll_id),
                    frame.version,
                    {"kind": "deferred_response", "poll": poll_id, "state": state},
                    resume,
                    _connection=conn,
                )
        except WorkConflict:
            # The exact receipt remains available on later eligible polls.
            return
