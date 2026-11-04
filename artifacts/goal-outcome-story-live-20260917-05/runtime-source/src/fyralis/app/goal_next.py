"""One read-only next recommendation from an authorized, current Goal Gap."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, Literal

from psycopg import Connection
from psycopg.errors import SerializationFailure, UniqueViolation
from psycopg.types.json import Jsonb

from fyralis.answering import (
    FrozenGoalNext,
    GapWatch,
    GoalExpectation,
    GoalNextAcceptance,
    GoalNextAcceptRequest,
    GoalNextConflict,
    GoalNextDenied,
    GoalNextNotReady,
    GoalNextResolveRequest,
    GoalNextRun,
    GoalOutcomeConflict,
    PostgresGoalGapStore,
    PostgresGoalNextStore,
    PostgresGoalOutcomeStore,
    QuestionAnsweringError,
    QuestionAnsweringService,
    QuestionRequest,
    ReleasedGoalNext,
)
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationService
from fyralis.app.goal_feedback import load_feedback, lock_feedback
from fyralis.app.goal_gap_inquiries import admit_inquiry_proposals
from fyralis.app.goal_gaps import GoalGapAuthorizer, GoalGapService
from fyralis.app.goal_next_acceptance import (
    check_next_changes,
    fence_next,
    next_inputs,
    preserve_next_scope,
)
from fyralis.foundation import Clock, HandleKind, PrincipalContext, RunId, SystemClock
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    PostgresRetrieval,
    RetrievalError,
    make_run_handle,
)
from fyralis.semantic_loop import (
    GoalNextAction,
    GoalNextContext,
    GoalNextGoal,
    GoalNextGoalCandidate,
    GoalNextQuestion,
    GoalOutcomeContext,
    PostgresGoalStore,
    SemanticExecutionConfig,
    goal_digest,
)


class GoalNextService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        answering: QuestionAnsweringService,
        retrieval: PostgresRetrieval,
        goals: PostgresGoalStore,
        gaps: GoalGapService,
        gap_store: PostgresGoalGapStore,
        config: SemanticExecutionConfig,
        authorizer: GoalGapAuthorizer | None = None,
        inquiry_authorizer: GoalGapAuthorizer | None = None,
        declarations: GoalDeclarationService | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._connect, self._answering, self._retrieval = connect, answering, retrieval
        self._goals, self._gaps, self._gap_store = goals, gaps, gap_store
        self._config, self._authorizer = config, authorizer
        self._store = PostgresGoalNextStore(connect)
        self._inquiry_authorizer = inquiry_authorizer
        self._declarations = declarations
        self._clock = clock or SystemClock()

    @staticmethod
    def run_id(principal: PrincipalContext, command_id: str) -> str:
        return (
            "goal-next:"
            + goal_digest([str(principal.tenant_id), str(principal.principal_id), command_id])[:32]
        )

    def resolve(
        self, principal: PrincipalContext, goal_id: str, command: GoalNextResolveRequest
    ) -> GoalNextRun:
        run_id = self.run_id(principal, command.command_id)
        row = self._store.get(principal, run_id=run_id)
        replayed = row is not None
        if row is None:
            frozen = self.prepare(principal, goal_id, command)
            self._store.register(principal, frozen)
            row = self._store.get(principal, run_id=run_id)
        assert row is not None
        frozen = self._store.frozen(row)
        if frozen.command != command or frozen.gap.goal_id != goal_id:
            raise GoalNextConflict("Next command belongs to different inputs")
        self.reauthorize(principal, frozen, current=False)
        if row["status"] != "completed":
            # A running request owns inference. A retry can recover only an already
            # completed semantic journal, never repeat indeterminate provider work.
            claimed = self._store.claim(principal, run_id)
            if claimed or self._store.semantic_complete(principal, run_id):
                try:
                    self._store.finish(principal, self.compute(principal, frozen))
                except Exception as error:
                    self._store.fail(
                        principal,
                        run_id,
                        getattr(error, "error_code", None) or type(error).__name__,
                    )
                    if not isinstance(error, QuestionAnsweringError):
                        raise
        return self.read(principal, goal_id, run_id).model_copy(update={"replayed": replayed})

    def read(self, principal: PrincipalContext, goal_id: str, run_id: str) -> GoalNextRun:
        row = self._store.get(principal, run_id=run_id)
        if row is None or row["goal_id"] != goal_id:
            raise GoalNextDenied("Next run is absent or inaccessible")
        frozen = self._store.frozen(row)
        try:
            self.reauthorize(principal, frozen, current=False)
            answer = None
            if row["released"] is not None:
                result = self._store.released(row)
                self._answering.reauthorize(
                    principal, result.released, require_current_coverage=False
                )
                answer = result.released.answer
        except (QuestionAnsweringError, RetrievalError) as error:
            raise GoalNextDenied("Saved Next inputs are no longer accessible") from error
        freshness: Literal["current", "historical", "unavailable"] = "current"
        try:
            self.reauthorize(principal, frozen, current=True)
            if row["released"] is not None:
                self._answering.reauthorize(principal, result.released)
                self.check_state_versions(principal, result.released.receipt.state_entry_ids)
                with self._connect() as connection:
                    check_next_changes(connection, principal, result)
        except (GoalNextConflict, QuestionAnsweringError):
            freshness = "historical"
        acceptance = (
            GoalNextAcceptance.model_validate_json(json.dumps(row["acceptance"]))
            if row["acceptance"] is not None
            else None
        )
        if acceptance is not None and acceptance.status in {"goal", "reused_goal"}:
            assert acceptance.destination_id is not None
            self._gaps.get(principal, acceptance.destination_id)
        return GoalNextRun(
            goal_id=frozen.gap.goal_id,
            goal_version_id=frozen.command.expected_goal_version_id,
            gap_assessment_id=frozen.command.expected_gap_assessment_id,
            run_id=run_id,
            status=(
                "indeterminate"
                if row["failure_code"] == "provider_call_indeterminate"
                or (row["status"] == "running" and self._store.indeterminate(principal, run_id))
                else row["status"]
            ),
            freshness=freshness,
            answer=answer,
            proposal_digest=row["proposal_digest"],
            failure_code=row["failure_code"],
            acceptance=acceptance,
            followup_pending=row["followup_pending"],
        )

    def accept(
        self,
        principal: PrincipalContext,
        goal_id: str,
        run_id: str,
        request: GoalNextAcceptRequest,
    ) -> GoalNextRun:
        visible = self.read(principal, goal_id, run_id)
        row = self._store.get(principal, run_id=run_id)
        assert row is not None
        if row["status"] != "completed" or request.proposal_digest != row["proposal_digest"]:
            raise GoalNextConflict("Accept requires the exact released proposal")
        result = self._store.released(row)
        frozen = result.frozen
        if (
            request.expected_goal_version_id != frozen.command.expected_goal_version_id
            or request.expected_gap_assessment_id != frozen.command.expected_gap_assessment_id
        ):
            raise GoalNextConflict("Acceptance pins do not match the saved proposal")
        if visible.acceptance is not None:
            self._follow_up(principal, result, visible.acceptance)
            return self.read(principal, goal_id, run_id).model_copy(update={"replayed": True})
        if visible.freshness != "current":
            raise GoalNextConflict("Next is historical; resolve again before accepting")
        self.reauthorize(principal, frozen, current=True)
        self._answering.reauthorize(principal, result.released)
        proposal = result.released.answer.goal_next
        if proposal is None or proposal.recommendation is None:
            raise GoalNextConflict("Next has no proposal to accept")
        item = proposal.recommendation
        goal = self._gaps.get(principal, goal_id).goal
        if (
            isinstance(item, GoalNextQuestion)
            and item.purpose == "factual"
            and (self._inquiry_authorizer is None or not self._inquiry_authorizer(principal, goal))
        ):
            raise GoalNextDenied("Inquiry admission is not authorized")
        try:
            with self._connect() as connection, connection.transaction():
                connection.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                try:
                    lock_feedback(connection, principal, goal_id)
                except GoalOutcomeConflict as error:
                    raise GoalNextConflict(str(error)) from error
                self.check_feedback(principal, frozen)
                fence_next(connection, principal, result)
                saved = connection.execute(
                    "SELECT acceptance FROM semantic_runs.goal_next_runs "
                    "WHERE tenant_id=%s AND run_id=%s FOR UPDATE",
                    (str(principal.tenant_id), run_id),
                ).fetchone()
                if saved is not None and saved[0] is not None:
                    accepted = GoalNextAcceptance.model_validate_json(json.dumps(saved[0]))
                else:

                    @contextmanager
                    def borrowed() -> Iterator[Connection[Any]]:
                        yield connection

                    accepted = GoalNextAcceptance(
                        command_id=request.command_id, status="recommendation_only"
                    )
                    if isinstance(item, GoalNextQuestion):
                        if item.purpose == "owner_choice":
                            accepted = accepted.model_copy(update={"status": "owner_choice"})
                        else:
                            preserve_next_scope(connection, principal, result)
                            evidence, objects = next_inputs(result)
                            admission = admit_inquiry_proposals(
                                borrowed,
                                principal,
                                result.released,
                                (item,),
                                config=self._config,
                                clock=self._clock,
                                extra_evidence_ids=evidence,
                                extra_object_ids=objects,
                            )
                            accepted = accepted.model_copy(
                                update={
                                    "status": "inquiry"
                                    if admission.status == "admitted"
                                    else "rejected",
                                    "destination_id": admission.questions[0].investigation_id
                                    if admission.questions
                                    else None,
                                    "rejection_code": admission.rejection_code,
                                }
                            )
                    elif isinstance(item, GoalNextGoal):
                        if item.existing_goal_id is not None:
                            accepted = accepted.model_copy(
                                update={
                                    "status": "reused_goal",
                                    "destination_id": item.existing_goal_id,
                                }
                            )
                        else:
                            if self._declarations is None:
                                raise GoalNextDenied("Goal declaration is not configured")
                            preserve_next_scope(connection, principal, result)
                            _, objects = next_inputs(result)
                            snapshot = result.released.answer.snapshot
                            owners = {
                                make_run_handle(
                                    principal.tenant_id, snapshot, HandleKind.OBJECT, str(oid)
                                ): oid
                                for oid in objects
                            }
                            owner = owners.get(item.owner_handle)
                            if owner is None:
                                raise GoalNextDenied("Goal owner is unavailable")
                            child = self._declarations.create_in_transaction(
                                connection,
                                principal,
                                CreateGoalRequest(
                                    command_id="next-accept:" + run_id,
                                    owner_object_id=owner,
                                    desired_state=item.desired_state,
                                ),
                            )
                            connection.execute(
                                "INSERT INTO semantic_runs.goal_child_origins "
                                "(tenant_id,child_goal_id,child_version_id,parent_goal_id,"
                                "parent_version_id,gap_assessment_id,next_run_id,"
                                "acceptance_command_id) "
                                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                                (
                                    str(principal.tenant_id),
                                    child.goal.goal_id,
                                    child.goal.version_id,
                                    goal_id,
                                    request.expected_goal_version_id,
                                    request.expected_gap_assessment_id,
                                    run_id,
                                    request.command_id,
                                ),
                            )
                            accepted = accepted.model_copy(
                                update={
                                    "status": "goal",
                                    "destination_id": child.goal.goal_id,
                                    "destination_version_id": child.goal.version_id,
                                }
                            )
                    if accepted.status == "inquiry" and (
                        self._inquiry_authorizer is None
                        or not self._inquiry_authorizer(principal, goal)
                    ):
                        raise GoalNextDenied("Inquiry admission permission changed")
                    if isinstance(item, (GoalNextAction, GoalNextGoal)):
                        if item.expectation is None and item.no_expectation_reason is None:
                            raise GoalNextConflict(
                                "Legacy proposal requires re-resolution for an expectation"
                            )
                        if item.expectation is not None:
                            now = self._clock.now()
                            eid = (
                                "goal-expectation:"
                                + goal_digest([str(principal.tenant_id), run_id])[:32]
                            )
                            expectation = GoalExpectation(
                                expectation_id=eid,
                                goal_id=goal_id,
                                next_run_id=run_id,
                                acceptance_command_id=request.command_id,
                                proposal_digest=request.proposal_digest,
                                accepted_at=now,
                                context=GoalOutcomeContext(
                                    expectation_id=eid,
                                    parent_goal_version_id=frozen.gap.goal_version_id,
                                    basis_gap_assessment_id=frozen.gap.assessment_id,
                                    chosen_next=item.statement
                                    if isinstance(item, GoalNextAction)
                                    else item.desired_state,
                                    immediate_effect=item.intended_effect
                                    if isinstance(item, GoalNextAction)
                                    else item.desired_state,
                                    expectation=item.expectation,
                                    predicted_at=result.released.answer.snapshot.frozen_at.isoformat(),
                                    accepted_at=now.isoformat(),
                                ),
                            )
                            PostgresGoalOutcomeStore.create(connection, principal, expectation)
                            accepted = accepted.model_copy(update={"expectation_id": eid})
                        else:
                            accepted = accepted.model_copy(
                                update={"no_expectation_reason": item.no_expectation_reason}
                            )
                    pending = accepted.status in {"inquiry", "goal"}
                    connection.execute(
                        "UPDATE semantic_runs.goal_next_runs SET acceptance=%s,followup_pending=%s "
                        "WHERE tenant_id=%s AND run_id=%s",
                        (
                            Jsonb(accepted.model_dump(mode="json")),
                            pending,
                            str(principal.tenant_id),
                            run_id,
                        ),
                    )
        except (SerializationFailure, UniqueViolation) as error:
            raise GoalNextConflict("Concurrent acceptance or reused acceptance command") from error
        self._follow_up(principal, result, accepted)
        return self.read(principal, goal_id, run_id)

    def _follow_up(
        self, principal: PrincipalContext, result: ReleasedGoalNext, accepted: GoalNextAcceptance
    ) -> None:
        run_id = str(result.frozen.question.question_run_id)
        row = self._store.get(principal, run_id=run_id)
        if row is None or not row["followup_pending"]:
            return
        try:
            if accepted.status == "inquiry" and accepted.destination_id is not None:
                self._gap_store.add_watches(
                    principal,
                    result.frozen.gap.view_id,
                    (GapWatch(kind="investigation", key=accepted.destination_id),),
                )
            if accepted.status == "goal" and accepted.destination_id is not None:
                self._gaps.request_refresh(principal, accepted.destination_id, run_id + ":child")
            self._gaps.request_refresh(principal, result.frozen.gap.goal_id, run_id + ":parent")
        except Exception:
            # The canonical destination already committed. Its durable flag survives
            # a restart; explicit acceptance replay retries this idempotent follow-up.
            return
        with self._connect() as connection:
            connection.execute(
                "UPDATE semantic_runs.goal_next_runs SET followup_pending=false "
                "WHERE tenant_id=%s AND run_id=%s",
                (str(principal.tenant_id), run_id),
            )

    def prepare(
        self, principal: PrincipalContext, goal_id: str, command: GoalNextResolveRequest
    ) -> FrozenGoalNext:
        change_snapshot = self._gap_store.capture_change_snapshot()
        current = self._gaps.get(principal, goal_id)
        if self._authorizer is None or not self._authorizer(principal, current.goal):
            raise GoalNextDenied("Next resolution is not authorized")
        if current.goal.status != "active":
            raise GoalNextNotReady("inactive")
        gap = current.current_gap
        if gap.freshness != "current" or gap.assessment_id is None:
            raise GoalNextNotReady("needs_gap_refresh")
        if (
            current.goal.version_id != command.expected_goal_version_id
            or gap.assessment_id != command.expected_gap_assessment_id
        ):
            raise GoalNextConflict("Goal or Gap assessment changed")
        assessment = self._gap_store.get_assessment(principal, gap.assessment_id)
        if assessment is None:
            raise GoalNextDenied("Gap assessment is unavailable")
        self._answering.reauthorize(principal, assessment.released)
        run_id = RunId(
            "goal-next:"
            + goal_digest(
                [str(principal.tenant_id), str(principal.principal_id), command.command_id]
            )[:32]
        )
        question = (
            f"As of {self._clock.now().isoformat()}, what is the single next useful commitment "
            "for this Goal, given its current Gap? "
            "Consider relevant existing work, inquiries and Goals before proposing anything new. "
            "Find grounded capability, availability, access and authority relevant to that step. "
            "Return a Question, an Action recommendation or a Goal proposal with a cited rationale."
        )
        context = self._retrieval.bootstrap(
            principal.tenant_id,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=run_id,
                question=question,
            ),
        )
        catalog = self._goals.load(
            principal.tenant_id,
            principal,
            context.snapshot,
            object_ids=(current.goal.owner_object_id, *current.goal.grounded_object_ids),
            limit=16,
        )
        related = tuple(g for g in catalog.goals if g.goal_id != goal_id)
        next_context = GoalNextContext(
            goal_version_id=current.goal.version_id,
            gap_assessment_id=assessment.assessment_id,
            gap_text=assessment.released.answer.rendered_text,
            related_goals=tuple(
                GoalNextGoalCandidate(
                    goal_id=g.goal_id,
                    version_id=g.version_id,
                    desired_state=g.desired_state,
                    status=g.status,
                )
                for g in related
            ),
            related_goals_complete=catalog.complete,
        )
        feedback, feedback_inputs = load_feedback(
            self._connect, self._answering, principal, goal_id
        )
        request = QuestionRequest(
            goal_feedback_context=feedback if feedback.episodes else None,
            goal_feedback_inputs=feedback_inputs,
            tenant_id=principal.tenant_id,
            principal=principal,
            question_run_id=run_id,
            question=question,
            goal_id=goal_id,
            snapshot=context.snapshot,
            goal_publication_sequence=catalog.publication_sequence,
            goal_next_context=next_context,
            config=self._config.model_copy(
                update={
                    "goal_gap": False,
                    "prompt_version": self._config.prompt_version + ":goal-next-v7",
                    "max_search_rounds": 1,
                }
            ),
        )
        return FrozenGoalNext(
            change_snapshot=change_snapshot,
            command=command,
            question=request,
            gap=assessment,
            related_goals=related,
        )

    def compute(self, principal: PrincipalContext, frozen: FrozenGoalNext) -> ReleasedGoalNext:
        self.reauthorize(principal, frozen, current=True)
        goal = self._gaps.get(principal, frozen.gap.goal_id).goal
        if self._authorizer is None or not self._authorizer(principal, goal):
            raise GoalNextDenied("Next resolution is not authorized")
        released = self._answering.ask_with_receipt(frozen.question)
        if released.answer.goal_next is None:
            raise GoalNextConflict("No validated Next was released")
        result = ReleasedGoalNext(frozen=frozen, released=released)
        self.reauthorize(principal, frozen, current=True)
        self._answering.reauthorize(principal, released)
        self.check_state_versions(principal, released.receipt.state_entry_ids)
        with self._connect() as connection:
            check_next_changes(connection, principal, result)
        return result

    def reauthorize(
        self, principal: PrincipalContext, frozen: FrozenGoalNext, *, current: bool
    ) -> None:
        if principal != frozen.question.principal:
            raise GoalNextDenied("Next belongs to another authorized scope")
        self._answering.reauthorize(
            principal, frozen.gap.released, require_current_coverage=current
        )
        snapshot = frozen.question.snapshot
        assert snapshot is not None
        if frozen.related_goals:
            visible = self._goals.load(
                principal.tenant_id,
                principal,
                snapshot,
                goal_ids=tuple(g.goal_id for g in frozen.related_goals),
                limit=16,
                publication_sequence=frozen.question.goal_publication_sequence,
            )
            if {g.version_id for g in visible.goals} != {
                g.version_id for g in frozen.related_goals
            }:
                raise GoalNextDenied("Related Goal input is no longer authorized")
        self._answering.reauthorize_feedback(frozen.question)
        if current:
            self.check_feedback(principal, frozen)
            view = self._gaps.get(principal, frozen.gap.goal_id)
            if (
                view.goal.status != "active"
                or view.goal.version_id != frozen.command.expected_goal_version_id
                or view.current_gap.assessment_id != frozen.command.expected_gap_assessment_id
                or view.current_gap.freshness != "current"
            ):
                raise GoalNextConflict("Next input assessment is no longer current")
            self.check_state_versions(principal, frozen.gap.released.receipt.state_entry_ids)
            with self._connect() as conn:
                if frozen.related_goals:
                    heads = conn.execute(
                        "SELECT v.version_id FROM semantic_runs.goal_entries e "
                        "JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id "
                        "AND v.goal_id=e.goal_id AND v.version=e.current_version "
                        "WHERE e.tenant_id=%s AND e.goal_id=ANY(%s)",
                        (str(principal.tenant_id), [g.goal_id for g in frozen.related_goals]),
                    ).fetchall()
                    if {r[0] for r in heads} != {g.version_id for g in frozen.related_goals}:
                        raise GoalNextConflict("Related Goal changed")

    def check_feedback(self, principal: PrincipalContext, frozen: FrozenGoalNext) -> None:
        feedback, _ = load_feedback(self._connect, self._answering, principal, frozen.gap.goal_id)
        current = feedback if feedback.episodes else None
        if current != frozen.question.goal_feedback_context:
            raise GoalNextConflict("Goal feedback changed; resolve again")

    def check_state_versions(self, principal: PrincipalContext, versions: tuple[str, ...]) -> None:
        if not versions:
            return
        with self._connect() as conn:
            changed = conn.execute(
                "SELECT 1 FROM semantic_runs.object_local_state_entry_versions old "
                "JOIN semantic_runs.object_local_state_entry_versions newer "
                "ON newer.tenant_id=old.tenant_id AND newer.object_id=old.object_id "
                "AND newer.access_scope_digest=old.access_scope_digest "
                "AND newer.entry_id=old.entry_id AND newer.entry_version>old.entry_version "
                "WHERE old.tenant_id=%s AND old.entry_version_id=ANY(%s) LIMIT 1",
                (str(principal.tenant_id), list(versions)),
            ).fetchone()
        if changed is not None:
            raise GoalNextConflict("Referenced State changed")
