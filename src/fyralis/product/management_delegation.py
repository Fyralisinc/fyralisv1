"""Read personally authorized native assignments for the Management workspace."""

from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

from fyralis.answering.product_requests import PostgresProductRequests
from fyralis.app.decisions import DecisionService
from fyralis.app.workflow_authoring import WorkflowAuthoringService
from fyralis.app.workflow_authoring_store import AuthoringNotFound
from fyralis.execution import (
    AskPreparationContext,
    PreparationCommand,
    WorkConflict,
    WorkFrame,
    WorkNotFound,
    WorkService,
)
from fyralis.execution.runner import completion_satisfied
from fyralis.foundation import Contract, ObjectId, PrincipalContext
from fyralis.product.work_assignments import list_assignments, read_assignment

if TYPE_CHECKING:
    from fyralis.app.company_work_installation import CompanyWorkInstallation

State = Literal[
    "queued",
    "running",
    "active",
    "waiting",
    "paused",
    "needs_attention",
    "completed",
    "achieved",
    "failed",
    "cancelled",
]
WaitKind = Literal["human", "external", "source", "verification", "other"]


class DelegationItem(Contract):
    id: str
    kind: Literal["work", "goal_assignment"]
    title: str
    instruction: str
    requested_by: str
    status: State
    work_id: str | None = None
    goal_id: str | None = None
    request_id: str | None = None
    thread_id: str | None = None
    deadline: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    wait_kind: WaitKind | None = None
    next_action: str | None = None
    needs_my_input: bool = False
    verified: bool = False


class DelegationCounts(Contract):
    open: int
    needs_my_input: int
    waiting: int
    verified: int


class ManagementDelegationPage(Contract):
    scope: Literal["personal"] = "personal"
    as_of: datetime
    items: tuple[DelegationItem, ...]
    counts: DelegationCounts
    next_work_cursor: str | None
    next_goal_cursor: str | None


def management_delegation_available(
    principal: PrincipalContext,
    work: WorkService | None,
    requests: PostgresProductRequests | None,
    *,
    installation: "CompanyWorkInstallation | None" = None,
    workflow: WorkflowAuthoringService | None = None,
    can_start: bool = False,
) -> bool:
    if work is None or requests is None or getattr(installation, "import_targets", None):
        return False
    if can_start and not work.saved_reads_only and installation is not None:
        command_id = "management-work-availability"
        try:
            allowed = installation.preparation.authority(
                principal,
                PreparationCommand(
                    command_id=command_id,
                    instruction="Check availability of native Work preparation.",
                    outcome="Check availability of native Work preparation.",
                    context=AskPreparationContext(question_run_id=command_id),
                ),
            )
        except PermissionError:
            allowed = None
        if allowed and allowed.deadline > work.runner.clock.now() and allowed.max_tool_calls:
            granted = work.runner.dispatcher.discover(principal, refs=frozenset(allowed.tools))
            if any(allowed.resource_ids.intersection(tool.resource_ids) for tool in granted):
                return True

    work_cursor = None
    while True:
        origins, work_cursor = requests.management_work_origins(principal, cursor=work_cursor)
        if any(_read_delegated_work(principal, work, workflow, origin) for origin in origins):
            return True
        if work_cursor is None:
            break
    goal_cursor = None
    while True:
        page = list_assignments(work.goal_pursuit_service, principal, None, goal_cursor)
        if page.items or page.next_cursor is None:
            return bool(page.items)
        goal_cursor = page.next_cursor


def _read_delegated_work(
    principal: PrincipalContext,
    work: WorkService,
    workflow: WorkflowAuthoringService | None,
    origin: dict[str, Any],
) -> WorkFrame | None:
    work_id = origin["request_id"]
    try:
        if origin["receipt_work_id"] != work_id:
            if workflow is None or not origin["authoring_id"]:
                return None
            prepared = workflow.read(principal, origin["authoring_id"])
            if (
                prepared["trial_work_id"] != work_id
                or prepared["method"] is None
                or prepared["draft"] is not None
            ):
                return None
        frame = work.read_saved(principal, work_id)
    except (PermissionError, WorkNotFound, AuthoringNotFound):
        return None
    # Its native root assignment represents the whole pursuit.
    return frame if frame.request.goal_step is None else None


