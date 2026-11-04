"""Small execution core. The caller persists reservations before contacting a provider."""

import hashlib
import json
from collections.abc import Callable
from datetime import timedelta
from typing import Protocol

from pydantic import ValidationError

from fyralis.execution.contracts import WorkContext, WorkDecision, WorkFrame, WorkWait
from fyralis.execution.handoffs import materialize_handoffs
from fyralis.foundation import Clock, PrincipalContext, SystemClock, can_read
from fyralis.tools import ToolDispatcher, ToolRejected, canonical_json


class WorkModel(Protocol):
    def next(self, context: WorkContext) -> WorkDecision: ...


def pointer(value: object, path: str) -> object:
    for part in path.split("/")[1:]:
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(value, dict):
            value = value[part]
        elif isinstance(value, list):
            value = value[int(part)]
        else:
            raise ValueError("Completion path is absent")
    return value


def operation_id(work_id: str, command: str) -> str:
    prefix = "work:" + hashlib.sha256(work_id.encode()).hexdigest()[:20] + ":"
    return (
        command
        if command.startswith(prefix)
        else prefix + hashlib.sha256(command.encode()).hexdigest()
    )


def completion_satisfied(frame: WorkFrame, commands: tuple[str, ...]) -> bool:
    if len(set(commands)) != len(commands):
        return False
    selected = [
        r
        for r in frame.results
        if r.command_id in commands
        and r.status == "completed"
        and r.command_id not in frame.invalidated_commands
    ]
    if len(selected) != len(commands):
        return False
    for check in frame.request.checks:
        matches = []
        for result in selected:
            if (
                result.tool != check.tool
                or result.data_json is None
                or not check.resource_ids <= {r.resource_id for r in result.resources}
            ):
                continue
            try:
                actual = pointer(json.loads(result.data_json), check.pointer)
                expected = json.loads(check.equals_json)
                # JSON true must not match integer 1.
                matches.append(canonical_json(actual) == canonical_json(expected))
            except (KeyError, IndexError, TypeError, ValueError):
                continue
        if not any(matches):
            return False
    return True


