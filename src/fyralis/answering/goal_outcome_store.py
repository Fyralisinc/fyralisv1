"""Small receipt store; application services own inference and authorization."""

import json
from collections.abc import Callable
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.answering.goal_outcome_types import FrozenGoalOutcome, GoalExpectation
from fyralis.foundation import PrincipalContext


class PostgresGoalOutcomeStore:
    def __init__(self, connect: Callable[[], Connection[Any]]) -> None:
        self._connect = connect

    def cancel_unexecuted(
        self, principal: PrincipalContext, goal_id: str, expectation_id: str
    ) -> None:
        """Coordinator-only retirement after native cancellation proved no intervention effect."""
        with self._connect() as conn, conn.transaction():
            row = conn.execute(
                "SELECT status,latest_assessment_id FROM semantic_runs.goal_expectations "
                "WHERE tenant_id=%s AND principal_id=%s AND goal_id=%s AND expectation_id=%s FOR UPDATE",
                (str(principal.tenant_id), str(principal.principal_id), goal_id, expectation_id),
            ).fetchone()
            if row is None or row[1] is not None:
                raise ValueError("Only an accessible unevaluated expectation can be retired")
            if row[0] == "open":
                conn.execute(
                    "UPDATE semantic_runs.goal_expectations SET status='cancelled' "
                    "WHERE tenant_id=%s AND expectation_id=%s",
                    (str(principal.tenant_id), expectation_id),
                )

    @staticmethod
    def create(
        connection: Connection[Any], principal: PrincipalContext, value: GoalExpectation
    ) -> None:
        connection.execute(
            "INSERT INTO semantic_runs.goal_expectations "
            "(tenant_id,principal_id,expectation_id,goal_id,next_run_id,payload,created_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (
                str(principal.tenant_id),
                str(principal.principal_id),
                value.expectation_id,
                value.goal_id,
                value.next_run_id,
                Jsonb(value.model_dump(mode="json")),
                value.accepted_at,
            ),
        )

    def expectation(
        self, principal: PrincipalContext, expectation_id: str
    ) -> dict[str, Any] | None:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM semantic_runs.goal_expectations WHERE tenant_id=%s "
                "AND principal_id=%s AND expectation_id=%s",
                (str(principal.tenant_id), str(principal.principal_id), expectation_id),
            )
            return cur.fetchone()

    def assessment(self, principal: PrincipalContext, assessment_id: str) -> dict[str, Any] | None:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM semantic_runs.goal_outcome_assessments WHERE tenant_id=%s "
                "AND principal_id=%s AND assessment_id=%s",
                (str(principal.tenant_id), str(principal.principal_id), assessment_id),
            )
            return cur.fetchone()

    def register(self, principal: PrincipalContext, frozen: FrozenGoalOutcome) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO semantic_runs.goal_outcome_assessments "
                "(tenant_id,principal_id,assessment_id,expectation_id,command_id,frozen,status) "
                "VALUES (%s,%s,%s,%s,%s,%s,'pending') ON CONFLICT DO NOTHING",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    str(frozen.question.question_run_id),
                    frozen.expectation_id,
                    frozen.command.command_id,
                    Jsonb(frozen.model_dump(mode="json")),
                ),
            )

    def claim(self, principal: PrincipalContext, assessment_id: str) -> bool:
        with self._connect() as conn:
            return (
                conn.execute(
                    "UPDATE semantic_runs.goal_outcome_assessments SET status='running' "
                    "WHERE tenant_id=%s AND principal_id=%s AND assessment_id=%s "
                    "AND status='pending' "
                    "RETURNING assessment_id",
                    (str(principal.tenant_id), str(principal.principal_id), assessment_id),
                ).fetchone()
                is not None
            )

    @staticmethod
    def frozen(row: dict[str, Any]) -> FrozenGoalOutcome:
        return FrozenGoalOutcome.model_validate_json(json.dumps(row["frozen"]))

    @staticmethod
    def payload(row: dict[str, Any]) -> GoalExpectation:
        return GoalExpectation.model_validate_json(json.dumps(row["payload"]))
