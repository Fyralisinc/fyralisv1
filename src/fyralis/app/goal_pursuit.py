"""GoalWorkService's finite coordinator; all execution stays in the existing Work service."""

import json
import logging
import re
from collections.abc import Callable
from contextlib import AbstractContextManager, suppress
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal, NoReturn, TypeGuard, cast

from psycopg import Connection
from pydantic import JsonValue, TypeAdapter

from fyralis.answering import (
    GoalNextRun,
    QuestionCoverageChanged,
    QuestionInputsChanged,
    ReleasedGoalNext,
)
from fyralis.evidence import Evidence
from fyralis.execution import RETRYABLE_POLL_ERRORS, CapabilityBindingRef, WorkFrame
from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    TenantId,
)
from fyralis.semantic_loop import (
    GoalNextAdmissionError,
    GoalNextAssignmentHistory,
    GoalNextContext,
    GoalNextDecisionAuthority,
    GoalNextExecutionRef,
    GoalNextOperations,
    GoalNextRecommendation,
    GoalNextTool,
    GoalNextVerification,
    GoalSuccessCriterion,
    GoalVersion,
    GoalWorkProof,
    GoalWorkReadProof,
    validate_goal_next_execution_choice,
)

if TYPE_CHECKING:
    from fyralis.app.company_work_installation import CompanyWorkInstallation
    from fyralis.app.compose import RuntimeApplication

from fyralis.answering import GoalNextAcceptRequest, GoalNextConflict, GoalNextResolveRequest
from fyralis.app.preparation import PreparationOrigin
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.execution import (
    AskPreparationContext,
    CompletionCheck,
    CompletionCheckTemplate,
    GoalPreparationContext,
    GoalPursuit,
    GoalPursuitFailure,
    GoalPursuitGrant,
    GoalPursuitRestartAuthorization,
    GoalPursuitStore,
    GoalResultRequirement,
    GoalStepBasis,
    GoalWorkRetirement,
    LiteralValue,
    PreparationCommand,
    PreparationEnvelope,
    PreparationFeedback,
    PreparationRecipe,
    PreparationSlot,
    PreparationTemplate,
    PursuitBoundStep,
    ResourceSelector,
    SlotArgument,
    TrustedVerificationProfile,
    WorkConflict,
    WorkflowDraft,
    WorkInput,
    WorkRequest,
    business_transition,
    compile_workflow,
    json_pointer,
    pursuit_digest,
)
from fyralis.execution import (
    goal_pursuit_PursuitAllowance as PursuitAllowance,
)
from fyralis.foundation import (
    GOAL_ASSESSMENT_SOURCES,
    GOAL_EXECUTION_BINDINGS,
    GOAL_MANAGED_DESTINATIONS,
    GOAL_STEP_ORIGINALS,
    FyralisError,
    GoalInputCapacity,
    PursuitDispatchDenied,
    SourceInstanceId,
)
from fyralis.providers import (
    PursuitDispatch,
    WorkflowAuthoringRequest,
    WorkflowTeachingExample,
    allowance_view,
    model_call,
    pursuit_dispatch,
)
from fyralis.semantic_loop import (
    GoalAssessmentContext,
    GoalAssessmentSource,
    GoalNextAction,
    GoalNextGoal,
    GoalNextQuestion,
    NativeGoalPursuitReceipt,
)
from fyralis.tools import (
    ToolDescription,
    ToolFeedback,
    ToolInvocation,
    ToolRef,
    ToolRejected,
    ToolResult,
    canonical_json,
)


class PursuitCorrection(WorkConflict):
    def __init__(
        self, kind: Literal["proposal", "next", "binding"], message: str, *, automatic: bool = True
    ):
        super().__init__(message)
        self.kind, self.automatic = kind, automatic


