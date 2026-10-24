"""Native work commands and one-step worker over the same runner and tool service."""

import contextlib
import hashlib
import json
from collections.abc import Callable
from datetime import timedelta

from fyralis.execution.contracts import WorkFrame, WorkInput, WorkRequest
from fyralis.execution.outcomes import ReviewObservation, assess_outcome
from fyralis.execution.runner import WorkRunner
from fyralis.execution.store import PostgresWorkStore, WorkConflict, WorkNotFound
from fyralis.foundation import AccessLabel, PrincipalContext, can_read
from fyralis.tools import ToolRejected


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
    ):
        if lease_duration <= timedelta(0):
            raise ValueError("Work lease duration must be positive")
        self.store, self.runner, self.authorize = store, runner, authorize
        self.labels, self.lease_duration = labels, lease_duration
        self.prepare = prepare
        self.inputs, self.authorize_input = inputs, authorize_input
        self.input_is_current = input_is_current

    def prepare_intent(
        self, principal: PrincipalContext, command_id: str, message: str, outcome: str, kind: str
    ) -> WorkFrame | None:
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
        return self.store.submit(principal, request, labels, selected)

    def read(self, principal: PrincipalContext, work_id: str) -> WorkFrame:
        frame = self.store.expire(principal, work_id, self.runner.clock.now())
        if not all(self.authorize_input(principal, item) for item in frame.inputs):
            raise PermissionError("Company work context is no longer authorized")
        completed = {r.command_id: r for r in frame.results if r.status == "completed"}
        for invocation in frame.invocations:
            if invocation.command_id in completed:
                self.runner.dispatcher.reauthorize(
                    principal,
                    invocation,
                    resource_ids=frame.request.resource_ids,
                    result=completed[invocation.command_id],
                )
        return frame

    def _context_is_current(self, principal: PrincipalContext, frame: WorkFrame) -> bool:
        """One guard for model reservation, non-effect decisions and effect dispatch."""
        if not all(
            self.authorize_input(principal, item) and self.input_is_current(principal, item)
            for item in frame.inputs
        ):
            return False
        invocations = {invocation.command_id: invocation for invocation in frame.invocations}
        try:
            return all(
                result.command_id in invocations
                and self.runner.dispatcher.result_is_current(
                    principal,
                    invocations[result.command_id],
                    result,
                    resource_ids=frame.request.resource_ids,
                )
                for result in frame.results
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
    ) -> WorkFrame:
        if kind == "reconcile":
            replay = self.store.replay_command(
                principal, work_id, command_id, expected_version, {"kind": "reconcile"}
            )
            if replay is not None:
                return self.read(principal, work_id)
            original = self.read(principal, work_id)
            if original.version != expected_version or original.pending is None:
                raise WorkConflict("Read the current work with its unresolved action")
            if original.status not in {"cancelled", "needs_attention"}:
                raise WorkConflict("Only stopped work can use operator reconciliation")
            result = self.runner.dispatcher.invoke(
                principal,
                original.pending,
                reconcile=True,
                input_labels=original.labels,
                resource_ids=original.request.resource_ids,
            )

            def reconciled(frame: WorkFrame) -> WorkFrame:
                results = (*[r for r in frame.results if r.command_id != result.command_id], result)
                return frame.model_copy(
                    update={
                        "results": results,
                        "pending": None if result.status == "completed" else frame.pending,
                        "phase": "idle" if result.status == "completed" else frame.phase,
                    }
                )

            return self.store.command(
                principal, work_id, command_id, expected_version, {"kind": "reconcile"}, reconciled
            )
        if kind not in {"cancel", "resume", "reply", "steer"}:
            raise ValueError("Choose a supported native work command")
        if len(message) > 4000:
            raise ValueError("Work steering must be bounded")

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
                if (
                    frame.status != "waiting"
                    or frame.wait is None
                    or frame.wait.reason != "human_decision"
                    or frame.wait.key != wait_key
                    or frame.wait.expires_at <= now
                    or not message.strip()
                ):
                    raise WorkConflict("Reply to the exact current unexpired human decision wait")
            elif kind == "resume":
                if frame.status != "needs_attention":
                    raise WorkConflict("Only attention work needs explicit resumption")
            elif frame.pending is not None:
                raise WorkConflict("Reconcile the pending action before steering")
            if kind != "reply" and wait_key is not None:
                raise ValueError("Only a wait reply carries a wait identity")
            return frame.model_copy(
                update={
                    "status": "queued",
                    "wait": None,
                    "phase": "tool_reserved" if frame.pending else "idle",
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
            {"kind": kind, "message": message, "wait_key": wait_key},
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
    ) -> WorkFrame:
        """Bind an authenticated conversational control to its original native version.

        Lost response recovery uses the saved control's version/wait identity, never a
        freshly read version or a newly guessed wait. Provider replies use WorkEventService.
        """
        if kind not in {"cancel", "resume", "reply", "steer"}:
            raise ValueError("Choose a supported conversational work control")
        frame = self.read(principal, work_id)
        with self.store.connect() as conn:
            saved = conn.execute(
                "SELECT intent_json FROM tool_execution.work_commands "
                "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s AND command_id=%s",
                (*self.store.key(principal, work_id), command_id),
            ).fetchone()
        wait_key = None
        expected_version = frame.version
        if saved is not None:
            intent = json.loads(saved[0])
            if intent.get("kind") != kind or intent.get("message") != message:
                raise WorkConflict("This control command already names a different instruction")
            expected_version, wait_key = intent["version"], intent.get("wait_key")
        elif kind == "reply":
            if frame.wait is None or frame.wait.reason != "human_decision":
                raise WorkConflict("Reply to the exact active human decision request")
            wait_key = frame.wait.key
        return self.control(
            principal,
            work_id,
            command_id=command_id,
            expected_version=expected_version,
            kind=kind,
            message=message,
            wait_key=wait_key,
        )

    def observe(
        self,
        principal: PrincipalContext,
        work_id: str,
        *,
        command_id: str,
        expected_version: int,
        observations: tuple[ReviewObservation, ...],
        authorize_observation: Callable[[PrincipalContext, ReviewObservation], bool],
        inputs: tuple[WorkInput, ...] = (),
    ) -> WorkFrame:
        # This hook is called by an installed poll/event adapter, not message interpretation.
        current = self.store.read(principal, work_id)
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
            if mandate is None or frame.status in {"completed", "cancelled", "failed"}:
                raise WorkConflict("This work has no active maintained mandate")
            if frame.pending is not None:
                raise WorkConflict("Reconcile in-flight effects before applying dependency changes")
            if not self.authorize(principal, frame.request):
                raise PermissionError("Maintained work grant is absent")
            previous = frame.outcome.observations if frame.outcome else ()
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

    def tick(self, principal: PrincipalContext, work_id: str) -> WorkFrame:
        original = self.read(principal, work_id)
        if not self._context_is_current(principal, original):
            raise PermissionError("Refresh current work inputs and result sources before execution")
        if not self.authorize(principal, original.request):
            raise PermissionError("Current host work grant is absent")
        lease = self.store.claim(principal, work_id, self.runner.clock.now(), self.lease_duration)
        if lease is None:
            return self.read(principal, work_id)
        try:
            if lease.frame.pending is None:
                frame = self.runner.reserve_model(principal, lease.frame)
                lease = self.store.save(
                    principal, lease, frame, "model_reserved", self.runner.clock.now()
                )
                if frame.status == "running":
                    decision_lease = lease

                    def decision_guard() -> None:
                        try:
                            self.store.assert_lease(
                                principal, work_id, decision_lease.fence, self.runner.clock.now()
                            )
                            if not self.authorize(
                                principal, decision_lease.frame.request
                            ) or not self._context_is_current(principal, decision_lease.frame):
                                raise WorkConflict("Work authority or source inputs changed")
                        except WorkConflict:
                            raise ToolRejected(
                                "work_stopped", "Refresh current authority and source inputs."
                            ) from None

                    frame = self.runner.decide(principal, lease.frame, decision_guard)
                    lease = self.store.save(
                        principal, lease, frame, "decided", self.runner.clock.now()
                    )
            if lease.frame.pending is not None and lease.frame.status == "running":
                active_lease = lease

                def guard() -> None:
                    try:
                        self.store.assert_lease(
                            principal, work_id, active_lease.fence, self.runner.clock.now()
                        )
                        if not self.authorize(
                            principal, active_lease.frame.request
                        ) or not self._context_is_current(principal, active_lease.frame):
                            raise WorkConflict("Work grant was revoked")
                    except WorkConflict:
                        raise ToolRejected(
                            "work_stopped",
                            "Work stopped, its authority changed or inputs need refresh.",
                        ) from None

                frame = self.runner.dispatch(principal, lease.frame, guard)
                lease = self.store.save(
                    principal, lease, frame, "tool_result", self.runner.clock.now()
                )
            lease = self.store.save(
                principal, lease, lease.frame, "released", self.runner.clock.now(), release=True
            )
        except WorkConflict:
            return self.read(principal, work_id)
        except Exception:
            # Reserved model charges and pending action identity survive provider failure.
            frame = lease.frame.model_copy(
                update={
                    "status": "needs_attention",
                    "messages": (
                        *lease.frame.messages,
                        "Execution interrupted; inspect receipts before resuming.",
                    ),
                }
            )
            with contextlib.suppress(WorkConflict):
                self.store.save(
                    principal, lease, frame, "interrupted", self.runner.clock.now(), release=True
                )
        return self.read(principal, work_id)
