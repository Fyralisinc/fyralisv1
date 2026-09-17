"""Authorized durable storage for explicit decision requests."""

import hashlib
from collections.abc import Callable
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import PrincipalContext, TenantId
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.decisions import Decision, DecisionVersion
from fyralis.semantic_loop.goal_store import PostgresGoalStore


class DecisionConflict(ValueError):
    pass


class PostgresDecisionStore:
    def __init__(self, connect: Callable[[], Connection[Any]]) -> None:
        self._connect = connect
        self._goals = PostgresGoalStore(connect)
        self._evidence = EvidenceLedger(connect)

    def write(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        command_id: str,
        decision: Decision,
        expected_version: int,
    ) -> DecisionVersion:
        self._validate_references(tenant_id, principal, snapshot, decision)
        digest = hashlib.sha256(decision.model_dump_json().encode()).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT decision_id,version,request_digest FROM semantic_runs.decision_commands "
                "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
                (str(tenant_id), str(principal.principal_id), command_id),
            )
            replay = cursor.fetchone()
            if replay is not None:
                if (replay["decision_id"], replay["request_digest"]) != (
                    decision.decision_id,
                    digest,
                ):
                    raise DecisionConflict("Decision command changed")
                return self._version(
                    cursor, tenant_id, decision.decision_id, int(replay["version"])
                )
            current = self._current_version(cursor, tenant_id, decision.decision_id)
            if current != expected_version:
                raise DecisionConflict("Decision version changed")
            version = current + 1
            cursor.execute(
                "INSERT INTO semantic_runs.decision_versions "
                "(tenant_id,decision_id,version,authority_binding_id,decision_status,"
                "related_goal_ids,record) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    str(tenant_id),
                    decision.decision_id,
                    version,
                    decision.authority_binding_id,
                    decision.status,
                    list(decision.related_goal_ids),
                    Jsonb(decision.model_dump(mode="json")),
                ),
            )
            cursor.execute(
                "INSERT INTO semantic_runs.decision_commands "
                "(tenant_id,principal_id,command_id,decision_id,version,request_digest) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    str(tenant_id), str(principal.principal_id), command_id,
                    decision.decision_id, version, digest,
                ),
            )
            return self._version(cursor, tenant_id, decision.decision_id, version)

    def _validate_references(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        decision: Decision,
    ) -> None:
        goals = self._goals.load(
            tenant_id, principal, snapshot, goal_ids=decision.related_goal_ids,
            limit=len(decision.related_goal_ids),
        )
        if {goal.goal_id for goal in goals.goals} != set(decision.related_goal_ids):
            raise DecisionConflict("Decision Goals are absent or inaccessible")
        evidence = self._evidence.get_many(tenant_id, decision.basis_evidence_ids, principal)
        if {item.evidence_id for item in evidence} != set(decision.basis_evidence_ids):
            raise DecisionConflict("Decision basis Evidence is absent or inaccessible")

    @staticmethod
    def _current_version(cursor: Any, tenant_id: TenantId, decision_id: str) -> int:
        cursor.execute(
            "SELECT COALESCE(max(version),0) AS version FROM semantic_runs.decision_versions "
            "WHERE tenant_id=%s AND decision_id=%s", (str(tenant_id), decision_id)
        )
        return int(cursor.fetchone()["version"])

    @staticmethod
    def _version(
        cursor: Any, tenant_id: TenantId, decision_id: str, version: int
    ) -> DecisionVersion:
        cursor.execute(
            "SELECT record,version,created_at FROM semantic_runs.decision_versions "
            "WHERE tenant_id=%s AND decision_id=%s AND version=%s",
            (str(tenant_id), decision_id, version),
        )
        row = cursor.fetchone()
        if row is None:
            raise DecisionConflict("Decision command receipt is absent")
        record = dict(row["record"])
        record["related_goal_ids"] = tuple(record["related_goal_ids"])
        record["basis_evidence_ids"] = tuple(record["basis_evidence_ids"])
        record["constraints"] = tuple(record["constraints"])
        record["options"] = tuple(record["options"])
        return DecisionVersion.model_validate(
            {**record, "version": row["version"], "created_at": row["created_at"]}
        )


__all__ = ["DecisionConflict", "PostgresDecisionStore"]
