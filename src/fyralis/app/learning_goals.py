"""Read-only Goal orientation using existing scoped releases and flat input authorization."""

import json
from collections.abc import Callable
from typing import Any

from psycopg import Connection

from fyralis.answering import (
    GoalFeedbackInput,
    PostgresGoalGapStore,
    PostgresGoalNextStore,
    QuestionAnsweringService,
)
from fyralis.app.goal_feedback import (
    authorize_inputs,
    load_feedback,
    next_inputs,
    release_inputs,
    unique_inputs,
)
from fyralis.app.goal_gaps import GoalGapAuthorizer
from fyralis.foundation import Clock, FyralisError, ObjectId, PrincipalContext, RunId, SystemClock
from fyralis.retrieval import PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop import (
    GoalVersion,
    LearningGoalContext,
    LearningGoalLead,
    PostgresGoalStore,
)

ConnectionFactory = Callable[[], Connection[Any]]


class GoalLearningReader:
    def __init__(
        self,
        connect: ConnectionFactory,
        retrieval: PostgresRetrieval,
        goals: PostgresGoalStore,
        answering: QuestionAnsweringService,
        *,
        clock: Clock | None = None,
        gap_authorizer: GoalGapAuthorizer | None = None,
        next_authorizer: GoalGapAuthorizer | None = None,
        outcome_authorizer: GoalGapAuthorizer | None = None,
    ) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()
        self._retrieval = retrieval
        self._goals = goals
        self._answering = answering
        self._gap_authorizer = gap_authorizer
        self._next_authorizer = next_authorizer
        self._outcome_authorizer = outcome_authorizer
        self._gaps = PostgresGoalGapStore(connect)
        self._next = PostgresGoalNextStore(connect)

    def _snapshot(self, principal: PrincipalContext) -> RetrievalSnapshot:
        return self._retrieval.freeze_snapshot(
            principal.tenant_id, principal, RunId("learning-goal-orientation")
        )

    def load(
        self, principal: PrincipalContext, object_ids: tuple[ObjectId, ...]
    ) -> LearningGoalContext | None:
        if not object_ids:
            return None
        catalog = self._goals.load(
            principal.tenant_id,
            principal,
            self._snapshot(principal),
            object_ids=object_ids,
            limit=16,
        )
        leads: list[LearningGoalLead] = []
        dependencies: list[GoalFeedbackInput] = []
        for goal in catalog.goals:
            if goal.status != "active":
                continue
            lead = LearningGoalLead(
                goal_id=goal.goal_id,
                goal_version_id=goal.version_id,
                owner_object_id=goal.owner_object_id,
                desired_state=goal.desired_state,
            )
            view = self._gaps.get_view(principal, goal.version_id)
            if (
                self._gap_authorizer is not None
                and self._gap_authorizer(principal, goal)
                and view is not None
                and view.latest_assessment_id is not None
                and view.requested_generation == view.completed_generation
                and (view.next_due_at is None or view.next_due_at > self._clock.now())
            ):
                assessment = self._gaps.get_assessment(principal, view.latest_assessment_id)
                if assessment is not None:
                    inputs = release_inputs(assessment.released)
                    try:
                        authorize_inputs(self._answering, principal, inputs)
                    except (FyralisError, PermissionError):
                        pass  # Goal remains useful even when its derived Gap is inaccessible.
                    else:
                        lead = lead.model_copy(
                            update={
                                "gap_assessment_id": assessment.assessment_id,
                                "gap": assessment.released.answer.rendered_text,
                            }
                        )
                        dependencies.extend(inputs)
            if (
                lead.gap_assessment_id is not None
                and self._next_authorizer is not None
                and self._next_authorizer(principal, goal)
            ):
                proposal, inputs = self._proposal(principal, lead)
                lead = lead.model_copy(update={"next_proposal": proposal})
                dependencies.extend(inputs)
            if self._outcome_authorizer is not None and self._outcome_authorizer(principal, goal):
                feedback, inputs = load_feedback(
                    self._connect, self._answering, principal, goal.goal_id
                )
                lead = lead.model_copy(
                    update={
                        "outcomes": tuple(e.model_dump(mode="json") for e in feedback.episodes),
                    }
                )
                dependencies.extend(inputs)
            leads.append(lead)
        if not leads:
            return None
        context = LearningGoalContext(
            principal=principal,
            goals=tuple(leads),
            complete=False,
            authorization_inputs=tuple(
                item.model_dump(mode="json") for item in unique_inputs(tuple(dependencies))
            ),
        )
        self.authorize(principal, context)
        return context

    def _proposal(
        self, principal: PrincipalContext, lead: LearningGoalLead
    ) -> tuple[dict[str, Any] | None, tuple[GoalFeedbackInput, ...]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT run_id FROM semantic_runs.goal_next_runs WHERE tenant_id=%s "
                "AND principal_id=%s AND goal_id=%s AND status='completed' "
                "ORDER BY created_at DESC,run_id DESC LIMIT 4",
                (str(principal.tenant_id), str(principal.principal_id), lead.goal_id),
            ).fetchall()
        for row in rows:
            stored = self._next.get(principal, run_id=row[0])
            if stored is None:
                continue
            released = self._next.released(stored)
            if (
                released.frozen.gap.goal_version_id != lead.goal_version_id
                or released.frozen.gap.assessment_id != lead.gap_assessment_id
            ):
                continue
            inputs = next_inputs(released)
            try:
                authorize_inputs(self._answering, principal, inputs)
            except (FyralisError, PermissionError):
                continue
            next_answer = released.released.answer.goal_next
            if next_answer is None or next_answer.recommendation is None:
                continue
            return {
                "run_id": row[0],
                "accepted": stored.get("acceptance") is not None,
                "recommendation": next_answer.recommendation.model_dump(
                    mode="json",
                    exclude={
                        "basis_evidence",
                        "owner_handle",
                        "subject_handles",
                        "focus_objects",
                    },
                ),
                "meaning": "Proposal/expectation only; acceptance does not establish execution.",
            }, inputs
        return None, ()

    def authorize(self, principal: PrincipalContext, context: LearningGoalContext) -> None:
        if principal != context.principal:
            raise PermissionError("Learning Goal context belongs to another principal")
        catalog = self._goals.load(
            principal.tenant_id,
            principal,
            self._snapshot(principal),
            goal_ids=tuple(g.goal_id for g in context.goals),
            limit=16,
        )
        current = {g.version_id for g in catalog.goals if g.status == "active"}
        if any(g.goal_version_id not in current for g in context.goals):
            raise PermissionError("Learning Goal context changed or is no longer accessible")
        self._authorize_feedback(principal, context, catalog.goals)

    def authorize_completed(
        self, principal: PrincipalContext, context: LearningGoalContext
    ) -> None:
        """A saved result uses its historical Goal, without granting new-work freshness."""
        if principal != context.principal:
            raise PermissionError("Learning Goal context belongs to another principal")
        versions = self._goals.load_versions(
            principal.tenant_id,
            principal,
            self._snapshot(principal),
            tuple(g.goal_version_id for g in context.goals),
        )
        by_version = {g.version_id: g for g in versions}
        if any(
            lead.goal_version_id not in by_version
            or by_version[lead.goal_version_id].goal_id != lead.goal_id
            for lead in context.goals
        ):
            raise PermissionError("Completed Learning Goal context is no longer accessible")
        self._authorize_feedback(principal, context, versions)

    def _authorize_feedback(
        self,
        principal: PrincipalContext,
        context: LearningGoalContext,
        versions: tuple[GoalVersion, ...],
    ) -> None:
        by_version = {g.version_id: g for g in versions}
        for lead in context.goals:
            goal = by_version[lead.goal_version_id]
            for present, grant in (
                (lead.gap is not None, self._gap_authorizer),
                (lead.next_proposal is not None, self._next_authorizer),
                (bool(lead.outcomes), self._outcome_authorizer),
            ):
                if present and (grant is None or not grant(principal, goal)):
                    raise PermissionError("Learning Goal feedback permission changed")
        inputs = tuple(
            GoalFeedbackInput.model_validate_json(json.dumps(item))
            for item in context.authorization_inputs
        )
        authorize_inputs(self._answering, principal, inputs)
