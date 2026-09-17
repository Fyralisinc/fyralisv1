"""Version-specific, authorized Goal assessments over the ordinary answering path."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from datetime import datetime
from typing import Annotated, Any, Literal, cast
from uuid import uuid4

from psycopg import Connection
from pydantic import Field

from fyralis.answering import (
    GapAssessment,
    GapFrozenRequest,
    GapRefresh,
    GapWatch,
    GoalGapConflict,
    GoalGapLeaseLost,
    GroundedAnswer,
    PostgresGoalGapStore,
    QuestionAnsweringService,
    QuestionReleaseReceipt,
    QuestionRequest,
)
from fyralis.app.goal_feedback import load_feedback
from fyralis.app.goal_gap_inquiries import (
    GapInquiryAdmission,
    GapSupportingQuestion,
    admit_supporting_inquiries,
    read_inquiry_admission,
)
from fyralis.foundation import Clock, Contract, PrincipalContext, RunId, SystemClock
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop import GoalVersion, PostgresGoalStore, SemanticExecutionConfig


class GoalGapDenied(PermissionError):
    pass


class GoalGapUnavailable(RuntimeError):
    pass


class GoalGapRefreshRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]


class GoalGapStatus(Contract):
    refresh_id: str
    goal_id: str
    goal_version_id: str
    status: str
    assessment_id: str | None = None
    failure_code: str | None = None


class GoalGapRead(Contract):
    goal_version_id: str
    root_question_id: str | None = None
    assessment_id: str | None = None
    question_run_id: RunId | None = None
    text_revision_id: str | None = None
    text: str | None = None
    answer: GroundedAnswer | None = None
    assessed_at: datetime | None = None
    freshness: Literal["unassessed", "current", "stale", "unavailable"] = "unassessed"
    refresh_state: Literal["idle", "pending", "running", "failed"] = "idle"
    supporting_questions: tuple[GapSupportingQuestion, ...] = ()
    inquiry_admission: GapInquiryAdmission | None = None


class GoalWithGap(Contract):
    goal: GoalVersion
    current_gap: GoalGapRead


class GoalGapHistory(Contract):
    assessments: tuple[GoalGapRead, ...] = ()
    next_cursor: str | None = None


GoalGapAuthorizer = Callable[[PrincipalContext, GoalVersion], bool]


class GoalGapService:
    """Read permission does not itself permit spending inference or opening inquiries."""

    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        answering: QuestionAnsweringService,
        retrieval: PostgresRetrieval,
        goals: PostgresGoalStore,
        store: PostgresGoalGapStore,
        config: SemanticExecutionConfig,
        authorizer: GoalGapAuthorizer | None = None,
        reader_authorizer: GoalGapAuthorizer | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._answering = answering
        self._retrieval = retrieval
        self._goals = goals
        self._store = store
        self._config = config
        self._authorizer = authorizer
        self._reader_authorizer = reader_authorizer or authorizer
        self._clock = clock or SystemClock()

    def _current_goal(
        self, principal: PrincipalContext, goal_id: str, *, run_id: RunId | None = None
    ) -> tuple[GoalVersion, RetrievalSnapshot, int]:
        context = self._retrieval.bootstrap(
            principal.tenant_id,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=run_id or RunId("goal-gap-read:" + uuid4().hex),
                question="Read the selected pursuit " + goal_id,
            ),
        )
        selected = self._goals.load(
            principal.tenant_id, principal, context.snapshot, goal_ids=(goal_id,)
        )
        if len(selected.goals) != 1:
            raise GoalGapDenied("Goal is absent or inaccessible")
        return selected.goals[0], context.snapshot, selected.publication_sequence

    def _authorize(self, principal: PrincipalContext, goal: GoalVersion) -> None:
        if self._authorizer is None or not self._authorizer(principal, goal):
            raise GoalGapDenied("Goal gap refresh is not authorized")

    def _authorize_read(self, principal: PrincipalContext, goal: GoalVersion) -> None:
        if self._reader_authorizer is None or not self._reader_authorizer(principal, goal):
            raise GoalGapDenied("Goal gap read is not authorized")

    def request_refresh(
        self, principal: PrincipalContext, goal_id: str, command_id: str
    ) -> GoalGapStatus:
        command = GoalGapRefreshRequest(command_id=command_id)
        if not command.command_id.strip():
            raise ValueError("Refresh command ID must not be blank")
        return self._enqueue_refresh(principal, goal_id, "external:" + command.command_id)

    def request_automatic_refresh(
        self, principal: PrincipalContext, goal_id: str, command_id: str
    ) -> GoalGapStatus:
        """Host worker namespace is separate from client-controlled idempotency keys."""
        return self._enqueue_refresh(principal, goal_id, "automatic:" + command_id)

    def _enqueue_refresh(
        self, principal: PrincipalContext, goal_id: str, command_id: str
    ) -> GoalGapStatus:
        saved = self._store.get_by_command(principal, command_id)
        if saved is not None and saved.goal_id != goal_id:
            raise GoalGapConflict("Refresh command belongs to another Goal")
        goal, _, _ = self._current_goal(principal, goal_id)
        self._authorize(principal, goal)
        if saved is not None:
            return self._status(saved)
        if goal.status != "active":
            raise GoalGapConflict("Only a current active Goal can be refreshed")
        return self._status(self._store.enqueue(principal, goal, command_id))

    def inspect_refresh(
        self, principal: PrincipalContext, goal_id: str, refresh_id: str
    ) -> GoalGapStatus:
        goal, _, _ = self._current_goal(principal, goal_id)
        self._authorize_read(principal, goal)
        refresh = self._store.get_refresh(principal, refresh_id)
        if refresh is None or refresh.goal_id != goal_id:
            raise GoalGapDenied("Refresh is absent or inaccessible")
        return self._status(refresh)

    def refresh(self, principal: PrincipalContext, goal_id: str, command_id: str) -> GoalGapStatus:
        """Synchronous host convenience; HTTP queues work through request_refresh instead."""
        requested = self.request_refresh(principal, goal_id, command_id)
        return self.run_refresh(principal, requested.refresh_id)

    def run_refresh(self, principal: PrincipalContext, refresh_id: str) -> GoalGapStatus:
        refresh = self._store.get_refresh(principal, refresh_id)
        if refresh is None:
            raise GoalGapDenied("Refresh is absent or inaccessible")
        goal, _, _ = self._current_goal(principal, refresh.goal_id)
        self._authorize(principal, goal)
        if refresh.status in {"completed", "obsolete", "indeterminate"}:
            if refresh.assessment_id is not None:
                assessment = self._store.get_assessment(principal, refresh.assessment_id)
                if assessment is None:
                    raise GoalGapUnavailable("Assessment receipt is unavailable")
                # This returns the caller's scoped execution status, never cached answer
                # text. Answer/history endpoints independently authorize the full closure.
            return self._status(refresh)
        lease = self._store.claim(principal, refresh.refresh_id)
        if lease is None:
            current = self._store.get_refresh(principal, refresh.refresh_id)
            assert current is not None
            return self._status(current)
        try:
            refresh = self._store.get_refresh(principal, lease.refresh_id)
            assert refresh is not None
            frozen = refresh.frozen_request
            if frozen is None:
                change_snapshot = self._store.capture_change_snapshot()
                run_id = RunId("goal-gap:" + refresh.canonical_refresh_id)
                goal, snapshot, publication = self._current_goal(
                    principal, refresh.goal_id, run_id=run_id
                )
                if goal.version_id != refresh.goal_version_id or goal.status != "active":
                    return self._status(self._store.fail(principal, lease, code="goal_changed"))
                self._authorize(principal, goal)
                assessed_at = self._clock.now()
                feedback, feedback_inputs = load_feedback(
                    self._connect, self._answering, principal, goal.goal_id
                )
                request = QuestionRequest(
                    goal_feedback_context=feedback if feedback.episodes else None,
                    goal_feedback_inputs=feedback_inputs,
                    tenant_id=principal.tenant_id,
                    question_run_id=run_id,
                    principal=principal,
                    question=self._question(goal, assessed_at),
                    goal_id=goal.goal_id,
                    goal_publication_sequence=publication,
                    snapshot=snapshot,
                    config=self._config.model_copy(
                        update={
                            "goal_gap": True,
                            "max_search_rounds": min(self._config.max_search_rounds, 2),
                        }
                    ),
                )
                frozen = GapFrozenRequest(
                    change_snapshot=change_snapshot,
                    question_request=request,
                    expected_goal_version_id=goal.version_id,
                    assessed_at=assessed_at,
                    prior_assessment_id=lease.prior_assessment_id,
                    captured_generation=lease.requested_generation,
                    versions={
                        "gap": "goal-gap-v2",
                        "prompt": request.config.prompt_version,
                        "protocol": request.config.protocol_version,
                    },
                )
                refresh = self._store.freeze(principal, lease, frozen)
                assert refresh.frozen_request is not None
                frozen = refresh.frozen_request
            released = self._answering.ask_with_receipt(frozen.question_request)
            current_goal, _, _ = self._current_goal(principal, refresh.goal_id)
            self._authorize(principal, current_goal)
            self._answering.reauthorize(principal, released)
            assessed_goal = next(
                item
                for item in released.receipt.goal_history
                if item.version_id == released.answer.goal_version_id
            )
            watches = self._watches(assessed_goal, released.receipt)
            text_revision_id = None
            if frozen.prior_assessment_id is not None:
                prior = self._store.get_assessment(principal, frozen.prior_assessment_id)
                if prior is not None:
                    # Exact text equality is a safe sufficient no-churn test. Support/coverage
                    # still belong to the new released receipt, never copied from the old one.
                    old_text = tuple(s.text for s in prior.released.answer.segments)
                    new_text = tuple(s.text for s in released.answer.segments)
                    if old_text == new_text:
                        text_revision_id = prior.text_revision_id
            details = released.answer.goal_gap
            next_due_at = None if details is None else details.next_review_at
            if next_due_at is not None and next_due_at <= self._clock.now():
                next_due_at = None
            with self._connect() as connection, connection.transaction():

                @contextmanager
                def borrowed() -> Iterator[Connection[Any]]:
                    yield connection

                # Registration catches changes outside the earlier Goal scope that committed
                # after the pre-bootstrap database snapshot, even if already dispatched.
                from fyralis.app.goal_gap_worker import GoalGapChangeRouter

                publication_store = PostgresGoalGapStore(borrowed, clock=self._clock)
                publication_store.add_watches(
                    principal,
                    lease.view_id,
                    watches,
                    change_snapshot=frozen.change_snapshot,
                )
                router = GoalGapChangeRouter(borrowed)
                router.deliver(principal, limit=1024, view_id=lease.view_id)
                if router.has_pending_deliveries(principal, lease.view_id):
                    raise GoalGapConflict("Gap change catch-up exceeds publication budget")
                assessment = publication_store.publish(
                    principal,
                    lease,
                    released,
                    watches=watches,
                    text_revision_id=text_revision_id,
                    next_due_at=next_due_at,
                )
                if assessment.outcome == "published":
                    admission = admit_supporting_inquiries(
                        borrowed,
                        principal,
                        assessment,
                        config=self._config,
                        clock=self._clock,
                    )
                    publication_store.add_watches(
                        principal,
                        assessment.view_id,
                        tuple(
                            GapWatch(kind="investigation", key=item.investigation_id)
                            for item in admission.questions
                        ),
                        change_snapshot=frozen.change_snapshot,
                    )
                    router.deliver(principal, limit=1024, view_id=lease.view_id)
                    if router.has_pending_deliveries(principal, lease.view_id):
                        raise GoalGapConflict("Inquiry catch-up exceeds publication budget")
        except Exception as error:
            # The semantic journal owns provider recovery. Never silently restart an ambiguous
            # in-flight inference; retain a safe code without exposing inputs in the HTTP surface.
            code = type(error).__name__
            with suppress(GoalGapLeaseLost):
                self._store.fail(
                    principal,
                    lease,
                    code=code,
                    indeterminate=getattr(error, "error_code", None)
                    == "provider_call_indeterminate",
                )
            raise
        result = self._store.get_refresh(principal, refresh_id)
        assert result is not None
        return self._status(result)

    def get(self, principal: PrincipalContext, goal_id: str) -> GoalWithGap:
        goal, _, _ = self._current_goal(principal, goal_id)
        self._authorize_read(principal, goal)
        view = self._store.get_view(principal, goal.version_id)
        if view is None:
            return GoalWithGap(goal=goal, current_gap=GoalGapRead(goal_version_id=goal.version_id))
        assessment = (
            None
            if view.latest_assessment_id is None
            else self._store.get_assessment(principal, view.latest_assessment_id)
        )
        dirty = view.completed_generation < view.requested_generation
        refresh_state: Literal["idle", "pending", "running", "failed"] = (
            "pending" if dirty else "idle"
        )
        latest = self._store.latest_refresh(principal, view.view_id)
        if latest is not None and dirty:
            if latest.status == "running":
                refresh_state = "running"
            elif latest.status in {"failed", "indeterminate"}:
                refresh_state = "failed"
        if assessment is None:
            return GoalWithGap(
                goal=goal,
                current_gap=GoalGapRead(
                    goal_version_id=goal.version_id,
                    root_question_id=view.root_id,
                    refresh_state=refresh_state,
                ),
            )
        try:
            self._answering.reauthorize(principal, assessment.released)
        except Exception:
            return GoalWithGap(
                goal=goal,
                current_gap=GoalGapRead(
                    goal_version_id=goal.version_id,
                    root_question_id=view.root_id,
                    freshness="unavailable",
                    refresh_state=refresh_state,
                ),
            )
        return GoalWithGap(
            goal=goal,
            current_gap=self._assessment_read(
                assessment,
                freshness="stale" if dirty or goal.status != "active" else "current",
                refresh_state=refresh_state,
            ),
        )

    def history(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        cursor: str | None = None,
        limit: int = 32,
    ) -> GoalGapHistory:
        goal, _, _ = self._current_goal(principal, goal_id)
        self._authorize_read(principal, goal)
        page = self._store.history(principal, goal_id, before_assessment_id=cursor, limit=limit)
        items = []
        for assessment in page.assessments:
            try:
                self._answering.reauthorize(principal, assessment.released)
            except Exception:
                continue
            items.append(self._assessment_read(assessment, freshness="stale"))
        return GoalGapHistory(assessments=tuple(items), next_cursor=page.next_assessment_id)

    @staticmethod
    def _status(refresh: GapRefresh) -> GoalGapStatus:
        return GoalGapStatus(
            refresh_id=refresh.refresh_id,
            goal_id=refresh.goal_id,
            goal_version_id=refresh.goal_version_id,
            status=refresh.status,
            assessment_id=refresh.assessment_id,
            failure_code=refresh.failure_code,
        )

    def _assessment_read(
        self,
        assessment: GapAssessment,
        *,
        freshness: Literal["current", "stale"],
        refresh_state: Literal["idle", "pending", "running", "failed"] = "idle",
    ) -> GoalGapRead:
        answer = assessment.released.answer
        admission = read_inquiry_admission(
            cast(Any, self._connect),
            assessment.released.receipt.request.principal,
            assessment.assessment_id,
        )
        return GoalGapRead(
            supporting_questions=admission.questions,
            inquiry_admission=admission,
            goal_version_id=assessment.goal_version_id,
            root_question_id=assessment.root_id,
            assessment_id=assessment.assessment_id,
            question_run_id=answer.question_run_id,
            text_revision_id=assessment.text_revision_id,
            text="\n".join(segment.text for segment in answer.segments),
            answer=answer,
            assessed_at=assessment.assessed_at,
            freshness=freshness,
            refresh_state=refresh_state,
        )

    @staticmethod
    def _question(goal: GoalVersion, assessed_at: datetime) -> str:
        return (
            "Assess the selected pursuit as of " + assessed_at.isoformat() + ". "
            "What currently stands between present reality and this desired outcome? "
            "Give a concise cited explanation of remaining conditions, supported obstacles, "
            "and consequential unknowns. Search original Evidence before answering. "
            "Distinguish actual outcomes, forecasts, promises and desired outcomes. "
            "Frame scheduled future checks prospectively; do not infer their outcome "
            "or rule out a separately evidenced earlier replacement. "
            "Do not invent a cause, success threshold, deadline or achievement, and do not "
            "recommend actions or change intent. An absence of observation is not a blocker. "
            "Keep approval, observation and occurrence separate: absent approval proves "
            "neither occurrence nor nonoccurrence. State only the supported approval status; "
            "leave occurrence unknown unless separate Evidence establishes it. "
            "Where useful propose at most three material supporting inquiries, identifying "
            "what information would resolve each and why it could change this assessment. "
            "The desired outcome is: " + goal.desired_state
        )

    @staticmethod
    def _watches(goal: GoalVersion, receipt: QuestionReleaseReceipt) -> tuple[GapWatch, ...]:
        values = {("goal", goal.goal_id)}
        values.update(("object", str(value)) for value in goal.grounded_object_ids)
        values.add(("object", str(goal.owner_object_id)))
        values.update(("evidence", str(value)) for value in receipt.evidence_ids)
        values.update(("object", str(value)) for value in receipt.object_ids)
        values.update(("state_entry", str(value)) for value in receipt.state_entry_ids)
        values.update(("investigation", str(value)) for value in receipt.investigation_ids)
        return tuple(
            GapWatch.model_validate({"kind": kind, "key": key}) for kind, key in sorted(values)
        )
