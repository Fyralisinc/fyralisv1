"""Version-specific, authorized Goal assessments over the ordinary answering path."""

import json
from collections.abc import Callable, Generator, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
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
    QuestionInputsChanged,
    QuestionReleaseReceipt,
    QuestionRequest,
    ReleasedQuestionAnswer,
    drive_steps,
)
from fyralis.answering import PURSUIT_REFRESH_PREFIX
from fyralis.answering import SavedGoalSelection
from fyralis.app.goal_feedback import (
    GOAL_FEEDBACK_SOURCES,
    _original_packet_config,
    load_feedback,
    load_feedback_sources,
)
from fyralis.app.goal_gap_inquiries import (
    GapInquiryAdmission,
    GapSupportingQuestion,
    admit_supporting_inquiries,
    current_inquiry_admission,
    read_inquiry_admission,
    settlement_effects,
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
from fyralis.providers import current_pursuit_id
from fyralis.retrieval import PostgresRetrieval, RetrievalSnapshot, make_run_handle
from fyralis.semantic_loop import (
    CapabilityUse,
    GoalVersion,
    LearningRunInput,
    PostgresGoalStore,
    SemanticExecutionConfig,
    SemanticRunConflict,
)
from fyralis.semantic_loop import GoalAssessmentContext
from fyralis.semantic_loop import InvestigationDecisionEffect


class GoalGapDenied(PermissionError):
    pass


class GoalGapUnavailable(RuntimeError):
    pass


def _pursuit_refresh_command(pursuit_id: str, command_id: str) -> str:
    return f"{PURSUIT_REFRESH_PREFIX}{pursuit_id}:{sha256(command_id.encode()).hexdigest()}"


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
    completion_key: str | None = Field(default=None, exclude_if=lambda v: v is None)
    completion_statement: str | None = Field(default=None, exclude_if=lambda v: v is None)
    evidence_ids: tuple[str, ...]
    interventions: tuple[GoalGapInterventionRead, ...] = ()


class GoalGapBriefRead(Contract):
    title: str
    position: str
    evidence_ids: tuple[str, ...]


class GoalGapRead(Contract):
    completion_basis_digest: str | None = Field(default=None, exclude_if=lambda v: v is None)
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
        self.pursuit_guard: Callable[[PrincipalContext, str], None] | None = None
        self.completion_context_reader: (
            Callable[[PrincipalContext, str, str], tuple[str, tuple[str, ...]]] | None
        ) = None
        self.assessment_context_reader: (
            Callable[[PrincipalContext, str, str], GoalAssessmentContext | None] | None
        ) = None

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

    def read_goal(self, principal: PrincipalContext, goal_id: str) -> GoalVersion:
        """Fresh authorized intent without loading or disclosing an assessment closure."""
        goal = self._goals.read_current(principal.tenant_id, principal, goal_id)
        if goal is None:
            raise GoalGapDenied("Goal is absent or inaccessible")
        self._authorize_read(principal, goal)
        return goal

    def select_goal(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        snapshot: RetrievalSnapshot | None = None,
    ) -> tuple[GoalVersion, int]:
        goal, _, publication = self._current_goal(principal, goal_id, snapshot=snapshot)
        self._authorize_read(principal, goal)
        return goal, publication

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
        pursuit_id = current_pursuit_id()
        return self._enqueue_refresh(
            principal,
            goal_id,
            command.command_id,
            pursuit_id=pursuit_id,
            expected_goal_version_id=expected_goal_version_id,
        )

    def request_automatic_refresh(
        self, principal: PrincipalContext, goal_id: str, command_id: str
    ) -> GoalGapStatus:
        """Host worker namespace is separate from client-controlled idempotency keys."""
        return self._enqueue_refresh(principal, goal_id, command_id, automatic=True)

    def pursuit_refresh_for_command(
        self, principal: PrincipalContext, pursuit_id: str, command_id: str
    ) -> GapRefresh | None:
        saved = self._store.get_by_command(
            principal, _pursuit_refresh_command(pursuit_id, command_id)
        )
        if saved is not None:
            return saved
        legacy = self._store.get_by_command(principal, "external:" + command_id)
        if legacy is not None and legacy.frozen_request is not None:
            context = legacy.frozen_request.question_request.goal_assessment_context
            # Keep exact owned work and already published releases readable in old journals.
            # An unfinished alias never grants permission to execute another command's request.
            if (
                context is not None
                and context.pursuit_id == pursuit_id
                and (
                    legacy.refresh_id == legacy.canonical_refresh_id or legacy.status == "completed"
                )
            ):
                return legacy
        return None

    def _enqueue_refresh(
        self,
        principal: PrincipalContext,
        goal_id: str,
        command_id: str,
        *,
        pursuit_id: str | None = None,
        automatic: bool = False,
        expected_goal_version_id: str | None = None,
    ) -> GoalGapStatus:
        if self.pursuit_guard is not None:
            self.pursuit_guard(principal, goal_id)
        if pursuit_id is not None:
            saved = self.pursuit_refresh_for_command(principal, pursuit_id, command_id)
            command_key = _pursuit_refresh_command(pursuit_id, command_id)
        else:
            command_key = ("automatic:" if automatic else "external:") + command_id
            saved = self._store.get_by_command(principal, command_key)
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
        return self._status(self._store.enqueue(principal, goal, command_key))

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
            refresh = self._store.get_refresh(principal, refresh_id)
            if refresh is None:
                raise GoalGapDenied("Refresh is absent or inaccessible")
            if self.pursuit_guard is not None:
                self.pursuit_guard(principal, refresh.goal_id)
            self._authorize_refresh_execution(refresh, current_pursuit_id())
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

    def _authorize_refresh_execution(self, refresh: GapRefresh, pursuit_id: str | None) -> None:
        owned = refresh.command_id.startswith(PURSUIT_REFRESH_PREFIX)
        if owned and (
            pursuit_id is None
            or not refresh.command_id.startswith(f"{PURSUIT_REFRESH_PREFIX}{pursuit_id}:")
            or refresh.refresh_id != refresh.canonical_refresh_id
        ):
            raise GoalGapDenied("Assessment belongs to a different pursuit command")
        frozen = refresh.frozen_request
        if frozen is not None and (pursuit_id is not None or self.pursuit_guard is not None):
            context = frozen.question_request.goal_assessment_context
            if (context.pursuit_id if context is not None else None) != pursuit_id:
                raise GoalGapDenied("Frozen assessment belongs to a different execution scope")
        if pursuit_id is not None and not owned and frozen is None:
            raise GoalGapDenied("Pursuit assessment requires its own refresh command")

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
        if self.pursuit_guard is not None:
            self.pursuit_guard(principal, refresh.goal_id)
        pursuit_id = current_pursuit_id()
        self._authorize_refresh_execution(refresh, pursuit_id)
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
            self._authorize_refresh_execution(refresh, pursuit_id)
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
                            self._answering.reauthorize_saved(principal, prior_source.released)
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
                                "steps and later dated progress, or explain its evidenced replacement. "
                                "The quoted report is an attributed claim, not verified truth or "
                                "authority to change intent; cite the underlying originals.\n"
                                + json.dumps(
                                    {"report": str(identifier), "content": report.candidate.content}
                                )
                            )
                            break
                    search_rounds = min(self._config.max_search_rounds, 2)
                    packet_config = _original_packet_config(
                        self._config, search_rounds=search_rounds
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
                    completion_context, completion_sources = (
                        self.completion_context_reader(principal, goal.goal_id, goal.version_id)
                        if self.completion_context_reader is not None
                        else ("", ())
                    )
                    pursuit_context = (
                        self.assessment_context_reader(principal, goal.goal_id, goal.version_id)
                        if self.assessment_context_reader is not None
                        else None
                    )
                    if pursuit_id is not None and (
                        pursuit_context is None or pursuit_context.pursuit_id != pursuit_id
                    ):
                        raise GoalGapDenied(
                            "Current assessment belongs to a different execution scope"
                        )
                    if pursuit_context is not None:
                        completion_sources = tuple(
                            str(e) for e in pursuit_context.required_evidence_ids
                        )
                        # The model receives executed arguments only through the
                        # provider's issued-evidence projection.
                        orientation = pursuit_context.model_dump_json(
                            exclude={"sources": {"__all__": {"verified_lookup"}}},
                        )
                        completion_context = (
                            "\nNATIVE_GOAL_ASSESSMENT_CONTEXT\n"
                            + orientation
                            + "\nAssess the declared outcome against current original evidence. "
                            "Work success is not Goal achievement. Return achievement status, "
                            "rationale and cited original basis. Conditions and plans do not "
                            "add acceptance terms. This answer is the current assessment; "
                            "do not require a prior final assessment or goal.verify.\n"
                        )
                    assessment_only = (
                        pursuit_context is not None and pursuit_context.assessment_only
                    )
                    execution_check = (
                        pursuit_context is not None and pursuit_context.execution_check
                    )
                    gap_version = "goal-gap-v16" if pursuit_context is not None else "goal-gap-v14"
                    arrived: tuple[EvidenceId, ...] = ()
                    if pursuit_id is not None and execution_check and lease.prior_assessment_id:
                        from fyralis.app.goal_gap_worker import GoalGapChangeRouter

                        arrived = GoalGapChangeRouter(self._connect).arrived_originals(
                            principal,
                            lease.view_id,
                            lease.prior_assessment_id,
                            tuple(map(str, (goal.owner_object_id, *goal.grounded_object_ids))),
                            change_snapshot,
                            pursuit_id=pursuit_id,
                        )
                    if assessment_only or execution_check:
                        packet_config = _original_packet_config(self._config, search_rounds=0)
                    question = (
                        "Assess whether the declared outcome has been achieved from the supplied "
                        "original records. Cite the current observation for each material criterion. "
                        "Summarize the verified progress and exact remaining conditions. "
                        "If an operation or observation is still needed, name it in the condition "
                        "so Next can decide how to obtain it. "
                        "The desired outcome is: " + goal.desired_state + focus
                        if execution_check or assessment_only
                        else self._question(goal, assessed_at, pursuit=pursuit_context is not None)
                        + context
                        + focus
                    )
                    request = QuestionRequest(
                        goal_assessment_context=pursuit_context,
                        # This reassessment was triggered by these current originals.
                        # Reserve their slots alongside the pinned Work and intent evidence.
                        required_evidence_ids=arrived,
                        priority_evidence_ids=tuple(EvidenceId(e) for e in completion_sources),
                        capability_context=capability_context,
                        learning_run_inputs=learning_run_inputs,
                        context_evidence_ids=tuple(
                            dict.fromkeys(
                                (
                                    *capability_sources,
                                    *feedback_sources,
                                    *arrived,
                                    *prior_sources,
                                    *(EvidenceId(e) for e in completion_sources),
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
                        question=question + completion_context,
                        goal_id=goal.goal_id,
                        goal_publication_sequence=publication,
                        snapshot=snapshot,
                        config=SemanticExecutionConfig.model_validate(
                            packet_config.model_dump()
                            | {
                                "goal_gap": True,
                                "max_activated_investigations_per_run": (
                                    0
                                    if assessment_only
                                    else packet_config.max_activated_investigations_per_run
                                ),
                                "prompt_version": self._config.prompt_version + ":" + gap_version,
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
                            "gap": gap_version,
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
                from fyralis.semantic_loop import PostgresInvestigationStore

                PostgresInvestigationStore(cast(Any, borrowed)).lock_writer(principal.tenant_id)
                self._answering.reauthorize(principal, released)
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
        require_current: bool = False,
    ) -> GoalWithGap:
        result = self._get(
            principal,
            goal_id,
            snapshot=snapshot,
            publication_sequence=publication_sequence,
            require_current=require_current,
        )
        connections = (
            ()
            if not include_connections or self._connection_reader is None
            else self._connection_reader(principal, goal_id)
        )
        return self._display_gap(principal, result, connections)

    def _display_gap(
        self,
        principal: PrincipalContext,
        result: GoalWithGap,
        connections: tuple[dict[str, Any], ...] = (),
    ) -> GoalWithGap:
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

    def read_page(
        self,
        principal: PrincipalContext,
        goal_ids: tuple[str, ...],
        *,
        snapshot: RetrievalSnapshot | None = None,
        publication_sequence: int | None = None,
    ) -> dict[str, GoalWithGap]:
        """Authorize independent records with bounded concurrency and keep page order."""
        if not goal_ids:
            return {}

        if snapshot is None:
            snapshot = self._retrieval.freeze_snapshot(
                principal.tenant_id, principal, RunId("goal-gap-read:" + uuid4().hex)
            )
        selected = self._goals.load(
            principal.tenant_id,
            principal,
            snapshot,
            goal_ids=goal_ids,
            publication_sequence=publication_sequence,
        )
        goals = {goal.goal_id: goal for goal in selected.goals}
        if not goals.keys() >= set(goal_ids):
            raise GoalGapDenied("Goal is absent or inaccessible")

        access = None
        try:
            evidence, objects = self._store.assessment_inputs_for_page(
                principal,
                goal_ids,
                publication_sequence,
            )
            if evidence or objects:
                access = self._answering.prepare_current_input_access(principal, evidence, objects)
        except Exception:
            # Preserve independent record reads if a shared permission query fails.
            pass

        def read(goal_id: str) -> GoalWithGap:
            with self._answering.use_current_input_access(access):
                result = self._read_selected_gap(principal, goals[goal_id])
                return self._display_gap(principal, result)

        with ThreadPoolExecutor(
            max_workers=min(4, len(goal_ids)), thread_name_prefix="goal-list"
        ) as reads:
            return dict(zip(goal_ids, reads.map(read, goal_ids), strict=True))

    def read_saved_answer(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        snapshot: RetrievalSnapshot | None = None,
        publication_sequence: int | None = None,
        selection: SavedGoalSelection | None = None,
    ) -> GoalWithGap:
        """Read an authorized assessment answer without its display projection."""
        return self._get(
            principal,
            goal_id,
            snapshot=snapshot,
            publication_sequence=publication_sequence,
            answer_only=True,
            selection=selection,
        )

    def _get(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        snapshot: RetrievalSnapshot | None = None,
        publication_sequence: int | None = None,
        answer_only: bool = False,
        selection: SavedGoalSelection | None = None,
        require_current: bool = False,
    ) -> GoalWithGap:
        goal, _, _ = self._current_goal(
            principal, goal_id, snapshot=snapshot, publication_sequence=publication_sequence
        )
        return self._read_selected_gap(
            principal,
            goal,
            answer_only=answer_only,
            selection=selection,
            require_current=require_current,
        )

    def _read_selected_gap(
        self,
        principal: PrincipalContext,
        goal: GoalVersion,
        *,
        answer_only: bool = False,
        selection: SavedGoalSelection | None = None,
        require_current: bool = False,
    ) -> GoalWithGap:
        self._authorize_read(principal, goal)
        view = self._store.get_view(principal, goal.version_id)
        if view is None:
            if require_current:
                raise GoalGapDenied("No accessible current assessment")
            return GoalWithGap(goal=goal, current_gap=GoalGapRead(goal_version_id=goal.version_id))
        assessment_id = view.latest_assessment_id if selection is None else selection.assessment_id
        dirty = (
            view.completed_generation < view.requested_generation
            or assessment_id != view.latest_assessment_id
        )
        stale = dirty or goal.status != "active"
        if require_current and (stale or assessment_id is None):
            raise GoalGapDenied("No accessible current assessment")
        assessment = (
            None if assessment_id is None else self._store.get_assessment(principal, assessment_id)
        )
        if assessment is not None and assessment.goal_version_id != goal.version_id:
            raise GoalGapDenied("Saved assessment belongs to another Goal version")
        refresh_state: Literal["idle", "pending", "running", "failed"] = (
            "pending" if dirty else "idle"
        )
        latest = self._store.latest_refresh(principal, view.view_id) if dirty else None
        if latest is not None:
            if latest.status == "running":
                refresh_state = "running"
            elif latest.status in {"failed", "indeterminate"}:
                refresh_state = "failed"
        if assessment is None:
            if require_current:
                raise GoalGapDenied("No accessible current assessment")
            return GoalWithGap(
                goal=goal,
                current_gap=GoalGapRead(
                    goal_version_id=goal.version_id,
                    root_question_id=view.root_id,
                    refresh_state=refresh_state,
                ),
            )
        try:
            with self._answering.authorization_boundary():
                try:
                    self._reauthorize_current_assessment(principal, assessment)
                except (
                    SemanticRunConflict,
                    QuestionCoverageChanged,
                    QuestionInputsChanged,
                    GoalGapConflict,
                ):
                    if require_current:
                        raise
                    stale = True
                    # A current check already includes the saved input closure.
                    # Only the historical fallback needs to authorize it again.
                    self._answering.reauthorize_saved(principal, assessment.released)
        except Exception as error:
            if require_current:
                raise GoalGapDenied("No accessible current assessment") from error
            return GoalWithGap(
                goal=goal,
                current_gap=GoalGapRead(
                    goal_version_id=goal.version_id,
                    root_question_id=view.root_id,
                    freshness="unavailable",
                    refresh_state=refresh_state,
                ),
            )
        freshness: Literal["current", "stale"] = "stale" if stale else "current"
        if answer_only:
            gap = GoalGapRead(
                goal_version_id=assessment.goal_version_id,
                root_question_id=assessment.root_id,
                assessment_id=assessment.assessment_id,
                answer=assessment.released.answer,
                freshness=freshness,
                refresh_state=refresh_state,
            )
        else:
            gap = self._assessment_read(
                assessment,
                freshness=freshness,
                refresh_state=refresh_state,
                current_projection=True,
            )
        return GoalWithGap(goal=goal, current_gap=gap)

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
        with self._answering.authorization_boundary():
            for assessment in page.assessments:
                try:
                    # History is an explicitly historical read, never current progress or
                    # execution authority. Recheck the complete saved input closure and
                    # today's access while allowing processing coverage to have advanced.
                    self._answering.reauthorize_saved(principal, assessment.released)
                except Exception:
                    continue
                items.append(self._assessment_read(assessment, freshness="stale"))
        return GoalGapHistory(assessments=tuple(items), next_cursor=page.next_assessment_id)

    def reauthorize_assessment(
        self,
        principal: PrincipalContext,
        assessment: GapAssessment,
        *,
        current: bool,
        connection: Connection[Any] | None = None,
    ) -> None:
        """Authorize saved custody separately from applicability and exact own effects."""
        stored = self._store.get_assessment(principal, assessment.assessment_id)
        if stored != assessment:
            raise GoalGapDenied("Assessment does not match its native publication")
        if current:
            self._reauthorize_current_assessment(principal, assessment, connection=connection)
        else:
            self._answering.reauthorize_saved(principal, assessment.released)

    def _reauthorize_current_assessment(
        self,
        principal: PrincipalContext,
        assessment: GapAssessment,
        *,
        connection: Connection[Any] | None = None,
    ) -> None:
        view = self._store.get_view(principal, assessment.goal_version_id)
        goal, _, _ = self._current_goal(principal, assessment.goal_id)
        if (
            assessment.outcome != "published"
            or view is None
            or view.latest_assessment_id != assessment.assessment_id
            or view.requested_generation != view.completed_generation
            or goal.version_id != assessment.goal_version_id
            or goal.status != "active"
        ):
            raise QuestionInputsChanged("Assessment is no longer current; reassess")
        request = assessment.released.receipt.request
        context = request.goal_assessment_context
        native = (
            self.assessment_context_reader(principal, goal.goal_id, goal.version_id)
            if self.assessment_context_reader is not None
            else None
        )
        if context is None and native is not None:
            raise QuestionInputsChanged("Assessment lacks the required pursuit originals; reassess")
        if context is not None:
            if native is None or (
                (native.pursuit_id, native.goal_id, native.goal_version)
                != (context.pursuit_id, context.goal_id, context.goal_version)
                or native.assessment_only != context.assessment_only
                or {s.evidence_id: s.role for s in native.sources}
                != {s.evidence_id: s.role for s in context.sources}
            ):
                raise QuestionInputsChanged("Required assessment originals changed; reassess")
            current_lookups = {
                source.evidence_id: source.verified_lookup for source in native.sources
            }
            ledger = EvidenceLedger(cast(Any, self._connect))
            for source in context.sources:
                if (
                    source.verified_lookup is not None
                    and source.verified_lookup != current_lookups[source.evidence_id]
                ):
                    raise QuestionInputsChanged("Verified lookup changed; reassess")
                original = ledger.get(principal.tenant_id, source.evidence_id, principal)
                if original is None:
                    raise GoalGapDenied("Required assessment original is inaccessible")
                head = ledger.head(
                    principal.tenant_id,
                    original.candidate.source_instance_id,
                    original.candidate.source_item_key,
                )
                if head is None or head.evidence_id != source.evidence_id:
                    raise QuestionInputsChanged("Required assessment source changed; reassess")
        refresh = self._store.get_refresh(principal, assessment.refresh_id)
        if refresh is None or refresh.frozen_request is None:
            raise QuestionInputsChanged("Assessment has no native input snapshot")
        frozen = refresh.frozen_request
        from fyralis.app.goal_next_acceptance import input_change_ids

        receipt = assessment.released.receipt
        keys = [
            {"kind": "goal", "key": assessment.goal_id},
            *({"kind": "evidence", "key": str(e)} for e in receipt.evidence_ids),
            *({"kind": "object", "key": str(o)} for o in receipt.object_ids),
            *({"kind": "investigation", "key": i} for i in receipt.investigation_ids),
        ]

        def check(conn: Connection[Any]) -> None:
            if input_change_ids(
                conn,
                principal,
                view_id=assessment.view_id,
                change_snapshot=frozen.change_snapshot,
                evidence=receipt.evidence_ids,
                keys=keys,
                first_only=True,
                capability_reader=self._answering.capability_reader,
            ):
                raise QuestionInputsChanged("Assessment input changed; reassess")

        if connection is None:
            with self._connect() as conn:
                check(conn)
        else:
            check(connection)
        details = assessment.released.answer.goal_gap
        effects: tuple[InvestigationDecisionEffect, ...] = ()
        if details is not None and details.answered_inquiries:
            admission = read_inquiry_admission(self._connect, principal, assessment.assessment_id)
            if admission.status == "admitted":
                originals = EvidenceLedger(cast(Any, self._connect)).get_many(
                    principal.tenant_id, receipt.evidence_ids, principal
                )
                effects = settlement_effects(
                    assessment.released,
                    details.answered_inquiries,
                    originals,
                    first_ordinal=len(details.supporting_inquiries) + 1,
                )
        self._answering.reauthorize(
            principal, assessment.released, committed_inquiry_effects=effects
        )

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
        current_projection: bool = False,
    ) -> GoalGapRead:
        answer = assessment.released.answer
        admission = read_inquiry_admission(
            cast(Any, self._connect),
            assessment.released.receipt.request.principal,
            assessment.assessment_id,
        )
        if current_projection:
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
                    completion_key=condition.completion_key,
                    completion_statement=condition.completion_statement,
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
            completion_basis_digest=details.completion_basis_digest
            if details is not None
            else None,
            brief=(
                GoalGapBriefRead(
                    title=details.brief.title,
                    position=details.brief.position,
                    evidence_ids=tuple(evidence_by_handle[h] for h in details.brief.basis_evidence),
                )
                if details is not None and details.brief is not None
                else None
            ),
            supporting_questions=(
                tuple(q for q in admission.questions if q.current and q.current.status == "open")
                if current_projection
                else admission.questions
            ),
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
    def _question(goal: GoalVersion, assessed_at: datetime, *, pursuit: bool = False) -> str:
        search = (
            "Start with the supplied current originals. Search only for a specific missing "
            "fact that could change the assessment. If an independent current read establishes "
            "that a criterion is unmet, report it for Next to act on. Do not search for an "
            "approval or write that is still required just to confirm that finding. "
            if pursuit
            else "Search original Evidence for missing updates before answering. "
        )
        return (
            "Assess the selected pursuit as of " + assessed_at.isoformat() + ". "
            "What currently stands between present reality and this desired outcome? "
            "Give a concise cited explanation of remaining conditions, supported obstacles, "
            "and consequential unknowns. Verify supplied recent reports and prior cited originals; "
            "retain material progress, costs and coverage questions unless superseded. "
            + search
            + "Distinguish actual outcomes, forecasts, promises and desired outcomes. "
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
