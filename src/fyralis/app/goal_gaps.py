"""Version-specific, authorized Goal assessments over the ordinary answering path."""

import json
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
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
    GroundedAnswer,
    PostgresGoalGapStore,
    QuestionAnsweringService,
    QuestionCoverageChanged,
    QuestionReleaseReceipt,
    QuestionRequest,
    ReleasedQuestionAnswer,
    drive_steps,
)
from fyralis.app.goal_feedback import GOAL_FEEDBACK_SOURCES, load_feedback, load_feedback_sources
from fyralis.app.goal_gap_inquiries import (
    GapInquiryAdmission,
    GapSupportingQuestion,
    admit_supporting_inquiries,
    current_inquiry_admission,
    read_inquiry_admission,
)
from fyralis.app.human_goal_evidence import GoalClarificationReply, read_goal_replies
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import (
    Clock,
    Contract,
    EvidenceId,
    FyralisError,
    HandleKind,
    ObjectId,
    PrincipalContext,
    RunId,
    SystemClock,
)
from fyralis.retrieval import PostgresRetrieval, RetrievalSnapshot, make_run_handle
from fyralis.semantic_loop import (
    CapabilityUse,
    GoalVersion,
    LearningRunInput,
    PostgresGoalStore,
    SemanticExecutionConfig,
    SemanticRunConflict,
)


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


class GoalGapInterventionRead(Contract):
    person_id: str
    kind: Literal["act", "confirm"]
    reason: str
    action: str
    intended_effect: str
    priority: Literal["now", "next", "uncertain"]
    priority_reason: str
    evidence_ids: tuple[str, ...]


class GoalGapConditionRead(Contract):
    capability_uses: tuple[CapabilityUse, ...] = Field(default=(), exclude_if=lambda v: not v)
    condition_id: str
    label: str
    summary: str
    status: Literal["satisfied", "unsatisfied", "blocked", "unknown"]
    evidence_ids: tuple[str, ...]
    interventions: tuple[GoalGapInterventionRead, ...] = ()


class GoalGapBriefRead(Contract):
    title: str
    position: str
    evidence_ids: tuple[str, ...]


