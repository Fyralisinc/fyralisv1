"""Native work commands and one-step worker over the same runner and tool service."""

import contextlib
import hashlib
import json
import secrets
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextvars import copy_context
from datetime import timedelta
from threading import Lock
from typing import Any, cast

from pydantic import JsonValue

from fyralis.execution.conditions import (
    ConditionAssessment,
    ConditionObservation,
    MaintainedCondition,
    assess_conditions,
)
from fyralis.execution.contracts import (
    WorkControlAcknowledgement,
    WorkControlReceipt,
    WorkFrame,
    WorkInput,
    WorkRequest,
    interrupt_parallel_reads,
    settle_result,
)
from fyralis.execution.decisions import DecisionReceipt, DecisionReply, decision_prompt
from fyralis.execution.goal_pursuit import GoalPursuit
from fyralis.execution.outcomes import (
    MaintainedOutcome,
    OutcomeAssessment,
    ReviewObservation,
    assess_outcome,
)
from fyralis.execution.preparation_contracts import (
    AskPreparationContext,
    PreparationCommand,
    PreparationFeedback,
    PreparedCommand,
    WorkKind,
    preparation_digest,
)
from fyralis.execution.runner import WorkRunner, operation_id, settle_deferred_waits
from fyralis.execution.store import PostgresWorkStore, WorkConflict, WorkNotFound
from fyralis.foundation import AccessLabel, PrincipalContext, PursuitDispatchDenied, can_read
from fyralis.tools import (
    ToolInvocation,
    ToolRef,
    ToolRejected,
    ToolResult,
    canonical_json,
    preserve_unresolved_readback,
)