def read_management_delegations(
    principal: PrincipalContext,
    work: WorkService,
    requests: PostgresProductRequests,
    *,
    workflow: WorkflowAuthoringService | None = None,
    decisions: DecisionService | None = None,
    actor: ObjectId | None = None,
    work_cursor: str | None = None,
    goal_cursor: str | None = None,
) -> ManagementDelegationPage:
    if work_cursor is not None and goal_cursor is not None:
        raise ValueError("Page Work or Goal assignments one at a time")
    now = work.runner.clock.now()
    requester = str(principal.principal_id)
    items: list[DelegationItem] = []
    waiting_decisions: set[str] | None = None

    def is_my_decision(decision_id: str | None) -> bool:
        nonlocal waiting_decisions
        if not decision_id or actor is None or decisions is None or work.saved_reads_only:
            return False
        if waiting_decisions is None:
            waiting_decisions = {
                item.item_id
                for item in decisions.waiting_on_you(
                    principal,
                    actor_object_id=actor,
                ).items
            }
        return decision_id in waiting_decisions

    next_work = next_goal = None
    if goal_cursor is None:
        origins, next_work = requests.management_work_origins(principal, cursor=work_cursor)
        for origin in origins:
            work_id = origin["request_id"]
            frame = _read_delegated_work(principal, work, workflow, origin)
            if frame is None:
                continue
            wait = frame.wait if frame.status == "waiting" else None
            my_input = bool(
                wait
                and wait.reason == "human_decision"
                and wait.expires_at > now
                and frame.request.deadline > now
                and not work.saved_reads_only
                and work.authorize(principal, frame.request)
                and (wait.native_decision_id is None or is_my_decision(wait.native_decision_id))
            )
            next_action = wait.question if wait else None
            if frame.status == "needs_attention" and frame.messages:
                next_action = frame.messages[-1]
            elif frame.status == "running" and frame.active_step_key and frame.plan_history:
                next_action = next(
                    (
                        step.action
                        for step in frame.plan_history[-1].steps
                        if step.key == frame.active_step_key
                    ),
                    None,
                )
            items.append(
                DelegationItem(
                    id=work_id,
                    kind="work",
                    title=frame.request.outcome,
                    instruction=origin["instruction"],
                    requested_by=requester,
                    status=frame.status,
                    work_id=work_id,
                    request_id=origin["request_id"],
                    thread_id=origin["thread_id"],
                    goal_id=frame.request.goal_id,
                    deadline=frame.request.deadline,
                    created_at=origin["created_at"],
                    updated_at=origin["updated_at"],
                    wait_kind=("human" if wait.reason == "human_decision" else "external")
                    if wait
                    else ("other" if frame.status == "needs_attention" else None),
                    next_action=next_action,
                    needs_my_input=my_input,
                    verified=frame.status == "completed"
                    and completion_satisfied(frame, frame.completion_commands),
                )
            )

    coordinator = work.goal_pursuit_service
    if work_cursor is None and coordinator is not None:
        assignments = list_assignments(coordinator, principal, None, goal_cursor)
        next_goal = assignments.next_cursor
        for assignment in assignments.items:
            try:
                detail = read_assignment(coordinator, principal, assignment.assignment_id)
                original = coordinator.pursuits.read_lineage(principal, assignment.assignment_id)[0]
            except (PermissionError, WorkNotFound):
                continue
            # Read the coherent detail rather than retaining status from an earlier version.
            assignment = detail.assignment
            ask = None
            try:
                origin = requests.read(principal, original.command_id)
                receipt = (origin["message_receipt"] or {}).get("goal_pursuit") or {}
                if receipt.get("pursuit_id") == assignment.assignment_id:
                    ask = origin
            except PermissionError:
                pass  # A Goal can be explicitly assigned from its native control as well.
            question = None
            if assignment.status == "needs_attention" and not work.saved_reads_only:
                try:
                    target = coordinator.reply_target(principal, assignment.pursuit_id)
                except (PermissionError, WorkConflict, WorkNotFound):
                    target = None
                if target is not None and target.version == assignment.version:
                    question = target.question
            status = assignment.status
            reason = assignment.wait_reason
            wait_kind: WaitKind | None = None
            if status in {"waiting", "paused", "needs_attention"}:
                if question or detail.decision_id or reason == "owner_choice":
                    wait_kind = "human"
                elif reason == "external_event":
                    wait_kind = "external"
                elif reason == "goal_achievement_evidence_missing" or assignment.phase == "verify":
                    wait_kind = "verification"
                elif reason == "observation":
                    wait_kind = "source"
                else:
                    wait_kind = "other"
            items.append(
                DelegationItem(
                    id=assignment.assignment_id,
                    kind="goal_assignment",
                    title=assignment.title,
                    instruction=original.instruction,
                    requested_by=requester,
                    status=status,
                    work_id=detail.active_work_id,
                    goal_id=assignment.goal_id,
                    request_id=ask["request_id"] if ask else None,
                    thread_id=ask["question_request"].get("thread_id") if ask else None,
                    created_at=ask["created_at"] if ask else None,
                    wait_kind=wait_kind,
                    next_action=question
                    or (detail.blocker.reason if detail.blocker else detail.handoff_step),
                    needs_my_input=bool(question or is_my_decision(detail.decision_id)),
                    verified=bool(
                        status == "achieved"
                        and detail.observation
                        and detail.observation.verification_evidence_ids
                    ),
                )
            )
    terminal = {"completed", "achieved", "failed", "cancelled"}
    return ManagementDelegationPage(
        as_of=now,
        items=tuple(items),
        counts=DelegationCounts(
            open=sum(row.status not in terminal for row in items),
            needs_my_input=sum(row.needs_my_input for row in items),
            waiting=sum(row.wait_kind is not None for row in items),
            verified=sum(row.verified for row in items),
        ),
        next_work_cursor=next_work,
        next_goal_cursor=next_goal,
    )
