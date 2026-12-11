"""Read the admitted assignment through native Goal, Work and Evidence authority."""

import json
from typing import TYPE_CHECKING, Literal, cast

from pydantic import Field

from fyralis.answering import GapAssessment, QuestionAnsweringError
from fyralis.execution import (
    GoalPursuit,
    GoalPursuitAuthorityError,
    PursuitStopped,
    WorkConflict,
    WorkFrame,
    WorkNotFound,
)
from fyralis.foundation import Contract, EvidenceId, PrincipalContext
from fyralis.semantic_loop import GoalVersion
from fyralis.tools import ToolRejected

if TYPE_CHECKING:
    from fyralis.app import GoalPursuitCoordinator


class AssignmentSummary(Contract):
    assignment_id: str
    pursuit_id: str
    goal_id: str
    goal_version: str
    title: str
    instruction: str
    version: int
    status: Literal["active", "waiting", "paused", "needs_attention", "achieved", "cancelled"]
    phase: Literal[
        "assess", "select", "handoff", "execute", "observe", "verify", "reassess", "close"
    ]
    wait_reason: str | None
    current_goal: bool
    next_action: (
        Literal[
            "external_reply",
            "approval",
            "apply_approved_change",
            "resume_verification",
        ]
        | None
    ) = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )


class AssignmentObservation(Contract):
    assessment_id: str
    finding: str
    evidence_ids: tuple[str, ...]
    verification_evidence_ids: tuple[str, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )


class AssignmentPage(Contract):
    items: tuple[AssignmentSummary, ...] = ()
    next_cursor: str | None = None


class AssignmentRun(Contract):
    pursuit_id: str
    number: int
    status: Literal["active", "waiting", "paused", "needs_attention", "achieved", "cancelled"]


class AssignmentCompletionApproval(Contract):
    decision_id: str
    version: int


class AssignmentBlocker(Contract):
    reason: str
    resolution: str


class AssignmentCriterion(Contract):
    key: str
    statement: str
    assessment: Literal["unreviewed", "satisfied", "unsatisfied", "blocked", "unknown"]


class AssignmentDetail(Contract):
    assignment: AssignmentSummary
    earlier_runs: tuple[AssignmentRun, ...]
    jobs: tuple[WorkFrame, ...]
    active_work_id: str | None
    handoff_step: str | None = Field(default=None, exclude_if=lambda value: value is None)
    decision_id: str | None
    baseline: AssignmentObservation | None
    observation: AssignmentObservation | None
    history_limited: bool
    completion_approval: AssignmentCompletionApproval | None = None
    blocker: AssignmentBlocker | None = Field(default=None, exclude_if=lambda value: value is None)
    criteria: tuple[AssignmentCriterion, ...] = Field(
        default=(), exclude_if=lambda items: not items
    )
    can_resume: bool = Field(default=False, exclude_if=lambda value: not value)
    can_resume_verification: bool = Field(default=False, exclude_if=lambda value: not value)
    correction_question: str | None = Field(default=None, exclude_if=lambda value: value is None)
    saved_change_awaiting_check: bool = Field(default=False, exclude_if=lambda value: not value)


def _current_work_id(state: GoalPursuit) -> str | None:
    return state.work_id if state.phase in {"execute", "observe", "reassess", "close"} else None


def _read_work(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    work_id: str,
) -> WorkFrame | None:
    try:
        return service.host.work.read_saved(p, work_id)
    except (PermissionError, WorkNotFound):
        return None


def _saved_change_awaiting_check(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    state: GoalPursuit,
    work_id: str,
) -> bool:
    """Retain only the confirmed milestone when the detailed Work read is unavailable."""
    try:
        frame = service.host.work.read_source_custody(p, work_id)
        if state.step is None or frame.request.goal_step != state.step:
            return False
        pending = {
            (check.exact_write.write_tool, check.resource_ids)
            for check in frame.request.checks
            if check.exact_write is not None and check.key not in frame.verified_checks
        }
        return any(
            result.status == "completed"
            and result.command_id not in frame.invalidated_commands
            and (
                result.tool,
                frozenset(
                    resource.resource_id
                    for resource in result.resources
                    if resource.role in {"target", "destination"}
                ),
            )
            in pending
            and service._approval_receipt(p, frame, result) is not None
            for result in frame.results
        )
    except (PermissionError, WorkNotFound, ToolRejected):
        return False


