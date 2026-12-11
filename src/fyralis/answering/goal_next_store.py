"""Durable Next execution receipts. The application owns all read/write authorization."""

import json
from collections.abc import Callable
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.answering.goal_gap_store import gap_principal_digest
from fyralis.answering.goal_next_types import (
    FrozenGoalNext,
    GoalNextConflict,
    GoalNextDenied,
    GoalNextResolveRequest,
    ReleasedGoalNext,
)
from fyralis.answering.types import GroundedAnswer, ReleasedQuestionAnswer
from fyralis.foundation import Contract, EvidenceId, PrincipalContext
from fyralis.semantic_loop import GoalAssessmentContext, goal_digest

_REFERENCED_GAP = """
    LEFT JOIN LATERAL (
        SELECT a.record FROM semantic_runs.goal_gap_assessments a
        JOIN semantic_runs.goal_gap_views v USING (tenant_id,view_id)
        WHERE a.tenant_id=n.tenant_id
          AND a.assessment_id=n.frozen#>>'{command,expected_gap_assessment_id}'
          AND v.principal_digest=%s
    ) gap ON n.frozen ? 'gap_digest'
"""


class _StoredNextRelease(Contract):
    released: ReleasedQuestionAnswer
    frozen_digest: str
    assessment_context_digest: str


def _pack_frozen(frozen: FrozenGoalNext) -> dict[str, Any]:
    return frozen.model_dump(mode="json", exclude={"gap"}) | {"gap_digest": goal_digest(frozen.gap)}


def _pack_release(result: ReleasedGoalNext) -> dict[str, Any]:
    return _StoredNextRelease(
        released=result.released,
        frozen_digest=goal_digest(result.frozen),
        assessment_context_digest=goal_digest(
            result.frozen.gap.released.receipt.request.goal_assessment_context
        ),
    ).model_dump(mode="json")


