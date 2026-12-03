"""Authorized durable storage for explicit decision requests."""

import hashlib
from collections.abc import Callable
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, TenantId
from fyralis.objects import ObjectPublicationFence
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.authority import AuthorityBindingVersion, authority_is_active
from fyralis.semantic_loop.authority_store import PostgresAuthorityBindingStore
from fyralis.semantic_loop.decision_feedback import append_decision_feedback
from fyralis.semantic_loop.decisions import Decision, DecisionVersion, waiting_on_user
from fyralis.semantic_loop.delegations import DelegationVersion, delegation_is_active
from fyralis.semantic_loop.goal_store import PostgresGoalStore
from fyralis.semantic_loop.goals import goal_digest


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
        authority: AuthorityBindingVersion,
        at: datetime,
        expected_version: int,
    ) -> DecisionVersion:
        if decision.status != "open" or waiting_on_user(decision, authority, created_at=at) is None:
            raise DecisionConflict("Decision requires matching active authority")
        self._validate_references(tenant_id, principal, snapshot, decision)
        digest = hashlib.sha256(decision.model_dump_json().encode()).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock(cursor, tenant_id)
            self._validate_current_authority(cursor, tenant_id, authority, at=at)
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
            ObjectPublicationFence.check(
                cursor,
                tenant_id,
                [decision.model_dump(mode="json"), str(authority.subject_object_id)],
                DecisionConflict,
            )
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
                    str(tenant_id),
                    str(principal.principal_id),
                    command_id,
                    decision.decision_id,
                    version,
                    digest,
                ),
            )
            return self._version(cursor, tenant_id, decision.decision_id, version)

    def commit(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        command_id: str,
        decision_id: str,
        chosen_option_id: str,
        actor_object_id: ObjectId,
        authority: AuthorityBindingVersion,
        at: datetime,
        expected_version: int,
        delegation: DelegationVersion | None = None,
    ) -> DecisionVersion:
        digest = hashlib.sha256(
            f"{decision_id}\0{chosen_option_id}\0{actor_object_id}\0"
            f"{'' if delegation is None else delegation.delegation_id}".encode()
        ).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock(cursor, tenant_id)
            self._validate_current_authority(cursor, tenant_id, authority, at=at)
            if delegation is not None:
                self._validate_current_delegation(
                    cursor,
                    tenant_id,
                    delegation,
                    authority=authority,
                    actor_object_id=actor_object_id,
                    at=at,
                )
            replay = self._command(cursor, tenant_id, principal, command_id)
            if replay is not None:
                if (replay["decision_id"], replay["request_digest"]) != (decision_id, digest):
                    raise DecisionConflict("Decision command changed")
                return self._version(cursor, tenant_id, decision_id, int(replay["version"]))
            current_version = self._current_version(cursor, tenant_id, decision_id)
            if current_version != expected_version:
                raise DecisionConflict("Decision version changed")
            current = self._version(cursor, tenant_id, decision_id, current_version)
            if current.status != "open":
                raise DecisionConflict("Decision is not open")
            if current.authority_binding_id != authority.binding_id:
                raise DecisionConflict("Decision authority changed")
            if waiting_on_user(current, authority, created_at=at) is None:
                raise DecisionConflict("Decision authority no longer covers the request")
            if delegation is not None and (
                delegation.scope != current.required_scope
                or not set(current.related_goal_ids).issubset(delegation.target_goal_ids)
            ):
                raise DecisionConflict("Decision Delegation does not cover the request")
            if authority.subject_object_id != actor_object_id and delegation is None:
                raise DecisionConflict("Decision actor lacks named authority")
            ObjectPublicationFence.check(
                cursor,
                tenant_id,
                [
                    str(authority.subject_object_id),
                    str(actor_object_id),
                    None if delegation is None else delegation.model_dump(mode="json"),
                ],
                DecisionConflict,
            )
            committed = current.model_dump(exclude={"version", "created_at"}) | {
                "status": "committed",
                "chosen_option_id": chosen_option_id,
                "committed_by": actor_object_id,
                "committed_via_delegation_id": (
                    None if delegation is None else delegation.delegation_id
                ),
                "committed_at": at,
            }
            value = Decision.model_validate(committed)
            self._validate_references(tenant_id, principal, snapshot, value)
            version = current_version + 1
            self._insert(cursor, tenant_id, value, version)
            append_decision_feedback(connection, principal, snapshot, value, version=version, at=at)
            self._insert_command(
                cursor, tenant_id, principal, command_id, decision_id, version, digest
            )
            return self._version(cursor, tenant_id, decision_id, version)

    def current(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        decision_id: str,
    ) -> DecisionVersion | None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            version = self._current_version(cursor, tenant_id, decision_id)
            if version == 0:
                return None
            decision = self._version(cursor, tenant_id, decision_id, version)
        return (
            decision if self._references_visible(tenant_id, principal, snapshot, decision) else None
        )

    def open(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        limit: int = 100,
    ) -> tuple[DecisionVersion, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("Decision limit must be between 1 and 100")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT record,version,created_at FROM ("
                "SELECT DISTINCT ON (decision_id) decision_id,record,version,created_at,"
                "decision_status "
                "FROM semantic_runs.decision_versions WHERE tenant_id=%s "
                "ORDER BY decision_id,version DESC) current "
                "WHERE decision_status='open' ORDER BY created_at,decision_id LIMIT %s",
                (str(tenant_id), limit),
            )
            decisions = tuple(self._record_version(row) for row in cursor.fetchall())
        return tuple(
            item
            for item in decisions
            if self._references_visible(tenant_id, principal, snapshot, item)
        )

    def committed_for_goal(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        goal_id: str,
    ) -> tuple[DecisionVersion, ...]:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT record,version,created_at FROM ("
                "SELECT DISTINCT ON (decision_id) decision_id,record,version,created_at,"
                "decision_status,related_goal_ids FROM semantic_runs.decision_versions "
                "WHERE tenant_id=%s ORDER BY decision_id,version DESC) current "
                "WHERE decision_status='committed' AND %s=ANY(related_goal_ids) "
                "ORDER BY created_at DESC,decision_id LIMIT 10",
                (str(tenant_id), goal_id),
            )
            decisions = tuple(self._record_version(row) for row in cursor.fetchall())
        return tuple(
            item
            for item in decisions
            if self._references_visible(tenant_id, principal, snapshot, item)
        )

    def feedback_evidence_id(
        self, principal: PrincipalContext, decision: DecisionVersion
    ) -> EvidenceId | None:
        command = (
            "decision-feedback:"
            + goal_digest([str(principal.tenant_id), decision.decision_id, decision.version])[:32]
        )
        with self._connect() as connection:
            row = connection.execute(
                "SELECT evidence_id FROM evidence.append_receipts "
                "WHERE tenant_id=%s AND command_id=%s",
                (str(principal.tenant_id), command),
            ).fetchone()
        if row is None:
            return None
        evidence = self._evidence.get(principal.tenant_id, EvidenceId(row[0]), principal)
        return None if evidence is None else evidence.evidence_id

    def _validate_references(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        decision: Decision,
    ) -> None:
        goals = self._goals.load(
            tenant_id,
            principal,
            snapshot,
            goal_ids=decision.related_goal_ids,
            limit=len(decision.related_goal_ids),
        )
        if {goal.goal_id for goal in goals.goals} != set(decision.related_goal_ids):
            raise DecisionConflict("Decision Goals are absent or inaccessible")
        evidence = self._evidence.get_many(tenant_id, decision.basis_evidence_ids, principal)
        if {item.evidence_id for item in evidence} != set(decision.basis_evidence_ids):
            raise DecisionConflict("Decision basis Evidence is absent or inaccessible")

    def _references_visible(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        decision: Decision,
    ) -> bool:
        try:
            self._validate_references(tenant_id, principal, snapshot, decision)
        except DecisionConflict:
            return False
        return True

    @staticmethod
    def _validate_current_authority(
        cursor: Any,
        tenant_id: TenantId,
        authority: AuthorityBindingVersion,
        *,
        at: datetime,
    ) -> None:
        cursor.execute(
            "SELECT record,version,created_at FROM semantic_runs.authority_binding_versions "
            "WHERE tenant_id=%s AND binding_id=%s ORDER BY version DESC LIMIT 1",
            (str(tenant_id), authority.binding_id),
        )
        row = cursor.fetchone()
        if row is None:
            raise DecisionConflict("Decision authority is absent")
        current = PostgresAuthorityBindingStore._record_version(row)
        if current != authority or not authority_is_active(current, at=at):
            raise DecisionConflict("Decision authority is no longer current")

    @staticmethod
    def _validate_current_delegation(
        cursor: Any,
        tenant_id: TenantId,
        delegation: DelegationVersion,
        *,
        authority: AuthorityBindingVersion,
        actor_object_id: ObjectId,
        at: datetime,
    ) -> None:
        cursor.execute(
            "SELECT record,version,created_at FROM semantic_runs.delegation_versions "
            "WHERE tenant_id=%s AND delegation_id=%s ORDER BY version DESC LIMIT 1",
            (str(tenant_id), delegation.delegation_id),
        )
        row = cursor.fetchone()
        if row is None:
            raise DecisionConflict("Decision Delegation is absent")
        record = dict(row["record"])
        record["target_goal_ids"] = tuple(record["target_goal_ids"])
        for field in ("valid_from", "valid_to", "accepted_at", "revoked_at"):
            if isinstance(record.get(field), str):
                record[field] = datetime.fromisoformat(record[field].replace("Z", "+00:00"))
        current = DelegationVersion.model_validate(
            {**record, "version": row["version"], "created_at": row["created_at"]}
        )
        if (
            current != delegation
            or not delegation_is_active(current, at=at)
            or current.parent_binding_id != authority.binding_id
            or current.delegate_object_id != actor_object_id
            or current.scope != authority.scope
            or not authority.delegable
            or not set(current.target_goal_ids).issubset(authority.target_goal_ids)
        ):
            raise DecisionConflict("Decision Delegation is no longer current")

    @staticmethod
    def _command(
        cursor: Any,
        tenant_id: TenantId,
        principal: PrincipalContext,
        command_id: str,
    ) -> dict[str, Any] | None:
        cursor.execute(
            "SELECT decision_id,version,request_digest FROM semantic_runs.decision_commands "
            "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
            (str(tenant_id), str(principal.principal_id), command_id),
        )
        row = cursor.fetchone()
        return None if row is None else dict(row)

    @staticmethod
    def _insert(cursor: Any, tenant_id: TenantId, decision: Decision, version: int) -> None:
        ObjectPublicationFence.check(
            cursor, tenant_id, decision.model_dump(mode="json"), DecisionConflict
        )
        cursor.execute(
            "INSERT INTO semantic_runs.decision_versions "
            "(tenant_id,decision_id,version,authority_binding_id,decision_status,"
            "related_goal_ids,record) VALUES (%s,%s,%s,%s,%s,%s,%s)",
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

    @staticmethod
    def _insert_command(
        cursor: Any,
        tenant_id: TenantId,
        principal: PrincipalContext,
        command_id: str,
        decision_id: str,
        version: int,
        digest: str,
    ) -> None:
        cursor.execute(
            "INSERT INTO semantic_runs.decision_commands "
            "(tenant_id,principal_id,command_id,decision_id,version,request_digest) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            (
                str(tenant_id),
                str(principal.principal_id),
                command_id,
                decision_id,
                version,
                digest,
            ),
        )

    @staticmethod
    def _lock(cursor: Any, tenant_id: TenantId) -> None:
        # Committing a decision may add its native author reference in this transaction.
        ObjectPublicationFence.acquire(cursor, tenant_id)
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("fyralis-authority:" + str(tenant_id),),
        )

    @staticmethod
    def _current_version(cursor: Any, tenant_id: TenantId, decision_id: str) -> int:
        cursor.execute(
            "SELECT COALESCE(max(version),0) AS version FROM semantic_runs.decision_versions "
            "WHERE tenant_id=%s AND decision_id=%s",
            (str(tenant_id), decision_id),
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
        return PostgresDecisionStore._record_version(row)

    @staticmethod
    def _record_version(row: dict[str, Any]) -> DecisionVersion:
        record = dict(row["record"])
        record["related_goal_ids"] = tuple(record["related_goal_ids"])
        record["basis_evidence_ids"] = tuple(record["basis_evidence_ids"])
        record["constraints"] = tuple(record["constraints"])
        record["options"] = tuple(record["options"])
        if isinstance(record.get("committed_at"), str):
            record["committed_at"] = datetime.fromisoformat(record["committed_at"])
        return DecisionVersion.model_validate(
            {**record, "version": row["version"], "created_at": row["created_at"]}
        )


__all__ = ["DecisionConflict", "PostgresDecisionStore"]