class GoalPursuitCoordinator:
    host: "CompanyWorkInstallation"
    runtime: "RuntimeApplication"
    scope: str
    require_live_gate: Callable[[], None] | None
    _pursuit_after: str | None

    if TYPE_CHECKING:

        def _source_label(
            self, p: PrincipalContext, evidence: set[EvidenceId], objects: set[ObjectId]
        ) -> AccessLabel: ...
        def observations_current(
            self, p: PrincipalContext, frame: WorkFrame, ids: tuple[str, ...]
        ) -> bool: ...
        def observe(self, p: PrincipalContext, frame: WorkFrame) -> None: ...
        def poll(self, p: PrincipalContext, work_id: str) -> None: ...
        def _approval_receipt(
            self,
            p: PrincipalContext,
            frame: WorkFrame,
            result: ToolResult | ToolInvocation,
        ) -> object | None: ...
        def approval_change_xids(
            self, p: PrincipalContext, frame: WorkFrame
        ) -> tuple[int, ...]: ...

    """Mixin on the existing GoalWorkService, retaining its native Decision/result bridges."""

    def install_pursuits(self) -> None:
        self.pursuits = GoalPursuitStore(self.host.connect, self.host.clock)
        self.provider_free = self.host.pursuit_provider_free
        self.require_live_gate = self.host.pursuit_gate
        self.proposer = self.host.workflow_authoring_model
        self.oneoff_profiles = (
            self.host.workflow_authoring_policy.profiles
            if self.host.workflow_authoring_policy
            else ()
        )
        self.runtime.goal_gaps.assessment_context_reader = self.assessment_context
        self.runtime.goal_next.pursuit_operations = self.operation_context
        self.runtime.goal_next._execution_options = self.execution_options
        from fyralis.answering import GoalNextDenied, GoalOutcomeDenied
        from fyralis.app.goal_gaps import GoalGapDenied

        def guard(p: PrincipalContext, goal_id: str, error_type: type[Exception]) -> None:
            try:
                self.guard_goal_dispatch(p, goal_id)
            except PermissionError as error:
                raise error_type(str(error)) from error

        self.runtime.goal_gaps.pursuit_guard = lambda p, g: guard(p, g, GoalGapDenied)
        self.runtime.goal_next.pursuit_guard = lambda p, g: guard(p, g, GoalNextDenied)
        self.runtime.goal_outcomes.pursuit_guard = lambda p, g: guard(p, g, GoalOutcomeDenied)
        preparation = self.host.preparation
        preparation.builder.validate_goal_request = self._validate_prepared_goal_write
        original = preparation.origins["goal_next"]
        historical = preparation.historical_origins["goal_next"]
        preparation.origins["goal_next"] = lambda p, c: (
            self.pursuit_origin(p, c)
            if isinstance(c.context, GoalPreparationContext) and c.context.goal_step is not None
            else original(p, c)
        )
        preparation.historical_origins["goal_next"] = lambda p, c: (
            self.pursuit_origin(p, c, current=False)
            if isinstance(c.context, GoalPreparationContext) and c.context.goal_step is not None
            else historical(p, c)
        )

        def tick(
            p: PrincipalContext,
            work_id: str,
            native_tick: Callable[[PrincipalContext, str], WorkFrame],
        ) -> WorkFrame:
            frame = self.host.work.store.read(p, work_id)
            if frame.request.goal_step is None:
                return native_tick(p, work_id)
            if frame.status in {"completed", "failed", "cancelled"}:
                return native_tick(p, work_id)
            state = self.pursuits.read(p, frame.request.goal_step.pursuit_id)
            if state.work_id != work_id or state.step != frame.request.goal_step:
                raise PermissionError("Work does not match the pursuit's admitted intervention")
            if state.status != "active" or state.phase != "execute":
                return frame  # A separate Work worker cannot bypass pursuit pause or wait.
            self.authorize_pursuit(p, state)
            with self.dispatch_scope(p, state.pursuit_id):
                return native_tick(p, work_id)

        self.host.work.pursuit_tick = tick
        self.host.work.live_input_observation = self.live_input_observation
        self.host.work.validate_fresh_write = self._validate_fresh_goal_write

        def stop(p: PrincipalContext, frame: WorkFrame, denial: PursuitDispatchDenied) -> None:
            step = frame.request.goal_step
            if step is not None:
                self.pursuits.stop_work_dispatch(
                    p, step, frame.request.command_id, frame.version, denial
                )

        self.host.work.pursuit_denial = stop
        self.host.work.goal_pursuit_service = self
        self._pursuit_after = None

    def start_pursuit(
        self,
        p: PrincipalContext,
        command_id: str,
        instruction: str,
        goal_id: str,
        expected_version: str | None,
        *,
        assessment_only: bool = False,
    ) -> GoalPursuit | PreparationFeedback:
        goal = self.runtime.goal_gaps.read_goal(p, goal_id)
        if expected_version is not None and expected_version != goal.version_id:
            return PreparationFeedback(
                status="needs_clarification", message="The Goal changed; read its current version."
            )
        if goal.status != "active" or goal.standing != "declared":
            raise PermissionError("Pursuit requires an active declared Goal")
        previous = self.pursuits.find(p, goal_id, goal.version_id)
        if previous is not None:
            self.authorize_pursuit(p, previous)
            if previous.instruction != instruction or previous.assessment_only != assessment_only:
                if previous.command_id == command_id:
                    raise ValueError("Pursuit command reused with changed instructions")
                return PreparationFeedback(
                    status="needs_clarification",
                    message=(
                        "This Goal already has an assignment. This request did not change it. "
                        "Open the existing assignment from the Goal to review or pause it."
                    ),
                )
            return previous
        if not self.provider_free and self.require_live_gate is None:
            return PreparationFeedback(
                status="unavailable",
                message=(
                    "Install qualified pursuit transport and current native proof before execution."
                ),
            )
        command = PreparationCommand(
            command_id=command_id,
            instruction=instruction,
            outcome=goal.desired_state,
            context=AskPreparationContext(question_run_id=command_id),
        )
        authority = self.host.preparation.host_authority(p, command)
        if (
            authority is None
            or self.scope not in authority.resource_ids
            or authority.deadline <= self.host.clock.now()
        ):
            raise PermissionError("Pursuit has no current host scope")
        state = GoalPursuit(
            pursuit_id="goal-pursuit:"
            + pursuit_digest([str(p.tenant_id), goal_id, goal.version_id]),
            principal=p,
            goal_id=goal_id,
            goal_version=goal.version_id,
            instruction=instruction,
            command_id=command_id,
            next_revision=0,
            assessment_only=assessment_only,
            grant=GoalPursuitGrant(
                policy_id=authority.policy_id,
                policy_version=authority.policy_version,
                resources=authority.resource_ids,
                tools=() if assessment_only else authority.tools,
                approval_bindings=self.host.goal_completion_approvals,
            ),
            allowance=PursuitAllowance(
                model_limit=authority.max_model_calls,
                tool_limit=0 if assessment_only else authority.max_tool_calls,
                deadline=authority.deadline,
            ),
        )
        return self.pursuits.create(p, state)

    def _unsettled_effect(
        self, p: PrincipalContext, frame: WorkFrame, *, stopped_for_verification: bool = False
    ) -> bool:
        from fyralis.tools import PostgresActionExecutor

        if (
            frame.status not in {"completed", "failed", "cancelled"}
            and not stopped_for_verification
        ):
            return True  # Cancellation must fence future dispatch before inspecting its journal.
        if any(r.status == "uncertain" for r in frame.results):
            return True
        if frame.pending is None or any(
            r.command_id == frame.pending.command_id and r.status == "completed"
            for r in frame.results
        ):
            return False
        binding = next((b for b in self.host.bindings if b.ref == frame.pending.tool), None)
        if binding is None:
            return True
        if binding.effect == "read":
            return False
        status = PostgresActionExecutor(self.host.connect).dispatch_state(
            p, frame.pending.command_id
        )
        return status not in {None, "prepared", "failed", "cancelled_before_dispatch"}

    def verification_recovery(
        self,
        p: PrincipalContext,
        state: GoalPursuit,
        command_id: str,
    ) -> tuple[GoalPursuitRestartAuthorization, WorkFrame]:
        from fyralis.app.goal_verification_recovery import select_verification

        seconds = self.host.verification_recovery_seconds
        if seconds is None:
            raise PermissionError("This workspace has no verification recovery allowance")
        if (
            state.status != "needs_attention"
            or state.phase != "execute"
            or not state.work_id
            or state.allowance.unsettled
            or state.failure is None
            or state.failure.kind != "capacity"
            or state.verification is not None
        ):
            raise WorkConflict(
                "Work needs a settled capacity interruption before verification can resume"
            )
        goal = self.runtime.goal_gaps.read_goal(p, state.goal_id)
        if (
            goal.status != "active"
            or goal.version_id != state.goal_version
            or goal.standing != "declared"
        ):
            raise PermissionError("The Goal changed before verification could resume")
        authority = self.host.preparation.host_authority(
            p,
            PreparationCommand(
                command_id=command_id,
                instruction=state.instruction,
                outcome=goal.desired_state,
                context=AskPreparationContext(question_run_id=command_id),
            ),
        )
        now = self.host.clock.now()
        if (
            authority is None
            or self.scope not in authority.resource_ids
            or authority.deadline <= now
            or not authority.max_tool_calls
            or not authority.max_model_calls
        ):
            raise PermissionError("The current workspace grant cannot resume verification")
        frame = self.host.work.read_saved(p, state.work_id)
        if (
            frame.status not in {"queued", "running", "needs_attention"}
            or frame.request.goal_step != state.step
            or frame.phase != "idle"
            or frame.has_reservation
            or frame.wait is not None
            or self._unsettled_effect(p, frame, stopped_for_verification=True)
        ):
            raise WorkConflict("The earlier Work must be settled before verification can resume")
        key = "resume-verification:" + pursuit_digest([state.pursuit_id, command_id])
        candidate = select_verification(self, p, frame, key)
        if candidate.invocation.tool not in authority.tools:
            raise PermissionError("The verifier is unavailable under the current workspace grant")
        return GoalPursuitRestartAuthorization(
            authorization_id=key,
            predecessor_id=state.pursuit_id,
            goal_id=goal.goal_id,
            goal_version=goal.version_id,
            principal=p,
            verification_only=True,
            allowance=PursuitAllowance(
                model_limit=1,
                tool_limit=1,
                deadline=min(authority.deadline, now + timedelta(seconds=seconds)),
            ),
        ), frame

    def resume_verification(
        self,
        p: PrincipalContext,
        pursuit_id: str,
        *,
        command_id: str,
        expected_version: int,
    ) -> GoalPursuit:
        state = self.read_pursuit(p, pursuit_id)
        if state.verification is not None:
            key = "replay-verification:" + pursuit_digest([pursuit_id, command_id])
            prior = self.pursuits.receipt(p, pursuit_id, key, "control")
            if prior is not None:
                if prior["expected_version"] != expected_version or prior["kind"] != "resume":
                    raise WorkConflict("Verification replay already names a different request")
                return state
            if state.version != expected_version or state.status != "needs_attention":
                raise WorkConflict("Read the current stopped verification before resuming")
            if not self.verification_replay_available(p, state):
                raise WorkConflict("The exact verification result has not been committed")
            return self.pursuits.control(
                p,
                pursuit_id,
                command_id=key,
                expected_version=expected_version,
                kind="resume",
                _replay_completed_phase=True,
            )
        key = "resume-verification:" + pursuit_digest([pursuit_id, command_id])
        prior = self.pursuits.receipt(p, pursuit_id, key, "restart")
        if prior is not None:
            if prior["expected_version"] != expected_version or prior["command_id"] != command_id:
                raise WorkConflict("Verification resume already names a different request")
            return self.read_pursuit(p, prior["successor_id"])
        if state.version != expected_version:
            raise WorkConflict("Read the current assignment version before resuming verification")
        try:
            permit, frame = self.verification_recovery(p, state, command_id)
            return self.restart_pursuit(
                p,
                pursuit_id,
                command_id=command_id,
                expected_version=expected_version,
                authorization_id=key,
                _verification_resume=(permit, frame),
            )
        except ToolRejected as error:
            raise PermissionError(
                "Current tool access or saved evidence cannot support verification"
            ) from error
        except WorkConflict:
            prior = self.pursuits.receipt(p, pursuit_id, key, "restart")
            if (
                prior is None
                or prior["expected_version"] != expected_version
                or prior["command_id"] != command_id
            ):
                raise
            return self.read_pursuit(p, prior["successor_id"])

    def verification_replay_available(self, p: PrincipalContext, state: GoalPursuit) -> bool:
        from fyralis.app.goal_verification_recovery import (
            saved_verification_result,
            select_verification,
            verified_read_checks,
        )

        proof = state.verification
        allowance = state.allowance
        if (
            state.phase != "verify"
            or proof is None
            or allowance.unsettled
            or allowance.deadline <= self.host.clock.now()
            or allowance.model_calls >= allowance.model_limit
        ):
            return False
        result = saved_verification_result(self, p, state)
        if result is None:
            return False
        self.authorize_pursuit(p, state)
        frame = self.host.work.read_saved(p, proof.work_id)
        try:
            if select_verification(self, p, frame, state.pursuit_id) != proof or not all(
                item.kind == "goal_next" or self.host.work.input_is_current(p, item)
                for item in frame.inputs
            ):
                raise PermissionError("The saved verification basis or approval changed")
        except ToolRejected as error:
            raise PermissionError("Current tool access cannot support verification") from error
        verified_read_checks(frame, proof, result)
        return True

    def restart_pursuit(
        self,
        p: PrincipalContext,
        pursuit_id: str,
        *,
        command_id: str,
        expected_version: int,
        authorization_id: str,
        _verification_resume: tuple[GoalPursuitRestartAuthorization, WorkFrame] | None = None,
    ) -> GoalPursuit:
        old = self.pursuits.read(p, pursuit_id)
        goal = self.runtime.goal_gaps.read_goal(p, old.goal_id)
        authorize = self.host.pursuit_restart_authorizer
        raw = (
            _verification_resume[0]
            if _verification_resume is not None
            else authorize(p, old, authorization_id)
            if authorize
            else None
        )
        if raw is None:
            raise PermissionError("A fresh host-issued restart authorization is required")
        issued = GoalPursuitRestartAuthorization.model_validate(raw)
        if (
            issued.authorization_id != authorization_id
            or issued.principal != p
            or issued.predecessor_id != pursuit_id
            or issued.goal_id != goal.goal_id
            or issued.goal_version != goal.version_id
            or old.goal_version != goal.version_id
            or goal.status != "active"
            or goal.standing != "declared"
        ):
            raise PermissionError(
                "Restart authorization differs from the current Goal and predecessor"
            )
        new_id = "goal-pursuit:" + pursuit_digest(
            [str(p.tenant_id), goal.goal_id, goal.version_id, authorization_id]
        )
        prior = self.pursuits.receipt(p, pursuit_id, authorization_id, "restart")
        if prior is not None:
            if (
                prior.get("command_id") != command_id
                or prior.get("expected_version") != expected_version
                or prior.get("authorization") != issued.model_dump(mode="json")
            ):
                raise WorkConflict("Restart authorization reused with changed intent")
            return self.read_pursuit(p, new_id)
        if (
            old.version != expected_version
            or old.status not in {"needs_attention", "cancelled"}
            or set(old.allowance.unsettled) != set(issued.retained_unsettled_requests)
        ):
            raise WorkConflict("Restart requires the current stopped predecessor and settled usage")
        from fyralis.execution import WorkNotFound

        try:
            frame = self.host.work.store.read(p, old.work_id) if old.work_id else None
        except WorkNotFound:
            # Adoption commits the launch identity before Work is issued. A fresh
            # admission may retire that intent, but never hide a missing issued Work.
            key = old.pursuit_id + ":handoff:" + str(old.cycle)
            intent = self.pursuits.receipt(p, old.pursuit_id, key, "handoff")
            if (
                old.phase != "handoff"
                or intent is None
                or intent.get("command", {}).get("command_id") != old.work_id
            ):
                raise
            frame = None
        if _verification_resume is not None and (
            frame is None or frame.version != _verification_resume[1].version
        ):
            raise WorkConflict("The saved Work changed before verification could resume")
        saved_handoff, saved_draft = None, None
        completed_read = None
        resume: dict[str, Any] = {}
        if issued.reuse_saved_plan:
            if (
                frame is None
                or old.status != "needs_attention"
                or old.phase != "execute"
                or old.failure is None
                or old.failure.kind != "capacity"
                or old.allowance.unsettled
                or old.step is None
                or old.step != frame.request.goal_step
                or frame.status != "needs_attention"
                or frame.has_reservation
                or frame.invocations
                or frame.results
                or frame.wait
                or frame.deferred_waits
                or frame.decision_receipts
                or not frame.plan_history
                or frame.plan_needs_revision
                or old.grant.approval_bindings != self.host.goal_completion_approvals
            ):
                raise WorkConflict(
                    "Saved plan recovery requires capacity-stopped Work before any dispatch"
                )
            self._next_release(p, old)
            row = self.host.preparation.admission._load(p, command_id=frame.request.command_id)
            if row is None or WorkRequest.model_validate_json(row["request_json"]) != frame.request:
                raise WorkConflict("The saved plan has no matching prepared Work admission")
            command = PreparationEnvelope.model_validate_json(row["references_json"]).command
            if (
                not isinstance(command.context, GoalPreparationContext)
                or command.context.goal_step != old.step
            ):
                raise WorkConflict("The prepared command differs from the saved intervention")
            basis = old.step.model_copy(update={"pursuit_id": new_id})
            work_id = "goal-step:" + pursuit_digest([new_id, basis.next_run_id])
            command = command.model_copy(
                update={
                    "command_id": work_id,
                    "context": command.context.model_copy(update={"goal_step": basis}),
                }
            )
            saved_handoff = {
                "command": command.model_dump(mode="json"),
                "saved_work_id": frame.request.command_id,
                "saved_work_version": frame.version,
            }
            saved_draft = self.pursuits.receipt(
                p,
                old.pursuit_id,
                "draft:" + basis.next_run_id,
                "draft",
            )
            resume = {
                "phase": "handoff",
                "work_id": work_id,
                "step": basis,
                "next_run_id": basis.next_run_id,
                "cycle": old.cycle,
                "assessment_id": old.assessment_id,
                "expectation_id": old.expectation_id,
            }
        elif issued.settle_saved_read:
            from fyralis.app.goal_verification_recovery import settle_saved_read

            if (
                frame is None
                or old.phase != "execute"
                or old.status != "needs_attention"
                or old.allowance.unsettled
                or old.step is None
                or old.step != frame.request.goal_step
            ):
                raise WorkConflict(
                    "Saved read recovery requires the exact stopped Work and known usage"
                )
            self.host.work.read_saved(p, frame.request.command_id)
            completed_read = settle_saved_read(self, p, frame)
        elif frame and self._unsettled_effect(
            p, frame, stopped_for_verification=_verification_resume is not None
        ):
            raise WorkConflict(
                "Cancel running Work and reconcile its uncertain effect before restarting"
            )
        authority = self.host.preparation.host_authority(
            p,
            PreparationCommand(
                command_id=command_id,
                instruction=old.instruction,
                outcome=goal.desired_state,
                context=AskPreparationContext(question_run_id=command_id),
            ),
        )
        a = issued.allowance
        if (
            authority is None
            or self.scope not in authority.resource_ids
            or a.deadline <= self.host.clock.now()
            or a.deadline > authority.deadline
            or a.model_limit > authority.max_model_calls
            or a.tool_limit > authority.max_tool_calls
            or (
                completed_read is not None
                and not set(completed_read.request.tools) <= set(authority.tools)
            )
        ):
            raise PermissionError("Fresh capacity exceeds current host authority")
        inherited = frame is not None and any(r.status == "completed" for r in frame.results)
        verification = None
        if issued.verification_only:
            from fyralis.app.goal_verification_recovery import select_verification

            if not inherited or frame is None or frame.request.goal_step != old.step:
                raise WorkConflict("Exact verification requires the predecessor's saved Work")
            assert old.work_id is not None
            verification = select_verification(
                self, p, self.host.work.read_saved(p, old.work_id), new_id
            )
            if verification.invocation.tool not in authority.tools:
                raise PermissionError("The exact verifier exceeds current host authority")
            if _verification_resume is not None:
                verification = verification.model_copy(update={"work_version": frame.version + 1})
        new = GoalPursuit(
            pursuit_id=new_id,
            principal=p,
            goal_id=goal.goal_id,
            goal_version=goal.version_id,
            instruction=old.instruction,
            command_id=command_id,
            admission_number=old.admission_number + 1,
            predecessor_id=pursuit_id,
            next_revision=0,
            allowance=a,
            assessment_only=issued.assessment_only,
            verification=verification,
            grant=GoalPursuitGrant(
                policy_id=authority.policy_id,
                policy_version=authority.policy_version,
                resources=authority.resource_ids,
                tools=(
                    (verification.invocation.tool,)
                    if verification is not None
                    else ()
                    if issued.assessment_only
                    else authority.tools
                ),
                approval_bindings=self.host.goal_completion_approvals,
            ),
            phase="observe" if inherited else "assess",
            assessment_id=old.assessment_id if inherited else None,
            inherited_work_id=old.work_id if inherited else None,
            expectation_id=old.expectation_id if inherited and verification is None else None,
            required_source_ids=old.required_source_ids,
            observation_ids=old.observation_ids,
        )
        if resume:
            new = new.model_copy(update=resume)

        def assert_saved_work(conn: Connection[Any]) -> None:
            assert frame is not None
            row = self.host.work.store._load(conn, p, frame.request.command_id, lock=True)
            if row["frame"] != frame or (
                row["lease_until"] is not None and row["lease_until"] > self.host.clock.now()
            ):
                raise WorkConflict("The saved plan changed or its worker still owns it")

        def retire_work(conn: Connection[Any]) -> None:
            assert frame is not None
            store = self.host.work.store
            row = store._load(conn, p, frame.request.command_id, lock=True)
            if row["frame"] != frame or (
                row["lease_until"] is not None and row["lease_until"] > self.host.clock.now()
            ):
                raise WorkConflict("Work changed or is still executing; reopen it before resuming")
            store.command(
                p,
                frame.request.command_id,
                authorization_id + ":retire",
                frame.version,
                {"kind": "retired_for_verification"},
                lambda current: current.model_copy(update={"status": "cancelled"}),
                _connection=conn,
            )

        def finish_saved_read(conn: Connection[Any]) -> None:
            assert frame is not None and completed_read is not None
            assert_saved_work(conn)
            self.host.work.store.command(
                p,
                frame.request.command_id,
                authorization_id + ":settle-read",
                frame.version,
                {
                    "kind": "settled_saved_read",
                    "commands": list(completed_read.completion_commands),
                },
                lambda current: completed_read,
                _connection=conn,
            )

        return self.pursuits.restart(
            p,
            old,
            new,
            command_id=command_id,
            authorization_id=authorization_id,
            authorization=issued.model_dump(mode="json"),
            retire_work=(
                retire_work
                if _verification_resume is not None
                else finish_saved_read
                if completed_read is not None
                else assert_saved_work
                if saved_handoff is not None
                else None
            ),
            saved_handoff=saved_handoff,
            saved_draft=saved_draft,
        )

    def authorize_pursuit(
        self, p: PrincipalContext, state: GoalPursuit, *, allow_closed: bool = False
    ) -> GoalVersion:
        goal = self.runtime.goal_gaps.read_goal(p, state.goal_id)
        if goal.version_id != state.goal_version or (goal.status != "active" and not allow_closed):
            raise PermissionError("Goal target changed; obtain a new pursuit admission")
        command = PreparationCommand(
            command_id=state.command_id,
            instruction=state.instruction,
            outcome=goal.desired_state,
            context=AskPreparationContext(question_run_id=state.command_id),
        )
        authority = self.host.preparation.host_authority(p, command)
        if authority is None or (
            authority.policy_id != state.grant.policy_id
            or authority.policy_version != state.grant.policy_version
            or not state.grant.resources <= authority.resource_ids
            or not set(state.grant.tools) <= set(authority.tools)
            or self.host.goal_completion_approvals != state.grant.approval_bindings
            or state.allowance.deadline > authority.deadline
            or state.allowance.model_limit > authority.max_model_calls
            or state.allowance.tool_limit > authority.max_tool_calls
        ):
            raise PermissionError("Pursuit authority changed")
        return goal

    def read_pursuit(self, p: PrincipalContext, pursuit_id: str) -> GoalPursuit:
        state = self.pursuits.read(p, pursuit_id)
        # Reading a historical record grants neither execution nor continuation.
        self.runtime.goal_gaps.read_goal(p, state.goal_id)
        return state

    def control_pursuit(self, p: PrincipalContext, pursuit_id: str, **command: Any) -> GoalPursuit:
        if "_replay_completed_phase" in command:
            raise ValueError("Completed-phase replay is derived from native receipts")
        state = self.pursuits.read(p, pursuit_id)
        if command.get("kind") in {"pause", "cancel"}:
            self.runtime.goal_gaps.read_goal(p, state.goal_id)
        else:
            self.authorize_pursuit(p, state)
        replay = (
            command.get("kind") == "resume"
            and state.phase == "verify"
            and state.status in {"needs_attention", "paused"}
            and self.verification_replay_available(p, state)
        )
        if command.get("kind") == "resume" and state.status == "needs_attention":
            key = f"{pursuit_id}:{state.cycle}:{state.phase}:{state.attempt}"
            if state.phase in {"assess", "reassess"}:
                refresh = self.runtime.goal_gaps.pursuit_refresh_for_command(p, pursuit_id, key)
                if (
                    refresh is not None
                    and refresh.status == "completed"
                    and refresh.assessment_id is not None
                    and self.pursuits.receipt(p, pursuit_id, key, "assessed") is None
                    and (
                        state.expectation_id is None or refresh.assessment_id != state.assessment_id
                    )
                ):
                    assessment = self.runtime.goal_gaps._store.get_assessment(
                        p, refresh.assessment_id
                    )
                    if assessment is not None:
                        self.runtime.goal_gaps.reauthorize_assessment(p, assessment, current=True)
                        replay = True
            elif state.phase == "select":
                from fyralis.semantic_loop import goal_digest

                run_id = (
                    "goal-next:" + goal_digest([str(p.tenant_id), str(p.principal_id), key])[:32]
                )
                saved = self.runtime.goal_next._store.get(p, run_id=run_id)
                if saved is not None and saved["status"] == "completed":
                    result = self.runtime.goal_next._store.released(saved)
                    self.runtime.goal_next.reauthorize(p, result.frozen, current=True)
                    self.runtime.answering.reauthorize(p, result.released)
                    replay = True
        if not replay and command.get("kind") == "resume" and state.status == "needs_attention":
            key = f"{pursuit_id}:{state.cycle}:{state.phase}:{state.attempt}"
            replay = self._committed_reassessment(p, state, key)
        return self.pursuits.control(p, pursuit_id, _replay_completed_phase=replay, **command)

    def _committed_reassessment(self, p: PrincipalContext, state: GoalPursuit, key: str) -> bool:
        """One receipt-bound decision for resuming and consuming a committed phase."""
        if state.phase != "reassess" or state.expectation_id is None or state.assessment_id is None:
            return False
        if self.pursuits.receipt(
            p, state.pursuit_id, key + ":assessment", "business_reassessed"
        ) != {"assessment_id": state.assessment_id}:
            return False
        from fyralis.semantic_loop import goal_digest

        intent = self.pursuits.receipt(p, state.pursuit_id, key, "outcome_intent")
        refresh = self.runtime.goal_gaps.pursuit_refresh_for_command(p, state.pursuit_id, key)
        identifier = (
            "goal-outcome:" + goal_digest([str(p.tenant_id), str(p.principal_id), key])[:32]
        )
        outcome = self.runtime.goal_outcomes._store.assessment(p, identifier)
        if intent is None or refresh is None or outcome is None:
            return False
        frozen = self.runtime.goal_outcomes._store.frozen(outcome)
        return (
            refresh.status == "completed"
            and refresh.assessment_id == state.assessment_id
            and outcome["status"] == "completed"
            and frozen.expectation_id == state.expectation_id
            and frozen.question.goal_id == state.goal_id
            and frozen.command.model_dump(mode="json") == intent
        )

    def dispatch_scope(self, p: PrincipalContext, pursuit_id: str) -> AbstractContextManager[None]:
        # HTTP metering can run on another thread; capture this exact owner now.
        claim = self.pursuits.current_claim(pursuit_id)

        def reserve(request_id: str, kind: str) -> GoalPursuit:
            self.authorize_pursuit(p, self.pursuits.read(p, pursuit_id))
            if claim is not None:
                self.pursuits.renew_claim(p, pursuit_id, claim)
            return self.pursuits.reserve(p, pursuit_id, request_id, kind)

        return pursuit_dispatch(
            PursuitDispatch(
                pursuit_id=pursuit_id,
                reserve=reserve,
                settle=lambda request_id, known, receipt=None: self.pursuits.settle(
                    p, pursuit_id, request_id, known=known, receipt=receipt
                ),
                allowance=lambda: self.pursuits.read(p, pursuit_id).allowance,
                provider_free=self.provider_free,
                require_live_gate=self.require_live_gate,
            )
        )

    def assessment_context(
        self, p: PrincipalContext, goal_id: str, goal_version: str
    ) -> GoalAssessmentContext | None:
        from fyralis.app.goal_pursuit_closure import native_goal_evidence_role
        from fyralis.app.goal_work_proof import current_assessment_inputs

        try:
            state = self.pursuits.find(p, goal_id, goal_version)
        except PermissionError:
            return None  # Another operator's pursuit is not this advisory's context.
        if state is None or state.status in {"cancelled", "achieved"}:
            return None
        goal = self.runtime.goal_gaps.read_goal(p, goal_id)
        sources = {
            e: GoalAssessmentSource(evidence_id=e, role="goal_intent")
            for e in (*goal.operation_evidence_ids, *goal.supporting_evidence_ids)
        }
        proof_heads = []
        proof_sources = dict.fromkeys(
            (criterion.proof_source, criterion.proof_item_key)
            for criterion in goal.success_criteria
            if criterion.proof_source is not None and criterion.proof_item_key is not None
        )
        for source, item in proof_sources:
            head = self.runtime.evidence.head(p.tenant_id, source, item)
            if head is not None:
                proof_heads.append(head.evidence_id)
        ids = (*state.required_source_ids, *proof_heads, *self._observation_context_ids(p, state))
        originals, lookups = current_assessment_inputs(self, p, state, ids)
        for original in originals:
            e = original.evidence_id
            if e in sources:
                continue
            sources[e] = GoalAssessmentSource(
                evidence_id=e,
                role=native_goal_evidence_role(original),
                verified_lookup=lookups.get(e),
            )
        if len(sources) > GOAL_ASSESSMENT_SOURCES:
            raise GoalInputCapacity(
                f"Goal input capacity: {len(sources)} mandatory originals; "
                f"maximum {GOAL_ASSESSMENT_SOURCES}. Retained history is unchanged. "
                "Supply an explicit current observation set or narrow optional context; "
                "mandatory effects and approvals cannot be omitted.",
            )
        return GoalAssessmentContext(
            pursuit_id=state.pursuit_id,
            goal_id=goal_id,
            goal_version=goal_version,
            assessment_only=state.assessment_only,
            # Supplied originals support a bounded verdict before the first Work.
            # Next owns selecting and authorizing the intervention.
            execution_check=bool(
                state.observation_ids
                or state.inherited_work_id
                or state.assessment_only
                or goal.success_criteria
                or any(source.role == "observation" for source in sources.values())
            ),
            success_criteria=goal.success_criteria,
            sources=tuple(sources.values()),
        )

    def _observation_context_ids(
        self, p: PrincipalContext, state: GoalPursuit
    ) -> tuple[EvidenceId, ...]:
        """Keep effect custody and material facts without replaying every old read."""
        values = {}
        latest_work = None
        baseline_assessment = None
        originals = {
            original.evidence_id: original
            for original in self.runtime.evidence.get_many(p.tenant_id, state.observation_ids, p)
        }
        if set(originals) != set(state.observation_ids):
            raise PermissionError("Native result original is inaccessible")
        for identifier in state.observation_ids:
            original = originals[identifier]
            value = (
                json.loads(original.candidate.content)
                if str(original.candidate.source_instance_id).startswith("goal-work-results:")
                else {}
            )
            values[identifier] = value
            if value.get("work_id"):
                if latest_work != value["work_id"]:
                    baseline_assessment = None
                latest_work = value["work_id"]
                if value.get("goal_step"):
                    baseline_assessment = value["goal_step"]["assessment_id"]
        # Selection cannot depend on the assessment it is about to publish/consume.
        # The admitted Work's frozen starting assessment stays stable through both.
        cited = set()
        if baseline_assessment is not None:
            prior = self.runtime.goal_gaps._store.get_assessment(p, baseline_assessment)
            if prior is not None and prior.released is not None:
                cited = {
                    citation.evidence_id
                    for segment in prior.released.answer.segments
                    for citation in segment.citations
                }
        effects: dict[ToolRef, str] = {
            binding.ref: binding.effect for binding in self.host.bindings
        }
        return tuple(
            identifier
            for identifier, value in values.items()
            if baseline_assessment is None
            or identifier in cited
            or value.get("work_id") == latest_work
            or value.get("record_role") == "native_verification"
            or "result" not in value
            or effects.get(ToolRef.model_validate(value["result"]["tool"])) != "read"
        )

    def guard_goal_dispatch(self, p: PrincipalContext, goal_id: str) -> None:
        from fyralis.providers import current_pursuit_id

        goal = self.runtime.goal_gaps.read_goal(p, goal_id)
        try:
            state = self.pursuits.find(p, goal_id, goal.version_id)
        except PermissionError:
            return
        if (
            state is not None
            and state.status not in {"achieved", "cancelled"}
            and current_pursuit_id() != state.pursuit_id
        ):
            raise PermissionError(
                "The pursuit coordinator owns Goal synthesis under its shared allowance"
            )

    def _next(
        self, p: PrincipalContext, state: GoalPursuit, *, current: bool = True
    ) -> tuple[GoalNextRun, GoalNextRecommendation]:
        visible, action, _ = self._next_release(p, state, current=current)
        return visible, action

    def _next_release(
        self, p: PrincipalContext, state: GoalPursuit, *, current: bool = True
    ) -> tuple[GoalNextRun, GoalNextRecommendation, ReleasedGoalNext]:
        if state.next_run_id is None:
            raise WorkConflict("A released Next is required")
        admitted = (
            current and state.step is not None and state.step.next_run_id == state.next_run_id
        )
        next_run, released = self.runtime.goal_next._read_release(
            p, state.goal_id, state.next_run_id, current=current and not admitted
        )
        if next_run.status != "completed" or (
            current and not admitted and next_run.freshness != "current"
        ):
            raise WorkConflict("Next changed; reassess before launching another effect")
        if released is None:
            raise WorkConflict("Native Next receipt is unavailable")
        if admitted:
            from fyralis.app.goal_next_acceptance import next_change_ids

            assert state.step is not None

            if state.step.adoption_xid is None:
                raise PermissionError("Intervention has no native adoption fence")
            self.runtime.goal_next.check_feedback(p, released.frozen)
            self.runtime.goal_next.check_state_versions(
                p, released.released.receipt.state_entry_ids
            )
            with self.host.connect() as connection:
                changes = next_change_ids(
                    connection,
                    p,
                    released,
                    capability_reader=self.runtime.answering.capability_reader,
                )
                changed = connection.execute(
                    "SELECT 1 FROM semantic_runs.goal_gap_changes WHERE tenant_id=%s "
                    "AND change_id=ANY(%s) AND producer_xid<>%s "
                    "AND producer_key NOT LIKE "
                    "'evidence.document_entitlement_transitions:%%' LIMIT 1",
                    (str(p.tenant_id), list(changes), state.step.adoption_xid),
                ).fetchone()
            if changed:
                own: tuple[int, ...] = ()
                if state.work_id is not None:
                    frame = self.host.work.store.read(p, state.work_id)
                    if frame.request.goal_step != state.step:
                        raise PermissionError("Work differs from the adopted intervention")
                    own = self.approval_change_xids(p, frame)
                with self.host.connect() as connection:
                    foreign = connection.execute(
                        "SELECT 1 FROM semantic_runs.goal_gap_changes WHERE tenant_id=%s "
                        "AND change_id=ANY(%s) AND producer_xid<>ALL(%s::bigint[]) "
                        "AND producer_key NOT LIKE "
                        "'evidence.document_entitlement_transitions:%%' LIMIT 1",
                        (str(p.tenant_id), list(changes), [state.step.adoption_xid, *own]),
                    ).fetchone()
                if foreign:
                    raise WorkConflict("An admitted Next input changed outside its own execution")
        answer = released.released.answer.goal_next
        if answer is None or answer.recommendation is None or next_run.proposal_digest is None:
            raise WorkConflict("Next lacks a complete released proposal")
        return next_run, answer.recommendation, released

    def operation_context(
        self, p: PrincipalContext, goal: GoalVersion
    ) -> GoalNextOperations | None:
        try:
            state = self.pursuits.find(p, goal.goal_id, goal.version_id)
        except PermissionError:
            return None
        if state is None or state.status in {"cancelled", "achieved"}:
            return None
        self.authorize_pursuit(p, state)
        available = self._operation_tools(p, state)
        if self.host.reply_intake is not None:
            available = self.host.reply_intake.planning_tools(available)
        tools = tuple(
            GoalNextTool(
                tool_id=t.tool.tool_id,
                version=t.tool.version,
                description=t.description,
                effect=t.effect,
                connection_id=t.connection_id,
                resource_ids=t.resource_ids,
                input_schema=json.loads(t.input_schema_json),
                output_schema=json.loads(t.output_schema_json),
            )
            for t in available
        )
        profiles = self._verification_profiles(available) if self.proposer is not None else ()
        oneoff = bool(profiles)
        readable = tuple(tool for tool in available if tool.effect == "read")
        factual = (
            bool(readable)
            and self.runtime.goal_next._inquiry_authorizer is not None
            and self.runtime.goal_next._inquiry_authorizer(p, goal)
        )
        authorities = self.runtime.decision_service.available_authorities(p, goal.goal_id)
        managed = self._managed_goal_ids(p, goal, state)
        handoffs: list[Literal["factual", "owner_choice", "action", "managed_goal"]] = []
        if factual:
            handoffs.append("factual")
        if any(a.scope != "goal_route_edit" for a in authorities):
            handoffs.append("owner_choice")
        if oneoff or self.execution_options(p, goal):
            handoffs.append("action")
        if managed:
            handoffs.append("managed_goal")
        work_issued, confirmed_writes, unsettled_writes = self.pursuits.work_history(p, state)
        return GoalNextOperations(
            tools=tools,
            assignment_history=GoalNextAssignmentHistory(
                work_issued=work_issued,
                confirmed_writes=confirmed_writes,
                unsettled_writes=unsettled_writes,
            ),
            resource_ids=tuple(sorted(state.grant.resources)),
            oneoff_available=oneoff,
            verification_profiles=tuple(
                GoalNextVerification(
                    profile_id=profile.profile_id,
                    tool_id=profile.tool.tool_id,
                    version=profile.tool.version,
                    pointer=profile.pointer,
                    expected=profile.expected.value,
                    semantics=profile.semantics,
                    requires_resources=profile.requires_resources,
                    required_profiles=profile.required_profiles,
                    exact_write_tool_id=(
                        profile.exact_write.write_tool.tool_id
                        if profile.exact_write is not None
                        else None
                    ),
                )
                for profile in profiles
            ),
            handoffs=tuple(handoffs),
            managed_goal_ids=managed,
            approval_bindings=self._approval_routes(
                p, state, {tool.tool_id for tool in tools if tool.effect == "write"}
            ),
            requester_instruction=state.instruction,
        )

    def _operation_tools(
        self, p: PrincipalContext, state: GoalPursuit
    ) -> tuple[ToolDescription, ...]:
        tools = tuple(
            tool.model_copy(update={"resource_ids": scoped}) if tool.resource_ids else tool
            for tool in self.host.dispatcher.discover(p)
            if tool.tool in state.grant.tools
            and tool.tool.tool_id not in {"goal.read", "goal.assess", "goal.verify"}
            and (
                not tool.resource_ids
                or (scoped := tuple(r for r in tool.resource_ids if r in state.grant.resources))
            )
        )
        # Scope and app grants must expose both sides of an installed proof route.
        # Keep unrelated reads available even when a guarded writer is infeasible.
        available = {tool.tool: tool for tool in tools}
        protected = {
            profile.exact_write.write_tool
            for profile in self.oneoff_profiles
            if profile.exact_write is not None
        }
        for profile in self._verification_profiles(tools):
            if profile.exact_write is not None:
                writer = available.get(profile.exact_write.write_tool)
                reader = available[profile.tool]
                if (
                    writer is not None
                    and writer.connection_id == reader.connection_id
                    and (set(writer.resource_ids) & set(reader.resource_ids))
                ):
                    protected.discard(writer.tool)
        return tuple(tool for tool in tools if tool.tool not in protected)

    def _verification_profiles(
        self, tools: tuple[ToolDescription, ...]
    ) -> tuple[TrustedVerificationProfile, ...]:
        installed = {profile.profile_id: profile for profile in self.oneoff_profiles}
        if len(installed) != len(self.oneoff_profiles):
            return ()  # A profile ID must identify exactly one trusted predicate.
        refs = {tool.tool for tool in tools}
        profiles = {
            key: profile
            for key, profile in installed.items()
            if profile.tool in refs
            and (profile.exact_write is None or profile.exact_write.write_tool in refs)
        }
        while True:
            usable = {
                key: profile
                for key, profile in profiles.items()
                if set(profile.required_profiles) <= profiles.keys()
            }
            if usable.keys() == profiles.keys():
                return tuple(usable.values())
            profiles = usable

    def execution_options(
        self, p: PrincipalContext, goal: GoalVersion
    ) -> tuple[GoalNextExecutionRef, ...]:
        options = self.host.execution.options(p, goal)
        state = self.pursuits.find(p, goal.goal_id, goal.version_id)
        if state is None or state.status in {"cancelled", "achieved"}:
            if len(options) > GOAL_EXECUTION_BINDINGS:
                raise GoalInputCapacity(
                    "Execution offer exceeds 64 eligible bindings; narrow its scope"
                )
            return options  # Standalone advisory/legacy launch retains its existing contract.
        self.authorize_pursuit(p, state)
        allowed = {tool.tool for tool in self._operation_tools(p, state)}
        result = []
        for ref in options:
            try:
                binding = self.host.execution.read(p, ref.capability, ref.binding_version)
                if binding.preparation is None:
                    continue
                steps = self.host.execution.bound_steps(p, binding)
                if any(not set(step.tools) <= allowed for step in steps):
                    continue
                result.append(ref)
            except (PermissionError, ValueError, WorkConflict):
                continue
        if len(result) > GOAL_EXECUTION_BINDINGS:
            raise GoalInputCapacity(
                "Execution offer exceeds 64 eligible bindings; narrow its scope"
            )
        return tuple(result)

    def _dependency_cycle(
        self,
        connection: Connection[Any],
        p: PrincipalContext,
        parent_goal_id: str,
        child_pursuit_id: str,
    ) -> bool:
        # Traverse only the selected native dependency chain, not the company graph.
        row = connection.execute(
            "WITH RECURSIVE dependencies AS ("
            "SELECT pursuit_id,goal_id,record->>'destination_id' destination_id,"
            "ARRAY[goal_id]::text[] path,false cycle FROM tool_execution.goal_pursuits "
            "WHERE tenant_id=%s AND principal_id=%s AND pursuit_id=%s "
            "UNION ALL SELECT q.pursuit_id,q.goal_id,q.record->>'destination_id',"
            "d.path||q.goal_id,q.goal_id=ANY(d.path) FROM dependencies d "
            "JOIN tool_execution.goal_pursuits q ON q.tenant_id=%s AND q.principal_id=%s "
            "AND q.goal_id=d.destination_id "
            "JOIN semantic_runs.goal_entries e ON e.tenant_id=q.tenant_id AND e.goal_id=q.goal_id "
            "JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id "
            "AND v.goal_id=e.goal_id AND v.version=e.current_version "
            "AND v.version_id=q.goal_version "
            "WHERE NOT d.cycle AND q.record->>'status' NOT IN ('cancelled','achieved')) "
            "SELECT coalesce(bool_or(cycle OR goal_id=%s),false) FROM dependencies",
            (
                str(p.tenant_id),
                str(p.principal_id),
                child_pursuit_id,
                str(p.tenant_id),
                str(p.principal_id),
                parent_goal_id,
            ),
        ).fetchone()
        return row is not None and bool(row[0])

    def _managed_goal_ids(
        self, p: PrincipalContext, goal: GoalVersion, state: GoalPursuit
    ) -> tuple[str, ...]:
        # The actor's admitted current pursuits determine executable children.
        # An unrelated first discovery page must not hide an eligible destination.
        with self.host.connect() as connection:
            candidates = connection.execute(
                "SELECT q.goal_id,q.goal_version FROM tool_execution.goal_pursuits q "
                "JOIN semantic_runs.goal_entries e ON e.tenant_id=q.tenant_id AND e.goal_id=q.goal_id "
                "JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id "
                "AND v.goal_id=e.goal_id AND v.version=e.current_version "
                "WHERE q.tenant_id=%s AND q.principal_id=%s AND q.goal_version=v.version_id "
                "AND q.record->>'status' IN ('active','waiting') ORDER BY q.goal_id",
                (str(p.tenant_id), str(p.principal_id)),
            ).fetchall()
        scope = {goal.owner_object_id, *goal.grounded_object_ids}
        result = []
        for identity, version in candidates:
            if identity == goal.goal_id:
                continue
            try:
                child = self.runtime.goal_gaps.read_goal(p, identity)
                if (
                    child.version_id != version
                    or child.status != "active"
                    or not scope.intersection(
                        {
                            child.owner_object_id,
                            *child.grounded_object_ids,
                            *child.contextual_object_ids,
                        }
                    )
                ):
                    continue
                managed = self.pursuits.find(p, child.goal_id, child.version_id)
                if managed is None or managed.status not in {"active", "waiting"}:
                    continue
                self.authorize_pursuit(p, managed)
                with self.host.connect() as connection:
                    if self._dependency_cycle(connection, p, state.goal_id, managed.pursuit_id):
                        continue
                result.append(child.goal_id)
            except (PermissionError, WorkConflict):
                continue
        if len(result) > GOAL_MANAGED_DESTINATIONS:
            raise GoalInputCapacity("Managed Goal offer exceeds 32 destinations; narrow its scope")
        return tuple(result)

    def _current_next_context(self, p: PrincipalContext, state: GoalPursuit) -> GoalNextContext:
        row = self.runtime.goal_next._store.get(p, run_id=str(state.next_run_id))
        if row is None:
            raise WorkConflict("Native Next offer is unavailable")
        original = self.runtime.goal_next._store.frozen(row).question.goal_next_context
        if original is None:
            raise WorkConflict("Native Next has no frozen context")
        return self._refresh_next_offer(p, state, original)

    def _refresh_next_offer(
        self, p: PrincipalContext, state: GoalPursuit, original: GoalNextContext
    ) -> GoalNextContext:
        goal = self.authorize_pursuit(p, state)
        return GoalNextContext.model_validate(
            {
                **original.model_dump(),
                "operations": self.operation_context(p, goal),
                "execution_bindings": self.execution_options(p, goal),
                "decision_authorities": tuple(
                    GoalNextDecisionAuthority(
                        authority_binding_id=a.binding_id, version=a.version, required_scope=a.scope
                    )
                    for a in self.runtime.decision_service.available_authorities(p, goal.goal_id)
                    if a.scope != "goal_route_edit"
                ),
            }
        )

    def _approval_routes(
        self, p: PrincipalContext, state: GoalPursuit, write_tool_ids: set[str]
    ) -> dict[str, str]:
        if not state.grant.approval_bindings:
            return {}
        available = {
            a.binding_id
            for a in self.runtime.decision_service.available_authorities(p, state.goal_id)
            if a.scope == "approval"
        }
        return {
            tool_id: binding_id
            for tool_id in write_tool_ids
            if (binding_id := state.grant.approval_bindings.get(tool_id)) is not None
            and binding_id in available
        }

    def step_originals(self, p: PrincipalContext, next_run_id: str) -> tuple[Evidence, ...]:
        packet = self.runtime.goal_next._store.original_packet(p, run_id=next_run_id)
        if packet is None:
            raise PermissionError("Original-source packet has no issued Next")
        # Whole-closure authorization is checked by _next / the Goal Next WorkInput.
        # Each original below still requires fresh native read access and exact membership.
        ids = packet[2]
        if len(ids) > GOAL_STEP_ORIGINALS:
            raise WorkConflict(
                f"Step exceeds {GOAL_STEP_ORIGINALS} originals; narrow it or install an authorized read route"
            )
        originals = tuple(self.runtime.evidence.get_many(p.tenant_id, ids, p))
        if {e.evidence_id for e in originals} != set(ids):
            raise PermissionError("A required intervention original is inaccessible")
        return tuple(originals)

    @staticmethod
    def original_input(
        next_run_id: str, original: Evidence, *, read_route: dict[str, JsonValue] | None = None
    ) -> WorkInput:
        from fyralis.app.goal_source_packet import OriginalReadRoute, original_source_input

        return original_source_input(
            next_run_id,
            original,
            read_route=OriginalReadRoute.model_validate(read_route) if read_route else None,
        )

    def intervention_original_inputs(
        self,
        p: PrincipalContext,
        state: GoalPursuit,
        originals: tuple[Evidence, ...] | None = None,
    ) -> tuple[WorkInput, ...]:
        """Check full producer limits before authoring; never infer or widen read authority."""
        if state.next_run_id is None:
            raise WorkConflict("Original-source preparation requires a released Next")
        if originals is None:
            originals = self.step_originals(p, state.next_run_id)
        if len(originals) > GOAL_STEP_ORIGINALS:
            raise WorkConflict(
                f"Step exceeds {GOAL_STEP_ORIGINALS} originals; narrow the intervention"
            )
        if any(len(e.candidate.content) > 64000 for e in originals):
            raise WorkConflict(
                "An original exceeds the complete 64000-character authoring limit; "
                "narrow the intervention or provide a supported complete authoring route"
            )
        try:
            return tuple(self.original_input(state.next_run_id, e) for e in originals)
        except WorkConflict:
            pass  # At least one complete original needs the explicitly granted read route.

        from fyralis.app.knowledge_tools import SOURCE

        available = {t.tool: t for t in self.host.dispatcher.discover(p)}
        route: dict[str, JsonValue] | None = None
        if SOURCE in state.grant.tools and SOURCE in available:
            resources = (
                set(available[SOURCE].resource_ids)
                & state.grant.resources
                & self.host.knowledge_scopes.keys()
            )
            if resources:
                route = {
                    "pursuit_id": state.pursuit_id,
                    "resource_id": sorted(resources)[0],
                    "source_tool": SOURCE.model_dump(mode="json"),
                }
        return tuple(self.original_input(state.next_run_id, e, read_route=route) for e in originals)

    def authorize_original_input(
        self, p: PrincipalContext, item: WorkInput, *, current: bool = False
    ) -> bool:
        try:
            data = json.loads(item.content_json)
            next_run_id = data["next_run_id"]
            original = next(
                e
                for e in self.step_originals(p, next_run_id)
                if str(e.evidence_id) == item.reference
            )
            if data.get("content_delivery") == "native_source_read":
                state = self.pursuits.read(p, data["read_route"]["pursuit_id"])
                packet = self.runtime.goal_next._store.original_packet(p, run_id=next_run_id)
                if packet is None:
                    return False
                if (state.goal_id, state.goal_version) != packet[:2]:
                    return False
                state = state.model_copy(update={"next_run_id": next_run_id})
                if item not in self.intervention_original_inputs(p, state, (original,)):
                    return False
            elif self.original_input(next_run_id, original) != item:
                return False
            head = self.runtime.evidence.head(
                p.tenant_id,
                original.candidate.source_instance_id,
                original.candidate.source_item_key,
            )
            return not current or (head is not None and head.evidence_id == original.evidence_id)
        except (ValueError, TypeError, KeyError, StopIteration, PermissionError, FyralisError):
            return False

    def live_input_observation(
        self, p: PrincipalContext, consuming: WorkFrame, item: WorkInput
    ) -> tuple[ToolInvocation, ToolResult] | None:
        """Recover the exact read behind a prior Work original, under current access."""
        if not item.key.startswith("goal-original:"):
            return None
        original = self.runtime.evidence.get(p.tenant_id, EvidenceId(item.reference), p)
        if original is None:
            raise ToolRejected(
                "live_basis_unavailable", "Restore access to the original Work evidence."
            )
        candidate = original.candidate
        if candidate.author_locator != "fyralis:native-work-result:v1":
            return None
        try:
            payload = json.loads(candidate.content)
            result = ToolResult.model_validate_json(canonical_json(payload["result"]))
        except (KeyError, TypeError, ValueError):
            raise ToolRejected(
                "live_basis_unavailable", "The prior Work receipt is invalid."
            ) from None
        binding = next((b for b in self.host.bindings if b.ref == result.tool), None)
        if binding is not None and not binding.recheck_before_write:
            return None
        if binding is None:
            raise ToolRejected(
                "live_basis_unavailable", "The exact tool behind a prior Work input is unavailable."
            )
        try:
            frame = self.host.work.store.read(p, payload["work_id"])
        except (PermissionError, KeyError):
            raise ToolRejected(
                "live_basis_unavailable",
                "Restore access to the Work that recorded this live result.",
            ) from None
        invocation = next(
            (call for call in frame.invocations if call.command_id == result.command_id), None
        )
        if invocation is None or result not in frame.results:
            raise ToolRejected(
                "live_basis_unavailable", "The prior Work input has no exact read receipt."
            )
        scope = consuming.request.resource_ids
        allowed = result.tool in consuming.request.tools and (
            scope is None or all(resource.resource_id in scope for resource in result.resources)
        )
        step = consuming.request.goal_step
        if not allowed and step is not None:
            # A native verification of a previously admitted input stays inside
            # this Goal's grant. It does not add an operation to the model's menu.
            state = self.pursuits.read(p, step.pursuit_id)
            self.authorize_pursuit(p, state)
            allowed = (
                state.step == step
                and state.work_id == consuming.request.command_id
                and result.tool in state.grant.tools
                and all(
                    resource.resource_id in state.grant.resources for resource in result.resources
                )
            )
        if not allowed:
            raise ToolRejected(
                "live_basis_scope",
                "Replan this publication with the exact live source in its admitted scope.",
            )
        self.host.dispatcher.reauthorize(
            p, invocation, resource_ids=frame.request.resource_ids, result=result
        )
        return invocation, result

    def pursuit_origin(
        self, p: PrincipalContext, command: PreparationCommand, *, current: bool = True
    ) -> PreparationOrigin:
        if (
            not isinstance(command.context, GoalPreparationContext)
            or command.context.goal_step is None
        ):
            raise PermissionError("Use the exact native Goal intervention context")
        basis = command.context.goal_step
        state = self.pursuits.read(p, basis.pursuit_id)
        if command.command_id != "goal-step:" + pursuit_digest(
            [basis.pursuit_id, basis.next_run_id]
        ):
            raise PermissionError("Intervention command differs from the native launch identity")
        if current:
            goal = self.authorize_pursuit(p, state)
            if state.step != basis:
                raise PermissionError("Intervention has not been natively adopted")
        else:
            from uuid import uuid4

            from fyralis.foundation import RunId

            snapshot = self.runtime.retrieval.freeze_snapshot(
                p.tenant_id, p, RunId("pursuit-read:" + uuid4().hex)
            )
            versions = self.runtime.goals.load_versions(
                p.tenant_id, p, snapshot, (basis.goal_version,)
            )
            if len(versions) != 1:
                raise PermissionError("Historical Goal original is inaccessible")
            goal = versions[0]
        if current and (state.status != "active" or state.next_run_id != basis.next_run_id):
            raise PermissionError("The admitted intervention is no longer current")
        next_state = state.model_copy(update={"next_run_id": basis.next_run_id})
        visible, action, native = self._next_release(p, next_state, current=current)
        if not self._executable_next(action) or (
            basis.goal_id != goal.goal_id
            or basis.goal_version != goal.version_id
            or basis.proposal_digest != visible.proposal_digest
            or command.instruction != self._step_statement(action)
            or command.outcome != self._step_statement(action)
            or basis.approval_bindings != state.grant.approval_bindings
        ):
            raise PermissionError("Preparation differs from the released intervention")
        selection = None
        if isinstance(action, GoalNextAction) and action.execution is not None:
            from fyralis.execution import CapabilityBindingRef

            ref = action.execution
            selection = CapabilityBindingRef(
                capability_id=ref.capability.capability_id,
                capability_version=ref.capability.version,
                binding_version=ref.binding_version,
            )
        released = native.released
        label = self._source_label(
            p,
            set(released.receipt.evidence_ids) | set(goal.supporting_evidence_ids),
            set(released.receipt.object_ids),
        )
        return PreparationOrigin(
            selection,
            (
                WorkInput(
                    key="goal",
                    kind="goal",
                    reference=goal.goal_id,
                    version=goal.version_id,
                    content_json=goal.model_dump_json(),
                    access=label,
                ),
                WorkInput(
                    key="goal-next-context:" + basis.next_run_id,
                    kind="goal_next",
                    reference=basis.next_run_id,
                    version=basis.proposal_digest,
                    content_json=action.model_dump_json(),
                    access=label,
                ),
                *self.intervention_original_inputs(p, next_state),
            ),
            deadline=state.allowance.deadline,
        )

    def authorize_step_input(
        self, p: PrincipalContext, item: WorkInput, *, current: bool = False
    ) -> bool:
        try:
            row = self.runtime.goal_next._store.get(p, run_id=item.reference)
            if row is None or item.kind != "goal_next" or item.version != row["proposal_digest"]:
                return False
            result = self.runtime.goal_next._store.released(row)
            self.runtime.goal_next.reauthorize(p, result.frozen, current=False)
            self.runtime.answering.reauthorize_saved(p, result.released)
            next_answer = result.released.answer.goal_next
            if next_answer is None or next_answer.recommendation is None:
                return False
            expected = next_answer.recommendation
            if json.loads(item.content_json) != json.loads(expected.model_dump_json()):
                return False
            label = self._source_label(
                p,
                set(result.released.receipt.evidence_ids),
                set(result.released.receipt.object_ids),
            )
            if item.access != label:
                return False
            if current:
                state = self.pursuits.find(
                    p, row["goal_id"], result.frozen.command.expected_goal_version_id
                )
                if state is None or state.step is None or state.step.next_run_id != item.reference:
                    return False
                self.authorize_pursuit(p, state)
                self._next(p, state)
            return True
        except (ValueError, PermissionError, WorkConflict, FyralisError):
            return False

    def _draft_key(self, state: GoalPursuit) -> str:
        if state.next_run_id is None:
            raise WorkConflict("A released Next is required")
        return "draft:" + state.next_run_id

    def _intervention_tools(
        self, p: PrincipalContext, state: GoalPursuit, action: GoalNextRecommendation
    ) -> tuple[ToolDescription, ...]:
        factual = isinstance(action, GoalNextQuestion) and action.purpose == "factual"
        tools = tuple(
            tool for tool in self._operation_tools(p, state) if not factual or tool.effect == "read"
        )
        if self.host.reply_intake is not None:
            tools = self.host.reply_intake.planning_tools(tools)
        return tools

    @staticmethod
    def _missing_result_tools(
        action: GoalNextAction | GoalNextQuestion,
        tools: set[ToolRef],
    ) -> tuple[str, ...]:
        available = {(tool.tool_id, tool.version) for tool in tools}
        return tuple(
            f"{result.tool_id} v{result.version} {result.pointer or '/'}"
            for result in action.required_tool_outputs or ()
            if (result.tool_id, result.version) not in available
        )

    @staticmethod
    def _bind_required_results(
        action: GoalNextAction | GoalNextQuestion,
        recipe: PreparationRecipe,
        offered: tuple[ToolDescription, ...],
    ) -> tuple[GoalResultRequirement, ...]:
        from fyralis.foundation import declared_null_is_value

        tools = {tool.tool: tool for tool in offered}
        result = []
        for output in action.required_tool_outputs or ():
            ref = ToolRef(tool_id=output.tool_id, version=output.version)
            candidates = {step.key for step in recipe.step_bindings if ref in step.tools}
            if len(candidates) > 1:
                check_keys = {check.key for check in recipe.template.checks if check.tool == ref}
                candidates &= {
                    rule.step_key
                    for rule in recipe.template.step_requirements
                    if check_keys.intersection(rule.readiness_checks)
                }
            if len(candidates) != 1 or ref not in tools:
                raise ValueError(
                    f"Bind required {output.tool_id} {output.pointer or '/'} to exactly one "
                    "producer. If the method uses this tool in several steps, "
                    "attach its authoritative readiness check to the intended producer."
                )
            tool = tools[ref]
            result.append(
                GoalResultRequirement(
                    tool=ref,
                    pointer=output.pointer,
                    producer_step=next(iter(candidates)),
                    connection_id=tool.connection_id,
                    resource_ids=tool.resource_ids,
                    query={
                        term.pointer: json.loads(term.value_json) for term in output.query or ()
                    },
                    null_is_value=declared_null_is_value(
                        json.loads(tool.output_schema_json), output.pointer
                    ),
                )
            )
        return tuple(result)

    def _exact_read_recipe(
        self,
        p: PrincipalContext,
        state: GoalPursuit,
        action: GoalNextAction | GoalNextQuestion,
        proposal_digest: str,
        tools: tuple[ToolDescription, ...],
    ) -> PreparationRecipe | None:
        """Compile an issued lookup when it already fixes the complete read."""
        if not action.required_tool_outputs:
            return None
        if isinstance(action, GoalNextAction) and (
            action.execution is not None
            or not re.match(r"^read[ -]only\b", action.constraints.strip(), re.IGNORECASE)
        ):
            return None
        assert state.next_run_id is not None
        offered = {tool.tool: tool for tool in tools if tool.effect == "read"}
        reads: dict[ToolRef, tuple[str, dict[str, JsonValue]]] = {}
        for requested in action.required_tool_outputs:
            ref = ToolRef(tool_id=requested.tool_id, version=requested.version)
            if ref not in offered or len(requested.pointer) > 500:
                return None
            query = {term.pointer: json.loads(term.value_json) for term in requested.query or ()}
            first = reads.setdefault(ref, (requested.pointer, query))
            if canonical_json(first[1]) != canonical_json(query):
                return None  # Separate invocations of one tool need independently bound producers.
        if len(reads) > 12:
            return None

        references = self.host.workflow_resource_references(p, tuple(offered[ref] for ref in reads))
        slots: dict[tuple[str, str], PreparationSlot] = {}
        locked: dict[str, JsonValue] = {}
        checks: list[CompletionCheckTemplate] = []
        steps = []
        arguments: list[SlotArgument] = []
        work_id = "goal-step:" + pursuit_digest([state.pursuit_id, state.next_run_id])
        for index, (ref, (pointer, query)) in enumerate(reads.items(), 1):
            tool = offered[ref]
            schema = json.loads(tool.input_schema_json)
            paths = {
                "/" + name.replace("~", "~0").replace("/", "~1"): name
                for name in schema.get("properties", {})
            }
            if not query.keys() <= paths.keys():
                return None  # Nested fields can be authored as explicit whole argument values.
            requested_args = {paths[path]: value for path, value in query.items()}
            if "work_id" in schema.get("properties", {}):
                if requested_args.get("work_id", work_id) != work_id:
                    return None
                requested_args["work_id"] = work_id
            invocation = ToolInvocation(
                command_id=work_id,
                tool=ref,
                arguments_json=canonical_json(requested_args),
            )
            try:
                fixed = self.host.dispatcher.validate_arguments(p, invocation).model_dump(
                    mode="json"
                )
                targets = self.host.dispatcher.verification_targets(
                    p,
                    invocation,
                    resource_ids=state.grant.resources,
                )
            except ToolRejected:
                return None
            if fixed.keys() != schema.get("properties", {}).keys() or not targets:
                return None
            scoped = []
            for resource in sorted(targets):
                matches = tuple(
                    option
                    for option in references
                    if option.connection_id == tool.connection_id and option.native_id == resource
                )
                if len(matches) != 1:
                    return None
                option = matches[0]
                identity = (option.connection_id, option.native_id)
                slot = slots.get(identity)
                if slot is None:
                    slot = PreparationSlot(
                        key=f"read-scope-{len(slots) + 1}",
                        type="reference",
                        reference_kind=option.reference_kind,
                    )
                    slots[identity] = slot
                    locked[slot.key] = {
                        "native_id": option.native_id,
                        "connection_id": option.connection_id,
                        "reference_kind": option.reference_kind,
                    }
                scoped.append(ResourceSelector(slot=slot.key))
            step = PursuitBoundStep(
                local_step_key=f"read-{index}",
                key=f"read-{index}",
                proposal_receipt_id=self._draft_key(state),
                draft_digest=proposal_digest,
                tools=(ref,),
            )
            steps.append(step)
            proofs: tuple[GoalWorkReadProof, ...] = ()
            if len(reads) == 1:
                goal = self.runtime.goal_gaps.read_goal(p, state.goal_id)
                if goal.version_id != state.goal_version:
                    raise PermissionError("The prepared read requires the current Goal version")
                proofs = tuple(
                    proof
                    for criterion in goal.success_criteria
                    if isinstance(proof := criterion.work_proof, GoalWorkReadProof)
                    and (proof.read_tool_id, proof.read_tool_version) == (ref.tool_id, ref.version)
                    and proof.connection_id == tool.connection_id
                    and targets == {proof.resource_id}
                )
            if len(proofs) == 1:
                checks.extend(
                    CompletionCheckTemplate(
                        key=f"{step.key}-proof-{number}",
                        description="Verify the declared Goal proof field on the exact resource.",
                        tool=ref,
                        pointer=field,
                        expected=LiteralValue(value=value),
                        resources=tuple(scoped),
                    )
                    for number, (field, value) in enumerate(sorted(proofs[0].fields.items()), 1)
                )
            else:
                checks.append(
                    CompletionCheckTemplate(
                        key=step.key,
                        description="Read the exact requested original or current result.",
                        tool=ref,
                        pointer=pointer,
                        expected=None,
                        resources=tuple(scoped),
                    )
                )
            arguments.extend(
                SlotArgument(
                    target_step=step.key,
                    target_tool=ref,
                    argument_pointer=path,
                    source=LiteralValue(value=fixed[name]),
                )
                for path, name in paths.items()
            )
        if len(slots) > 64 or len(arguments) > 100:
            return None

        return PreparationRecipe(
            PreparationTemplate(
                slots=tuple(slots.values()),
                resources=tuple(ResourceSelector(slot=key) for key in locked),
                checks=tuple(checks),
                slot_arguments=tuple(arguments),
            ),
            step_bindings=tuple(steps),
            locked_values=locked,
        )

    def pursuit_recipe(
        self, p: PrincipalContext, command: PreparationCommand, *, current: bool = True
    ) -> PreparationRecipe | PreparationFeedback | None:
        origin = self.pursuit_origin(p, command, current=current)
        if origin.selection is not None:
            return None  # Existing saved-method preparation.
        if (
            not isinstance(command.context, GoalPreparationContext)
            or command.context.goal_step is None
        ):
            raise PermissionError("Use the exact native Goal intervention context")
        basis = command.context.goal_step
        state = self.pursuits.read(p, basis.pursuit_id)
        payload = self.pursuits.receipt(p, state.pursuit_id, "draft:" + basis.next_run_id, "draft")
        if payload is None:
            raise PermissionError("One-off preparation has no native proposal receipt")
        action: GoalNextRecommendation = TypeAdapter(GoalNextRecommendation).validate_json(
            next(
                item.content_json
                for item in origin.inputs
                if item.key == "goal-next-context:" + basis.next_run_id
            )
        )
        tools = self._intervention_tools(p, state, action)
        read_recipe = payload.get("exact_read")
        if read_recipe is not None:
            exact_action = cast(GoalNextAction | GoalNextQuestion, action)
            template = PreparationTemplate.model_validate_json(
                canonical_json(read_recipe["template"])
            )
            steps = TypeAdapter(tuple[PursuitBoundStep, ...]).validate_json(
                canonical_json(read_recipe["steps"])
            )
            locked = TypeAdapter(dict[str, JsonValue]).validate_json(
                canonical_json(read_recipe["scope"])
            )
            recipe = PreparationRecipe(
                template,
                step_bindings=steps,
                locked_values=locked,
                inputs=origin.inputs,
            )
            if (
                not {ref for step in steps for ref in step.tools}
                <= {tool.tool for tool in tools if tool.effect == "read"}
                or self._bind_required_results(exact_action, recipe, tools)
                != basis.required_results
            ):
                return PreparationFeedback(
                    status="unavailable",
                    message="The original scoped Goal read is unavailable.",
                )
            return recipe
        draft = WorkflowDraft.model_validate_json(canonical_json(payload["draft"]))
        components = self.host.execution.authoring_components(
            p,
            tools=tools,
            refs=tuple(dict.fromkeys(s.component for s in draft.method.steps if s.component)),
            current=current,
        )
        result = compile_workflow(
            draft,
            tools=tools,
            profiles=self._verification_profiles(tools),
            draft_evidence_id="",
            proposal_receipt_id=payload["proposal_receipt_id"],
            components=components,
        )
        if result.compiled is None:
            return PreparationFeedback(
                status="needs_clarification",
                message="; ".join(f.message + " " + f.correction for f in result.feedback)[:4000],
            )
        recipe = result.compiled.recipe
        if any(requirement.producer_step is not None for requirement in basis.required_results):
            try:
                if not isinstance(action, (GoalNextAction, GoalNextQuestion)):
                    raise ValueError("Required tool outputs need an action or question")
                bound = self._bind_required_results(action, recipe, tools)
                if bound != basis.required_results:
                    raise ValueError(
                        "The current producer or tool account differs from the adopted result route."
                    )
            except ValueError as error:
                return PreparationFeedback(status="needs_clarification", message=str(error)[:4000])
        elif missing := {r.tool for r in basis.required_results} - {
            tool for step in recipe.step_bindings for tool in step.tools
        }:
            return PreparationFeedback(
                status="needs_clarification",
                message="Restore the adopted result tools: "
                + ", ".join(sorted(tool.tool_id for tool in missing)),
            )
        return PreparationRecipe(
            recipe.template,
            step_bindings=recipe.step_bindings,
            inputs=(
                *origin.inputs,
                *recipe.inputs,
                *self.host.execution.component_inputs(p, components, current=current),
            ),
        )

    def _current_write_proof_feedback(
        self,
        goal: GoalVersion,
        criterion_keys: tuple[str, ...],
        checks: tuple[CompletionCheck | CompletionCheckTemplate, ...],
        tools: dict[ToolRef, ToolDescription],
        resources: dict[str, frozenset[str]] | None,
    ) -> tuple[str, ...]:
        feedback = []
        for criterion in goal.success_criteria:
            proof = criterion.work_proof
            if (
                not criterion.requires_current_state
                or criterion.key not in criterion_keys
                or not isinstance(proof, GoalWorkProof)
            ):
                continue
            writer = tools.get(
                ToolRef(tool_id=proof.write_tool_id, version=proof.write_tool_version)
            )
            if writer is None or writer.effect != "write":
                continue  # The intervention may be gathering evidence for a later write.
            if self._has_current_write_verifier(proof, writer, checks, tools, resources):
                continue
            feedback.append(
                f"preparation.checks [current_state_verifier_required]: Goal condition "
                f"{criterion.key!r} requires current-state proof. Use an independent readback "
                f"of {writer.tool.tool_id} on {proof.connection_id}/{proof.resource_id} "
                "with authoritative source freshness, or report that the verifier is unavailable."
            )
        return tuple(feedback)

    def _has_current_write_verifier(
        self,
        proof: GoalWorkProof,
        writer: ToolDescription,
        checks: tuple[CompletionCheck | CompletionCheckTemplate, ...],
        tools: dict[ToolRef, ToolDescription],
        resources: dict[str, frozenset[str]] | None,
    ) -> bool:
        return (
            writer.connection_id == proof.connection_id
            and proof.resource_id in writer.resource_ids
            and any(
                check.exact_write is not None
                and check.exact_write.write_tool == writer.tool
                and (reader := tools.get(check.tool)) is not None
                and reader.connection_id == proof.connection_id
                and proof.resource_id in reader.resource_ids
                and (
                    resources is None or resources.get(check.key) == frozenset({proof.resource_id})
                )
                and any(
                    binding.ref == reader.tool
                    and binding.effect == "read"
                    and binding.authoritative_output_currentness
                    for binding in self.host.bindings
                )
                for check in checks
            )
        )

    def _validate_prepared_goal_write(
        self,
        p: PrincipalContext,
        request: WorkRequest,
        tools: dict[ToolRef, ToolDescription],
    ) -> PreparationFeedback | None:
        step = request.goal_step
        if any(check.equals_json is None for check in request.checks) and any(
            tool.effect != "read" for tool in tools.values()
        ):
            return PreparationFeedback(
                status="denied",
                message="This exact Goal observation is limited to reads.",
            )
        if step is None or not step.criterion_keys:
            return None
        goal = self.runtime.goal_gaps.read_goal(p, step.goal_id)
        if goal.version_id != step.goal_version:
            raise PermissionError("The prepared intervention must use the current Goal version.")
        feedback = self._current_write_proof_feedback(
            goal,
            step.criterion_keys,
            request.checks,
            tools,
            {check.key: check.resource_ids for check in request.checks},
        )
        if feedback:
            return PreparationFeedback(status="unavailable", message=" ".join(feedback)[:4000])
        return None

    def _validate_fresh_goal_write(
        self,
        p: PrincipalContext,
        frame: WorkFrame,
        invocation: ToolInvocation,
    ) -> None:
        step = frame.request.goal_step
        if any(check.equals_json is None for check in frame.request.checks):
            raise ToolRejected("goal_read_only", "This exact Goal observation cannot write.")
        if step is None:
            return
        goal = self.runtime.goal_gaps.read_goal(p, step.goal_id)
        if goal.version_id != step.goal_version:
            raise PermissionError("The prepared intervention must use the current Goal version.")
        arguments = json.loads(invocation.arguments_json)
        criteria = tuple(
            criterion.key
            for criterion in goal.success_criteria
            if criterion.requires_current_state
            and isinstance(proof := criterion.work_proof, GoalWorkProof)
            and invocation.tool
            == ToolRef(tool_id=proof.write_tool_id, version=proof.write_tool_version)
            and (
                criterion.key in step.criterion_keys
                or (
                    not proof.learned_arguments
                    and proof.resource_id in (frame.request.resource_ids or ())
                    and canonical_json(arguments) == canonical_json(proof.arguments)
                )
            )
        )
        if not criteria:
            return
        tools = {
            item.tool: item
            for item in self.host.dispatcher.discover(
                p,
                refs=frozenset({invocation.tool, *(check.tool for check in frame.request.checks)}),
            )
        }
        if invocation.tool not in tools:
            raise ToolRejected("tool_unavailable", "Restore authorization for the exact write.")
        feedback = self._current_write_proof_feedback(
            goal,
            criteria,
            frame.request.checks,
            tools,
            {check.key: check.resource_ids for check in frame.request.checks},
        )
        if feedback:
            raise ToolRejected("current_state_verifier_required", " ".join(feedback)[:2000])

    def _prepare_draft(
        self,
        p: PrincipalContext,
        state: GoalPursuit,
        token: str,
        action: GoalNextAction | GoalNextQuestion,
        proposal_digest: str,
        criterion_keys: tuple[str, ...] = (),
    ) -> dict[str, JsonValue]:
        draft_key = self._draft_key(state)
        key = draft_key + (":r" + str(state.proposal_revision) if state.proposal_revision else "")
        saved = self.pursuits.receipt(p, state.pursuit_id, draft_key, "draft")
        if saved is not None:
            return TypeAdapter(dict[str, JsonValue]).validate_json(canonical_json(saved["values"]))
        goal = self.authorize_pursuit(p, state)
        assert state.next_run_id is not None
        try:
            originals = self.step_originals(p, state.next_run_id)
            self.intervention_original_inputs(p, state, originals)
        except WorkConflict as error:
            raise PursuitCorrection("next", str(error), automatic=False) from error
        tools = self._intervention_tools(p, state, action)
        read_recipe = self._exact_read_recipe(p, state, action, proposal_digest, tools)
        if read_recipe is not None:
            payload = {
                "exact_read": {
                    "template": read_recipe.template.model_dump(mode="json"),
                    "steps": [step.model_dump(mode="json") for step in read_recipe.step_bindings],
                    "scope": read_recipe.locked_values,
                },
                "values": {},
                "required_results": [
                    item.model_dump(mode="json")
                    for item in self._bind_required_results(action, read_recipe, tools)
                ],
            }
            self.pursuits.change(
                p, state.pursuit_id, token, draft_key, "draft", {}, payload=payload
            )
            return {}
        if self.proposer is None:
            raise PursuitCorrection(
                "next", "Select an exact scoped read with its arguments and outputs."
            )
        profiles = self._verification_profiles(tools)
        if not profiles:
            raise PursuitCorrection(
                "next",
                "Choose a fully scoped read with its exact arguments and required outputs. "
                "A change still requires a trusted verifier in scope.",
            )
        components = self.host.execution.authoring_components(p, tools=tools)
        current_draft = None
        compiler_feedback: tuple[str, ...] = (
            (state.correction_feedback,) if state.correction_feedback else ()
        )
        if state.proposal_revision:
            previous_key = draft_key + (
                ":r" + str(state.proposal_revision - 1) if state.proposal_revision > 1 else ""
            )
            previous = self.pursuits.receipt(p, state.pursuit_id, previous_key, "proposal_result")
            if previous is not None and previous.get("draft") is not None:
                data = dict(previous["draft"])
                # Reissue only the native self-reference, not arbitrary source aliases.
                data["context"] = dict(data["context"])
                data["context"]["sources"] = [
                    {**source, "reference": key} if source["reference"] == previous_key else source
                    for source in data["context"]["sources"]
                ]
                data.update(draft_id=key, provider_object_id=str(goal.owner_object_id), digest="")
                current_draft = WorkflowDraft.model_validate_json(canonical_json(data))
            validation = self.pursuits.receipt(
                p, state.pursuit_id, previous_key, "proposal_feedback"
            )
            if validation is not None:
                full_feedback = TypeAdapter(tuple[str, ...]).validate_python(validation["feedback"])
                compiler_feedback = tuple(
                    dict.fromkeys(
                        message[offset : offset + 16000]
                        for message in (
                            *(
                                compiler_feedback
                                if state.correction_feedback
                                and state.correction_feedback.startswith("Clarification: ")
                                else ()
                            ),
                            *full_feedback,
                        )
                        for offset in range(0, len(message), 16000)
                    )
                )
                if len(compiler_feedback) > 24:
                    raise WorkConflict(
                        "The complete compiler feedback exceeds this authoring request; "
                        "narrow the intervention before another proposal contact"
                    )
        request = WorkflowAuthoringRequest(
            examples=tuple(
                WorkflowTeachingExample(
                    reference=str(e.evidence_id),
                    revision=str(e.candidate.revision_key),
                    description="Authorized original for this exact intervention",
                    content=e.candidate.content,
                )
                for e in originals
            ),
            draft_id=key,
            provider_object_id=str(goal.owner_object_id),
            instruction=self._step_statement(action),
            employee_message=state.instruction,
            current_draft=current_draft,
            goal_context=goal,
            next_context=action,
            pursuit_allowance=None,
            tools=tools,
            components=components,
            approval_bindings=(
                self._approval_routes(
                    p, state, {t.tool.tool_id for t in tools if t.effect == "write"}
                )
                if isinstance(action, GoalNextAction)
                else {}
            ),
            verification_profiles_json=canonical_json(
                [profile.model_dump(mode="json") for profile in profiles]
            ),
            resource_references=self.host.workflow_resource_references(p, tools),
            compiler_feedback=compiler_feedback,
        )
        result = self.pursuits.receipt(p, state.pursuit_id, key, "proposal_result")
        if result is not None:
            from fyralis.providers import WorkflowAuthoringProposal

            proposal = WorkflowAuthoringProposal.model_validate_json(canonical_json(result))
        else:
            if self.pursuits.receipt(p, state.pursuit_id, key, "proposal_intent") is not None:
                raise WorkConflict(
                    "Proposal contact has no settled result; recover it before continuing"
                )
            self.pursuits.change(
                p,
                state.pursuit_id,
                token,
                key,
                "proposal_intent",
                {},
                payload=request.model_dump(mode="json"),
            )
            try:
                proposal = model_call(
                    lambda: self.proposer.propose(
                        WorkflowAuthoringRequest.model_validate(
                            {
                                name: getattr(request, name)
                                for name in WorkflowAuthoringRequest.model_fields
                            }
                            | {"pursuit_allowance": allowance_view()}
                        )
                    )
                )
            except Exception as error:
                current = self.pursuits.read(p, state.pursuit_id)
                if (
                    current.allowance.unsettled
                    or current.allowance.model_calls == state.allowance.model_calls
                ):
                    raise  # Preserve an unsettled contact or an unchanged spending boundary.
                self.pursuits.change(
                    p,
                    state.pursuit_id,
                    token,
                    key,
                    "proposal_rejected",
                    {},
                    payload={"feedback": str(error)[:4000], "known_usage": True},
                )
                raise PursuitCorrection(
                    "proposal", "Settled proposal was rejected: " + str(error)[:3000]
                ) from error
            self.pursuits.change(
                p,
                state.pursuit_id,
                token,
                key,
                "proposal_result",
                {},
                payload=proposal.model_dump(mode="json"),
            )
        if proposal.kind == "unsupported":
            # Feasibility can change the chosen commitment, not just its method.
            # The existing Next correction is bounded and preserves this receipt.
            raise PursuitCorrection("next", proposal.explanation)
        if proposal.kind != "draft" or proposal.draft is None:
            raise PursuitCorrection(
                "proposal", proposal.question or proposal.explanation, automatic=False
            )
        try:
            draft = WorkflowDraft.model_validate_json(proposal.draft.model_dump_json())
        except ValueError as error:
            raise PursuitCorrection(
                "proposal", "Correct the typed workflow: " + str(error)[:3000]
            ) from error
        feedback = []
        if draft.draft_id != key or draft.provider_object_id != request.provider_object_id:
            feedback.append("One-off draft identity differs from native request")
        if draft.outcome.description != request.instruction:
            feedback.append(
                "One-off proposal changed the intervention outcome; "
                "copy the exact requested instruction"
            )
        allowed_sources = {
            key,
            *(str(e.evidence_id) for e in originals),
            *map(str, goal.supporting_evidence_ids),
            *map(str, goal.operation_evidence_ids),
            *(source for component in components for source in component.source_refs),
        }
        unissued = sorted({s.reference for s in draft.context.sources} - allowed_sources)
        if unissued:
            feedback.append(
                "One-off proposal references an unissued source: "
                + canonical_json(unissued)
                + ". Allowed source references: "
                + canonical_json(sorted(allowed_sources))
                + ". Cite the current request's draft_id for its instruction."
            )
        compiled = compile_workflow(
            draft,
            tools=request.tools,
            profiles=profiles,
            draft_evidence_id="",
            proposal_receipt_id=key,
            components=components,
        )
        feedback.extend(
            f.path + " [" + f.code + "]: " + f.message + " " + f.correction
            for f in compiled.feedback
        )
        if compiled.compiled is not None:
            recipe = compiled.compiled.recipe
            planned_tools = {tool for step in recipe.step_bindings for tool in step.tools}
            missing = self._missing_result_tools(action, planned_tools)
            if missing:
                feedback.append(
                    "method.steps [missing_required_output_tool]: Add an executable step or "
                    "issued component for each required Next output: " + ", ".join(missing) + "."
                )
            else:
                try:
                    self._bind_required_results(action, recipe, tools)
                except ValueError as error:
                    feedback.append("method.steps [ambiguous_required_output]: " + str(error))
            declared = {slot.key for slot in recipe.template.slots}
            unknown = set(proposal.values) - declared
            if unknown:
                feedback.append(
                    "values [unknown_input]: Remove undeclared input names "
                    + canonical_json(sorted(unknown))
                    + ". Supply values only for the compiled workflow's named inputs "
                    + canonical_json(sorted(declared))
                    + "."
                )
        if not feedback and compiled.compiled is not None:
            statement = self._step_statement(action)
            preview = PreparationCommand(
                command_id="goal-step:" + pursuit_digest([state.pursuit_id, state.next_run_id]),
                instruction=statement,
                outcome=statement,
                context=GoalPreparationContext(
                    goal_id=state.goal_id,
                    goal_version=state.goal_version,
                    next_run_id=state.next_run_id,
                    proposal_digest=proposal_digest,
                ),
                values=proposal.values,
            )
            resources, mismatches = self.host.preparation.builder.preview_verifier_resources(
                p, preview, compiled.compiled.recipe, tools
            )
            for mismatch in mismatches:
                feedback.append(
                    f"preparation.checks.{mismatch.key}.resources [verifier_resource_mismatch]: "
                    f"{mismatch.tool.tool_id} does not cover "
                    f"{canonical_json(sorted(mismatch.requested))}. "
                    f"Current resources for this verifier: {canonical_json(sorted(mismatch.granted))}. "
                    "Use a native reference slot for the intended resource, and include it in "
                    "the Work scope. Reuse the action's target when verifying that same result. "
                    "If the intended resource is unavailable, report the missing prerequisite."
                )
            feedback.extend(
                self._current_write_proof_feedback(
                    goal,
                    criterion_keys,
                    recipe.template.checks,
                    {tool.tool: tool for tool in tools if tool.tool in planned_tools},
                    resources,
                )
            )
        if feedback:
            # The frame carries a short summary; the next typed request gets every finding.
            self.pursuits.change(
                p,
                state.pursuit_id,
                token,
                key,
                "proposal_feedback",
                {},
                payload={"feedback": feedback},
            )
            raise PursuitCorrection("proposal", "; ".join(feedback))
        assert compiled.compiled is not None
        payload = {
            "draft": draft.model_dump(mode="json"),
            "proposal_receipt_id": key,
            "values": proposal.values,
            "required_results": [
                item.model_dump(mode="json")
                for item in self._bind_required_results(action, compiled.compiled.recipe, tools)
            ],
        }
        self.pursuits.change(p, state.pursuit_id, token, draft_key, "draft", {}, payload=payload)
        return proposal.values

    def _handoff(self, p: PrincipalContext, state: GoalPursuit, token: str) -> GoalPursuit:
        if state.next_run_id is None or state.assessment_id is None:
            raise WorkConflict("Handoff requires a current Gap and Next")
        key = state.pursuit_id + ":handoff:" + str(state.cycle)
        intent = self.pursuits.receipt(p, state.pursuit_id, key, "handoff")
        required_results: tuple[GoalResultRequirement, ...] = ()
        if intent is not None and "command" not in intent:
            from fyralis.answering import GoalNextAcceptance

            # A committed destination is a wait, even if the response was lost.
            # Re-reading its historical proposal grants no new action authority.
            self._next(p, state, current=False)
            accepted = GoalNextAcceptance.model_validate(intent["acceptance"])
            if (
                accepted.status not in {"owner_choice", "goal", "reused_goal"}
                or accepted.destination_id != state.destination_id
                or accepted.expectation_id != state.expectation_id
            ):
                raise PermissionError("Native destination wait differs from its adoption")
            return self.pursuits.change(
                p,
                state.pursuit_id,
                token,
                key + ":wait:" + str(state.version),
                "handoff_wait_restored",
                {"status": "waiting", "wait_reason": accepted.status},
            )
        visible, action = self._next(p, state)
        assert visible.proposal_digest is not None
        next_run_id = state.next_run_id
        assessment_id = state.assessment_id
        proposal_digest = visible.proposal_digest
        if intent is None:
            values = {}
            criterion_keys: tuple[str, ...] = ()
            if isinstance(action, GoalNextGoal):
                managed = None
                if action.existing_goal_id:
                    child = self.runtime.goal_gaps.read_goal(p, action.existing_goal_id)
                    managed = self.pursuits.find(p, child.goal_id, child.version_id)
                if managed is None or managed.status not in {"active", "waiting"}:
                    raise PursuitCorrection(
                        "next",
                        "This pursuit cannot execute an unmanaged child Goal. "
                        "Use a factual Question to gather information, an Action, "
                        "or an independently admitted Goal. Do not relabel discovery as a Goal.",
                    )
                with self.host.connect() as connection:
                    if self._dependency_cycle(connection, p, state.goal_id, managed.pursuit_id):
                        raise PursuitCorrection(
                            "next", "Child Goal dependency would create a cycle."
                        )
            if isinstance(action, GoalNextGoal) and action.expectation is None:
                raise PursuitCorrection(
                    "next", "Child Goal adoption requires an observable parent expectation"
                )
            try:
                validate_goal_next_execution_choice(action, self._current_next_context(p, state))
            except GoalNextAdmissionError as error:
                raise PursuitCorrection("next", error.correction) from error
            if isinstance(action, GoalNextAction) and action.target_condition_ids:
                goal = self.runtime.goal_gaps.read_goal(p, state.goal_id)
                exact = {
                    c.key
                    for c in goal.success_criteria
                    if isinstance(c.work_proof, GoalWorkProof)
                    and (c.work_proof.learned_arguments or c.requires_current_state)
                }
                if exact:
                    start = self.runtime.goal_gaps._store.get_assessment(p, assessment_id)
                    details = start.released.answer.goal_gap if start is not None else None
                    if details is None:
                        raise WorkConflict("The adopted criterion assessment is unavailable")
                    criterion_keys = tuple(
                        c.completion_key
                        for index, c in enumerate(details.conditions, 1)
                        if c.completion_key in exact
                        and f"{assessment_id}:condition:{index}" in action.target_condition_ids
                    )
            if self._executable_next(action):
                if isinstance(action, GoalNextAction) and action.expectation is None:
                    raise PursuitCorrection(
                        "next", "Pursuit actions need an observable expectation; resolve Next again"
                    )
                selection = self._action_selection(action)
                if (
                    isinstance(action, GoalNextAction)
                    and action.execution
                    and action.required_tool_outputs
                ):
                    binding = self.host.execution.read(
                        p, action.execution.capability, action.execution.binding_version
                    )
                    if binding.preparation is None:
                        raise PursuitCorrection(
                            "next", "The selected method has no current runnable preparation."
                        )
                    try:
                        required_results = self._bind_required_results(
                            action,
                            PreparationRecipe(
                                binding.preparation,
                                step_bindings=self.host.execution.bound_steps(p, binding),
                            ),
                            self._intervention_tools(p, state, action),
                        )
                    except ValueError as error:
                        raise PursuitCorrection(
                            "next",
                            "This saved method cannot deliver required Next outputs: " + str(error),
                        ) from error
                if selection is None:
                    values = self._prepare_draft(
                        p, state, token, action, proposal_digest, criterion_keys
                    )
                    draft = self.pursuits.receipt(
                        p, state.pursuit_id, self._draft_key(state), "draft"
                    )
                    assert draft is not None
                    if "required_results" in draft:
                        required_results = TypeAdapter(
                            tuple[GoalResultRequirement, ...]
                        ).validate_json(canonical_json(draft["required_results"]))
                    else:
                        required_results = tuple(
                            GoalResultRequirement(
                                tool=ToolRef(tool_id=output.tool_id, version=output.version),
                                pointer=output.pointer,
                            )
                            for output in action.required_tool_outputs or ()
                        )
                    row = self.runtime.goal_next._store.get(p, run_id=state.next_run_id)
                    if row is None:
                        raise WorkConflict("Native Next receipt is unavailable")
                    released = self.runtime.goal_next._store.released(row)
                    self.runtime.goal_next.reauthorize(p, released.frozen, current=True)
                    self.runtime.answering.reauthorize(p, released.released)
            accept_request = GoalNextAcceptRequest(
                command_id=key,
                expected_goal_version_id=state.goal_version,
                expected_gap_assessment_id=state.assessment_id,
                proposal_digest=visible.proposal_digest,
            )

            def prepare_handoff(
                connection: Connection[Any], current: GoalPursuit
            ) -> tuple[dict[str, Any], dict[str, Any]]:
                if isinstance(action, GoalNextGoal):
                    connection.execute(
                        "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                        (f"goal-dependency:{p.tenant_id}:{p.principal_id}",),
                    )
                    child = self.runtime.goal_gaps.read_goal(p, str(action.existing_goal_id))
                    row = connection.execute(
                        "SELECT record FROM tool_execution.goal_pursuits WHERE tenant_id=%s "
                        "AND principal_id=%s AND goal_id=%s AND goal_version=%s "
                        "ORDER BY admission_number DESC LIMIT 1",
                        (str(p.tenant_id), str(p.principal_id), child.goal_id, child.version_id),
                    ).fetchone()
                    managed = (
                        GoalPursuit.model_validate_json(canonical_json(row[0])) if row else None
                    )
                    if managed is None or managed.status not in {"active", "waiting"}:
                        raise PursuitCorrection(
                            "next", "Child Goal execution is no longer available."
                        )
                    self.authorize_pursuit(p, managed)
                    if self._dependency_cycle(connection, p, state.goal_id, managed.pursuit_id):
                        raise PursuitCorrection(
                            "next", "Child Goal dependency would create a cycle."
                        )
                accepted = self.runtime.goal_next.accept(
                    p, state.goal_id, next_run_id, accept_request, _connection=connection
                ).acceptance
                if accepted is None:
                    raise WorkConflict("Next adoption has no native receipt")
                if accepted.status == "rejected" or accepted.rejection_code is not None:
                    raise PursuitCorrection(
                        "next", accepted.rejection_code or "Native Next adoption rejected"
                    )
                changes: dict[str, Any] = {
                    "expectation_id": accepted.expectation_id,
                    "destination_id": accepted.destination_id,
                }
                payload = {"acceptance": accepted.model_dump(mode="json")}
                if self._executable_next(action):
                    basis = GoalStepBasis(
                        pursuit_id=state.pursuit_id,
                        goal_id=state.goal_id,
                        goal_version=state.goal_version,
                        assessment_id=assessment_id,
                        next_run_id=next_run_id,
                        proposal_digest=proposal_digest,
                        expectation_id=accepted.expectation_id,
                        approval_bindings=state.grant.approval_bindings,
                        criterion_keys=criterion_keys,
                        required_results=required_results,
                    )
                    xid = connection.execute("SELECT txid_current()").fetchone()
                    if xid is None:
                        raise WorkConflict("Adoption transaction identity is unavailable")
                    basis = basis.model_copy(update={"adoption_xid": xid[0]})
                    work_id = "goal-step:" + pursuit_digest([state.pursuit_id, next_run_id])
                    command = PreparationCommand(
                        command_id=work_id,
                        instruction=self._step_statement(action),
                        outcome=self._step_statement(action),
                        context=GoalPreparationContext(
                            goal_id=state.goal_id,
                            goal_version=state.goal_version,
                            next_run_id=next_run_id,
                            proposal_digest=proposal_digest,
                            goal_step=basis,
                        ),
                        selection=self._action_selection(action),
                        values=values,
                    )
                    payload["command"] = command.model_dump(mode="json")
                    changes.update(step=basis, work_id=work_id)
                else:
                    changes.update(status="waiting", wait_reason=accepted.status)
                return changes, payload

            def adopt(
                connection: Connection[Any], current: GoalPursuit
            ) -> tuple[dict[str, Any], dict[str, Any]]:
                with self.runtime.database_scope.borrow_publication(connection):
                    return prepare_handoff(connection, current)

            state = self.pursuits.transition(p, state.pursuit_id, token, key, "handoff", adopt)
            intent = self.pursuits.receipt(p, state.pursuit_id, key, "handoff")
        if intent is None:
            raise WorkConflict("Native launch intent is unavailable")
        if "command" not in intent:
            return state
        command = PreparationCommand.model_validate_json(canonical_json(intent["command"]))
        if state.preparation_correction_id is not None:
            correction = self.pursuits.receipt(
                p, state.pursuit_id, state.preparation_correction_id, "preparation_correction"
            )
            if correction is None:
                raise WorkConflict("Native correction receipt is unavailable")
            command = PreparationCommand.model_validate_json(canonical_json(correction["command"]))
        from fyralis.execution import BindingProposal, BindingRequest, bind_values

        # Initial receipt identities stay compatible; explicit revisions never overwrite them.
        binding_key = key + (
            ":binding:r" + str(state.binding_revision) if state.binding_revision else ""
        )

        def rejected(error: Exception) -> NoReturn:
            message = str(error)[:3000]
            if self.pursuits.receipt(p, state.pursuit_id, binding_key, "binding_rejected") is None:
                self.pursuits.change(
                    p,
                    state.pursuit_id,
                    token,
                    binding_key,
                    "binding_rejected",
                    {},
                    payload={"feedback": message, "known_usage": True},
                )
            raise PursuitCorrection(
                "binding", "Settled input binding was rejected: " + message
            ) from error

        saved_binding = (
            None
            if state.preparation_correction_id
            else self.pursuits.receipt(p, state.pursuit_id, binding_key, "binding_result")
        )
        if saved_binding is not None:
            binding_intent = self.pursuits.receipt(
                p, state.pursuit_id, binding_key, "binding_intent"
            )
            request = BindingRequest.model_validate_json(canonical_json(binding_intent))
            try:
                proposal = BindingProposal.model_validate_json(canonical_json(saved_binding))
            except ValueError as error:
                rejected(error)
            if proposal.status != "ready":
                raise PursuitCorrection(
                    "binding", proposal.question or proposal.explanation, automatic=False
                )
            try:
                command = bind_values(command, request.inputs, proposal)
            except ValueError as error:
                rejected(error)
        prepared = self.host.work.prepare_command(p, command)
        if "saved_work_id" in intent:
            if isinstance(prepared, PreparationFeedback):
                raise WorkConflict(prepared.message)
            self._reuse_work_plan(p, prepared, intent)
        if (
            isinstance(prepared, PreparationFeedback)
            and prepared.status == "needs_clarification"
            and prepared.inputs is not None
            and state.preparation_correction_id is None
        ):
            binder = getattr(self.proposer, "bind", None)
            binding_payload = saved_binding
            if binding_payload is None and callable(binder):
                rejection = self.pursuits.receipt(
                    p, state.pursuit_id, binding_key, "binding_rejected"
                )
                if rejection is not None:
                    raise PursuitCorrection("binding", rejection["feedback"])
                if (
                    self.pursuits.receipt(p, state.pursuit_id, binding_key, "binding_intent")
                    is not None
                ):
                    # A missing result alone does not prove a known failed contact.
                    raise WorkConflict(
                        "Input binding has an unsettled contact; recover its saved result"
                    )
                feedback = prepared
                if state.binding_revision and state.correction_feedback:
                    feedback = PreparationFeedback.model_validate(
                        {
                            **prepared.model_dump(),
                            "message": (state.correction_feedback + "\n" + prepared.message)[:4000],
                        }
                    )
                request = BindingRequest(
                    command=command,
                    inputs=prepared.inputs,
                    feedback=feedback,
                    clarification=state.instruction,
                )
                self.pursuits.change(
                    p,
                    state.pursuit_id,
                    token,
                    binding_key,
                    "binding_intent",
                    {},
                    payload=request.model_dump(mode="json"),
                )
                before_calls = self.pursuits.read(p, state.pursuit_id).allowance.model_calls
                try:
                    proposal = model_call(
                        lambda: binder(
                            BindingRequest.model_validate(
                                {
                                    name: getattr(request, name)
                                    for name in BindingRequest.model_fields
                                }
                                | {"pursuit_allowance": allowance_view()}
                            )
                        )
                    )
                    binding_payload = proposal.model_dump(mode="json")
                except Exception as error:
                    current = self.pursuits.read(p, state.pursuit_id)
                    if (
                        isinstance(error, PermissionError)
                        or current.allowance.unsettled
                        or current.allowance.model_calls == before_calls
                    ):
                        raise  # Unknown usage and dispatch denials never create retry authority.
                    rejected(error)
                self.pursuits.change(
                    p,
                    state.pursuit_id,
                    token,
                    binding_key,
                    "binding_result",
                    {},
                    payload=binding_payload,
                )
            if binding_payload is not None:
                try:
                    proposal = BindingProposal.model_validate_json(canonical_json(binding_payload))
                except ValueError as error:
                    rejected(error)
                if proposal.status != "ready":
                    raise PursuitCorrection(
                        "binding", proposal.question or proposal.explanation, automatic=False
                    )
                try:
                    command = bind_values(command, prepared.inputs, proposal)
                except ValueError as error:
                    rejected(error)
                prepared = self.host.work.prepare_command(p, command)
                if (
                    isinstance(prepared, PreparationFeedback)
                    and prepared.status == "needs_clarification"
                ):
                    rejected(WorkConflict(prepared.message))
        if isinstance(prepared, PreparationFeedback):
            raise WorkConflict(prepared.message)
        return self.pursuits.change(
            p,
            state.pursuit_id,
            token,
            key + ":launched",
            "launched",
            {
                "phase": "execute",
                "work_id": prepared.request.command_id,
                "correction_feedback": None,
            },
        )

    def _reuse_work_plan(
        self, p: PrincipalContext, prepared: WorkFrame, intent: dict[str, Any]
    ) -> None:
        saved = self.host.work.read_saved(p, intent["saved_work_id"])
        request = prepared.request
        if saved.version != intent["saved_work_version"] or request != saved.request.model_copy(
            update={
                "command_id": request.command_id,
                "admission_id": request.admission_id,
                "instruction_digest": request.instruction_digest,
                "goal_step": request.goal_step,
                "deadline": request.deadline,
                "max_tool_calls": request.max_tool_calls,
                "max_model_calls": request.max_model_calls,
                "decision_requirements": tuple(
                    rule.model_copy(update={"expires_at": request.deadline})
                    for rule in saved.request.decision_requirements
                ),
            }
        ):
            raise WorkConflict("The current admission changed the saved plan's execution contract")
        if prepared.plan_history == saved.plan_history:
            return
        if (
            prepared.status != "queued"
            or prepared.plan_history
            or prepared.model_calls
            or prepared.invocations
        ):
            raise WorkConflict("Only unstarted Work can receive a saved plan")
        self.host.work.store.command(
            p,
            request.command_id,
            request.command_id + ":reuse-plan",
            prepared.version,
            {"kind": "reused_plan", "work_id": saved.request.command_id, "version": saved.version},
            lambda frame: frame.model_copy(update={"plan_history": saved.plan_history}),
        )

    @staticmethod
    def _executable_next(
        action: GoalNextRecommendation,
    ) -> TypeGuard[GoalNextAction | GoalNextQuestion]:
        return isinstance(action, GoalNextAction) or (
            isinstance(action, GoalNextQuestion) and action.purpose == "factual"
        )

    @staticmethod
    def _step_statement(action: GoalNextAction | GoalNextQuestion) -> str:
        return action.statement if isinstance(action, GoalNextAction) else action.question

    @staticmethod
    def _action_selection(action: GoalNextAction | GoalNextQuestion) -> CapabilityBindingRef | None:
        from fyralis.execution import CapabilityBindingRef

        ref = getattr(action, "execution", None)
        return (
            None
            if ref is None
            else CapabilityBindingRef(
                capability_id=ref.capability.capability_id,
                capability_version=ref.capability.version,
                binding_version=ref.binding_version,
            )
        )

    def advance_pursuit(self, p: PrincipalContext, pursuit_id: str) -> GoalPursuit:
        """Advance one bounded phase. A wait, pause or unchanged input spends nothing."""
        state = self.pursuits.read(p, pursuit_id)
        if state.status != "active":
            return state
        with self.pursuits.claim(p, pursuit_id) as token:
            state = self.pursuits.read(p, pursuit_id)
            if state.status != "active":
                return state
            key = (
                state.pursuit_id
                + ":"
                + str(state.cycle)
                + ":"
                + state.phase
                + ":"
                + str(state.attempt)
            )
            try:
                self.authorize_pursuit(p, state)
                if state.allowance.unsettled:
                    raise PursuitDispatchDenied(
                        "Usage for an earlier model request is unsettled", reason="unsettled"
                    )
                if state.allowance.deadline <= self.host.clock.now():
                    raise PursuitDispatchDenied("Pursuit allowance expired", reason="deadline")
                with self.dispatch_scope(p, pursuit_id):
                    if state.phase in {"assess", "reassess"}:
                        return self._assess_pursuit(p, state, token, key)
                    if state.phase == "select":
                        assert state.assessment_id is not None
                        result = self.runtime.goal_next.resolve(
                            p,
                            state.goal_id,
                            GoalNextResolveRequest(
                                command_id=key,
                                expected_goal_version_id=state.goal_version,
                                expected_gap_assessment_id=state.assessment_id,
                                correction_feedback=state.correction_feedback,
                            ),
                        )
                        if result.status != "completed" or result.answer is None:
                            denial = PursuitDispatchDenied.from_error_code(result.failure_code)
                            if denial is not None:
                                raise denial
                            raise WorkConflict("Next did not release: " + str(result.failure_code))
                        next_answer = result.answer.goal_next
                        if next_answer is None or next_answer.status != "ready":
                            assessment = self.runtime.goal_gaps._store.get_assessment(
                                p, state.assessment_id
                            )
                            if assessment is None:
                                raise WorkConflict("The declined Next has no saved assessment")
                            return self.pursuits.change(
                                p,
                                pursuit_id,
                                token,
                                key,
                                "blocked",
                                {
                                    "status": "needs_attention",
                                    "wait_reason": "no_supported_next",
                                    "message": (
                                        result.answer.rendered_text[:800]
                                        if next_answer is not None
                                        and next_answer.status == "insufficient_context"
                                        else "Provide a current result for the unresolved Goal "
                                        "conditions, or connect a tool that can establish it."
                                    ),
                                    "phase": "reassess",
                                    "wake_digest": self._observation_digest(
                                        assessment.captured_generation,
                                        assessment.next_due_at,
                                        assessment.assessed_at,
                                    ),
                                },
                            )
                        return self.pursuits.change(
                            p,
                            pursuit_id,
                            token,
                            key,
                            "selected",
                            {
                                "phase": "handoff",
                                "next_run_id": result.run_id,
                                "proposal_revision": 0,
                                "failure": None,
                                "correction_feedback": None,
                            },
                        )
                    if state.phase == "handoff":
                        return self._handoff(p, state, token)
                    if state.phase == "execute":
                        assert state.work_id is not None
                        try:
                            frame = self.host.work.tick(p, state.work_id)
                        except PermissionError:
                            frame = self.host.work.read(p, state.work_id)
                            recovered = self._replan_stale_intervention(p, state, token, key, frame)
                            if recovered is None:
                                raise
                            return recovered
                        if frame.status in {"failed", "cancelled", "needs_attention"}:
                            recovered = self._replan_stale_intervention(p, state, token, key, frame)
                            if recovered is not None:
                                return recovered
                            if (
                                frame.results
                                and frame.results[-1].feedback is not None
                                and (frame.results[-1].feedback.code == "live_basis_scope")
                            ):
                                raise QuestionInputsChanged(frame.results[-1].feedback.message)
                            raise WorkConflict(
                                "Intervention requires attention: "
                                + frame.status
                                + "; "
                                + "; ".join(frame.messages[-2:])
                            )
                        if frame.status == "completed":
                            return self.pursuits.change(
                                p, pursuit_id, token, key, "work_completed", {"phase": "observe"}
                            )
                        if frame.status == "waiting":
                            return self.pursuits.change(
                                p,
                                pursuit_id,
                                token,
                                key + ":" + str(frame.version),
                                "work_wait",
                                {
                                    "status": "waiting",
                                    "wait_reason": "work",
                                    "wake_digest": str(frame.version),
                                },
                            )
                        return self.pursuits.read(p, pursuit_id)
                    if state.phase == "observe":
                        return self._observe_pursuit(p, state, token, key)
                    if state.phase == "verify":
                        from fyralis.app.goal_verification_recovery import advance_verification

                        return advance_verification(self, p, state, token, key)
                    if state.phase == "close":
                        return self._close_pursuit(p, state, token, key)
            except Exception as error:
                # Known actions remain in their existing native journals. Never retry a
                # failed phase behind the operator's back or reopen an allowance.
                current = self.pursuits.read(p, pursuit_id)
                if current.status in {"paused", "cancelled", "achieved"}:
                    return current
                failure = GoalPursuitFailure(
                    kind="authority" if isinstance(error, PermissionError) else "execution"
                )
                native_denial = (
                    error
                    if isinstance(error, PursuitDispatchDenied)
                    else PursuitDispatchDenied.from_error_code(getattr(error, "error_code", None))
                    or PursuitDispatchDenied.from_error_code(current.wait_reason)
                )
                if current.allowance.unsettled and not isinstance(error, PermissionError):
                    native_denial = PursuitDispatchDenied(
                        "Usage for an earlier model request is unsettled", reason="unsettled"
                    )
                from fyralis.answering import QuestionNotAnswered

                if isinstance(error, GoalInputCapacity) or (
                    isinstance(error, QuestionNotAnswered)
                    and error.error_code == "input_incomplete"
                ):
                    failure = GoalPursuitFailure(kind="capacity")
                elif isinstance(error, PursuitCorrection):
                    failure = GoalPursuitFailure(kind=error.kind, recovery="correct")
                    revision = (
                        current.proposal_revision
                        if error.kind == "proposal"
                        else current.binding_revision
                        if error.kind == "binding"
                        else current.next_revision
                        if current.next_revision is not None
                        else current.attempt
                    )
                    if error.automatic and revision == 0 and self._correction_capacity(current):
                        return self._correct(
                            p, current, token, key + ":auto-correct", str(error), kind=error.kind
                        )
                elif (
                    not isinstance(error, PermissionError)
                    and native_denial is not None
                    and native_denial.reason
                    in {"model_limit", "tool_limit", "deadline", "unsettled"}
                ) or (
                    not isinstance(error, PermissionError)
                    and current.allowance.deadline <= self.host.clock.now()
                ):
                    failure = GoalPursuitFailure(kind="capacity")
                elif isinstance(
                    error, (QuestionInputsChanged, QuestionCoverageChanged, GoalNextConflict)
                ):
                    failure = GoalPursuitFailure(kind="stale_step", recovery="replan")
                elif current.phase == "select" and not isinstance(error, PermissionError):
                    from fyralis.semantic_loop import goal_digest

                    run_id = (
                        "goal-next:"
                        + goal_digest([str(p.tenant_id), str(p.principal_id), key])[:32]
                    )
                    saved = self.runtime.goal_next._store.get(p, run_id=run_id)
                    if saved is not None and saved["status"] == "completed":
                        failure = GoalPursuitFailure(kind="execution")
                    elif current.allowance.model_calls > state.allowance.model_calls:
                        failure = GoalPursuitFailure(kind="next", recovery="correct")
                    else:
                        failure = GoalPursuitFailure(kind="stale_step", recovery="replan")
                elif current.phase == "execute" and (
                    "Refresh current work inputs" in str(error)
                    or isinstance(error, GoalNextConflict)
                ):
                    failure = GoalPursuitFailure(kind="stale_step", recovery="replan")
                return self.pursuits.change(
                    p,
                    pursuit_id,
                    token,
                    key + ":failure:" + str(current.version),
                    "attention",
                    {
                        "status": "needs_attention",
                        "wait_reason": native_denial.error_code
                        if native_denial is not None
                        else getattr(error, "error_code", None) or type(error).__name__,
                        "message": str(error)[:4000],
                        "failure": failure,
                    },
                )
        return self.pursuits.read(p, pursuit_id)

    def _assess_pursuit(
        self, p: PrincipalContext, state: GoalPursuit, token: str, key: str
    ) -> GoalPursuit:
        from fyralis.app.work_replies import REPLY_AUTHOR

        latest = []
        replies = []
        for identifier in state.required_source_ids:
            original = self.runtime.evidence.get(p.tenant_id, identifier, p)
            if original is None:
                raise PermissionError("Required business original is inaccessible")
            head = self.runtime.evidence.head(
                p.tenant_id,
                original.candidate.source_instance_id,
                original.candidate.source_item_key,
            )
            current = self.runtime.evidence.get(p.tenant_id, head.evidence_id, p) if head else None
            if current is None:
                raise PermissionError("Current business original is inaccessible")
            latest.append(current.evidence_id)
            if current.candidate.author_locator == REPLY_AUTHOR:
                replies.append(current)
        if tuple(latest) != state.required_source_ids:
            state = self.pursuits.change(
                p,
                state.pursuit_id,
                token,
                key + ":sources",
                "source_revision",
                {"required_source_ids": tuple(latest)},
                payload={
                    "previous": list(map(str, state.required_source_ids)),
                    "current": list(map(str, latest)),
                },
            )
        intake = self.host.reply_intake
        if intake is not None and replies:
            lineage = frozenset(
                run.pursuit_id
                for run in self.pursuits.read_lineage(p, state.pursuit_id)
                if run.admission_number <= state.admission_number
            )
            audits = tuple(
                audit
                for reply in replies
                if (audit := intake.publish_resume_audit(p, reply, lineage)) is not None
            )
            observations = tuple(dict.fromkeys((*state.observation_ids, *audits)))
            if observations != state.observation_ids:
                state = self.pursuits.change(
                    p,
                    state.pursuit_id,
                    token,
                    key + ":resume-audit",
                    "resume_audit",
                    {"observation_ids": observations},
                )
        result = self.runtime.goal_gaps.refresh(
            p, state.goal_id, key, expected_goal_version_id=state.goal_version
        )
        if result.status in {"pending", "running"}:
            # The view has another publisher. Release this claim and retry the exact command
            # on the next worker tick, subject to the unchanged pursuit allowance.
            return self.pursuits.read(p, state.pursuit_id)
        if result.status != "completed":
            denial = PursuitDispatchDenied.from_error_code(result.failure_code)
            if denial is not None:
                raise denial
            raise WorkConflict("Goal assessment did not release: " + str(result.failure_code))
        if result.assessment_id is None:
            raise WorkConflict("Goal assessment has no native receipt")
        assessment = self.runtime.goal_gaps._store.get_assessment(p, result.assessment_id)
        if assessment is None:
            raise WorkConflict("Goal assessment receipt is inaccessible")
        details = assessment.released.answer.goal_gap
        if details is None or details.achievement is None:
            raise WorkConflict("Goal assessment lacks an explicit business achievement conclusion")
        # Settled Outcome publication intentionally invalidates the old Gap. Its
        # exact already-consumed phase is replayed as history, then a fresh Gap is
        # required before another selection/closure. This never makes it current.
        committed = details.achievement.status == "not_achieved" and self._committed_reassessment(
            p, state, key
        )
        self.runtime.goal_gaps.reauthorize_assessment(p, assessment, current=not committed)
        if (
            state.assessment_only or state.verification is not None
        ) and details.achievement.status != "achieved":
            return self.pursuits.change(
                p,
                state.pursuit_id,
                token,
                key,
                "assessed",
                {
                    "assessment_id": result.assessment_id,
                    "phase": "reassess",
                    "status": "waiting",
                    "wait_reason": "observation",
                    "wake_digest": self._observation_digest(
                        assessment.captured_generation,
                        assessment.next_due_at,
                        assessment.assessed_at,
                    ),
                },
            )
        fresh_selection = (
            state.next_revision is not None
            and result.assessment_id != state.assessment_id
            and details.achievement.status != "achieved"
        )
        # Information work contributes originals without a separate causal-credit pass.
        # An Outcome already issued under the older flow still has to replay.
        read_only = (
            details.achievement.status == "not_achieved"
            and state.expectation_id is not None
            and self.pursuits.receipt(p, state.pursuit_id, key, "outcome_intent") is None
            and self._completed_information_work(p, state)
        )
        if (
            details.achievement.status != "achieved"
            and state.expectation_id is not None
            and not read_only
        ):
            # Business truth is decided before causal credit. Keep the intervention
            # attached until its independent Outcome decision has durably completed.
            retained = self.pursuits.receipt(
                p, state.pursuit_id, key + ":assessment", "business_reassessed"
            )
            if retained is None:
                state = self.pursuits.change(
                    p,
                    state.pursuit_id,
                    token,
                    key + ":assessment",
                    "business_reassessed",
                    {"assessment_id": result.assessment_id},
                    payload={"assessment_id": result.assessment_id},
                )
            elif retained != {"assessment_id": result.assessment_id}:
                raise WorkConflict("Business reassessment receipt differs from its native phase")
            if details.achievement.status == "not_achieved":
                return self._evaluate_pursuit_outcome(p, state, token, key)
        changes: dict[str, Any] = {
            "assessment_id": result.assessment_id,
            "phase": business_transition(details.achievement.status),
        }
        if fresh_selection:
            changes["next_revision"] = 0
        if details.achievement.status != "achieved" and (
            state.work_id is not None
            or state.inherited_work_id is not None
            or state.expectation_id is not None
        ):
            changes.update(self._completed_intervention())
            changes["correction_feedback"] = state.correction_feedback
        return self.pursuits.change(
            p,
            state.pursuit_id,
            token,
            key,
            "assessed",
            changes,
        )

    @staticmethod
    def _completed_intervention() -> dict[str, Any]:
        """Release execution lineage only after business reassessment has consumed it."""
        return {
            "work_id": None,
            "inherited_work_id": None,
            "step": None,
            "next_run_id": None,
            "expectation_id": None,
            "destination_id": None,
            "preparation_correction_id": None,
            "binding_revision": 0,
            "proposal_revision": 0,
            "correction_feedback": None,
        }

    def _observe_pursuit(
        self, p: PrincipalContext, state: GoalPursuit, token: str, key: str
    ) -> GoalPursuit:
        from fyralis.app.goal_work import observation_source

        frame = None
        originals: tuple[EvidenceId, ...]
        if state.work_id is not None or state.inherited_work_id is not None:
            frame = self.host.work.read(p, state.work_id or str(state.inherited_work_id))
            if state.inherited_work_id is not None:
                assert state.predecessor_id is not None
                predecessor = self.pursuits.read(p, state.predecessor_id)
                if (
                    predecessor.work_id != state.inherited_work_id
                    or frame.request.goal_step != predecessor.step
                ):
                    raise PermissionError(
                        "Inherited observation differs from the exact predecessor Work"
                    )
            if self._unsettled_effect(p, frame) or (
                state.inherited_work_id is None and frame.request.goal_step != state.step
            ):
                raise WorkConflict("Observation requires the exact settled native intervention")
            self.observe(p, frame)
            gathered: list[EvidenceId] = []
            if frame.status in {"cancelled", "failed"}:
                retirement = GoalWorkRetirement(
                    pursuit_id=state.pursuit_id,
                    goal_id=state.goal_id,
                    work_id=frame.request.command_id,
                    work_version=frame.version,
                    work_status="cancelled" if frame.status == "cancelled" else "failed",
                    confirmed_commands=tuple(
                        r.command_id for r in frame.results if r.status == "completed"
                    ),
                )
                identity = "retired:" + pursuit_digest([state.pursuit_id, frame.version])
                gathered.append(
                    self.runtime.evidence.append(
                        EvidenceCandidate(
                            tenant_id=p.tenant_id,
                            source_instance_id=observation_source(frame.request.command_id),
                            source_item_key=identity,
                            revision_key="r1",
                            kind=EvidenceKind.EVENT,
                            content=retirement.model_dump_json(),
                            source_locator="fyralis-work:" + identity,
                            author_locator="fyralis:native-work-retirement:v1",
                            access=AccessLabel(
                                tenant_id=p.tenant_id,
                                required_compartments=p.compartments
                                | frozenset().union(
                                    *(
                                        label.required_compartments
                                        for label in frame.effective_labels()
                                    )
                                ),
                            ),
                        ),
                        "retirement:" + pursuit_digest([state.pursuit_id, frame.version]),
                    ).evidence.evidence_id
                )
            for result in frame.results:
                if result.status != "completed" or result.command_id in frame.invalidated_commands:
                    continue
                for identity in (
                    result.command_id,
                    "approval:" + result.command_id,
                ):
                    head = self.runtime.evidence.head(
                        p.tenant_id, observation_source(frame.request.command_id), identity
                    )
                    if head is not None:
                        gathered.append(head.evidence_id)
            originals = tuple(dict.fromkeys(gathered))
        else:
            if state.destination_id is None:
                raise WorkConflict("Observation requires an adopted child Goal")
            child = self.runtime.goal_gaps.read_goal(p, state.destination_id)
            if child.status != "closed":
                raise WorkConflict("Child Goal has not reached an observable outcome")
            receipt = NativeGoalPursuitReceipt(
                kind="native_child_goal_outcome",
                pursuit_id=state.pursuit_id,
                goal_id=state.goal_id,
                child_goal=child,
            )
            native = self._publish_native_receipt(
                p, state, receipt, child.goal_id + ":" + str(child.version)
            )
            originals = tuple(
                dict.fromkeys(
                    (native, *child.operation_evidence_ids, *child.supporting_evidence_ids)
                )
            )
        if state.expectation_id is None and frame is None:
            raise WorkConflict("Child Goal adoption requires an observable expectation")
        # Later interventions must not erase earlier execution/approval originals.
        # Goal assessment needs the whole admitted history, not only the latest Work.
        originals = tuple(dict.fromkeys((*state.observation_ids, *originals)))
        reply_ids = (
            tuple(
                i.reference
                for i in frame.inputs
                if i.kind == "evidence" and i.key.startswith("provider-reply:")
            )
            if frame is not None
            else ()
        )
        return self.pursuits.change(
            p,
            state.pursuit_id,
            token,
            key,
            "intervention_observed",
            {
                "phase": "verify" if state.verification and state.inherited_work_id else "reassess",
                "cycle": state.cycle + 1,
                "observation_ids": originals,
                "required_source_ids": tuple(
                    dict.fromkeys((*state.required_source_ids, *reply_ids))
                ),
            },
        )

    def _evaluate_pursuit_outcome(
        self, p: PrincipalContext, state: GoalPursuit, token: str, key: str
    ) -> GoalPursuit:
        from fyralis.answering import GoalOutcomeEvaluateRequest
        from fyralis.app.goal_work_proof import current_assessment_inputs

        assert state.expectation_id is not None
        intent = self.pursuits.receipt(p, state.pursuit_id, key, "outcome_intent")
        if intent is None:
            expectation = self.runtime.goal_outcomes.read(p, state.goal_id, state.expectation_id)
            assessment = self.runtime.goal_gaps._store.get_assessment(
                p, cast(str, state.assessment_id)
            )
            if assessment is None:
                raise WorkConflict("Outcome requires the committed business assessment")
            request = assessment.released.receipt.request
            originals, _ = current_assessment_inputs(
                self,
                p,
                state,
                tuple(
                    dict.fromkeys(
                        (
                            *state.required_source_ids,
                            *self._observation_context_ids(p, state),
                            *request.required_evidence_ids,
                        )
                    )
                ),
            )
            command = GoalOutcomeEvaluateRequest(
                command_id=key,
                expected_assessment_id=expectation.latest_assessment_id,
                source_evidence_ids=tuple(item.evidence_id for item in originals),
            )
            self.pursuits.change(
                p,
                state.pursuit_id,
                token,
                key,
                "outcome_intent",
                {},
                payload=command.model_dump(mode="json"),
            )
        else:
            command = GoalOutcomeEvaluateRequest.model_validate_json(canonical_json(intent))
        evaluation = self.runtime.goal_outcomes.evaluate(
            p,
            state.goal_id,
            state.expectation_id,
            command,
            business_assessment_id=state.assessment_id,
        )
        if evaluation.status != "completed":
            denial = PursuitDispatchDenied.from_error_code(evaluation.failure_code)
            if denial is not None:
                raise denial
            raise WorkConflict(
                "Outcome assessment did not release: " + str(evaluation.failure_code)
            )
        if evaluation.answer is None or evaluation.answer.goal_outcome is None:
            raise WorkConflict("Outcome assessment lacks its typed result")
        gap = self.runtime.goal_gaps.get(p, state.goal_id, include_connections=False).current_gap
        current = (
            evaluation.followup == "not_applicable"
            and gap.freshness == "current"
            and gap.assessment_id == state.assessment_id
        )
        # Outcome owns the attribution record. Next owns whether the pursuit can act.
        return self.pursuits.change(
            p,
            state.pursuit_id,
            token,
            key,
            "observed",
            {
                "phase": "select" if current else "reassess",
                "cycle": state.cycle + 1,
                "next_revision": 0 if current else state.next_revision,
                **self._completed_intervention(),
                "correction_feedback": state.correction_feedback,
            },
        )

    def _completed_read_only_work(self, p: PrincipalContext, state: GoalPursuit) -> bool:
        """Information work returns to planning; its future benefit may remain open.

        Native completed results and installed, versioned bindings establish this,
        never a model's description of its own effects. Missing or non-read effects
        retain the ordinary observation wait.
        """
        identifier = state.work_id or state.inherited_work_id
        if identifier is None:
            return False
        frame = self.host.work.store.read(p, identifier)
        if frame.status != "completed" or not frame.results:
            return False
        effects: dict[ToolRef, str] = {
            binding.ref: binding.effect for binding in self.host.bindings
        }
        return any(result.status == "completed" for result in frame.results) and all(
            result.status != "uncertain" and effects.get(result.tool) == "read"
            for result in frame.results
        )

    def _completed_information_work(self, p: PrincipalContext, state: GoalPursuit) -> bool:
        if self._completed_read_only_work(p, state):
            return True
        identifier = state.work_id or state.inherited_work_id
        intake = self.host.reply_intake
        if identifier is None or intake is None:
            return False
        frame = self.host.work.store.read(p, identifier)
        effects: dict[ToolRef, str] = {
            binding.ref: binding.effect for binding in self.host.bindings
        }
        return frame.status == "completed" and intake.completed_question(p, frame, effects)

    def supply_pursuit_sources(
        self,
        p: PrincipalContext,
        pursuit_id: str,
        *,
        command_id: str,
        evidence_ids: tuple[EvidenceId, ...],
        expected_version: int | None = None,
    ) -> GoalPursuit:
        """Explicit native evidence handoff, never a model-authored business observation."""
        state = self.pursuits.read(p, pursuit_id)
        self.authorize_pursuit(p, state)
        if state.status in {"paused", "cancelled", "achieved"}:
            raise WorkConflict("Source arrival cannot resume a paused or terminal pursuit")
        for identifier in evidence_ids:
            if self.runtime.evidence.get(p.tenant_id, identifier, p) is None:
                raise PermissionError("Business observation is absent or inaccessible")
        ids = tuple(dict.fromkeys(evidence_ids))
        if not ids or len(ids) > 8:
            raise ValueError("Supply one bounded set of current business originals")
        payload = {"evidence_ids": list(map(str, ids))}
        prior = self.pursuits.receipt(p, pursuit_id, command_id, "sources")
        if prior is not None:
            if prior != payload:
                raise WorkConflict("Source command reused with a different evidence set")
            return state
        if expected_version is not None and state.version != expected_version:
            raise WorkConflict("Pursuit changed before source handoff")
        digest = pursuit_digest(list(map(str, ids)))
        if state.required_source_ids == ids:
            return state
        allowance = state.allowance
        wakes = (
            not allowance.unsettled
            and allowance.model_calls < allowance.model_limit
            and allowance.deadline > self.host.clock.now()
            and (
                state.blocked_on_next
                or (state.status == "waiting" and state.wait_reason == "observation")
                or (
                    state.status == "needs_attention"
                    and state.wait_reason == "goal_achievement_evidence_missing"
                )
            )
        )
        with self.pursuits.claim(p, pursuit_id) as token:
            return self.pursuits.change(
                p,
                pursuit_id,
                token,
                command_id,
                "sources",
                {
                    "required_source_ids": ids,
                    "wake_digest": digest if wakes else state.wake_digest,
                    "status": "active" if wakes else state.status,
                    "phase": "reassess" if wakes and state.phase == "close" else state.phase,
                    "wait_reason": None if wakes else state.wait_reason,
                    "message": None if wakes else state.message,
                    "cycle": state.cycle + int(wakes),
                },
                payload=payload,
                expected_version=state.version,
            )

    def _close_pursuit(
        self, p: PrincipalContext, state: GoalPursuit, token: str, key: str
    ) -> GoalPursuit:
        from fyralis.app.goal_pursuit_closure import close_pursuit_goal

        return close_pursuit_goal(self, p, state, token, key)

    def criterion_has_witness(
        self, goal: GoalVersion, criterion: GoalSuccessCriterion, originals: tuple[Evidence, ...]
    ) -> bool:
        from fyralis.app.goal_pursuit_closure import native_goal_evidence_role

        if criterion.work_proof is not None:
            return False  # The native Work reader must validate this proof.
        intent = set(goal.supporting_evidence_ids) | set(goal.operation_evidence_ids)
        now = self.host.clock.now()
        for item in originals:
            if item.evidence_id in intent or native_goal_evidence_role(item) != "observation":
                continue
            witness = item.candidate
            if (
                criterion.proof_source is not None
                and witness.source_instance_id != criterion.proof_source
            ):
                continue
            if (
                criterion.proof_item_key is not None
                and witness.source_item_key != criterion.proof_item_key
            ):
                continue
            if criterion.occurred_by is not None and (
                witness.source_created_at is None
                or witness.source_created_at > min(now, criterion.occurred_by)
            ):
                continue
            if criterion.measurement is not None:
                head = self.runtime.evidence.head(
                    witness.tenant_id,
                    witness.source_instance_id,
                    witness.source_item_key,
                )
                if head is None or head.evidence_id != item.evidence_id:
                    continue
            if criterion.proof_fields or criterion.measurement is not None:
                try:
                    payload = json.loads(witness.content)
                    if any(
                        canonical_json(json_pointer(payload, path)) != canonical_json(expected)
                        for path, expected in criterion.proof_fields.items()
                    ):
                        continue
                    if criterion.measurement is not None and not criterion.measurement.accepts(
                        json_pointer(payload, criterion.measurement.path)
                    ):
                        continue
                except (KeyError, IndexError, TypeError, ValueError):
                    continue
            return True
        return False

    def _correction_capacity(self, state: GoalPursuit) -> bool:
        a = state.allowance
        return (
            not a.unsettled
            and a.deadline > self.host.clock.now()
            and a.model_calls < a.model_limit
            and (state.assessment_only or a.tool_calls < a.tool_limit)
        )

    def _correct(
        self,
        p: PrincipalContext,
        state: GoalPursuit,
        token: str,
        command_id: str,
        feedback: str,
        *,
        kind: str | None = None,
        clarification: str = "",
        reply_target: Any = None,
    ) -> GoalPursuit:
        kind = kind or (
            state.failure.kind
            if state.failure
            else (
                "proposal"
                if self.pursuits.receipt(
                    p, state.pursuit_id, self._draft_key(state), "proposal_result"
                )
                else "next"
            )
        )
        changes: dict[str, Any] = {
            "status": "active",
            "failure": None,
            "wait_reason": None,
            "message": None,
            "correction_feedback": (
                ("Clarification: " + clarification + "\n" + feedback) if clarification else feedback
            )[:4000],
        }
        if kind == "proposal":
            changes["proposal_revision"] = state.proposal_revision + 1
        elif kind == "binding":
            changes["binding_revision"] = state.binding_revision + 1
        else:
            changes.update(
                phase="select",
                next_run_id=None,
                proposal_revision=0,
                attempt=state.attempt + 1,
                next_revision=state.next_revision + 1 if state.next_revision is not None else None,
            )
        return self.pursuits.change(
            p,
            state.pursuit_id,
            token,
            command_id,
            "correction",
            changes,
            payload={
                "feedback": feedback[:4000],
                "kind": kind,
                "clarification": clarification,
                **({"reply_target": reply_target.model_dump(mode="json")} if reply_target else {}),
            },
        )

    def reply_target(self, p: PrincipalContext, pursuit_id: str) -> Any:
        from fyralis.semantic_loop import HumanReplyTarget

        state = self.read_pursuit(p, pursuit_id)
        self.authorize_pursuit(p, state)
        if (
            state.status != "needs_attention"
            or state.phase != "handoff"
            or state.failure is None
            or state.failure.recovery != "correct"
            or state.allowance.unsettled
        ):
            return None
        if state.failure.kind == "proposal":
            key = self._draft_key(state) + (
                ":r" + str(state.proposal_revision) if state.proposal_revision else ""
            )
            result = self.pursuits.receipt(p, pursuit_id, key, "proposal_result")
            if result is None or result.get("kind") != "needs_input":
                return None
        elif state.failure.kind == "binding":
            key = state.pursuit_id + ":handoff:" + str(state.cycle)
            key += ":binding:r" + str(state.binding_revision) if state.binding_revision else ""
            result = self.pursuits.receipt(p, pursuit_id, key, "binding_result")
            if result is None or result.get("status") != "needs_input":
                return None
        else:
            return None
        question = result.get("question") or result.get("explanation") or state.message
        if not isinstance(question, str) or not question:
            raise WorkConflict("The native Goal question is unavailable")
        return HumanReplyTarget(
            kind="goal_pursuit",
            record_id=pursuit_id,
            version=state.version,
            question_key=key,
            question=question,
        )

    def reply_pursuit(
        self, p: PrincipalContext, target: Any, *, command_id: str, clarification: str
    ) -> GoalPursuit:
        from fyralis.semantic_loop import HumanReplyTarget

        target = HumanReplyTarget.model_validate(target)
        if target.kind != "goal_pursuit":
            raise WorkConflict("Answer the exact current Goal question")
        state = self.read_pursuit(p, target.record_id)
        prior = self.pursuits.receipt(p, target.record_id, command_id, "correction")
        if prior is not None:
            if prior.get("clarification") != clarification or prior.get(
                "reply_target"
            ) != target.model_dump(mode="json"):
                raise WorkConflict(
                    "Correction command reused with changed clarification or question"
                )
            return state  # Historical acknowledgement does not authorize new continuation.
        if self.reply_target(p, target.record_id) != target:
            raise WorkConflict("The Goal question changed; read its current question")
        return self.correct_pursuit(
            p,
            target.record_id,
            command_id=command_id,
            expected_version=target.version,
            clarification=clarification,
            reply_target=target,
        )

    def correct_pursuit(
        self,
        p: PrincipalContext,
        pursuit_id: str,
        *,
        command_id: str,
        expected_version: int,
        clarification: str = "",
        reply_target: Any = None,
    ) -> GoalPursuit:
        if len(clarification) > 2000:
            raise ValueError("Clarification must be at most 2000 characters")
        state = self.pursuits.read(p, pursuit_id)
        self.authorize_pursuit(p, state)
        if reply_target is not None:
            from fyralis.semantic_loop import HumanReplyTarget

            reply_target = HumanReplyTarget.model_validate(reply_target)
            if (
                reply_target.kind != "goal_pursuit"
                or reply_target.record_id != pursuit_id
                or reply_target.version != expected_version
            ):
                raise WorkConflict("Answer the exact current Goal question")
        prior = self.pursuits.receipt(p, pursuit_id, command_id, "correction")
        if prior is not None:
            if prior.get("clarification", "") != clarification or prior.get("reply_target") != (
                reply_target.model_dump(mode="json") if reply_target else None
            ):
                raise WorkConflict("Correction command reused with changed clarification")
            return state
        if reply_target is not None and self.reply_target(p, pursuit_id) != reply_target:
            raise WorkConflict("The Goal question changed; read its current question")
        if (
            state.version != expected_version
            or state.status != "needs_attention"
            or state.phase not in {"handoff", "select"}
            or (
                state.work_id is not None
                and (state.failure is None or state.failure.kind != "binding")
            )
            or state.failure is None
            or state.failure.recovery != "correct"
        ):
            raise WorkConflict(
                "Correct only the current settled rejected proposal, Next or binding"
            )
        if not self._correction_capacity(state):
            raise WorkConflict("Correction cannot replenish an expired or unsettled allowance")
        with self.pursuits.claim(p, pursuit_id) as token:
            if self.pursuits.read(p, pursuit_id).version != expected_version:
                raise WorkConflict("Pursuit changed before correction")
            return self._correct(
                p,
                state,
                token,
                command_id,
                state.message or "",
                clarification=clarification,
                reply_target=reply_target,
            )

    def replan_pursuit(
        self, p: PrincipalContext, pursuit_id: str, *, command_id: str, expected_version: int
    ) -> GoalPursuit:
        from fyralis.execution import WorkNotFound

        state = self.pursuits.read(p, pursuit_id)
        self.authorize_pursuit(p, state)
        if self.pursuits.receipt(p, pursuit_id, command_id, "replan") is not None:
            return state
        if state.version != expected_version or state.status != "needs_attention":
            raise WorkConflict("Replan only the current stopped intervention")
        if not self._correction_capacity(state):
            raise WorkConflict("Replanning requires settled usage and current capacity")
        with self.pursuits.claim(p, pursuit_id) as token:
            if self.pursuits.read(p, pursuit_id).version != expected_version:
                raise WorkConflict("Pursuit changed before replanning")
            frame = None
            if state.work_id:
                with suppress(WorkNotFound):
                    frame = self.host.work.store.read(p, state.work_id)
            return self._replan(p, state, token, command_id, frame)

    def _replan(
        self,
        p: PrincipalContext,
        state: GoalPursuit,
        token: str,
        command_id: str,
        frame: WorkFrame | None,
        *,
        stale_feedback: ToolFeedback | None = None,
    ) -> GoalPursuit:
        if frame and frame.status not in {"completed", "cancelled", "failed"}:
            self.host.work.control_response(
                p,
                frame.request.command_id,
                command_id=command_id + ":cancel-work",
                expected_version=frame.version,
                kind="cancel",
            )
            frame = self.host.work.store.read(p, frame.request.command_id)
        if frame and self._unsettled_effect(p, frame):
            raise WorkConflict("Reconcile the existing effect under its original identity first")
        observed = frame is not None and any(r.status == "completed" for r in frame.results)
        feedback = None
        if stale_feedback is not None:
            feedback = (
                stale_feedback.message
                + " Choose a read-only Next to obtain that current observation "
                "before another publication or approval."
                if stale_feedback.code == "live_basis_scope"
                else stale_feedback.message
                + " Use the current authorized originals for the revised decision."
            )
        if observed:
            assert frame is not None
            changes: dict[str, Any] = {
                "status": "active",
                "phase": "observe",
                "failure": None,
                "message": None,
                "wait_reason": None,
                "correction_feedback": feedback,
            }
            # A stale draft blocked before egress earns no separate causal-credit pass.
            # Retain settled effects for the usual observation and outcome path.
            effect_by_tool = {binding.ref: binding.effect for binding in self.host.bindings}
            if (
                stale_feedback is not None
                and state.expectation_id
                and all(
                    r.status != "completed" or effect_by_tool.get(r.tool) == "read"
                    for r in frame.results
                )
            ):
                self.runtime.goal_outcomes._store.cancel_unexecuted(
                    p, state.goal_id, state.expectation_id
                )
                changes["expectation_id"] = None
            return self.pursuits.change(
                p,
                state.pursuit_id,
                token,
                command_id,
                "replan",
                changes,
                payload={
                    "retired_work_id": state.work_id,
                    "partial": frame.status != "completed",
                    "stale_action": frame.stale_action_id,
                },
                expected_version=state.version,
            )
        if state.expectation_id:
            self.runtime.goal_outcomes._store.cancel_unexecuted(
                p, state.goal_id, state.expectation_id
            )
        feedback = feedback or (
            state.message
            if state.phase == "handoff"
            and state.work_id is None
            and state.failure is not None
            and state.failure.kind == "next"
            else None
        )
        if frame is not None and feedback is None:
            live_replan = next(
                (
                    result.feedback
                    for result in reversed(frame.results)
                    if result.feedback is not None and result.feedback.code == "live_basis_scope"
                ),
                None,
            )
            if live_replan is not None:
                feedback = (
                    live_replan.message
                    + " Choose a read-only Next to obtain that current observation "
                    "before another publication or approval."
                )
        return self.pursuits.change(
            p,
            state.pursuit_id,
            token,
            command_id,
            "replan",
            {
                "status": "active",
                "phase": "reassess",
                "cycle": state.cycle + 1,
                "attempt": 0 if state.next_revision is None else state.attempt,
                "work_id": None,
                "inherited_work_id": None,
                "step": None,
                "next_run_id": None,
                "expectation_id": None,
                "destination_id": None,
                "preparation_correction_id": None,
                "proposal_revision": 0,
                "binding_revision": 0,
                "failure": None,
                "message": None,
                "wait_reason": None,
                "correction_feedback": feedback,
            },
            payload={"retired_work_id": state.work_id, "retired_next": state.next_run_id},
            expected_version=state.version,
        )

    def _replan_stale_intervention(
        self, p: PrincipalContext, state: GoalPursuit, token: str, key: str, frame: WorkFrame
    ) -> GoalPursuit | None:
        current = self.pursuits.read(p, state.pursuit_id)
        if (
            current.status != "active"
            or current.work_id != state.work_id
            or frame.request.goal_step != current.step
            or not self._correction_capacity(current)
        ):
            return None
        command = key + ":changed-live-basis"
        if frame.stale_action_id is not None and self._stale_work_can_return(
            p, frame, command + ":cancel-work"
        ):
            feedback = next(
                (
                    r.feedback
                    for r in frame.results
                    if r.command_id == frame.stale_action_id
                    and r.status == "rejected"
                    and r.feedback is not None
                    and r.feedback.code in {"live_basis_changed", "live_basis_scope"}
                ),
                None,
            )
        elif (
            not frame.has_reservation
            and (
                frame.status in {"queued", "running", "needs_attention"}
                or self._stale_work_can_return(p, frame, command + ":cancel-work")
            )
            and self._original_advanced(p, current, frame)
        ):
            feedback = ToolFeedback(
                code="work_basis_changed",
                message="An authorized original advanced to a new revision. Reassess the decision.",
            )
        else:
            return None
        if feedback is None:
            return None
        self.authorize_pursuit(p, current)
        return self._replan(p, current, token, command, frame, stale_feedback=feedback)

    def _original_advanced(self, p: PrincipalContext, state: GoalPursuit, frame: WorkFrame) -> bool:
        # Stop when the replacement is inaccessible. A permission failure alone
        # supplies no evidence of a new revision and authorizes no recovery.
        moved = False
        originals = dict.fromkeys(
            (
                *state.required_source_ids,
                *(
                    EvidenceId(i.reference)
                    for i in frame.inputs
                    if i.key.startswith("goal-original:")
                ),
            )
        )
        for identifier in originals:
            old = self.runtime.evidence.get(p.tenant_id, identifier, p)
            if old is None:
                return False
            head = self.runtime.evidence.head(
                p.tenant_id, old.candidate.source_instance_id, old.candidate.source_item_key
            )
            if head is None or self.runtime.evidence.get(p.tenant_id, head.evidence_id, p) is None:
                return False
            moved |= head.evidence_id != old.evidence_id
        return moved

    def _stale_work_can_return(
        self, p: PrincipalContext, frame: WorkFrame, retirement_id: str
    ) -> bool:
        from fyralis.execution import WorkNotFound

        if frame.status == "needs_attention":
            return True
        if frame.status == "cancelled":
            # A crash can leave the native child retirement committed first.
            # A requester cancellation with its own receipt still stops work.
            with suppress(WorkNotFound):
                receipt = self.host.work.store.control_acknowledgement(
                    p, frame.request.command_id, retirement_id
                )
                return receipt.operation == "cancel" and receipt.committed_version == frame.version
        return False

    def correct_pursuit_preparation(
        self,
        p: PrincipalContext,
        pursuit_id: str,
        *,
        command_id: str,
        expected_version: int,
        values: dict[str, JsonValue],
    ) -> GoalPursuit:
        from fyralis.execution import WorkNotFound

        state = self.pursuits.read(p, pursuit_id)
        self.authorize_pursuit(p, state)
        previous = self.pursuits.receipt(p, pursuit_id, command_id, "preparation_correction")
        if previous is not None:
            if previous["command"]["values"] != values:
                raise WorkConflict("Correction command reused with changed values")
            return state
        if (
            state.version != expected_version
            or state.status != "needs_attention"
            or state.phase != "handoff"
        ):
            raise WorkConflict("Correct only the current stopped preparation")
        if (
            state.allowance.unsettled
            or state.allowance.deadline <= self.host.clock.now()
            or state.allowance.model_calls >= state.allowance.model_limit
        ):
            raise WorkConflict("Correction cannot reopen an exhausted or unsettled allowance")
        if state.work_id is None:
            raise WorkConflict("No accepted launch intent needs input correction")
        try:
            self.host.work.store.read(p, state.work_id)
        except WorkNotFound:
            pass
        else:
            raise WorkConflict(
                "Use native Work controls after admission; preparation cannot replace it"
            )
        key = state.pursuit_id + ":handoff:" + str(state.cycle)
        intent = self.pursuits.receipt(p, pursuit_id, key, "handoff")
        if intent is None or "command" not in intent:
            raise WorkConflict("No accepted launch intent needs input correction")
        command = PreparationCommand.model_validate_json(
            canonical_json(intent["command"] | {"values": values})
        )
        with self.pursuits.claim(p, pursuit_id) as token:
            self.pursuits.change(
                p, pursuit_id, token, command_id, "correction_started", {"status": "active"}
            )
            try:
                if self.host.work.prepare_command_request is None:
                    raise PermissionError("Native preparation is unavailable")
                prepared = self.host.work.prepare_command_request(p, command)
                if isinstance(prepared, PreparationFeedback):
                    raise WorkConflict(prepared.message)
            except Exception as error:
                return self.pursuits.change(
                    p,
                    pursuit_id,
                    token,
                    command_id,
                    "correction_rejected",
                    {"status": "needs_attention", "message": str(error)[:4000]},
                )
            return self.pursuits.change(
                p,
                pursuit_id,
                token,
                command_id,
                "preparation_correction",
                {
                    "preparation_correction_id": command_id,
                    "status": "active",
                    "message": None,
                    "wait_reason": None,
                },
                payload={"command": command.model_dump(mode="json")},
            )

    def maintain_pursuits(
        self,
        principal: Callable[[TenantId, PrincipalId], PrincipalContext | None],
        *,
        limit: int = 8,
    ) -> tuple[GoalPursuit, ...]:
        from fyralis.foundation import PrincipalId, TenantId

        if not 1 <= limit <= 100:
            raise ValueError("Pursuit poll must be bounded")
        with self.host.connect() as connection:
            rows = connection.execute(
                "SELECT tenant_id,principal_id,pursuit_id FROM tool_execution.goal_pursuits "
                "WHERE tenant_id=%s AND (record->>'status' IN ('active','waiting') OR "
                "(record->>'status'='needs_attention' AND record->>'wait_reason'='no_supported_next')) "
                "AND (%s::text IS NULL OR pursuit_id>%s) ORDER BY pursuit_id LIMIT %s",
                (str(self.host.tenant_id), self._pursuit_after, self._pursuit_after, limit),
            ).fetchall()
        if not rows and self._pursuit_after is not None:
            self._pursuit_after = None
            return ()
        results = []
        for tenant, actor, identifier in rows:
            self._pursuit_after = identifier
            try:
                p = principal(TenantId(tenant), PrincipalId(actor))
                if p is None:
                    continue
                state = self.read_pursuit(p, identifier)
                if state.allowance.deadline <= self.host.clock.now():
                    with self.pursuits.claim(p, identifier) as token:
                        self.pursuits.change(
                            p,
                            identifier,
                            token,
                            "expiry:" + str(state.version),
                            "expired",
                            {
                                "status": "needs_attention",
                                "wait_reason": None,
                                "failure": GoalPursuitFailure(kind="capacity"),
                                "message": (
                                    "Execution allowance expired; "
                                    "a separately authorized admission is required."
                                ),
                            },
                            expected_version=state.version,
                        )
                    continue
                if state.blocked_on_next or (
                    state.status == "waiting" and state.wait_reason == "observation"
                ):
                    wake = self._observation_wake(p, state)
                    phase = (
                        state.phase
                        if wake != state.wake_digest
                        else self._offer_wake_phase(p, state)
                    )
                    if phase is not None:
                        changes: dict[str, Any] = {
                            "status": "active",
                            "wait_reason": None,
                            "message": None,
                            "wake_digest": wake,
                            "cycle": state.cycle + 1,
                            "phase": phase,
                        }
                        if phase == "select":
                            changes.update(next_revision=0, correction_feedback=None)
                        with self.pursuits.claim(p, identifier) as token:
                            state = self.pursuits.change(
                                p,
                                identifier,
                                token,
                                "wake:" + str(state.cycle) + ":" + wake,
                                "wake",
                                changes,
                                expected_version=state.version,
                            )
                if (
                    state.status == "waiting"
                    and state.wait_reason in {"owner_choice", "goal", "reused_goal"}
                    and state.destination_id
                ):
                    if state.wait_reason == "owner_choice":
                        decision = self.runtime.decision_service.get(p, state.destination_id)
                        authority_version = decision.authority_binding_version
                        authorities = self.runtime.decision_service.available_authorities(
                            p, state.goal_id
                        )
                        if not any(
                            a.binding_id == decision.authority_binding_id
                            and a.version == authority_version
                            for a in authorities
                        ):
                            with self.pursuits.claim(p, identifier) as token:
                                self.pursuits.change(
                                    p,
                                    identifier,
                                    token,
                                    "authority:" + str(state.version),
                                    "attention",
                                    {
                                        "status": "needs_attention",
                                        "wait_reason": None,
                                        "failure": GoalPursuitFailure(
                                            kind="authority", recovery="replan"
                                        ),
                                        "message": (
                                            "Decision authority changed; "
                                            "replan using current authority."
                                        ),
                                    },
                                    expected_version=state.version,
                                )
                            continue
                        ready = (
                            decision.status == "committed"
                            and authority_version is not None
                            and self.runtime.decision_service.choice_is_current(
                                p, decision, authority_version
                            )
                        )
                    else:
                        child_goal = self.runtime.goal_gaps.read_goal(p, state.destination_id)
                        ready = child_goal.status == "closed"
                        if not ready:
                            child_run = self.pursuits.find(
                                p, child_goal.goal_id, child_goal.version_id
                            )
                            if child_run is None:
                                blocked = "Child Goal has no current admitted execution."
                            elif child_run.status != "active":
                                detail = child_run.message or child_run.wait_reason
                                blocked = (
                                    f"Child Goal is {child_run.status}: "
                                    f"{detail or 'awaiting progress'}"
                                )
                            else:
                                blocked = "Waiting for the admitted child Goal outcome."
                            if state.message != blocked:
                                with self.pursuits.claim(p, identifier) as token:
                                    state = self.pursuits.change(
                                        p,
                                        identifier,
                                        token,
                                        "dependency-status:" + str(state.version),
                                        "dependency_status",
                                        {"message": blocked},
                                        expected_version=state.version,
                                    )
                    if ready:
                        observations = state.observation_ids
                        if state.wait_reason == "owner_choice":
                            native = self._publish_native_receipt(
                                p,
                                state,
                                NativeGoalPursuitReceipt(
                                    kind="native_goal_decision",
                                    pursuit_id=state.pursuit_id,
                                    goal_id=state.goal_id,
                                    decision=decision,
                                ),
                                decision.decision_id + ":" + str(decision.version),
                            )
                            observations = tuple(dict.fromkeys((*observations, native)))
                        with self.pursuits.claim(p, identifier) as token:
                            state = self.pursuits.change(
                                p,
                                identifier,
                                token,
                                "destination:" + str(state.cycle) + ":" + str(state.destination_id),
                                "wake",
                                {
                                    "status": "active",
                                    "phase": "reassess"
                                    if state.wait_reason == "owner_choice"
                                    else "observe",
                                    "wait_reason": None,
                                    "cycle": state.cycle + 1,
                                    "observation_ids": observations,
                                },
                                expected_version=state.version,
                            )
                if state.status == "waiting" and state.wait_reason == "work":
                    assert state.work_id is not None
                    self.poll(p, state.work_id)
                    frame = self.host.work.store.read(p, state.work_id)
                    if frame.status != "waiting" and str(frame.version) != state.wake_digest:
                        with self.pursuits.claim(p, identifier) as token:
                            state = self.pursuits.change(
                                p,
                                identifier,
                                token,
                                "work-wake:" + str(state.work_id) + ":" + str(frame.version),
                                "wake",
                                {"status": "active", "wait_reason": None},
                            )
                if state.status != "active":
                    continue
                if state.phase == "execute":
                    assert state.work_id is not None
                    frame = self.host.work.store.read(p, state.work_id)
                    if frame.status in {"queued", "running"}:
                        continue  # Existing WorkWorker executes it once per poll.
                results.append(self.advance_pursuit(p, identifier))
            except RETRYABLE_POLL_ERRORS:
                logging.getLogger(__name__).exception(
                    "Goal poll could not advance this assignment yet: %s",
                    identifier,
                )
            except (PermissionError, WorkConflict, KeyError):
                # A revoked scope or competing lease cannot stop unrelated Work.
                continue
        return tuple(results)

    def _offer_wake_phase(
        self, p: PrincipalContext, state: GoalPursuit
    ) -> Literal["select", "reassess"] | None:
        """Use the last declined offer as the baseline. Removing access cannot wake Work."""
        if (
            state.wait_reason != "no_supported_next"
            or state.assessment_id is None
            or not self._correction_capacity(state)
        ):
            return None
        next_service = self.runtime.goal_next
        command = f"{state.pursuit_id}:{state.cycle}:select:{state.attempt}"
        saved = next_service._store.get(p, run_id=next_service.run_id(p, command))
        if saved is None or saved["status"] != "completed":
            return None
        frozen = next_service._store.frozen(saved)
        previous = frozen.question.goal_next_context
        if previous is None or previous.gap_assessment_id != state.assessment_id:
            return None
        prior = previous.operations
        if prior is None:
            return None
        try:
            current = self._refresh_next_offer(p, state, previous)
        except GoalInputCapacity:
            return None  # An offer exceeding its request boundary supplies no supported action.
        offered = current.operations
        old_tools = {(tool.tool_id, tool.version): tool for tool in prior.tools}
        if offered is None or not (
            set(offered.handoffs) - set(prior.handoffs)
            or set(offered.managed_goal_ids or ()) - set(prior.managed_goal_ids or ())
            or offered.approval_bindings.items() - prior.approval_bindings.items()
            or any(item not in previous.execution_bindings for item in current.execution_bindings)
            or any(
                item not in previous.decision_authorities for item in current.decision_authorities
            )
            or (offered.oneoff_available and not prior.oneoff_available)
            or (
                prior.verification_profiles is not None
                and any(
                    profile not in prior.verification_profiles
                    for profile in offered.verification_profiles or ()
                )
            )
            or (
                offered.oneoff_available
                and any(
                    prior_tool is None
                    or (
                        prior_tool.resource_ids
                        and set(tool.resource_ids) - set(prior_tool.resource_ids)
                    )
                    for tool in offered.tools
                    for prior_tool in [old_tools.get((tool.tool_id, tool.version))]
                )
            )
        ):
            return None
        try:
            self.runtime.goal_gaps.reauthorize_assessment(p, frozen.gap, current=True)
        except (QuestionInputsChanged, QuestionCoverageChanged):
            return "reassess"
        return "select"

    def _observation_wake(self, p: PrincipalContext, state: GoalPursuit) -> str:
        from fyralis.app.goal_gap_worker import GoalGapChangeRouter

        store = self.runtime.goal_gaps._store
        router = GoalGapChangeRouter(
            self.host.connect, capability_reader=self.runtime.answering.capability_reader
        )
        router.dispatch(p.tenant_id, limit=1024)
        router.deliver(p, limit=1024, view_id=store.view_id(p, state.goal_version))
        view = store.get_view(p, state.goal_version)
        if view is None:
            return pursuit_digest([state.goal_version, "unassessed"])
        return self._observation_digest(
            view.requested_generation, view.next_due_at, self.host.clock.now()
        )

    @staticmethod
    def _observation_digest(generation: int, due_at: datetime | None, as_of: datetime) -> str:
        return pursuit_digest(
            [
                generation,
                due_at.isoformat() if due_at else None,
                bool(due_at and due_at <= as_of),
            ]
        )

    def _publish_native_receipt(
        self,
        p: PrincipalContext,
        state: GoalPursuit,
        receipt: NativeGoalPursuitReceipt,
        identity: str,
    ) -> EvidenceId:
        receipt = NativeGoalPursuitReceipt.model_validate_json(receipt.model_dump_json())
        source = SourceInstanceId("fyralis:goal-pursuit-receipts:v1")
        if receipt.decision is not None:
            evidence = set(receipt.decision.basis_evidence_ids)
        else:
            assert receipt.child_goal is not None
            evidence = set(receipt.child_goal.supporting_evidence_ids)
        label = self._source_label(p, evidence, set())
        ledger = self.runtime.evidence
        ledger.register_source(
            SourceDescriptor(
                tenant_id=p.tenant_id,
                source_instance_id=source,
                descriptor_version=1,
                source_type="native_goal_receipt",
                semantic_role="Native Decision or canonical child outcome",
                authority_notes=(
                    "Exact recorded operation; not new intent or future action authority"
                ),
                freshness_notes="Immutable versioned native receipt",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        content = receipt.model_dump_json()
        return ledger.append(
            EvidenceCandidate(
                tenant_id=p.tenant_id,
                source_instance_id=source,
                source_item_key=state.pursuit_id + ":" + identity,
                revision_key=pursuit_digest(receipt.model_dump(mode="json")),
                kind=EvidenceKind.EVENT,
                content=content,
                source_locator="fyralis-native:" + identity,
                author_locator="fyralis:native-goal-receipt",
                access=label,
            ),
            "pursuit-receipt:" + pursuit_digest([state.pursuit_id, identity]),
        ).evidence.evidence_id