def _summary(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    runs: tuple[GoalPursuit, ...],
    *,
    active: WorkFrame | None,
) -> tuple[AssignmentSummary, str | None, GoalVersion]:
    state = runs[-1]
    goal = service.runtime.goal_gaps.read_goal(p, state.goal_id)
    same_target = goal.version_id in (state.goal_version, state.closure_version)
    action: (
        Literal["external_reply", "approval", "apply_approved_change", "resume_verification"] | None
    ) = None
    decision_id = None
    if same_target and goal.status == "active":
        if state.status in {"active", "waiting"} and not state.blocked_on_next:
            wait = (
                active.wait
                if state.phase == "execute"
                and active
                and active.status == "waiting"
                and active.request.goal_step == state.step
                else None
            )
            if wait and wait.expires_at > service.host.clock.now():
                if wait.reason == "external_event":
                    action = "external_reply"
                decision_id = wait.native_decision_id
            elif state.status == "waiting" and state.wait_reason == "owner_choice":
                decision_id = state.destination_id
            if decision_id:
                try:
                    decision = service.runtime.decision_service.get(p, decision_id)
                except PermissionError:
                    decision_id = None
                else:
                    if decision.status == "open":
                        if decision.required_scope == "approval":
                            action = "approval"
                    else:
                        if (
                            wait
                            and decision.status == "committed"
                            and decision.chosen_option_id == "approve"
                        ):
                            action = "apply_approved_change"
                        decision_id = None
        elif state.status == "needs_attention" and state.phase == "execute":
            try:
                service.verification_recovery(p, state, "assignment-preview")
            except (PermissionError, WorkConflict, WorkNotFound, ToolRejected):
                pass
            else:
                action = "resume_verification"
        elif state.status == "needs_attention" and state.phase == "verify":
            try:
                if service.verification_replay_available(p, state):
                    action = "resume_verification"
            except (PermissionError, WorkConflict, WorkNotFound, ToolRejected):
                pass
    return (
        AssignmentSummary(
            assignment_id=runs[0].pursuit_id,
            pursuit_id=state.pursuit_id,
            goal_id=state.goal_id,
            goal_version=state.goal_version,
            title=goal.desired_state if same_target else state.instruction,
            instruction=state.instruction,
            version=state.version,
            status="needs_attention" if state.blocked_on_next else state.status,
            phase=state.phase,
            wait_reason=state.wait_reason,
            current_goal=same_target,
            next_action=action,
        ),
        decision_id,
        goal,
    )


def list_assignments(
    service: "GoalPursuitCoordinator | None",
    p: PrincipalContext,
    goal: str | None,
    cursor: str | None,
) -> AssignmentPage:
    if any(value is not None and not 1 <= len(value) <= 200 for value in (goal, cursor)):
        raise ValueError("Invalid assignment listing")
    if service is None:
        return AssignmentPage()
    with service.pursuits.connect() as connection:
        rows = connection.execute(
            "SELECT pursuit_id FROM tool_execution.goal_pursuits "
            "WHERE tenant_id=%s AND principal_id=%s AND predecessor_id IS NULL "
            "AND (%s::text IS NULL OR goal_id=%s) AND (%s::text IS NULL OR pursuit_id>=%s) "
            "ORDER BY pursuit_id LIMIT 21",
            (str(p.tenant_id), str(p.principal_id), goal, goal, cursor, cursor),
        ).fetchall()
    items = []
    for (identifier,) in rows[:20]:
        try:
            runs = service.pursuits.read_lineage(p, identifier)
            state = runs[-1]
            active = (
                _read_work(service, p, state.work_id)
                if state.status in {"active", "waiting"}
                and state.phase == "execute"
                and state.work_id
                else None
            )
            summary, _, _ = _summary(service, p, runs, active=active)
            items.append(summary)
        except PermissionError:
            continue
    return AssignmentPage(items=tuple(items), next_cursor=rows[20][0] if len(rows) > 20 else None)


