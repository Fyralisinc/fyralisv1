"""Bounded derived context and flat original-input authorization for Goal feedback."""

import json
import re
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
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, FyralisError, PrincipalContext, RunId
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import (
    GoalFeedbackContext,
    GoalFeedbackEpisode,
    SemanticExecutionConfig,
    goal_digest,
)

GOAL_FEEDBACK_SOURCES = (
    "fyralis:human-feedback:v1",
    "fyralis:human-goal-clarifications:v1",
    "fyralis:human-goal-outcomes:v1",
    "fyralis:human-goal-decisions:v1",
)


def _original_packet_config(
    config: SemanticExecutionConfig, *, search_rounds: int
) -> SemanticExecutionConfig:
    """Fund known originals from optional Search, preserving the total allowance."""
    search_rounds = min(search_rounds, config.max_search_rounds)
    retired = (config.max_search_rounds - search_rounds) * config.search_max_characters
    reserved = min(
        retired + (config.search_max_characters // 2 if search_rounds else 0),
        retired + search_rounds * (config.search_max_characters - 256),
    )
    borrowed = max(0, reserved - retired)
    per_search = config.search_max_characters - (
        (borrowed + search_rounds - 1) // search_rounds if search_rounds else 0
    )
    return SemanticExecutionConfig.model_validate(
        config.model_dump()
        | {
            "bootstrap_max_characters": config.bootstrap_max_characters + reserved,
            "search_max_characters": per_search,
            "max_search_rounds": search_rounds,
        }
    )


def load_feedback_sources(
    connect: Callable[[], Connection[Any]],
    principal: PrincipalContext,
    goal_id: str,
    snapshot: RetrievalSnapshot,
    *,
    expectation_id: str | None = None,
) -> tuple[EvidenceId, ...]:
    """Offer recent completed native reports even when assimilation made no State change.

    Discovery is bounded and is not authorization. The existing Evidence reader checks
    the exact originals again; the normal frozen Question receipt retains their custody.
    """
    with connect() as connection:
        rows = connection.execute(
            """SELECT item.evidence_id FROM evidence.items item
               CROSS JOIN LATERAL (
                 SELECT jsonb_object_agg(pair->>0,pair->>1) AS value
                 FROM jsonb_array_elements(item.attributes) pair
               ) attrs
               WHERE item.tenant_id=%s AND item.source_instance_id=ANY(%s)
                 AND item.evidence_sequence<=%s
                 AND item.access_compartments <@ %s::text[]
                 AND attrs.value->>'authenticated_principal_id'=%s
                 AND (attrs.value->>'goal_id'=%s OR %s=ANY(
                   string_to_array(attrs.value->>'related_goal_ids',',')))
                 AND (%s::text IS NULL OR attrs.value->>'expectation_id'=%s)
                 AND EXISTS (
                   SELECT 1 FROM workflow_assimilation.batch_members member
                   JOIN workflow_assimilation.batches batch USING(tenant_id,batch_id)
                   JOIN evidence.route_outbox route
                     ON route.tenant_id=member.tenant_id AND route.event_id=member.event_id
                   WHERE member.tenant_id=item.tenant_id
                     AND member.evidence_id=item.evidence_id
                     AND batch.status='complete' AND route.status='published')
                 AND NOT EXISTS (
                   SELECT 1 FROM evidence.route_outbox route
                   WHERE route.tenant_id=item.tenant_id AND route.evidence_id=item.evidence_id
                     AND route.semantic_route='assimilate' AND route.status<>'published')
               ORDER BY item.evidence_sequence DESC LIMIT 8""",
            (
                str(principal.tenant_id),
                list(GOAL_FEEDBACK_SOURCES),
                snapshot.evidence_cutoff_sequence,
                sorted(principal.compartments),
                str(principal.principal_id),
                goal_id,
                goal_id,
                expectation_id,
                expectation_id,
            ),
        ).fetchall()
    ids = tuple(EvidenceId(row[0]) for row in rows)
    ledger = EvidenceLedger(connect)
    reports = (
        {item.evidence_id: item for item in ledger.get_many(principal.tenant_id, ids, principal)}
        if ids
        else {}
    )
    # Explicit original IDs in a report are discovery leads, never read authority.
    # Load them mechanically so lexical Search cannot drop the cited counterexample.
    references = tuple(
        dict.fromkeys(
            EvidenceId(match)
            for identifier in ids
            if identifier in reports
            for match in (
                *re.findall(r"\bev_[a-f0-9]{32}\b", reports[identifier].candidate.content),
                *(
                    value
                    for key, value in reports[identifier].candidate.attributes
                    if key == "corrects_evidence_id" and value
                ),
            )
        )
    )[:8]
    originals = (
        {
            item.evidence_id
            for item in ledger.get_many(principal.tenant_id, references, principal)
            if item.evidence_sequence <= snapshot.evidence_cutoff_sequence
        }
        if references
        else set()
    )
    return tuple(
        dict.fromkeys(
            (
                *(identifier for identifier in ids if identifier in reports),
                *(identifier for identifier in references if identifier in originals),
            )
        )
    )


def release_inputs(released: ReleasedQuestionAnswer) -> tuple[GoalFeedbackInput, ...]:
    receipt = released.receipt
    own = GoalFeedbackInput(
        capability_context=receipt.request.capability_context,
        learning_run_inputs=receipt.request.learning_run_inputs,
        principal=receipt.request.principal,
        inputs=receipt.inputs,
        evidence_ids=tuple(
            sorted(
                set(receipt.inputs.evidence_ids)
                | set(receipt.request.context_evidence_ids)
                | {e for g in receipt.goal_history for e in g.supporting_evidence_ids},
                key=str,
            )
        ),
        object_ids=tuple(
            sorted(
                set(receipt.inputs.object_ids)
                | set(receipt.goal_names)
                | set(receipt.request.context_object_ids),
                key=str,
            )
        ),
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