class WorkRunner:
    def __init__(self, dispatcher: ToolDispatcher, model: WorkModel, *, clock: Clock | None = None):
        self.dispatcher, self.model, self.clock = dispatcher, model, clock or SystemClock()

    def _check(self, principal: PrincipalContext, frame: WorkFrame) -> None:
        if frame.status not in {"queued", "running"} or frame.request.deadline <= self.clock.now():
            raise ToolRejected("work_stopped", "Resume eligible work under its current limits.")
        if any(not can_read(label, principal) for label in frame.labels):
            raise ToolRejected("work_access_changed", "Restore access to the work inputs.")

    def reserve_model(self, principal: PrincipalContext, frame: WorkFrame) -> WorkFrame:
        self._check(principal, frame)
        if frame.phase != "idle" or frame.pending is not None:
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
        return frame.model_copy(
            update={
                "status": "running",
                "phase": "model_reserved",
                "model_calls": frame.model_calls + 1,
            }
        )

    def decide(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        guard: Callable[[], None] = lambda: None,
    ) -> WorkFrame:
        self._check(principal, frame)
        if frame.phase != "model_reserved":
            raise ValueError("Persist a model reservation before deciding")
        catalog = self.dispatcher.discover(principal, refs=frozenset(frame.request.tools))
        if frame.request.resource_ids is not None:
            catalog = tuple(
                t.model_copy(
                    update={
                        "resource_ids": tuple(
                            sorted(set(t.resource_ids) & frame.request.resource_ids)
                        )
                    }
                )
                for t in catalog
            )
        rejected = {r.command_id for r in frame.results if r.status == "rejected"}
        available = {tool.tool for tool in catalog}
        context = WorkContext(
            frame=frame,
            tools=catalog,
            correctable_commands=self.dispatcher.correctable_commands(
                principal,
                tuple(
                    i for i in frame.invocations if i.command_id in rejected and i.tool in available
                ),
            ),
        )
        if len(context.model_dump_json().encode()) > 262_144:
            return frame.model_copy(
                update={
                    "status": "needs_attention",
                    "phase": "idle",
                    "messages": (*frame.messages, "Work context exceeds the model input boundary."),
                }
            )
        try:
            decision = self.model.next(context)
            decision = WorkDecision.model_validate_json(decision.model_dump_json())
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
                        "Preserve the original request, current plan and tool authority.",
                    ),
                }
            )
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
                        "Refresh current inputs before continuing; the contact remains charged.",
                    ),
                }
            )
        active_plan = frame.plan_history[-1] if frame.plan_history else None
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
            ):
                changes["messages"] = (
                    *frame.messages,
                    "Plan must use the next version and exactly the original completion keys; "
                    "it cannot change the requested outcome, authority or limits.",
                )
            else:
                changes.update(
                    plan_history=(*frame.plan_history, decision.plan),
                    plan_needs_revision=False,
                    active_step_key=None,
                )
        elif frame.request.planning_required and (active_plan is None or frame.plan_needs_revision):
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
        elif decision.kind == "invoke":
            assert decision.invocation is not None
            invocation = decision.invocation.model_copy(
                update={
                    "command_id": operation_id(
                        frame.request.command_id, decision.invocation.command_id
                    ),
                    "corrects_command_id": operation_id(
                        frame.request.command_id, decision.invocation.corrects_command_id
                    )
                    if decision.invocation.corrects_command_id
                    else None,
                }
            )
            references = tuple(
                ref.model_copy(
                    update={
                        "source_command_id": operation_id(
                            frame.request.command_id, ref.source_command_id
                        )
                    }
                )
                for ref in decision.input_references
            )
            if frame.request.step_bindings or frame.request.argument_constraints or references:
                try:
                    invocation = materialize_handoffs(
                        self.dispatcher, principal, frame, invocation, decision.step_key, references
                    )
                except (ToolRejected, PermissionError, ValueError) as error:
                    feedback = (
                        str(error)
                        if not isinstance(error, ToolRejected)
                        else error.feedback.message
                    )
                    return frame.model_copy(
                        update={
                            "phase": "idle",
                            "messages": (
                                *frame.messages,
                                "Correct the typed step input: " + feedback,
                            ),
                        }
                    )
            if invocation.tool not in {t.tool for t in catalog}:
                changes["messages"] = (*frame.messages, "Discover a permitted work tool.")
            elif any(r.command_id == invocation.command_id for r in frame.results):
                changes["messages"] = (
                    *frame.messages,
                    "Use a new command for a corrected request.",
                )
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
                )
                if frame.request.step_bindings and decision.step_key is not None:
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
        elif decision.kind == "wait":
            assert decision.wait is not None
            if not self.clock.now() < decision.wait.expires_at <= frame.request.deadline:
                changes["messages"] = (*frame.messages, "Choose a wait inside the work deadline.")
            else:
                changes.update(
                    status="waiting", wait=decision.wait, active_step_key=decision.step_key
                )
        elif completion_satisfied(
            frame,
            tuple(operation_id(frame.request.command_id, c) for c in decision.evidence_commands),
        ):
            changes.update(
                status="completed",
                completion_commands=tuple(
                    operation_id(frame.request.command_id, c) for c in decision.evidence_commands
                ),
            )
        else:
            changes["messages"] = (
                *frame.messages,
                "Completion evidence does not meet every check.",
            )
        if changes.get("status") == "completed" and frame.request.maintenance is not None:
            mandate = frame.request.maintenance
            if frame.outcome is None or frame.outcome.condition != "ready":
                changes.update(
                    status="needs_attention",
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
                                for o in frame.outcome.observations
                            ),
                        ),
                    ),
                )
        return frame.model_copy(update=changes)

    def dispatch(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        guard: Callable[[], None] = lambda: None,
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

        def checked_guard() -> None:
            guard()
            if frame.request.step_bindings or frame.request.argument_constraints:
                assert frame.pending is not None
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

        result = self.dispatcher.invoke(
            principal,
            frame.pending,
            reconcile=uncertain,
            input_labels=frame.labels,
            pre_dispatch=checked_guard,
            resource_ids=frame.request.resource_ids,
        )
        results = (*[r for r in frame.results if r.command_id != result.command_id], result)
        labels = (
            tuple(dict.fromkeys((*frame.labels, result.access)))
            if result.status == "completed"
            else frame.labels
        )
        if result.status == "uncertain":
            return frame.model_copy(
                update={"status": "needs_attention", "results": results, "labels": labels}
            )
        return frame.model_copy(
            update={"phase": "idle", "pending": None, "results": results, "labels": labels}
        )