def _observation(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    state: GoalPursuit,
    identifier: str | None,
    goal: GoalVersion,
    *,
    assessment: GapAssessment | None = None,
) -> AssignmentObservation | None:
    if identifier is None:
        return None
    gaps = service.runtime.goal_gaps
    if assessment is None:
        assessment = gaps._store.get_assessment(p, identifier)
    if assessment is None or assessment.goal_version_id != state.goal_version:
        return None
    try:
        gaps.reauthorize_assessment(p, assessment, current=False)
    except (PermissionError, QuestionAnsweringError):
        return None
    answer = assessment.released.answer
    if answer.goal_gap is None:
        return None
    brief, achievement = answer.goal_gap.brief, answer.goal_gap.achievement
    if brief is None and achievement is None:
        return None
    if brief is not None:
        finding, basis = brief.position, brief.basis_evidence
    else:
        assert achievement is not None
        finding, basis = achievement.rationale, achievement.basis_evidence
    sources = {
        citation.handle: str(citation.evidence_id)
        for segment in answer.segments
        for citation in segment.citations
    }
    evidence_ids = tuple(sources[handle] for handle in basis)
    verification_ids: tuple[str, ...] = ()
    if state.status == "achieved" and identifier == state.assessment_id:
        committed_ids = (
            goal.operation_evidence_ids if goal.version_id == state.closure_version else ()
        )
        originals = service.runtime.evidence.get_many(
            p.tenant_id,
            tuple(dict.fromkeys((*map(EvidenceId, evidence_ids), *committed_ids))),
            p,
        )
        evidence_ids = tuple(
            dict.fromkeys(
                (
                    *evidence_ids,
                    *(
                        str(original.evidence_id)
                        for original in originals
                        if original.evidence_id in committed_ids
                    ),
                )
            )
        )
        verification_ids = tuple(
            str(original.evidence_id)
            for original in originals
            if str(original.candidate.source_instance_id).startswith("goal-work-results:")
            and json.loads(original.candidate.content).get("record_role") == "native_verification"
        )
    return AssignmentObservation(
        assessment_id=identifier,
        finding=finding,
        evidence_ids=evidence_ids,
        verification_evidence_ids=verification_ids,
    )


def _completion_approval(
    service: "GoalPursuitCoordinator", p: PrincipalContext, work_id: str | None
) -> AssignmentCompletionApproval | None:
    if work_id is None:
        return None
    # Only recover the consumed approval reference. The saved Decision and artifact
    # are separate authorized reads with their own access checks.
    with service.pursuits.connect() as connection:
        rows = connection.execute(
            "SELECT DISTINCT intent_json::jsonb->>'decision_id', intent_json::jsonb->>'version' "
            "FROM tool_execution.work_commands "
            "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s "
            "AND intent_json::jsonb->>'kind'='native_decision' LIMIT 2",
            (str(p.tenant_id), str(p.principal_id), work_id),
        ).fetchall()
    if len(rows) != 1 or not rows[0][0]:
        return None
    decision_id, version = rows[0]
    try:
        decision = service.runtime.decision_service.get(p, decision_id)
    except PermissionError:
        return None
    if (
        str(decision.version) != version
        or decision.required_scope != "approval"
        or decision.status != "committed"
        or decision.chosen_option_id != "approve"
    ):
        return None
    return AssignmentCompletionApproval(decision_id=decision_id, version=decision.version)


def read_assignment(
    service: "GoalPursuitCoordinator | None", p: PrincipalContext, identifier: str
) -> AssignmentDetail:
    if service is None:
        raise WorkNotFound("Assignments unavailable")
    with service.runtime.answering.authorization_boundary():
        return _read_assignment(service, p, identifier)


