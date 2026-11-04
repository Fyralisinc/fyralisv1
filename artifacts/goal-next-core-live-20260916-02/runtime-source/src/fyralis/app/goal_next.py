"""One read-only next recommendation from an authorized, current Goal Gap."""

from collections.abc import Callable
from typing import Any

from psycopg import Connection

from fyralis.answering import (
    FrozenGoalNext,
    GoalNextConflict,
    GoalNextDenied,
    GoalNextNotReady,
    GoalNextResolveRequest,
    PostgresGoalGapStore,
    QuestionAnsweringService,
    QuestionRequest,
    ReleasedGoalNext,
)
from fyralis.app.goal_gaps import GoalGapAuthorizer, GoalGapService
from fyralis.foundation import PrincipalContext, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    GoalNextContext,
    GoalNextGoalCandidate,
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
    ) -> None:
        self._connect, self._answering, self._retrieval = connect, answering, retrieval
        self._goals, self._gaps, self._gap_store = goals, gaps, gap_store
        self._config, self._authorizer = config, authorizer

    def prepare(
        self, principal: PrincipalContext, goal_id: str, command: GoalNextResolveRequest
    ) -> FrozenGoalNext:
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
            "What is the single next useful commitment for this Goal, given its current Gap? "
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
        request = QuestionRequest(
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
                    "prompt_version": self._config.prompt_version + ":goal-next-v1",
                    "max_search_rounds": 1,
                }
            ),
        )
        return FrozenGoalNext(
            command=command, question=request, gap=assessment, related_goals=related
        )

    def compute(self, principal: PrincipalContext, frozen: FrozenGoalNext) -> ReleasedGoalNext:
        self.reauthorize(principal, frozen, current=True)
        released = self._answering.ask_with_receipt(frozen.question)
        if released.answer.goal_next is None:
            raise GoalNextConflict("No validated Next was released")
        result = ReleasedGoalNext(frozen=frozen, released=released)
        self.reauthorize(principal, frozen, current=True)
        self._answering.reauthorize(principal, released)
        self.check_state_versions(principal, released.receipt.state_entry_ids)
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
        if current:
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
