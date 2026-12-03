"""Authorized persistence for explicit Goal-scoped authority bindings."""

import hashlib
from collections.abc import Callable
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import PrincipalContext, TenantId
from fyralis.objects import ObjectKind, ObjectPublicationFence, ObjectRegistry
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.authority import (
    AuthorityBinding,
    AuthorityBindingVersion,
    authority_is_active,
)
from fyralis.semantic_loop.goal_store import PostgresGoalStore


class AuthorityBindingConflict(ValueError):
    pass


class PostgresAuthorityBindingStore:
    def __init__(self, connect: Callable[[], Connection[Any]]) -> None:
        self._connect = connect
        self._goals = PostgresGoalStore(connect)
        self._evidence = EvidenceLedger(connect)
        self._objects = ObjectRegistry(connect, self._evidence)

    def write(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        command_id: str,
        binding: AuthorityBinding,
        expected_version: int,
    ) -> AuthorityBindingVersion:
        self._validate_references(tenant_id, principal, snapshot, binding)
        digest = hashlib.sha256(binding.model_dump_json().encode()).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock(cursor, tenant_id)
            cursor.execute(
                "SELECT binding_id,version,request_digest "
                "FROM semantic_runs.authority_binding_commands "
                "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
                (str(tenant_id), str(principal.principal_id), command_id),
            )
            replay = cursor.fetchone()
            if replay is not None:
                if (replay["binding_id"], replay["request_digest"]) != (
                    binding.binding_id,
                    digest,
                ):
                    raise AuthorityBindingConflict("Authority command changed")
                return self._version(cursor, tenant_id, binding.binding_id, int(replay["version"]))
            current = self._current_version(cursor, tenant_id, binding.binding_id)
            if current != expected_version:
                raise AuthorityBindingConflict("Authority binding version changed")
            ObjectPublicationFence.check(
                cursor, tenant_id, binding.model_dump(mode="json"), AuthorityBindingConflict
            )
            version = current + 1
            cursor.execute(
                "INSERT INTO semantic_runs.authority_binding_versions "
                "(tenant_id,binding_id,version,subject_object_id,authority_scope,status,"
                "target_goal_ids,basis_evidence_ids,record) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    str(tenant_id),
                    binding.binding_id,
                    version,
                    str(binding.subject_object_id),
                    binding.scope,
                    binding.status,
                    list(binding.target_goal_ids),
                    [str(item) for item in binding.basis_evidence_ids],
                    Jsonb(binding.model_dump(mode="json")),
                ),
            )
            cursor.execute(
                "INSERT INTO semantic_runs.authority_binding_commands "
                "(tenant_id,principal_id,command_id,binding_id,version,request_digest) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    str(tenant_id),
                    str(principal.principal_id),
                    command_id,
                    binding.binding_id,
                    version,
                    digest,
                ),
            )
            return self._version(cursor, tenant_id, binding.binding_id, version)

    def current(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        binding_id: str,
    ) -> AuthorityBindingVersion | None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            version = self._current_version(cursor, tenant_id, binding_id)
            if version == 0:
                return None
            binding = self._version(cursor, tenant_id, binding_id, version)
        return (
            binding if self._references_visible(tenant_id, principal, snapshot, binding) else None
        )

    def active_for_goal(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        goal_id: str,
        at: datetime,
    ) -> tuple[AuthorityBindingVersion, ...]:
        selected = self._goals.load(tenant_id, principal, snapshot, goal_ids=(goal_id,), limit=1)
        if len(selected.goals) != 1:
            raise AuthorityBindingConflict("Goal is absent or inaccessible")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT DISTINCT ON (binding_id) record,version,created_at "
                "FROM semantic_runs.authority_binding_versions WHERE tenant_id=%s "
                "ORDER BY binding_id,version DESC",
                (str(tenant_id),),
            )
            bindings = tuple(
                self._record_version(row)
                for row in cursor.fetchall()
                if goal_id in row["record"]["target_goal_ids"]
            )
        return tuple(
            binding
            for binding in bindings
            if authority_is_active(binding, at=at)
            and self._references_visible(tenant_id, principal, snapshot, binding)
        )

    def _validate_references(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        binding: AuthorityBinding,
    ) -> None:
        selected = self._goals.load(
            tenant_id,
            principal,
            snapshot,
            goal_ids=binding.target_goal_ids,
            limit=len(binding.target_goal_ids),
        )
        if {item.goal_id for item in selected.goals} != set(binding.target_goal_ids):
            raise AuthorityBindingConflict("Authority targets are absent or inaccessible")
        evidence = self._evidence.get_many(tenant_id, binding.basis_evidence_ids, principal)
        if {item.evidence_id for item in evidence} != set(binding.basis_evidence_ids):
            raise AuthorityBindingConflict("Authority basis Evidence is absent or inaccessible")
        subject = self._objects.get(tenant_id, binding.subject_object_id, principal)
        if subject is None or subject.kind != ObjectKind.PERSON:
            raise AuthorityBindingConflict("Authority subject must be a Person Object")

    def _references_visible(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        binding: AuthorityBinding,
    ) -> bool:
        selected = self._goals.load(
            tenant_id,
            principal,
            snapshot,
            goal_ids=binding.target_goal_ids,
            limit=len(binding.target_goal_ids),
        )
        if {item.goal_id for item in selected.goals} != set(binding.target_goal_ids):
            return False
        evidence = self._evidence.get_many(tenant_id, binding.basis_evidence_ids, principal)
        if {item.evidence_id for item in evidence} != set(binding.basis_evidence_ids):
            return False
        subject = self._objects.get(tenant_id, binding.subject_object_id, principal)
        return subject is not None and subject.kind == ObjectKind.PERSON

    @staticmethod
    def _current_version(cursor: Any, tenant_id: TenantId, binding_id: str) -> int:
        cursor.execute(
            "SELECT COALESCE(max(version),0) AS version "
            "FROM semantic_runs.authority_binding_versions WHERE tenant_id=%s AND binding_id=%s",
            (str(tenant_id), binding_id),
        )
        return int(cursor.fetchone()["version"])

    @staticmethod
    def _lock(cursor: Any, tenant_id: TenantId) -> None:
        ObjectPublicationFence.acquire(cursor, tenant_id, shared=True)
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("fyralis-authority:" + str(tenant_id),),
        )

    @staticmethod
    def _version(
        cursor: Any, tenant_id: TenantId, binding_id: str, version: int
    ) -> AuthorityBindingVersion:
        cursor.execute(
            "SELECT record,version,created_at FROM semantic_runs.authority_binding_versions "
            "WHERE tenant_id=%s AND binding_id=%s AND version=%s",
            (str(tenant_id), binding_id, version),
        )
        row = cursor.fetchone()
        if row is None:
            raise AuthorityBindingConflict("Authority command receipt is absent")
        return PostgresAuthorityBindingStore._record_version(row)

    @staticmethod
    def _record_version(row: dict[str, Any]) -> AuthorityBindingVersion:
        record = dict(row["record"])
        record["target_goal_ids"] = tuple(record["target_goal_ids"])
        record["basis_evidence_ids"] = tuple(record["basis_evidence_ids"])
        for field in ("valid_from", "valid_to"):
            if isinstance(record.get(field), str):
                record[field] = datetime.fromisoformat(record[field].replace("Z", "+00:00"))
        return AuthorityBindingVersion.model_validate(
            {**record, "version": row["version"], "created_at": row["created_at"]}
        )


__all__ = ["AuthorityBindingConflict", "PostgresAuthorityBindingStore"]
