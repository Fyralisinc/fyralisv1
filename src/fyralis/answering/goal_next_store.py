"""Durable Next execution receipts. The application owns all read/write authorization."""

import json
from collections.abc import Callable
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.answering.goal_next_types import FrozenGoalNext, GoalNextConflict, ReleasedGoalNext
from fyralis.foundation import PrincipalContext
from fyralis.semantic_loop import goal_digest


class PostgresGoalNextStore:
    def __init__(self, connect: Callable[[], Connection[Any]]) -> None:
        self._connect = connect

    def get(self, principal: PrincipalContext, *, run_id: str) -> dict[str, Any] | None:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM semantic_runs.goal_next_runs "
                "WHERE tenant_id=%s AND principal_id=%s AND run_id=%s",
                (str(principal.tenant_id), str(principal.principal_id), run_id),
            )
            return cur.fetchone()

    def register(self, principal: PrincipalContext, frozen: FrozenGoalNext) -> None:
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
                    Jsonb(frozen.model_dump(mode="json")),
                ),
            )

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
                    Jsonb(result.model_dump(mode="json")),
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
        result = FrozenGoalNext.model_validate_json(json.dumps(row["frozen"]))
        if (
            goal_digest([result.gap.goal_id, result.command.model_dump(mode="json")])
            != row["request_digest"]
        ):
            raise GoalNextConflict("Stored Next request digest mismatch")
        return result

    @staticmethod
    def released(row: dict[str, Any]) -> ReleasedGoalNext:
        result = ReleasedGoalNext.model_validate_json(json.dumps(row["released"]))
        if goal_digest(result.released.answer.goal_next) != row["proposal_digest"]:
            raise GoalNextConflict("Stored Next proposal digest mismatch")
        if result.frozen != PostgresGoalNextStore.frozen(row):
            raise GoalNextConflict("Stored Next input mismatch")
        return result