def _read_assignment(
    service: "GoalPursuitCoordinator",
    p: PrincipalContext,
    identifier: str,
) -> AssignmentDetail:
    runs = service.pursuits.read_lineage(p, identifier)
    state = runs[-1]
    current = _current_work_id(state)
    active = _read_work(service, p, current) if current is not None else None
    assignment, decision_id, goal = _summary(service, p, runs, active=active)
    assessment = None
    criteria: tuple[AssignmentCriterion, ...] = ()
    if assignment.current_goal and goal.success_criteria:
        from fyralis.app import review_criteria

        statuses: dict[str, str] = {}
        if state.assessment_id is not None and state.status != "achieved":
            gaps = service.runtime.goal_gaps
            assessment = gaps._store.get_assessment(p, state.assessment_id)
            if assessment is not None:
                try:
                    gaps.reauthorize_assessment(p, assessment, current=True)
                    statuses, _, _ = review_criteria(service, p, state, goal, assessment)
                except (PermissionError, QuestionAnsweringError):
                    pass
        criteria = tuple(
            AssignmentCriterion(
                key=criterion.key,
                statement=criterion.statement,
                assessment="satisfied"
                if state.status == "achieved"
                else cast(
                    Literal["unreviewed", "satisfied", "unsatisfied", "blocked", "unknown"],
                    statuses.get(criterion.key, "unreviewed"),
                ),
            )
            for criterion in goal.success_criteria
        )
    run_ids = [run.pursuit_id for run in runs]
    reserved_ids = [run.work_id for run in runs if run.phase == "handoff" and run.work_id]
    with service.pursuits.connect() as connection:
        rows = connection.execute(
            "SELECT work_id FROM tool_execution.work WHERE tenant_id=%s AND principal_id=%s "
            "AND frame_json::jsonb->'request'->'goal_step'->>'pursuit_id'=ANY(%s) "
            "AND work_id<>ALL(%s) ORDER BY created_at,work_id LIMIT 51",
            (
                str(p.tenant_id),
                str(p.principal_id),
                run_ids,
                reserved_ids,
            ),
        ).fetchall()
    jobs = []
    job_ids = dict.fromkeys([*(row[0] for row in rows[:50]), current, state.inherited_work_id])
    for job_id in job_ids:
        if job_id is None:
            continue
        job = active if job_id == current else _read_work(service, p, job_id)
        if job and job.request.goal_step and job.request.goal_step.pursuit_id in run_ids:
            jobs.append(job)
    active = next((job for job in jobs if job.request.command_id == current), None)
    first = jobs[0].request.goal_step if jobs else None
    saved_change_awaiting_check = (
        active is None
        and current is not None
        and assignment.current_goal
        and state.status == "needs_attention"
        and state.phase == "execute"
        and _saved_change_awaiting_check(service, p, state, current)
    )
    baseline_id = first.assessment_id if first else None
    if saved_change_awaiting_check and baseline_id is None:
        baseline_id = state.assessment_id
    observation = (
        None
        if saved_change_awaiting_check
        or (
            state.status == "needs_attention"
            and state.wait_reason == "goal_achievement_evidence_missing"
        )
        else _observation(
            service,
            p,
            state,
            state.assessment_id,
            goal,
            assessment=assessment,
        )
    )
    completion_work = current or state.inherited_work_id
    completion_approval = (
        _completion_approval(service, p, completion_work)
        if state.status == "achieved"
        and observation is not None
        and completion_work not in {job.request.command_id for job in jobs}
        else None
    )
    handoff_step = None
    if (
        assignment.current_goal
        and state.phase == "handoff"
        and state.status in {"active", "needs_attention"}
        and state.step is not None
        and state.step.next_run_id == state.next_run_id
    ):
        try:
            proposal, action = service._next(p, state, current=False)
        except (PermissionError, WorkConflict):
            pass
        else:
            if proposal.proposal_digest == state.step.proposal_digest and service._executable_next(
                action
            ):
                handoff_step = service._step_statement(action)
    blocker = None
    can_resume = False
    if state.blocked_on_next:
        blocker = AssignmentBlocker(
            reason=observation.finding
            if observation is not None
            else ("No available next step can establish the remaining Goal conditions."),
            resolution=state.message
            or (
                "Provide a current result for the unresolved Goal conditions, "
                "or connect a tool that can establish it."
            ),
        )
    elif state.wait_reason == "goal_achievement_evidence_missing":
        blocker = AssignmentBlocker(
            reason="The remaining Goal condition needs independent evidence.",
            resolution=state.message or "Provide a verified result for the remaining condition.",
        )
    elif state.phase == "close" and state.wait_reason == "GoalDeclarationDenied":
        blocker = AssignmentBlocker(
            reason="Closing this goal requires authorization from its owner.",
            resolution="Someone authorized to confirm outcomes for the goal\u2019s owner needs to close it.",
        )
    elif (
        state.status == "needs_attention"
        and state.failure
        and state.failure.kind == "authority"
        and state.failure.recovery is None
    ):
        try:
            service.authorize_pursuit(p, state)
            service.pursuits.require_resume_capacity(state)
        except GoalPursuitAuthorityError as error:
            blocker = AssignmentBlocker(
                reason=str(error),
                resolution=(
                    "Open the current goal to review the next step."
                    if error.error_code == "pursuit_authority_goal"
                    else "Ask your workspace administrator to review the assignment\u2019s Work access."
                ),
            )
        except PermissionError:
            blocker = AssignmentBlocker(
                reason="Fyralis could not verify access required for the current step.",
                resolution="Ask your workspace administrator to review the assignment\u2019s Work access.",
            )
        except PursuitStopped as error:
            blocker = AssignmentBlocker(
                reason="Work access is available, and this assignment still needs attention.",
                resolution=str(error),
            )
        else:
            can_resume = assignment.current_goal
            blocker = AssignmentBlocker(
                reason="This assignment stopped because its Work access changed.",
                resolution="Current access checks pass. You can resume this assignment.",
            )
    elif (
        state.status == "needs_attention"
        and state.phase == "handoff"
        and state.wait_reason == "WorkConflict"
        and state.message == "Current host admission is absent."
    ):
        blocker = AssignmentBlocker(
            reason="Your workspace administrator needs to authorize this step.",
            resolution="No action is needed from you.",
        )
    elif (
        saved_change_awaiting_check
        and state.failure is not None
        and state.failure.kind == "capacity"
    ):
        blocker = AssignmentBlocker(
            reason="The independent check is still pending.",
            resolution="An authorized run with current tool access can continue from the saved change.",
        )
    question = None
    if (
        assignment.current_goal
        and state.status == "needs_attention"
        and state.phase == "handoff"
        and service._correction_capacity(state)
    ):
        try:
            target = service.reply_target(p, state.pursuit_id)
        except (PermissionError, WorkConflict):
            pass
        else:
            if target and target.version == assignment.version:
                question = target.question
    return AssignmentDetail(
        assignment=assignment,
        earlier_runs=tuple(
            AssignmentRun(pursuit_id=run.pursuit_id, number=run.admission_number, status=run.status)
            for run in runs[:-1]
        ),
        jobs=tuple(jobs),
        active_work_id=active.request.command_id if active else None,
        handoff_step=handoff_step,
        decision_id=decision_id,
        baseline=_observation(service, p, state, baseline_id, goal)
        if baseline_id != state.assessment_id or saved_change_awaiting_check
        else None,
        observation=observation,
        history_limited=len(rows) > 50,
        completion_approval=completion_approval,
        criteria=criteria,
        blocker=blocker,
        can_resume=can_resume,
        can_resume_verification=assignment.next_action == "resume_verification",
        correction_question=question,
        saved_change_awaiting_check=saved_change_awaiting_check,
    )