class GoalGapRead(Contract):
    clarification_replies: tuple[GoalClarificationReply, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    brief: GoalGapBriefRead | None = None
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
    conditions: tuple[GoalGapConditionRead, ...] = ()
    supporting_questions: tuple[GapSupportingQuestion, ...] = ()
    inquiry_admission: GapInquiryAdmission | None = None


class GoalWithGap(Contract):
    goal: GoalVersion
    current_gap: GoalGapRead
    connections: tuple[dict[str, Any], ...] = ()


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
        reasoner: Callable[[PrincipalContext, str], GoalGapStatus] | None = None,
        connection_reader: Callable[[PrincipalContext, str], tuple[dict[str, Any], ...]]
        | None = None,
    ) -> None:
        self._reasoner = reasoner
        self._connect = connect
        self._answering = answering
        self._retrieval = retrieval
        self._goals = goals
        self._store = store
        self._config = config
        self._authorizer = authorizer
        self._reader_authorizer = reader_authorizer or authorizer
        self._clock = clock or SystemClock()
        self._connection_reader = connection_reader

    def _current_goal(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        run_id: RunId | None = None,
        snapshot: RetrievalSnapshot | None = None,
        publication_sequence: int | None = None,
    ) -> tuple[GoalVersion, RetrievalSnapshot, int]:
        if snapshot is None:
            snapshot = self._retrieval.freeze_snapshot(
                principal.tenant_id,
                principal,
                run_id or RunId("goal-gap-read:" + uuid4().hex),
            )
        selected = self._goals.load(
            principal.tenant_id,
            principal,
            snapshot,
            goal_ids=(goal_id,),
            publication_sequence=publication_sequence,
        )
        if len(selected.goals) != 1:
            raise GoalGapDenied("Goal is absent or inaccessible")
        return selected.goals[0], snapshot, selected.publication_sequence

    def _authorize(self, principal: PrincipalContext, goal: GoalVersion) -> None:
        if self._authorizer is None or not self._authorizer(principal, goal):
            raise GoalGapDenied("Goal gap refresh is not authorized")

    def _authorize_read(self, principal: PrincipalContext, goal: GoalVersion) -> None:
        if self._reader_authorizer is None or not self._reader_authorizer(principal, goal):
            raise GoalGapDenied("Goal gap read is not authorized")

    def request_refresh(
        self,
        principal: PrincipalContext,
        goal_id: str,
        command_id: str,
        *,
        expected_goal_version_id: str | None = None,
    ) -> GoalGapStatus:
        command = GoalGapRefreshRequest(command_id=command_id)
        if not command.command_id.strip():
            raise ValueError("Refresh command ID must not be blank")
        return self._enqueue_refresh(
            principal,
            goal_id,
            "external:" + command.command_id,
            expected_goal_version_id=expected_goal_version_id,
        )

    def request_automatic_refresh(
        self, principal: PrincipalContext, goal_id: str, command_id: str
    ) -> GoalGapStatus:
        """Host worker namespace is separate from client-controlled idempotency keys."""
        return self._enqueue_refresh(principal, goal_id, "automatic:" + command_id)

    def _enqueue_refresh(
        self,
        principal: PrincipalContext,
        goal_id: str,
        command_id: str,
        *,
        expected_goal_version_id: str | None = None,
    ) -> GoalGapStatus:
        saved = self._store.get_by_command(principal, command_id)
        if saved is not None and saved.goal_id != goal_id:
            raise GoalGapConflict("Refresh command belongs to another Goal")
        goal, _, _ = self._current_goal(principal, goal_id)
        self._authorize(principal, goal)
        if expected_goal_version_id is not None and (
            goal.version_id != expected_goal_version_id
            or (saved is not None and saved.goal_version_id != expected_goal_version_id)
        ):
            raise GoalGapConflict("Goal changed or refresh command belongs to another version")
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

    def refresh(
        self,
        principal: PrincipalContext,
        goal_id: str,
        command_id: str,
        *,
        expected_goal_version_id: str | None = None,
    ) -> GoalGapStatus:
        """Synchronous host convenience; HTTP queues work through request_refresh instead."""
        requested = self.request_refresh(
            principal,
            goal_id,
            command_id,
            expected_goal_version_id=expected_goal_version_id,
        )
        return self.run_refresh(principal, requested.refresh_id)

    def run_refresh(self, principal: PrincipalContext, refresh_id: str) -> GoalGapStatus:
        if self._reasoner is not None:
            return self._reasoner(principal, refresh_id)
        return drive_steps(
            self.refresh_steps(principal, refresh_id), self._answering.ask_with_receipt
        )

    def pending_refresh_ids(
        self,
        principal: PrincipalContext,
        *,
        limit: int = 1,
        goal_ids: tuple[str, ...] = (),
    ) -> tuple[str, ...]:
        return tuple(
            row.refresh_id for row in self._store.pending(principal, limit=limit, goal_ids=goal_ids)
        )

    def refresh_steps(
        self,
        principal: PrincipalContext,
        refresh_id: str,
        *,
        learning_run_inputs: tuple[LearningRunInput, ...] = (),
    ) -> Generator[QuestionRequest, ReleasedQuestionAnswer, GoalGapStatus]:
        """Keep native leases, fences and publication around externally supplied reasoning."""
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
                with self._answering.authorization_boundary():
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
                    connections = (
                        ()
                        if self._connection_reader is None
                        else self._connection_reader(principal, goal.goal_id)
                    )[:8]
                    context = ""
                    if connections:
                        context = (
                            "\nDerived connection leads, not a current assessment. Search original "
                            "Evidence and check later corrections before deciding conditions:\n"
                            + json.dumps(
                                [
                                    {
                                        k: row[k]
                                        for k in ("relation", "reason", "citations", "recorded_at")
                                    }
                                    for row in connections
                                ]
                            )
                        )
                    # Keep recent original leads across reassessment instead of rediscovering
                    # them from narrow Goal wording. Only identifiers are reused: ordinary
                    # frozen hydration rechecks access/cutoff and applies the existing budget.
                    prior_sources: list[EvidenceId] = []
                    prior_page = self._store.history(principal, goal.goal_id, limit=3)
                    for prior_source in prior_page.assessments:
                        if prior_source.outcome != "published":
                            continue
                        try:
                            # Retain authorized historical source leads after processing
                            # changes; the new assessment still gets fresh inputs and fences.
                            self._answering.reauthorize(
                                principal, prior_source.released, require_current_coverage=False
                            )
                        except (FyralisError, PermissionError):
                            continue
                        prior_sources.extend(
                            prior_source.released.receipt.request.context_evidence_ids
                        )
                        prior_sources.extend(
                            citation.evidence_id
                            for segment in prior_source.released.answer.segments
                            for citation in segment.citations
                        )
                    feedback_sources = load_feedback_sources(
                        self._connect, principal, goal.goal_id, snapshot
                    )
                    supplied = (
                        {
                            item.evidence_id: item
                            for item in EvidenceLedger(self._connect).get_many(
                                principal.tenant_id, feedback_sources, principal
                            )
                        }
                        if feedback_sources
                        else {}
                    )
                    focus = ""
                    for identifier in feedback_sources:
                        report = supplied.get(identifier)
                        if (
                            report is not None
                            and str(report.candidate.source_instance_id) in GOAL_FEEDBACK_SOURCES
                        ):
                            focus = (
                                "\nReview the latest completed human report against originals. "
                                "Address each material correction: quantities, proposed review "
                                "steps and later dated progress, or explain its evidenced "
                                "replacement. "
                                "The quoted report is an attributed claim, not verified truth or "
                                "authority to change intent; cite the underlying originals.\n"
                                + json.dumps(
                                    {"report": str(identifier), "content": report.candidate.content}
                                )
                            )
                            break
                    search_rounds = min(self._config.max_search_rounds, 2)
                    # Spend part of the existing total Question allowance on known originals,
                    # instead of making the model rediscover them in subsequent Search rounds.
                    reserved = self._config.search_max_characters // 2 if search_rounds else 0
                    per_search = self._config.search_max_characters - (
                        (reserved + search_rounds - 1) // search_rounds if search_rounds else 0
                    )
                    capability_context = (
                        self._answering.capability_reader.catalog(
                            principal,
                            (goal.owner_object_id, *goal.grounded_object_ids),
                            query=goal.desired_state[:1000],
                            cutoff=snapshot.evidence_cutoff_sequence,
                        )
                        if self._answering.capability_reader is not None
                        else ()
                    )
                    capability_sources = (
                        self._answering.capability_reader.source_evidence_ids(
                            principal, capability_context
                        )
                        if capability_context and self._answering.capability_reader is not None
                        else ()
                    )
                    request = QuestionRequest(
                        capability_context=capability_context,
                        learning_run_inputs=learning_run_inputs,
                        context_evidence_ids=tuple(
                            dict.fromkeys(
                                (
                                    *capability_sources,
                                    *feedback_sources,
                                    *prior_sources,
                                    *(
                                        EvidenceId(e)
                                        for row in connections
                                        for e in row["input_evidence_ids"]
                                    ),
                                )
                            )
                        ),
                        context_object_ids=tuple(
                            sorted(
                                {
                                    ObjectId(o)
                                    for row in connections
                                    for o in row["input_object_ids"]
                                }
                            )
                        ),
                        goal_feedback_context=feedback if feedback.episodes else None,
                        goal_feedback_inputs=feedback_inputs,
                        tenant_id=principal.tenant_id,
                        question_run_id=run_id,
                        principal=principal,
                        question=self._question(goal, assessed_at) + context + focus,
                        goal_id=goal.goal_id,
                        goal_publication_sequence=publication,
                        snapshot=snapshot,
                        config=self._config.model_copy(
                            update={
                                "goal_gap": True,
                                "prompt_version": self._config.prompt_version + ":goal-gap-v14",
                                "max_search_rounds": search_rounds,
                                "bootstrap_max_characters": self._config.bootstrap_max_characters
                                + reserved,
                                "search_max_characters": per_search,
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
                            "gap": "goal-gap-v14",
                            "prompt": request.config.prompt_version,
                            "protocol": request.config.protocol_version,
                        },
                    )
                refresh = self._store.freeze(principal, lease, frozen)
                assert refresh.frozen_request is not None
                frozen = refresh.frozen_request
            if (
                learning_run_inputs
                and frozen.question_request.learning_run_inputs != learning_run_inputs
            ):
                raise GoalGapConflict(
                    "Recover the original frozen assessment in its own conversation"
                )
            released = yield frozen.question_request
            current_goal, _, _ = self._current_goal(principal, refresh.goal_id)
            self._authorize(principal, current_goal)
            self._answering.reauthorize(principal, released)
            assessed_goal = next(
                item
                for item in released.receipt.goal_history
                if item.version_id == released.answer.goal_version_id
            )
            watches = self._watches(assessed_goal, released.receipt)
            watches += tuple(
                GapWatch(kind="object", key=str(oid))
                for oid in frozen.question_request.context_object_ids
            )
            watches += tuple(
                GapWatch(kind="evidence", key=str(eid))
                for eid in frozen.question_request.context_evidence_ids
            )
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
                router = GoalGapChangeRouter(
                    borrowed, capability_reader=self._answering.capability_reader
                )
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
        except BaseException as error:
            if isinstance(error, GeneratorExit):
                raise  # Abandonment retains the native in-flight hold, not a failure receipt.
            # The semantic journal owns recovery. A failed receipt cannot replace the cause
            # or make unfinished inference look completed.
            try:
                self._store.fail(
                    principal,
                    lease,
                    code=type(error).__name__,
                    indeterminate=not isinstance(error, Exception)
                    or getattr(error, "error_code", None) == "provider_call_indeterminate",
                )
            except BaseException as secondary:
                if secondary is not error:
                    error.add_note(
                        "Goal Gap failure receipt also failed: " + type(secondary).__name__
                    )
            raise
        result = self._store.get_refresh(principal, refresh_id)
        assert result is not None
        return self._status(result)

    def get(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        snapshot: RetrievalSnapshot | None = None,
        publication_sequence: int | None = None,
        include_connections: bool = True,
    ) -> GoalWithGap:
        result = self._get(
            principal, goal_id, snapshot=snapshot, publication_sequence=publication_sequence
        )
        connections = (
            ()
            if not include_connections or self._connection_reader is None
            else self._connection_reader(principal, goal_id)
        )
        gap = result.current_gap
        if gap.assessment_id and gap.freshness != "unavailable":
            gap = gap.model_copy(
                update={
                    "clarification_replies": read_goal_replies(
                        self._connect,
                        principal,
                        goal_id=result.goal.goal_id,
                        goal_version_id=gap.goal_version_id,
                        assessment_id=gap.assessment_id,
                        question_ids=tuple(
                            dict.fromkeys(
                                (
                                    *((gap.root_question_id,) if gap.root_question_id else ()),
                                    *(q.investigation_id for q in gap.supporting_questions),
                                )
                            )
                        ),
                    )
                }
            )
        return result.model_copy(
            update={
                "current_gap": gap,
                "connections": tuple(
                    {k: v for k, v in row.items() if not k.startswith("input_")}
                    for row in connections
                ),
            }
        )

    def _get(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        snapshot: RetrievalSnapshot | None = None,
        publication_sequence: int | None = None,
    ) -> GoalWithGap:
        goal, _, _ = self._current_goal(
            principal, goal_id, snapshot=snapshot, publication_sequence=publication_sequence
        )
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
            try:
                self._answering.reauthorize(principal, assessment.released)
            except (SemanticRunConflict, QuestionCoverageChanged):
                # Processing or inquiry progress changes freshness, not historical custody.
                # The full frozen closure is still freshly authorized for this saved read.
                self._answering.reauthorize(
                    principal, assessment.released, require_current_coverage=False
                )
                dirty = True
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
        # One finite synchronous page shares fresh read checks; a later page or
        # failed sibling still starts with fresh authority through the same owner.
        with self._answering.authorization_boundary():
            for assessment in page.assessments:
                try:
                    self._answering.reauthorize(
                        principal, assessment.released, require_current_coverage=False
                    )
                except Exception:
                    continue
                items.append(
                    self._assessment_read(
                        assessment, freshness="stale", include_current_inquiries=False
                    )
                )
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
        include_current_inquiries: bool = True,
    ) -> GoalGapRead:
        answer = assessment.released.answer
        admission = read_inquiry_admission(
            cast(Any, self._connect),
            assessment.released.receipt.request.principal,
            assessment.assessment_id,
        )
        if include_current_inquiries:
            admission = current_inquiry_admission(
                cast(Any, self._connect), assessment.released.receipt.request.principal, admission
            )
        details = answer.goal_gap
        evidence_by_handle = {
            citation.handle: str(citation.evidence_id)
            for segment in answer.segments
            for citation in segment.citations
        }
        receipt = assessment.released.receipt
        # State enrichment can issue People beyond the retrieval exposure. The complete
        # frozen input closure is reauthorized before this projection is released.
        people_by_handle = {
            make_run_handle(
                receipt.request.principal.tenant_id,
                receipt.inputs.exposure.snapshot,
                HandleKind.OBJECT,
                str(object_id),
            ): str(object_id)
            for object_id in receipt.inputs.object_ids
        }
        conditions = (
            ()
            if details is None
            else tuple(
                GoalGapConditionRead(
                    condition_id=f"{assessment.assessment_id}:condition:{index}",
                    label=condition.label,
                    summary=condition.summary,
                    capability_uses=condition.capability_uses,
                    status=condition.status,
                    evidence_ids=tuple(
                        evidence_by_handle[item] for item in condition.basis_evidence
                    ),
                    interventions=tuple(
                        GoalGapInterventionRead(
                            person_id=people_by_handle[item.person],
                            kind=item.kind,
                            reason=item.reason,
                            action=item.action,
                            intended_effect=item.intended_effect,
                            priority=item.priority,
                            priority_reason=item.priority_reason,
                            evidence_ids=tuple(evidence_by_handle[h] for h in item.basis_evidence),
                        )
                        for item in condition.interventions
                    ),
                )
                for index, condition in enumerate(details.conditions, start=1)
            )
        )
        return GoalGapRead(
            brief=(
                GoalGapBriefRead(
                    title=details.brief.title,
                    position=details.brief.position,
                    evidence_ids=tuple(evidence_by_handle[h] for h in details.brief.basis_evidence),
                )
                if details is not None and details.brief is not None
                else None
            ),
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
            conditions=conditions,
        )

    @staticmethod
    def _question(goal: GoalVersion, assessed_at: datetime) -> str:
        return (
            "Assess the selected pursuit as of " + assessed_at.isoformat() + ". "
            "What currently stands between present reality and this desired outcome? "
            "Give a concise cited explanation of remaining conditions, supported obstacles, "
            "and consequential unknowns. Verify supplied recent reports and prior cited originals; "
            "retain material progress, costs and coverage questions unless superseded. "
            "Search original Evidence for missing updates before answering. "
            "Distinguish actual outcomes, forecasts, promises and desired outcomes. "
            "Frame scheduled future checks prospectively; do not infer their outcome "
            "or rule out a separately evidenced earlier replacement. "
            "Do not invent a cause, success threshold, deadline or achievement, and do not "
            "change intent. Assess concrete, evidence-supported human interventions without "
            "executing them or assigning responsibility. "
            "An absence of observation is not a blocker. "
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
        values.update(("object", str(value)) for value in goal.contextual_object_ids)
        values.add(("object", str(goal.owner_object_id)))
        values.update(("evidence", str(value)) for value in receipt.evidence_ids)
        values.update(("object", str(value)) for value in receipt.object_ids)
        values.update(("state_entry", str(value)) for value in receipt.state_entry_ids)
        values.update(("investigation", str(value)) for value in receipt.investigation_ids)
        return tuple(
            GapWatch.model_validate({"kind": kind, "key": key}) for kind, key in sorted(values)
        )