class WorkService:
    def __init__(
        self,
        store: PostgresWorkStore,
        runner: WorkRunner,
        *,
        authorize: Callable[[PrincipalContext, WorkRequest], bool],
        labels: Callable[
            [PrincipalContext, WorkRequest], tuple[AccessLabel, ...]
        ] = lambda p, r: (),
        lease_duration: timedelta = timedelta(minutes=5),
        authorize_input: Callable[[PrincipalContext, WorkInput], bool] = lambda p, i: False,
        input_is_current: Callable[[PrincipalContext, WorkInput], bool] = lambda p, i: True,
        inputs: Callable[[PrincipalContext, WorkRequest], tuple[WorkInput, ...]] = lambda p, r: (),
        prepare: Callable[[PrincipalContext, str, str, str, str], WorkRequest | None] | None = None,
        prepare_command_request: Callable[
            [PrincipalContext, PreparationCommand], PreparedCommand | PreparationFeedback
        ]
        | None = None,
        prepare_intent_command: Callable[
            [PrincipalContext, PreparationCommand], PreparationCommand | PreparationFeedback
        ]
        | None = None,
        saved_reads_only: bool = False,
    ):
        if lease_duration <= timedelta(0):
            raise ValueError("Work lease duration must be positive")
        self.store, self.runner, self.authorize = store, runner, authorize
        self.labels, self.lease_duration = labels, lease_duration
        self.prepare = prepare
        self.inputs, self.authorize_input = inputs, authorize_input
        self.saved_reads_only = saved_reads_only
        self._list_cursors: OrderedDict[str, tuple[str, str, str | None, str | None, str]] = (
            OrderedDict()
        )
        self._list_cursor_lock = Lock()
        self.input_is_current = input_is_current
        self.live_input_observation: Callable[
            [PrincipalContext, WorkFrame, WorkInput], tuple[ToolInvocation, ToolResult] | None
        ] = lambda *_: None
        self.validate_fresh_write: Callable[[PrincipalContext, WorkFrame, ToolInvocation], None] = (
            lambda *_: None
        )
        self.prepare_command_request = prepare_command_request
        self.prepare_intent_command = prepare_intent_command
        self.prepare_goal: (
            Callable[
                [PrincipalContext, str, str, str, str | None],
                GoalPursuit | WorkFrame | PreparationFeedback,
            ]
            | None
        ) = None
        self.goal_pursuit_service: Any | None = None
        self.compiled_verification: Callable[[PrincipalContext, WorkFrame], WorkFrame | None] = (
            lambda *_: None
        )
        self.pursuit_tick: (
            Callable[
                [PrincipalContext, str, Callable[[PrincipalContext, str], WorkFrame]], WorkFrame
            ]
            | None
        ) = None
        self.pursuit_denial: (
            Callable[[PrincipalContext, WorkFrame, PursuitDispatchDenied], None] | None
        ) = None

    def _require_writable(self) -> None:
        if self.saved_reads_only:
            raise PermissionError("This Work service permits saved reads only")

    def prepare_command(
        self, principal: PrincipalContext, command: PreparationCommand
    ) -> WorkFrame | PreparationFeedback:
        """One origin-aware admission path; immutable replay precedes fresh preparation."""
        self._require_writable()
        digest = preparation_digest(command)
        try:
            prior = self.read(principal, command.command_id)
        except WorkNotFound:
            prior = None
        if prior is not None:
            if prior.request.preparation_version != 1 or prior.request.instruction_digest != digest:
                raise WorkConflict("This command already names different preparation values")
            if not self.authorize(principal, prior.request):
                raise PermissionError("Current work admission authority has changed")
            return prior
        if self.prepare_command_request is None:
            return PreparationFeedback(
                status="unavailable", message="Company work is not installed."
            )
        prepared = self.prepare_command_request(principal, command)
        if isinstance(prepared, PreparationFeedback):
            return prepared
        if (
            prepared.request.command_id != command.command_id
            or prepared.request.outcome != command.outcome
            or prepared.request.instruction_digest != digest
            or prepared.request.preparation_version != 1
        ):
            raise ValueError("Preparation must preserve its full native command and issued scope")
        return self.submit(principal, prepared.request, inputs=prepared.inputs)

    def prepare_intent(
        self,
        principal: PrincipalContext,
        command_id: str,
        message: str,
        outcome: str,
        kind: str,
        *,
        values: dict[str, JsonValue] | None = None,
    ) -> WorkFrame | None:
        self._require_writable()
        if self.prepare_intent_command is not None:
            command = self.prepare_intent_command(
                principal,
                PreparationCommand(
                    command_id=command_id,
                    instruction=message,
                    outcome=outcome,
                    kind=cast(WorkKind, kind),
                    context=AskPreparationContext(question_run_id=command_id),
                    values=values or {},
                ),
            )
            if isinstance(command, PreparationFeedback):
                from fyralis.execution.grounding import GroundingResult, WorkPreparationNeeded

                raise WorkPreparationNeeded(
                    GroundingResult(
                        status="needs_clarification"
                        if command.status == "needs_clarification"
                        else "denied",
                        question=command.message,
                    )
                )
            prepared = self.prepare_command(principal, command)
            if isinstance(prepared, PreparationFeedback):
                from fyralis.execution.grounding import GroundingResult, WorkPreparationNeeded

                raise WorkPreparationNeeded(
                    GroundingResult(
                        status="needs_clarification"
                        if prepared.status == "needs_clarification"
                        else "denied",
                        question=prepared.message,
                    )
                )
            return prepared
        if values:
            from fyralis.execution.grounding import GroundingResult, WorkPreparationNeeded

            raise WorkPreparationNeeded(
                GroundingResult(
                    status="needs_clarification",
                    question="Install the parameterized company preparation path for typed values.",
                )
            )
        digest = hashlib.sha256(
            json.dumps([message, outcome, kind], separators=(",", ":")).encode()
        ).hexdigest()
        try:
            previous = self.read(principal, command_id)
        except WorkNotFound:
            previous = None
        if previous is not None:
            if previous.request.instruction_digest != digest:
                raise WorkConflict("This command already names a different current instruction")
            if not self.authorize(principal, previous.request):
                raise PermissionError("Work admission has changed")
            return previous
        if self.prepare is None:
            return None
        request = self.prepare(principal, command_id, message, outcome, kind)
        if request is None:
            return None
        if request.command_id != command_id or request.outcome != outcome:
            raise ValueError("Prepared work must preserve the current request identity and outcome")
        return self.submit(principal, request.model_copy(update={"instruction_digest": digest}))

    def submit(
        self,
        principal: PrincipalContext,
        request: WorkRequest,
        *,
        inputs: tuple[WorkInput, ...] | None = None,
    ) -> WorkFrame:
        self._require_writable()
        if not self.authorize(principal, request):
            raise PermissionError("Work scope and finite allowances require a current host grant")
        if request.deadline <= self.runner.clock.now():
            raise ValueError("Work must have a future deadline")
        selected = self.inputs(principal, request) if inputs is None else inputs
        if not all(self.authorize_input(principal, item) for item in selected):
            raise PermissionError("Company work context requires its current native reader")
        labels = tuple(
            dict.fromkeys((*self.labels(principal, request), *(item.access for item in selected)))
        )
        return self._authorized_frame(
            principal, self.store.submit(principal, request, labels, selected)
        )

    def read(self, principal: PrincipalContext, work_id: str) -> WorkFrame:
        if self.saved_reads_only:
            return self.read_saved(principal, work_id)
        frame = self.store.expire(principal, work_id, self.runner.clock.now())
        return self._authorized_frame(principal, frame)

    def read_with_committed_reply(
        self,
        principal: PrincipalContext,
        work_id: str | None,
    ) -> tuple[WorkFrame, tuple[int, str] | None] | None:
        if work_id is not None:
            frame = self.read(principal, work_id)
            record = self.store.committed_reply(principal, frame=frame)
            return frame, (record[1], record[2]) if record else None
        record = self.store.committed_reply(principal)
        if record is None:
            return None
        work_id, version, message = record
        try:
            frame = self.read(principal, work_id)
        except (WorkNotFound, PermissionError):
            return None
        return (frame, (version, message)) if version <= frame.version else None

    def read_saved(self, principal: PrincipalContext, work_id: str) -> WorkFrame:
        """Read committed custody without settling expiry or taking a writer lock.

        Native verifiers may use this reader while observation publication owns the work
        row. Mandate/deadline settlement remains with the ordinary read/worker boundary.
        """
        return self._authorized_frame(principal, self.store.read(principal, work_id))

    def read_source_custody(self, principal: PrincipalContext, work_id: str) -> WorkFrame:
        """Read authorized human/input custody without recursively grading tool results.

        A verifier can read this Work's inputs and human replies while its own saved
        result is being reauthorized. The store checks actor and labels; current native
        input readers still apply. This reader does not verify or settle execution.
        """
        frame = self.store.read(principal, work_id)
        if not all(self.authorize_input(principal, item) for item in frame.inputs):
            raise PermissionError("Company work context is no longer authorized")
        return frame

    def _authorized_frame(self, principal: PrincipalContext, frame: WorkFrame) -> WorkFrame:
        if any(not can_read(label, principal) for label in frame.effective_labels()):
            raise PermissionError("Current access does not cover the work inputs")
        if not all(self.authorize_input(principal, item) for item in frame.inputs):
            raise PermissionError("Company work context is no longer authorized")
        labels = list(frame.effective_labels())
        covered = frozenset().union(*(label.required_compartments for label in labels))
        completed = {r.command_id: r for r in frame.results if r.status == "completed"}
        for invocation in frame.invocations:
            if invocation.command_id in completed:
                current_labels = self.runner.dispatcher.current_labels(
                    principal,
                    invocation,
                    resource_ids=frame.request.resource_ids,
                    result=completed[invocation.command_id],
                )
                for label in current_labels:
                    if not label.required_compartments <= covered:
                        labels.append(label)
                        covered |= label.required_compartments
        return frame.model_copy(update={"labels": tuple(dict.fromkeys(labels))})

    def list(
        self,
        principal: PrincipalContext,
        *,
        status: str | None = None,
        cursor: str | None = None,
        limit: int = 20,
        goal_id: str | None = None,
        saved_only: bool = False,
    ) -> dict[str, object]:
        """Bounded projection; each result passes the exact native historical reader."""
        valid = {
            "queued",
            "running",
            "waiting",
            "needs_attention",
            "completed",
            "failed",
            "cancelled",
        }
        if status is not None and status not in valid:
            raise ValueError("Choose an existing work status")
        if (
            not 1 <= limit <= 50
            or (cursor is not None and len(cursor) > 200)
            or (goal_id is not None and not 1 <= len(goal_id) <= 200)
        ):
            raise ValueError("Work pagination is bounded")
        scope = (str(principal.tenant_id), str(principal.principal_id), status, goal_id)
        after = None
        if cursor is not None:
            with self._list_cursor_lock:
                position = self._list_cursors.get(cursor)
                if position is None or position[:4] != scope:
                    raise ValueError(
                        "Work cursor expired or belongs to a different listing; restart it"
                    )
                self._list_cursors.move_to_end(cursor)
                after = position[4]
        with self.store.connect() as conn:
            rows = conn.execute(
                "SELECT work_id FROM tool_execution.work WHERE tenant_id=%s AND principal_id=%s "
                "AND (%s::text IS NULL OR frame_json::jsonb->>'status'=%s) "
                "AND (%s::text IS NULL OR frame_json::jsonb->'request'->>'goal_id'=%s) "
                "AND (%s::text IS NULL OR work_id>%s) ORDER BY work_id LIMIT %s",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    status,
                    status,
                    goal_id,
                    goal_id,
                    after,
                    after,
                    100,
                ),
            ).fetchall()
        result = []
        next_cursor = None
        scanned = None
        for (work_id,) in rows:
            scanned = work_id
            try:
                frame = (
                    self.read_saved(principal, work_id)
                    if saved_only
                    else self.read(principal, work_id)
                )
            except (PermissionError, WorkNotFound):
                continue
            result.append(frame.model_dump(mode="json"))
            if len(result) == limit:
                break
        if scanned is not None and (len(rows) == 100 or len(result) == limit):
            next_cursor = secrets.token_urlsafe(24)
            with self._list_cursor_lock:
                self._list_cursors[next_cursor] = (*scope, scanned)
                while len(self._list_cursors) > 1024:
                    self._list_cursors.popitem(last=False)
        return {"items": result, "next_cursor": next_cursor}

    def _work_result_is_current(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        invocation: ToolInvocation,
        position: int,
        *,
        context_labels: tuple[AccessLabel, ...] | None = None,
        allow_historical_read: bool = False,
    ) -> bool:
        result = frame.results[position]
        later: tuple[ToolResult, ...] = ()
        if result.tool.tool_id == "artifact.index" and frame.request.maintenance is None:
            step = frame.invocation_steps.get(result.command_id)
            basis = frame.request.goal_step or frame.request.goal_completion
            # Index navigation may predate this Work's own new outputs. A declared proof,
            # handoff, or approval still refers to the exact catalog that was read.
            if (
                not any(check.tool == result.tool for check in frame.request.checks)
                and not any(
                    rule.source_tool == result.tool and rule.source_step == step
                    for rule in frame.request.handoffs
                )
                and not any(
                    step in rule.basis_steps for rule in frame.request.decision_requirements
                )
                and not (basis and basis.approval_bindings)
            ):
                later = frame.results[position + 1 :]
        return self.runner.dispatcher.result_is_current(
            principal,
            invocation,
            result,
            resource_ids=frame.request.resource_ids,
            context_labels=context_labels,
            later_work_results=later,
            allow_historical_read=allow_historical_read,
        )

    def _context_is_current(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        *,
        refresh_after_delivery: frozenset[ToolRef] = frozenset(),
    ) -> bool:
        """Check all authority and freshness, including before model or effect dispatch."""
        if not all(
            self.authorize_input(principal, item) and self.input_is_current(principal, item)
            for item in frame.inputs
        ):
            return False
        invocations = {invocation.command_id: invocation for invocation in frame.invocations}
        try:
            return all(
                result.command_id in invocations
                and self._work_result_is_current(
                    principal,
                    frame,
                    invocations[result.command_id],
                    position,
                    context_labels=frame.effective_labels(),
                    allow_historical_read=result.tool in refresh_after_delivery,
                )
                for position, result in enumerate(frame.results)
                if result.status == "completed"
                and result.command_id not in frame.invalidated_commands
            )
        except (PermissionError, ToolRejected):
            return False

    def control(
        self,
        principal: PrincipalContext,
        work_id: str,
        *,
        command_id: str,
        expected_version: int,
        kind: str,
        message: str = "",
        wait_key: str | None = None,
        decision: DecisionReply | None = None,
    ) -> WorkFrame:
        return self._authorized_frame(
            principal,
            self._apply_control(
                principal,
                work_id,
                command_id=command_id,
                expected_version=expected_version,
                kind=kind,
                message=message,
                wait_key=wait_key,
                decision=decision,
            ),
        )

    def control_response(
        self,
        principal: PrincipalContext,
        work_id: str,
        *,
        command_id: str,
        expected_version: int,
        kind: str,
        message: str = "",
        wait_key: str | None = None,
        decision: DecisionReply | None = None,
    ) -> WorkControlReceipt | WorkControlAcknowledgement:
        frame = self._apply_control(
            principal,
            work_id,
            command_id=command_id,
            expected_version=expected_version,
            kind=kind,
            message=message,
            wait_key=wait_key,
            decision=decision,
        )
        return self._control_response(principal, frame, command_id)

    def _control_response(
        self,
        principal: PrincipalContext,
        frame: WorkFrame,
        command_id: str,
    ) -> WorkControlReceipt | WorkControlAcknowledgement:
        acknowledgement = self.store.control_acknowledgement(
            principal, frame.request.command_id, command_id
        )
        try:
            authorized = self._authorized_frame(principal, frame)
        except PermissionError:
            return WorkControlAcknowledgement.model_validate(acknowledgement.model_dump())
        return WorkControlReceipt(acknowledgement=acknowledgement, work=authorized)

    def _apply_control(
        self,
        principal: PrincipalContext,
        work_id: str,
        *,
        command_id: str,
        expected_version: int,
        kind: str,
        message: str = "",
        wait_key: str | None = None,
        decision: DecisionReply | None = None,
    ) -> WorkFrame:
        self._require_writable()
        if decision is not None:
            decision = DecisionReply.model_validate(decision)
            if kind != "reply":
                raise ValueError("Only a required decision reply carries a structured choice")
        intent: dict[str, object] = {"kind": kind, "message": message, "wait_key": wait_key}
        if decision is not None:
            intent["decision"] = decision.model_dump(mode="json")
        if kind == "reconcile":
            replay = self.store.replay_command(
                principal,
                work_id,
                command_id,
                expected_version,
                {"kind": "reconcile"},
                check_labels=False,
            )
            if replay is not None:
                return replay
            original = self.read(principal, work_id)
            if original.version != expected_version or original.pending is None:
                raise WorkConflict("Read the current work with its unresolved action")
            if original.status not in {"cancelled", "needs_attention"}:
                raise WorkConflict("Only stopped work can use operator reconciliation")
            result = self.runner.dispatcher.invoke(
                principal,
                original.pending,
                reconcile=True,
                input_labels=original.effective_labels(),
                resource_ids=original.request.resource_ids,
            )
            result = preserve_unresolved_readback(result)

            def reconciled(frame: WorkFrame) -> WorkFrame:
                return settle_result(frame, result).model_copy(
                    update={
                        "pending": None if result.status != "uncertain" else frame.pending,
                        "phase": "idle" if result.status != "uncertain" else frame.phase,
                        "write_connection_hold": (
                            None if result.status == "completed" else frame.write_connection_hold
                        ),
                    }
                )

            return self.store.command(
                principal, work_id, command_id, expected_version, {"kind": "reconcile"}, reconciled
            )
        if kind not in {"cancel", "resume", "reply", "steer"}:
            raise ValueError("Choose a supported native work command")
        if len(message) > 4000:
            raise ValueError("Work steering must be bounded")
        if kind != "cancel":
            replay = self.store.replay_command(
                principal,
                work_id,
                command_id,
                expected_version,
                intent,
                check_labels=False,
            )
            if replay is not None:
                return replay
            self.read(principal, work_id)

        def change(frame: WorkFrame) -> WorkFrame:
            if frame.status in {"completed", "failed", "cancelled"}:
                raise WorkConflict("Terminal work cannot resume or change")
            if kind == "cancel":
                return frame.model_copy(
                    update={
                        "status": "cancelled",
                        "messages": (
                            *frame.messages,
                            "Cancelled. Previously dispatched effects remain recorded.",
                        ),
                    }
                )
            now = self.runner.clock.now()
            if frame.request.deadline <= now or not self.authorize(principal, frame.request):
                raise PermissionError(
                    "Current work admission or deadline does not permit continuation"
                )
            if kind == "reply":
                if frame.wait is not None and frame.wait.native_decision_id is not None:
                    raise WorkConflict("Use the named company Decision for this approval.")
                if (
                    frame.status != "waiting"
                    or frame.wait is None
                    or frame.wait.reason != "human_decision"
                    or frame.wait.key != wait_key
                    or frame.wait.expires_at <= now
                    or (not message.strip() and decision is None)
                ):
                    raise WorkConflict("Reply to the exact current unexpired human decision wait")
                if frame.wait.decision is not None:
                    issued = frame.wait.decision
                    if decision is None or decision.basis_digest != issued.basis_digest:
                        raise WorkConflict(
                            "Choose approve or revise for the exact current decision."
                        )
                    rule = next(
                        (
                            r
                            for r in frame.request.decision_requirements
                            if r.key == issued.requirement_id
                        ),
                        None,
                    )
                    if decision.choice == "approve" and (
                        rule is None
                        or decision_prompt(frame, rule, now) != issued
                        or not self._context_is_current(principal, frame)
                    ):
                        raise WorkConflict(
                            "The result or action changed. Revise it and request a fresh decision."
                        )
                    receipt = DecisionReceipt(
                        prompt=issued,
                        choice=decision.choice,
                        actor_id=principal.principal_id,
                        command_id=command_id,
                        decided_at=now,
                    )
                    frame = frame.model_copy(
                        update={"decision_receipts": (*frame.decision_receipts, receipt)}
                    )
                    if decision.choice == "revise":
                        frame = frame.model_copy(
                            update={
                                "pending": None,
                                "phase": "idle",
                                "plan_needs_revision": frame.request.planning_required,
                            }
                        )
                elif decision is not None:
                    raise WorkConflict("This clarification needs a reply, not an approval choice.")
            elif kind == "resume":
                if frame.status != "needs_attention":
                    raise WorkConflict("Only attention work needs explicit resumption")
                frame = self.runner.resume_write_connection(principal, frame)
                frame = self.runner.resume_rejected_destination(principal, frame)
            elif frame.pending is not None:
                raise WorkConflict("Reconcile the pending action before steering")
            if kind != "reply" and wait_key is not None:
                raise ValueError("Only a wait reply carries a wait identity")
            if kind in {"resume", "steer"}:
                frame = interrupt_parallel_reads(
                    frame, now, AccessLabel(tenant_id=principal.tenant_id)
                )
            return frame.model_copy(
                update={
                    "status": "queued",
                    "wait": None,
                    "deferred_waits": {} if kind in {"resume", "steer"} else frame.deferred_waits,
                    "stale_action_id": None,
                    "phase": "tool_reserved" if frame.has_reservation else "idle",
                    "messages": (*frame.messages, f"Requester {kind}: {message}"),
                    "plan_needs_revision": frame.plan_needs_revision
                    or (kind == "steer" and frame.request.planning_required),
                }
            )

        return self.store.command(
            principal,
            work_id,
            command_id,
            expected_version,
            intent,
            change,
        )

    def control_intent(
        self,
        principal: PrincipalContext,
        work_id: str,
        *,
        command_id: str,
        kind: str,
        message: str,
        expected_version: int | None = None,
        wait_key: str | None = None,
        decision: DecisionReply | None = None,
    ) -> WorkFrame:
        return self._authorized_frame(
            principal,
            self._apply_control_intent(
                principal,
                work_id,
                command_id=command_id,
                kind=kind,
                message=message,
                expected_version=expected_version,
                wait_key=wait_key,
                decision=decision,
            ),
        )

    def control_intent_response(
        self,
        principal: PrincipalContext,
        work_id: str,
        *,
        command_id: str,
        kind: str,
        message: str,
        expected_version: int | None = None,
        wait_key: str | None = None,
        decision: DecisionReply | None = None,
    ) -> WorkControlReceipt | WorkControlAcknowledgement:
        return self._control_response(
            principal,
            self._apply_control_intent(
                principal,
                work_id,
                command_id=command_id,
                kind=kind,
                message=message,
                expected_version=expected_version,
                wait_key=wait_key,
                decision=decision,
            ),
            command_id,
        )

    def _apply_control_intent(
        self,
        principal: PrincipalContext,
        work_id: str,
        *,
        command_id: str,
        kind: str,
        message: str,
        expected_version: int | None = None,
        wait_key: str | None = None,
        decision: DecisionReply | None = None,
    ) -> WorkFrame:
        """Bind an authenticated conversational control to its original native version.

        Lost response recovery uses the saved control's version/wait identity, never a
        freshly read version or a newly guessed wait. Provider replies use WorkEventService.
        """
        self._require_writable()
        if kind not in {"cancel", "resume", "reply", "steer"}:
            raise ValueError("Choose a supported conversational work control")
        if kind != "reply" and (
            expected_version is not None or wait_key is not None or decision is not None
        ):
            raise ValueError("Only a reply binds a frozen question")
        frame = self.store.cancellation_context(principal, work_id)
        with self.store.connect() as conn:
            saved = conn.execute(
                "SELECT intent_json FROM tool_execution.work_commands "
                "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s AND command_id=%s",
                (*self.store.key(principal, work_id), command_id),
            ).fetchone()
        if saved is not None:
            intent = json.loads(saved[0])
            if (
                intent.get("kind") != kind
                or intent.get("message") != message
                or intent.get("decision")
                != (decision.model_dump(mode="json") if decision else None)
                or (expected_version is not None and expected_version != intent["version"])
                or (wait_key is not None and wait_key != intent.get("wait_key"))
            ):
                raise WorkConflict("This control command already names a different instruction")
            expected_version, wait_key = intent["version"], intent.get("wait_key")
        elif kind == "reply":
            if frame.wait is None or frame.wait.reason != "human_decision":
                raise WorkConflict("Reply to the exact active human decision request")
            wait_key = wait_key if wait_key is not None else frame.wait.key
        return self._apply_control(
            principal,
            work_id,
            command_id=command_id,
            expected_version=expected_version if expected_version is not None else frame.version,
            kind=kind,
            message=message,
            wait_key=wait_key,
            decision=decision,
        )

    def observe(
        self,
        principal: PrincipalContext,
        work_id: str,
        *,
        command_id: str,
        expected_version: int,
        observations: tuple[ReviewObservation, ...] | tuple[ConditionObservation, ...],
        authorize_observation: Callable[..., bool],
        inputs: tuple[WorkInput, ...] = (),
    ) -> WorkFrame:
        # This hook is called by an installed poll/event adapter, not message interpretation.
        self._require_writable()
        current = self.store.read(principal, work_id)
        if isinstance(current.request.maintenance, MaintainedCondition):
            if any(not isinstance(item, ConditionObservation) for item in observations):
                raise ValueError("Neutral mandates require neutral condition observations")
            return self._observe_conditions(
                principal,
                work_id,
                command_id=command_id,
                expected_version=expected_version,
                observations=cast(tuple[ConditionObservation, ...], observations),
                authorize_observation=authorize_observation,
                inputs=inputs,
            )
        if any(not isinstance(item, ReviewObservation) for item in observations):
            raise ValueError("Historical mandates require review observations")
        observations = cast(tuple[ReviewObservation, ...], observations)
        population = (
            set(current.request.maintenance.finding_ids) if current.request.maintenance else set()
        )
        observations = tuple(item for item in observations if item.finding_id in population)
        keys = {"observation:" + item.finding_id for item in observations}
        inputs = tuple(item for item in inputs if item.key in keys)
        if not observations:
            return self.read(principal, work_id)
        if not all(authorize_observation(principal, item) for item in observations):
            raise PermissionError("Maintenance observations require current source authorization")
        observation_labels = tuple(
            item.access
            or AccessLabel(
                tenant_id=principal.tenant_id, required_compartments=principal.compartments
            )
            for item in observations
        )
        if not all(can_read(label, principal) for label in observation_labels):
            raise PermissionError("Observation source access is absent")
        if any(
            item.key not in keys
            or item.kind != "evidence"
            or not self.authorize_input(principal, item)
            for item in inputs
        ):
            raise PermissionError("Observation context requires its native evidence reader")

        def change(frame: WorkFrame) -> WorkFrame:
            mandate = frame.request.maintenance
            if not isinstance(mandate, MaintainedOutcome) or frame.status in {
                "completed",
                "cancelled",
                "failed",
            }:
                raise WorkConflict("This work has no active maintained mandate")
            if frame.has_reservation:
                raise WorkConflict("Settle in-flight tools before applying dependency changes")
            if not self.authorize(principal, frame.request):
                raise PermissionError("Maintained work grant is absent")
            previous = (
                frame.outcome.observations if isinstance(frame.outcome, OutcomeAssessment) else ()
            )
            outcome = assess_outcome(mandate, previous, observations, self.runner.clock.now())
            changed = {
                item.finding_id
                for item in outcome.observations
                if any(
                    old.finding_id == item.finding_id
                    and (
                        old.repository != item.repository
                        or old.complete != item.complete
                        or old.fix_revision != item.fix_revision
                        or old.executed_revision != item.executed_revision
                        or old.test_artifact_id != item.test_artifact_id
                        or old.accepted_revision != item.accepted_revision
                        or old.acceptance_source_id != item.acceptance_source_id
                        or old.readiness_status != item.readiness_status
                        or old.acceptance_status != item.acceptance_status
                        or old.verification_digest != item.verification_digest
                    )
                    for old in previous
                )
            }
            dependent_checks = tuple(
                check for check in frame.request.checks if check.depends_on_resource_ids & changed
            )
            invalid = tuple(
                dict.fromkeys(
                    (
                        *frame.invalidated_commands,
                        *(
                            r.command_id
                            for r in frame.results
                            if (
                                any(resource.resource_id in changed for resource in r.resources)
                                or any(
                                    check.tool == r.tool
                                    and check.resource_ids
                                    <= {resource.resource_id for resource in r.resources}
                                    for check in dependent_checks
                                )
                            )
                        ),
                    )
                )
            )
            newly_invalid = set(invalid) - set(frame.invalidated_commands)
            dependency_repairs = (
                {finding for check in dependent_checks for finding in check.depends_on_resource_ids}
                & changed
                if newly_invalid
                else set()
            )
            repair_findings = set(outcome.repair_findings) | dependency_repairs
            repairs = frame.repairs + len(repair_findings)
            ended = outcome.condition == "ended"
            exhausted = repairs > mandate.max_repairs
            status = (
                "needs_attention"
                if ended or exhausted
                else "waiting"
                if frame.wait is not None and frame.wait.reason == "human_decision"
                else "queued"
                if (
                    repair_findings
                    or (
                        outcome.condition == "ready"
                        and (frame.outcome is None or frame.outcome.condition != "ready")
                    )
                )
                else frame.status
            )
            history = tuple(
                item.model_copy(
                    update={
                        "key": "history:observation:"
                        + hashlib.sha256(item.model_dump_json().encode()).hexdigest()
                    }
                )
                for item in frame.inputs
                if item.key in keys and item not in inputs
            )
            retained = tuple(item for item in frame.inputs if item.key not in keys)
            selected_inputs = tuple(dict.fromkeys((*inputs, *retained, *history)))
            return frame.model_copy(
                update={
                    "outcome": outcome,
                    "labels": tuple(dict.fromkeys((*frame.labels, *observation_labels))),
                    "inputs": selected_inputs,
                    "repairs": repairs,
                    "invalidated_commands": invalid,
                    "plan_needs_revision": frame.plan_needs_revision
                    or (bool(changed) and frame.request.planning_required),
                    "status": status,
                    "wait": None if status != "waiting" else frame.wait,
                    "messages": (
                        *frame.messages,
                        *outcome.reasons,
                        *(
                            ("Company inputs changed; refresh the affected completion evidence.",)
                            if dependency_repairs
                            else ()
                        ),
                    ),
                }
            )

        return self.store.command(
            principal,
            work_id,
            command_id,
            expected_version,
            {
                "kind": "observe",
                "observations": [o.model_dump(mode="json") for o in observations],
                **({"inputs": [i.model_dump(mode="json") for i in inputs]} if inputs else {}),
            },
            change,
        )

    def _observe_conditions(
        self,
        principal: PrincipalContext,
        work_id: str,
        *,
        command_id: str,
        expected_version: int,
        observations: tuple[ConditionObservation, ...],
        authorize_observation: Callable[..., bool],
        inputs: tuple[WorkInput, ...],
    ) -> WorkFrame:
        from fyralis.execution.conditions import condition_input_key

        current = self.store.read(principal, work_id)
        mandate = current.request.maintenance
        if not isinstance(mandate, MaintainedCondition):
            raise WorkConflict("This work has no neutral mandate")
        allowed = {
            (subject, check.key): check
            for check in current.request.checks
            for subject in check.depends_on_resource_ids
        }
        selected = tuple(o for o in observations if (o.subject_id, o.check_key) in allowed)
        keys = {condition_input_key(o.subject_id, o.check_key) for o in selected}
        selected_inputs = tuple(i for i in inputs if i.key in keys)
        if not selected:
            return self.read(principal, work_id)
        if any(
            not authorize_observation(principal, o)
            or not can_read(o.access, principal)
            or o.checker != allowed[(o.subject_id, o.check_key)].tool
            for o in selected
        ) or any(
            i.kind != "evidence" or not self.authorize_input(principal, i) for i in selected_inputs
        ):
            raise PermissionError("Conditions require exact authorized installed checker sources")

        def change(frame: WorkFrame) -> WorkFrame:
            active = frame.request.maintenance
            if not isinstance(active, MaintainedCondition) or frame.status in {
                "completed",
                "cancelled",
                "failed",
            }:
                raise WorkConflict("This work has no active neutral mandate")
            if frame.has_reservation:
                raise WorkConflict("Settle in-flight tools before changing condition inputs")
            if not self.authorize(principal, frame.request) or any(
                not authorize_observation(principal, item) for item in selected
            ):
                raise PermissionError("Condition source or mandate authority changed")
            if frame.outcome is not None and not isinstance(frame.outcome, ConditionAssessment):
                raise ValueError("Neutral mandate has a different historical observation codec")
            previous = frame.outcome.observations if frame.outcome else ()
            outcome = assess_conditions(
                active, frame.request.checks, previous, selected, self.runner.clock.now()
            )
            changed = set(outcome.repair_subjects)
            checks = tuple(c for c in frame.request.checks if c.depends_on_resource_ids & changed)
            invalid = set(frame.invalidated_commands)
            invocation_map = {i.command_id: i for i in frame.invocations}
            for result in frame.results:
                if result.status != "completed" or result.command_id in invalid:
                    continue
                dependent = any(
                    c.tool == result.tool
                    and c.resource_ids <= {r.resource_id for r in result.resources}
                    for c in checks
                )
                if not dependent and changed and result.command_id in invocation_map:
                    try:
                        dependent = not self.runner.dispatcher.result_is_current(
                            principal,
                            invocation_map[result.command_id],
                            result,
                            resource_ids=frame.request.resource_ids,
                        )
                    except (PermissionError, ToolRejected):
                        dependent = True
                if dependent:
                    invalid.add(result.command_id)
            while True:
                additional = {
                    command
                    for command, refs in frame.invocation_sources.items()
                    if any(ref.source_command_id in invalid for ref in refs)
                } - invalid
                if not additional:
                    break
                invalid.update(additional)
            history = tuple(
                item.model_copy(
                    update={
                        "key": "history:observation:"
                        + hashlib.sha256(item.model_dump_json().encode()).hexdigest()
                    }
                )
                for item in frame.inputs
                if item.key in keys and item not in selected_inputs
            )
            retained = tuple(item for item in frame.inputs if item.key not in keys)
            repairs = frame.repairs + len(changed) if frame.outcome is not None else frame.repairs
            ended = outcome.condition == "ended" or repairs > active.max_repairs
            human_pause = frame.wait is not None and frame.wait.reason == "human_decision"
            status = (
                "needs_attention"
                if ended
                else "waiting"
                if human_pause
                else "queued"
                if changed
                else frame.status
            )
            return frame.model_copy(
                update={
                    "outcome": outcome,
                    "inputs": tuple(dict.fromkeys((*selected_inputs, *retained, *history))),
                    "labels": tuple(dict.fromkeys((*frame.labels, *(o.access for o in selected)))),
                    "repairs": repairs,
                    "invalidated_commands": tuple(
                        r.command_id for r in frame.results if r.command_id in invalid
                    ),
                    "plan_needs_revision": frame.plan_needs_revision or bool(changed),
                    "status": status,
                    "wait": frame.wait if status == "waiting" else None,
                    "messages": (*frame.messages, *outcome.reasons),
                }
            )

        return self.store.command(
            principal,
            work_id,
            command_id,
            expected_version,
            {
                "kind": "observe_conditions",
                "observations": [o.model_dump(mode="json") for o in selected],
                "inputs": [i.model_dump(mode="json") for i in selected_inputs],
            },
            change,
        )

    def _refresh_result_sources(self, principal: PrincipalContext, frame: WorkFrame) -> WorkFrame:
        if (
            frame.request.maintenance is not None
            or frame.status not in {"queued", "running"}
            or frame.has_reservation
        ):
            return frame
        stale: set[str] = set(frame.invalidated_commands)
        invocations = {item.command_id: item for item in frame.invocations}
        for position, result in enumerate(frame.results):
            if result.status != "completed" or result.command_id in stale:
                continue
            invocation = invocations.get(result.command_id)
            if invocation is None:
                raise PermissionError("Saved result has no authorized native invocation")
            # Denied disclosure is never downgraded into a refreshable stale result.
            if not self._work_result_is_current(principal, frame, invocation, position):
                stale.add(result.command_id)
        if stale == set(frame.invalidated_commands):
            return frame
        invalid = self.runner.invalidate_observations(frame, stale).invalidated_commands
        try:
            return self.store.command(
                principal,
                frame.request.command_id,
                "refresh:" + hashlib.sha256(canonical_json(invalid).encode()).hexdigest(),
                frame.version,
                {"kind": "source_refresh", "invalidated_commands": invalid},
                lambda latest: latest.model_copy(
                    update={
                        "invalidated_commands": invalid,
                        "plan_needs_revision": latest.request.planning_required,
                        "messages": (
                            *latest.messages,
                            "Source revisions changed. Refresh affected inputs and "
                            "revise the plan before continuing.",
                        ),
                    }
                ),
            )
        except WorkConflict:
            return self.read(principal, frame.request.command_id)

    def _retain_current_labels(self, principal: PrincipalContext, frame: WorkFrame) -> WorkFrame:
        saved = self.store.read(principal, frame.request.command_id)
        labels = frame.effective_labels()
        current_scope = frozenset().union(*(label.required_compartments for label in labels))
        saved_scope = frozenset().union(
            *(label.required_compartments for label in saved.effective_labels())
        )
        if current_scope <= saved_scope:
            return frame
        identity = hashlib.sha256(
            canonical_json([label.model_dump(mode="json") for label in labels]).encode()
        ).hexdigest()
        try:
            return self.store.command(
                principal,
                frame.request.command_id,
                "source-labels:" + identity,
                frame.version,
                {
                    "kind": "source_restrictions",
                    "labels": [label.model_dump(mode="json") for label in labels],
                },
                lambda latest: latest.model_copy(
                    update={"labels": tuple(dict.fromkeys((*latest.effective_labels(), *labels)))}
                ),
            )
        except WorkConflict:
            return self.read(principal, frame.request.command_id)

    def tick(self, principal: PrincipalContext, work_id: str) -> WorkFrame:
        self._require_writable()
        if self.pursuit_tick is not None:
            return self.pursuit_tick(principal, work_id, self._tick)
        return self._tick(principal, work_id)

    def record_execution_denial(self, principal: PrincipalContext, work_id: str) -> None:
        """Expose a safe blocker without disturbing leases, held actions or human waits."""
        self._require_writable()
        with self.store.connect() as conn:
            row = self.store._load(conn, principal, work_id, lock=True)
            frame = row["frame"]
            now = self.runner.clock.now()
            if (
                frame.status not in {"queued", "running"}
                or frame.phase != "idle"
                or frame.has_reservation
                or frame.deferred_waits
                or (row["lease_until"] is not None and row["lease_until"] > now)
            ):
                return
            blocked = frame.model_copy(
                update={
                    "status": "needs_attention",
                    "messages": (
                        *frame.messages,
                        "Execution access changed. Restore access and resume this Work.",
                    ),
                }
            )
            self.store._write(conn, principal, row, blocked, "execution_access_changed")

    def _tick(self, principal: PrincipalContext, work_id: str) -> WorkFrame:
        original = self.read(principal, work_id)
        if original.status not in {"queued", "running"}:
            return original
        original = self._retain_current_labels(principal, original)
        # One-off Work can refresh a moved source head directly. Maintained Work
        # needs the observer to refresh the source and its condition together.
        original = self._refresh_result_sources(principal, original)
        # A reserved action must reach its existing dispatcher/journal even when a
        # source moves. Its fresh pre-dispatch guard blocks a new effect; confirmed
        # history can settle without reposting. No new model decision is permitted.
        if not original.has_reservation and not self._context_is_current(principal, original):
            raise PermissionError("Refresh current work inputs and result sources before execution")
        if not self.authorize(principal, original.request):
            raise PermissionError("Current host work grant is absent")
        if self.runner.retry_sleep_until(principal, original) is not None:
            return original
        claimed = self.store.claim(principal, work_id, self.runner.clock.now(), self.lease_duration)
        if claimed is None:
            return self.read(principal, work_id)
        lease = claimed
        try:
            if lease.frame.status == "running" and not lease.frame.has_reservation:
                verification = self.compiled_verification(principal, lease.frame)
                if verification is not None:
                    lease = self.store.save(
                        principal,
                        lease,
                        verification,
                        "verification_reserved",
                        self.runner.clock.now(),
                    )
                else:

                    def decision_guard() -> None:
                        try:
                            self.store.assert_lease(
                                principal, work_id, lease.fence, self.runner.clock.now()
                            )
                            if not self.authorize(
                                principal, lease.frame.request
                            ) or not self._context_is_current(principal, lease.frame):
                                raise WorkConflict("Work authority or source inputs changed")
                        except WorkConflict:
                            raise ToolRejected(
                                "work_stopped", "Refresh current authority and source inputs."
                            ) from None

                    frame = self.runner.decide_issued(principal, lease.frame, decision_guard)
                    if frame is None:
                        frame = self.runner.reserve_model(principal, lease.frame)
                        lease = self.store.save(
                            principal, lease, frame, "model_reserved", self.runner.clock.now()
                        )
                        if frame.status == "running":
                            frame = self.runner.decide(principal, lease.frame, decision_guard)
                            lease = self.store.save(
                                principal, lease, frame, "decided", self.runner.clock.now()
                            )
                    else:
                        lease = self.store.save(
                            principal, lease, frame, "decided", self.runner.clock.now()
                        )
            if lease.frame.has_reservation and lease.frame.status == "running":
                active_lease = lease

                def guard(*, check_sources: bool = True) -> None:
                    try:
                        self.store.assert_lease(
                            principal, work_id, active_lease.fence, self.runner.clock.now()
                        )
                        if not self.authorize(principal, active_lease.frame.request) or (
                            check_sources
                            and not self._context_is_current(principal, active_lease.frame)
                        ):
                            raise WorkConflict("Work grant was revoked")
                        if check_sources and active_lease.frame.pending is not None:
                            self.compiled_verification(principal, active_lease.frame)
                    except WorkConflict:
                        raise ToolRejected(
                            "work_stopped",
                            "Work stopped, its authority changed or inputs need refresh.",
                        ) from None

                reads = active_lease.frame.pending_reads
                if reads:
                    interrupted = None
                    with ThreadPoolExecutor(max_workers=len(reads)) as pool:
                        futures = [
                            pool.submit(
                                copy_context().run,
                                self.runner.dispatch_parallel_read,
                                principal,
                                active_lease.frame,
                                invocation,
                                guard,
                            )
                            for invocation in reads
                        ]
                        for future in as_completed(futures):
                            try:
                                result = future.result()
                            except Exception as error:
                                interrupted = interrupted or error
                                continue
                            remaining = tuple(
                                read
                                for read in lease.frame.pending_reads
                                if read.command_id != result.command_id
                            )
                            frame = self.runner.settle_tool_result(lease.frame, result).model_copy(
                                update={
                                    "pending_reads": remaining,
                                    "phase": "tool_reserved" if remaining else "idle",
                                }
                            )
                            lease = self.store.save(
                                principal, lease, frame, "tool_result", self.runner.clock.now()
                            )
                    if interrupted is not None:
                        raise interrupted
                else:
                    stale: set[str] = set()
                    failed_recheck: tuple[ToolInvocation, ToolResult] | None = None
                    refreshed_input: tuple[ToolInvocation, ToolResult] | None = None
                    checked_live = False
                    checked_write = False

                    def recheck_live_observations() -> bool:
                        nonlocal lease, checked_live, checked_write, failed_recheck, refreshed_input
                        if checked_live:
                            return False
                        from fyralis.foundation import allowance_view, reserve_tool

                        by_source: dict[
                            tuple[ToolRef, str] | None,
                            tuple[ToolInvocation, ToolResult, bool],
                        ] = {}
                        work = lease.frame
                        if not checked_write:
                            assert work.pending is not None
                            self.validate_fresh_write(principal, work, work.pending)
                            checked_write = True
                        basis = work.request.goal_step or work.request.goal_completion
                        exact_approval = (
                            work.pending is not None
                            and basis is not None
                            and work.pending.tool.tool_id in basis.approval_bindings
                        ) or any(
                            work.active_step_key in rule.guarded_steps
                            for rule in work.request.decision_requirements
                        )
                        if exact_approval:
                            for item in work.inputs:
                                try:
                                    imported_observation = self.live_input_observation(
                                        principal, work, item
                                    )
                                except (PermissionError, WorkNotFound, WorkConflict):
                                    raise ToolRejected(
                                        "live_basis_unavailable",
                                        "Restore current access to the prior live evidence.",
                                    ) from None
                                if imported_observation is not None:
                                    read, result = imported_observation
                                    source = self.runner.dispatcher.live_observation_key(read)
                                    previous = by_source.get(source)
                                    if (
                                        previous is None
                                        or result.observed_at >= previous[1].observed_at
                                    ):
                                        by_source[source] = read, result, True
                        for read, result in self.runner.live_observations(lease.frame):
                            by_source[self.runner.dispatcher.live_observation_key(read)] = (
                                read,
                                result,
                                False,
                            )
                        observations = tuple(by_source.values())
                        if not observations:
                            return False
                        if work.pending is not None:
                            self.runner._require_verifier(
                                principal,
                                work,
                                work.pending,
                                pursuit_reserved=True,
                                additional_calls=len(observations),
                            )
                        allowance = allowance_view()
                        if len(
                            observations
                        ) > lease.frame.request.max_tool_calls - lease.frame.tool_calls or (
                            allowance is not None
                            and len(observations) > allowance.tool_calls_remaining
                        ):
                            raise ToolRejected(
                                "live_basis_allowance",
                                "Work has insufficient tool allowance to recheck live evidence.",
                            )
                        for original_read, observed, _ in observations:
                            if observed.command_id in lease.frame.invalidated_commands:
                                raise ToolRejected(
                                    "live_basis_refresh_required",
                                    "Replace the stale live observation before another write.",
                                )
                            self.runner.require_retry_ready(lease.frame, original_read)
                        for original_read, observed, was_imported in observations:
                            guard(check_sources=False)
                            command = operation_id(
                                work_id, f"live-basis:{lease.frame.version}:{observed.command_id}"
                            )
                            reserved = lease.frame.model_copy(
                                update={"tool_calls": lease.frame.tool_calls + 1}
                            )
                            try:
                                lease = self.store.save(
                                    principal,
                                    lease,
                                    reserved,
                                    "live_basis_reserved",
                                    self.runner.clock.now(),
                                )
                                reserve_tool(command)
                            except (WorkConflict, PursuitDispatchDenied):
                                raise ToolRejected(
                                    "live_basis_allowance",
                                    "Work authority or allowance cannot recheck live evidence.",
                                ) from None
                            recheck = original_read.model_copy(update={"command_id": command})
                            current = self.runner.dispatcher.invoke(
                                principal,
                                recheck,
                                pre_dispatch=lambda: guard(check_sources=False),
                                resource_ids=(
                                    frozenset(
                                        resource.resource_id for resource in observed.resources
                                    )
                                    if was_imported
                                    else lease.frame.request.resource_ids
                                ),
                            )
                            if current.status != "completed":
                                failed_recheck = recheck, current
                                raise ToolRejected(
                                    "live_basis_unavailable",
                                    "Live evidence could not be rechecked. Refresh it before delivery.",
                                )
                            if (
                                not current.access.required_compartments.issubset(
                                    observed.access.required_compartments
                                )
                                or current.resources != observed.resources
                                or canonical_json(json.loads(current.data_json or "null"))
                                != canonical_json(json.loads(observed.data_json or "null"))
                            ):
                                stale.add(observed.command_id)
                                if was_imported and (
                                    original_read.tool not in work.request.tools
                                    or (
                                        work.request.resource_ids is not None
                                        and not all(
                                            r.resource_id in work.request.resource_ids
                                            for r in current.resources
                                        )
                                    )
                                ):
                                    raise ToolRejected(
                                        "live_basis_scope",
                                        "A prior live source changed. Refresh "
                                        f"{original_read.tool.tool_id} on "
                                        + ", ".join(r.resource_id for r in observed.resources)
                                        + " before requesting a new approval.",
                                    )
                                if was_imported or work.request.goal_step is not None:
                                    refreshed_input = recheck, current
                                raise ToolRejected(
                                    "live_basis_changed",
                                    "Live evidence changed. Refresh it and request a new exact approval.",
                                )
                        checked_live = True
                        return True

                    frame = self.runner.dispatch(
                        principal,
                        lease.frame,
                        guard,
                        recheck_observations=recheck_live_observations,
                    )
                    frame = frame.model_copy(update={"tool_calls": lease.frame.tool_calls})
                    action = lease.frame.pending
                    rejected = next(
                        (
                            result
                            for result in frame.results
                            if action is not None
                            and result.command_id == action.command_id
                            and result.status == "rejected"
                        ),
                        None,
                    )
                    dispatch_feedback = rejected.feedback if rejected is not None else None
                    if failed_recheck is not None:
                        invocation, failure = failed_recheck
                        frame = settle_result(frame, failure).model_copy(
                            update={"invocations": (*frame.invocations, invocation)}
                        )
                    if stale:
                        frame = self.runner.invalidate_observations(frame, stale).model_copy(
                            update={
                                "plan_needs_revision": frame.request.planning_required,
                                "messages": (
                                    *frame.messages,
                                    "Refresh the changed live evidence before proposing a new action.",
                                ),
                            }
                        )
                    if refreshed_input is not None:
                        invocation, current = refreshed_input
                        frame = settle_result(frame, current).model_copy(
                            update={"invocations": (*frame.invocations, invocation)}
                        )
                    if (
                        stale
                        and frame.request.goal_step is not None
                        and rejected is not None
                        and dispatch_feedback is not None
                        and dispatch_feedback.code in {"live_basis_changed", "live_basis_scope"}
                    ):
                        frame = frame.model_copy(
                            update={
                                "status": "needs_attention",
                                "stale_action_id": rejected.command_id,
                            }
                        )
                    elif (
                        dispatch_feedback is not None
                        and dispatch_feedback.code == "live_basis_scope"
                    ):
                        frame = frame.model_copy(
                            update={
                                "status": "needs_attention",
                                "messages": (*frame.messages, dispatch_feedback.message),
                            }
                        )
                    lease = self.store.save(
                        principal, lease, frame, "tool_result", self.runner.clock.now()
                    )
            lease = self.store.save(
                principal,
                lease,
                settle_deferred_waits(lease.frame),
                "released",
                self.runner.clock.now(),
                release=True,
            )
        except Exception as error:
            if isinstance(error, WorkConflict) and not isinstance(error, PursuitDispatchDenied):
                return self.read(principal, work_id)
            message = "Execution interrupted; inspect receipts before resuming."
            if isinstance(error, PursuitDispatchDenied):
                if self.pursuit_denial is not None and lease.frame.request.goal_step is not None:
                    self.pursuit_denial(principal, lease.frame, error)
                message = str(error)
            # Reserved model charges and pending action identity survive provider failure.
            frame = lease.frame.model_copy(
                update={
                    "status": "needs_attention",
                    "messages": (
                        *lease.frame.messages,
                        message,
                    ),
                }
            )
            with contextlib.suppress(WorkConflict):
                self.store.save(
                    principal, lease, frame, "interrupted", self.runner.clock.now(), release=True
                )
        return self.read(principal, work_id)
