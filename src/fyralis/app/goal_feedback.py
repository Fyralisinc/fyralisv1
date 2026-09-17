"""Bounded derived context and flat original-input authorization for Goal feedback."""

import json
from collections.abc import Callable
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.answering import (
    GoalFeedbackInput,
    PostgresGoalNextStore,
    PostgresGoalOutcomeStore,
    QuestionAnsweringService,
    QuestionRequest,
    ReleasedGoalNext,
    ReleasedQuestionAnswer,
)
from fyralis.foundation import FyralisError, PrincipalContext, RunId
from fyralis.semantic_loop import GoalFeedbackContext, GoalFeedbackEpisode, goal_digest


def release_inputs(released: ReleasedQuestionAnswer) -> tuple[GoalFeedbackInput, ...]:
    receipt = released.receipt
    own = GoalFeedbackInput(
        principal=receipt.request.principal,
        inputs=receipt.inputs,
        evidence_ids=tuple(
            sorted(
                set(receipt.inputs.evidence_ids)
                | {e for g in receipt.goal_history for e in g.supporting_evidence_ids},
                key=str,
            )
        ),
        object_ids=tuple(sorted(set(receipt.inputs.object_ids) | set(receipt.goal_names), key=str)),
    )
    return (*receipt.request.goal_feedback_inputs, own)


def next_inputs(result: ReleasedGoalNext) -> tuple[GoalFeedbackInput, ...]:
    inputs = [*release_inputs(result.frozen.gap.released), *release_inputs(result.released)]
    inputs[-1] = inputs[-1].model_copy(
        update={
            "evidence_ids": tuple(
                sorted(
                    set(inputs[-1].evidence_ids)
                    | {e for g in result.frozen.related_goals for e in g.supporting_evidence_ids},
                    key=str,
                )
            ),
            "object_ids": tuple(
                sorted(
                    set(inputs[-1].object_ids)
                    | {
                        o
                        for g in result.frozen.related_goals
                        for o in (g.owner_object_id, *g.grounded_object_ids)
                    },
                    key=str,
                )
            ),
        }
    )
    return unique_inputs(tuple(inputs))


def unique_inputs(inputs: tuple[GoalFeedbackInput, ...]) -> tuple[GoalFeedbackInput, ...]:
    return tuple({goal_digest(value): value for value in inputs}.values())


def authorize_inputs(
    answering: QuestionAnsweringService,
    principal: PrincipalContext,
    inputs: tuple[GoalFeedbackInput, ...],
) -> None:
    answering.reauthorize_feedback(
        QuestionRequest(
            tenant_id=principal.tenant_id,
            principal=principal,
            question_run_id=RunId("goal-feedback-authorization"),
            question="Authorize the complete original input closure.",
            goal_feedback_inputs=inputs,
        )
    )


def load_feedback(
    connect: Callable[[], Connection[Any]],
    answering: QuestionAnsweringService,
    principal: PrincipalContext,
    goal_id: str,
) -> tuple[GoalFeedbackContext, tuple[GoalFeedbackInput, ...]]:
    # Bound candidates before loading payloads. Coverage is deliberately not claimed complete:
    # inaccessible candidate existence cannot change an exposed count or completeness flag.
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT e.* FROM semantic_runs.goal_expectations e "
            "JOIN semantic_runs.goal_outcome_assessments a ON a.tenant_id=e.tenant_id "
            "AND a.assessment_id=e.latest_assessment_id "
            "WHERE e.tenant_id=%s AND e.principal_id=%s AND (e.goal_id=%s OR e.goal_id IN "
            "(SELECT child_goal_id FROM semantic_runs.goal_child_origins WHERE tenant_id=%s "
            "AND parent_goal_id=%s)) ORDER BY a.created_at DESC,a.assessment_id DESC LIMIT 16",
            (
                str(principal.tenant_id),
                str(principal.principal_id),
                goal_id,
                str(principal.tenant_id),
                goal_id,
            ),
        )
        rows = cur.fetchall()
    store, next_store = PostgresGoalOutcomeStore(connect), PostgresGoalNextStore(connect)
    episodes: list[GoalFeedbackEpisode] = []
    inputs: list[GoalFeedbackInput] = []
    for row in rows:
        baseline_row = next_store.get(principal, run_id=row["next_run_id"])
        outcome_row = store.assessment(principal, row["latest_assessment_id"])
        if baseline_row is None or outcome_row is None or outcome_row["released"] is None:
            continue
        baseline = next_store.released(baseline_row)
        released = ReleasedQuestionAnswer.model_validate_json(json.dumps(outcome_row["released"]))
        dependencies = unique_inputs((*next_inputs(baseline), *release_inputs(released)))
        try:
            authorize_inputs(answering, principal, dependencies)
        except (FyralisError, PermissionError):
            continue
        expectation = store.payload(row)
        assert released.answer.goal_outcome is not None
        summary = "\n".join(s.text for s in released.answer.segments)
        episodes.append(
            GoalFeedbackEpisode(
                expectation_id=row["expectation_id"],
                assessment_id=row["latest_assessment_id"],
                parent_goal_version_id=expectation.context.parent_goal_version_id,
                expected_effect=expectation.context.expectation.parent_effect,
                summary=summary[:6000],
            )
        )
        inputs.extend(dependencies)
        if len(episodes) == 4:
            break
    return GoalFeedbackContext(episodes=tuple(episodes), complete=False), unique_inputs(
        tuple(inputs)
    )


def lock_feedback(connection: Connection[Any], principal: PrincipalContext, goal_id: str) -> None:
    from fyralis.answering import GoalOutcomeConflict

    row = connection.execute(
        "SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0))",
        (f"goal-feedback:{principal.tenant_id}:{principal.principal_id}:{goal_id}",),
    ).fetchone()
    if row is None or not row[0]:
        raise GoalOutcomeConflict("Goal feedback is changing; retry")