class PostgresGoalNextStore:
    def __init__(self, connect: Callable[[], Connection[Any]]) -> None:
        self._connect = connect

    def get(self, principal: PrincipalContext, *, run_id: str) -> dict[str, Any] | None:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT n.*,gap.record AS gap_record FROM semantic_runs.goal_next_runs n "
                + _REFERENCED_GAP
                + " WHERE n.tenant_id=%s AND n.principal_id=%s AND n.run_id=%s",
                (
                    gap_principal_digest(principal),
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    run_id,
                ),
            )
            row = cur.fetchone()
        if (
            row
            and "gap_digest" in row["frozen"]
            and row["gap_record"] is None
            and row["frozen"]["question"]["principal"] != principal.model_dump(mode="json")
        ):
            raise GoalNextDenied("Next belongs to another authorized scope")
        return row

    def register(self, principal: PrincipalContext, frozen: FrozenGoalNext) -> None:
        if frozen.gap.assessment_id != frozen.command.expected_gap_assessment_id:
            raise GoalNextConflict("Frozen Next does not match the Gap assessment")
        request_digest = goal_digest([frozen.gap.goal_id, frozen.command.model_dump(mode="json")])
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO semantic_runs.goal_next_runs "
                "(tenant_id,principal_id,command_id,run_id,goal_id,request_digest,frozen,status) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,'pending') ON CONFLICT DO NOTHING",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    frozen.command.command_id,
                    str(frozen.question.question_run_id),
                    frozen.gap.goal_id,
                    request_digest,
                    Jsonb(_pack_frozen(frozen)),
                ),
            )

    def original_packet(
        self, principal: PrincipalContext, *, run_id: str
    ) -> tuple[str, str, tuple[EvidenceId, ...]] | None:
        """Read issued original membership without hydrating the complete proof history.

        This is not closure authorization. The Goal Next WorkInput still reauthorizes
        the complete released inputs; each original requires its fresh Evidence read.
        """
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT n.goal_id,n.request_digest,n.proposal_digest,"
                "released ? 'frozen' AS legacy_release,"
                "released->>'assessment_context_digest' AS assessment_context_digest,"
                "COALESCE(frozen#>>'{gap,goal_id}',gap.record->>'goal_id') AS frozen_goal_id,"
                "released#>>'{frozen,gap,goal_id}' AS released_goal_id,"
                "frozen->'command' AS command,released#>'{frozen,command}' AS saved_command,"
                "released#>'{released,answer}' AS answer,"
                "COALESCE(frozen#>'{gap,released,receipt,request,goal_assessment_context}',"
                "gap.record#>'{released,receipt,request,goal_assessment_context}') AS assessment,"
                "released#>'{frozen,gap,released,receipt,request,goal_assessment_context}' "
                "AS saved_assessment FROM semantic_runs.goal_next_runs n "
                + _REFERENCED_GAP
                + " WHERE n.tenant_id=%s AND n.principal_id=%s AND n.run_id=%s",
                (
                    gap_principal_digest(principal),
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    run_id,
                ),
            )
            row = cur.fetchone()
        if row is None:
            return None
        command = GoalNextResolveRequest.model_validate_json(json.dumps(row["command"]))
        answer = GroundedAnswer.model_validate_json(json.dumps(row["answer"]))
        if row["legacy_release"]:
            assessment_matches = (
                row["frozen_goal_id"] == row["released_goal_id"]
                and row["command"] == row["saved_command"]
                and row["assessment"] == row["saved_assessment"]
            )
        else:
            assessment_matches = goal_digest(row["assessment"]) == row["assessment_context_digest"]
        if (
            row["goal_id"] != row["frozen_goal_id"]
            or not assessment_matches
            or answer.goal_id != row["goal_id"]
            or answer.goal_version_id != command.expected_goal_version_id
            or goal_digest([row["goal_id"], command.model_dump(mode="json")])
            != row["request_digest"]
            or goal_digest(answer.goal_next) != row["proposal_digest"]
        ):
            raise GoalNextConflict("Stored Next original membership differs from publication")
        details = answer.goal_next
        if details is None or details.recommendation is None:
            raise GoalNextConflict("Original-source packet requires a released recommendation")
        by_handle = {c.handle: c.evidence_id for s in answer.segments for c in s.citations}
        context = (
            GoalAssessmentContext.model_validate_json(json.dumps(row["assessment"]))
            if row["assessment"] is not None
            else None
        )
        ids = tuple(
            dict.fromkeys(
                (
                    *(by_handle[h] for h in details.recommendation.basis_evidence),
                    *(
                        (s.evidence_id for s in context.sources if s.role != "goal_intent")
                        if context
                        else ()
                    ),
                )
            )
        )
        return row["goal_id"], command.expected_goal_version_id, ids

    def claim(self, principal: PrincipalContext, run_id: str) -> bool:
        with self._connect() as conn:
            return (
                conn.execute(
                    "UPDATE semantic_runs.goal_next_runs SET status='running',"
                    "updated_at=clock_timestamp() "
                    "WHERE tenant_id=%s AND principal_id=%s AND run_id=%s AND status='pending' "
                    "RETURNING run_id",
                    (str(principal.tenant_id), str(principal.principal_id), run_id),
                ).fetchone()
                is not None
            )

    def semantic_complete(self, principal: PrincipalContext, run_id: str) -> bool:
        with self._connect() as conn:
            return (
                conn.execute(
                    "SELECT 1 FROM semantic_runs.runs "
                    "WHERE tenant_id=%s AND semantic_run_id=%s AND status='completed' "
                    "AND terminal_outcome->>'disposition'='answered' "
                    "AND jsonb_typeof(terminal_outcome->'answer')='object'",
                    (str(principal.tenant_id), run_id),
                ).fetchone()
                is not None
            )

    def indeterminate(self, principal: PrincipalContext, run_id: str) -> bool:
        with self._connect() as conn:
            return (
                conn.execute(
                    "SELECT 1 FROM semantic_runs.runs WHERE tenant_id=%s AND semantic_run_id=%s "
                    "AND status <> 'completed' AND lease_until<=clock_timestamp()",
                    (str(principal.tenant_id), run_id),
                ).fetchone()
                is not None
            )

    def finish(self, principal: PrincipalContext, result: ReleasedGoalNext) -> None:
        run_id = str(result.frozen.question.question_run_id)
        with self._connect() as conn:
            conn.execute(
                "UPDATE semantic_runs.goal_next_runs SET status='completed',released=%s, "
                "proposal_digest=%s,failure_code=NULL,updated_at=clock_timestamp() "
                "WHERE tenant_id=%s AND principal_id=%s AND run_id=%s "
                "AND status IN ('running','failed')",
                (
                    Jsonb(_pack_release(result)),
                    goal_digest(result.released.answer.goal_next),
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    run_id,
                ),
            )

    def fail(self, principal: PrincipalContext, run_id: str, code: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE semantic_runs.goal_next_runs SET status='failed',failure_code=%s, "
                "updated_at=clock_timestamp() WHERE tenant_id=%s AND principal_id=%s "
                "AND run_id=%s AND status='running'",
                (code, str(principal.tenant_id), str(principal.principal_id), run_id),
            )

    @staticmethod
    def frozen(row: dict[str, Any]) -> FrozenGoalNext:
        stored = row["frozen"]
        gap_digest = stored.get("gap_digest")
        if gap_digest is not None:
            gap_record = row["gap_record"]
            if gap_record is None:
                raise GoalNextConflict("Frozen Next Gap assessment is missing")
            stored = {key: value for key, value in stored.items() if key != "gap_digest"} | {
                "gap": gap_record
            }
        result = FrozenGoalNext.model_validate_json(json.dumps(stored))
        if gap_digest is not None and goal_digest(result.gap) != gap_digest:
            raise GoalNextConflict("Frozen Next Gap assessment differs from publication")
        if (
            goal_digest([result.gap.goal_id, result.command.model_dump(mode="json")])
            != row["request_digest"]
        ):
            raise GoalNextConflict("Stored Next request digest mismatch")
        return result

    @staticmethod
    def released(row: dict[str, Any]) -> ReleasedGoalNext:
        frozen = PostgresGoalNextStore.frozen(row)
        if "frozen" in row["released"]:
            result = ReleasedGoalNext.model_validate_json(json.dumps(row["released"]))
            if result.frozen != frozen:
                raise GoalNextConflict("Stored Next input mismatch")
        else:
            stored = _StoredNextRelease.model_validate_json(json.dumps(row["released"]))
            if goal_digest(frozen) != stored.frozen_digest:
                raise GoalNextConflict("Stored Next input mismatch")
            result = ReleasedGoalNext(frozen=frozen, released=stored.released)
        if goal_digest(result.released.answer.goal_next) != row["proposal_digest"]:
            raise GoalNextConflict("Stored Next proposal digest mismatch")
        return result
