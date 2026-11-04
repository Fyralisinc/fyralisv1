"""Durable accepted delegations bounded by one current authority binding."""

import hashlib
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import ObjectId, PrincipalContext, TenantId
from fyralis.objects import ObjectKind, ObjectPublicationFence, ObjectRegistry
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.authority import AuthorityBindingVersion, authority_is_active
from fyralis.semantic_loop.authority_store import PostgresAuthorityBindingStore
from fyralis.semantic_loop.delegations import Delegation, DelegationVersion, delegation_is_active
from fyralis.semantic_loop.goal_store import PostgresGoalStore


class DelegationConflict(ValueError):
    pass


class PostgresDelegationStore:
    def __init__(self, connect: Callable[[], Connection[Any]]) -> None:
        self._connect = connect
        self._goals = PostgresGoalStore(connect)
        evidence = EvidenceLedger(connect)
        self._objects = ObjectRegistry(connect, evidence)

    def display_metadata(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        delegation: DelegationVersion,
    ) -> dict[str, Any]:
        """Canonical labels retain the same native Goal and identity read authorization."""
        goals = self._goals.load(
            tenant_id,
            principal,
            snapshot,
            goal_ids=delegation.target_goal_ids,
            limit=len(delegation.target_goal_ids),
        )
        people = tuple(
            self._objects.get(tenant_id, oid, principal)
            for oid in (delegation.delegator_object_id, delegation.delegate_object_id)
        )
        if {goal.goal_id for goal in goals.goals} != set(delegation.target_goal_ids) or any(
            person is None or person.kind != ObjectKind.PERSON for person in people
        ):
            raise DelegationConflict("Delegation references are absent or inaccessible")
        delegator, delegate = people
        assert delegator is not None and delegate is not None
        titles = {goal.goal_id: goal.desired_state for goal in goals.goals}
        return {
            "delegator_name": delegator.canonical_name,
            "delegate_name": delegate.canonical_name,
            "target_goals": [
                {"goal_id": gid, "title": titles[gid]} for gid in delegation.target_goal_ids
            ],
        }

    def propose(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        command_id: str,
        delegation: Delegation,
        parent: AuthorityBindingVersion,
        at: datetime,
        expected_version: int,
    ) -> DelegationVersion:
        if delegation.status != "proposed":
            raise DelegationConflict("Only proposed Delegations may be created")
        self._validate(tenant_id, principal, snapshot, delegation, parent, at=at)
        digest = hashlib.sha256(delegation.model_dump_json().encode()).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock(cursor, tenant_id)
            self._validate_parent(cursor, tenant_id, parent, at=at, require_active=True)
            replay = self._command(cursor, tenant_id, principal, command_id)
            if replay is not None:
                if (replay["delegation_id"], replay["request_digest"]) != (
                    delegation.delegation_id,
                    digest,
                ):
                    raise DelegationConflict("Delegation command changed")
                return self._version(
                    cursor, tenant_id, delegation.delegation_id, int(replay["version"])
                )
            current = self._current_version(cursor, tenant_id, delegation.delegation_id)
            if current != expected_version:
                raise DelegationConflict("Delegation version changed")
            version = current + 1
            self._insert(cursor, tenant_id, delegation, version)
            self._insert_command(
                cursor, tenant_id, principal, command_id, delegation.delegation_id, version, digest
            )
            return self._version(cursor, tenant_id, delegation.delegation_id, version)

    def transition(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        command_id: str,
        delegation_id: str,
        action: Literal["accept", "revoke"],
        actor_object_id: ObjectId,
        parent: AuthorityBindingVersion,
        at: datetime,
        expected_version: int,
    ) -> DelegationVersion:
        digest = hashlib.sha256(
            f"{action}\0{delegation_id}\0{actor_object_id}".encode()
        ).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock(cursor, tenant_id)
            self._validate_parent(
                cursor, tenant_id, parent, at=at, require_active=action == "accept"
            )
            replay = self._command(cursor, tenant_id, principal, command_id)
            if replay is not None:
                if (replay["delegation_id"], replay["request_digest"]) != (
                    delegation_id,
                    digest,
                ):
                    raise DelegationConflict("Delegation command changed")
                return self._version(cursor, tenant_id, delegation_id, int(replay["version"]))
            current_version = self._current_version(cursor, tenant_id, delegation_id)
            if current_version != expected_version:
                raise DelegationConflict("Delegation version changed")
            current = self._version(cursor, tenant_id, delegation_id, current_version)
            self._validate(
                tenant_id,
                principal,
                snapshot,
                current,
                parent,
                at=at,
                require_active=action == "accept",
            )
            if action == "accept":
                if current.status != "proposed" or current.delegate_object_id != actor_object_id:
                    raise DelegationConflict("Delegation cannot be accepted by this actor")
                changes = {"status": "accepted", "accepted_at": at}
            else:
                if current.status not in {"proposed", "accepted"}:
                    raise DelegationConflict("Delegation is already revoked")
                if current.delegator_object_id != actor_object_id:
                    raise DelegationConflict("Delegation cannot be revoked by this actor")
                changes = {"status": "revoked", "revoked_at": at}
            value = Delegation.model_validate(
                current.model_dump(exclude={"version", "created_at"}) | changes
            )
            version = current_version + 1
            self._insert(cursor, tenant_id, value, version)
            self._insert_command(
                cursor, tenant_id, principal, command_id, delegation_id, version, digest
            )
            return self._version(cursor, tenant_id, delegation_id, version)

    def allowed_actions(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        delegation: DelegationVersion,
        *,
        parent: AuthorityBindingVersion,
        actor_object_id: ObjectId,
        at: datetime,
    ) -> tuple[str, ...]:
        """Read advisory availability; transition rechecks these rules under its lock."""
        current = self.current(
            tenant_id, principal, snapshot, delegation_id=delegation.delegation_id
        )
        if current != delegation:
            return ()
        actions = []
        for action in ("accept", "revoke"):
            try:
                self._validate(
                    tenant_id,
                    principal,
                    snapshot,
                    delegation,
                    parent,
                    at=at,
                    require_active=action == "accept",
                )
            except DelegationConflict:
                continue
            if action == "accept":
                allowed = (
                    delegation.status == "proposed"
                    and delegation.delegate_object_id == actor_object_id
                )
            else:
                allowed = (
                    delegation.status in {"proposed", "accepted"}
                    and delegation.delegator_object_id == actor_object_id
                )
            if allowed:
                actions.append(action)
        return tuple(actions)

    def current(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        delegation_id: str,
    ) -> DelegationVersion | None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            version = self._current_version(cursor, tenant_id, delegation_id)
            if version == 0:
                return None
            delegation = self._version(cursor, tenant_id, delegation_id, version)
        return (
            delegation
            if self._references_visible(tenant_id, principal, snapshot, delegation)
            else None
        )

    def list(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        actor_object_id: ObjectId,
        limit: int = 100,
    ) -> tuple[DelegationVersion, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("Delegation limit must be between 1 and 100")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT record,version,created_at FROM ("
                "SELECT DISTINCT ON (delegation_id) delegation_id,record,version,created_at,"
                "delegator_object_id,delegate_object_id "
                "FROM semantic_runs.delegation_versions WHERE tenant_id=%s "
                "ORDER BY delegation_id,version DESC) current "
                "WHERE delegator_object_id=%s OR delegate_object_id=%s "
                "ORDER BY created_at DESC,delegation_id LIMIT %s",
                (str(tenant_id), str(actor_object_id), str(actor_object_id), limit),
            )
            values = tuple(self._record_version(row) for row in cursor.fetchall())
        return tuple(
            item
            for item in values
            if self._references_visible(tenant_id, principal, snapshot, item)
        )

    def accepted_for_parent(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        parent: AuthorityBindingVersion,
        actor_object_id: ObjectId,
        required_goal_ids: tuple[str, ...],
        at: datetime,
    ) -> DelegationVersion | None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT record,version,created_at FROM ("
                "SELECT DISTINCT ON (delegation_id) delegation_id,record,version,created_at,"
                "parent_binding_id,delegate_object_id,delegation_status "
                "FROM semantic_runs.delegation_versions WHERE tenant_id=%s "
                "ORDER BY delegation_id,version DESC) current "
                "WHERE parent_binding_id=%s AND delegate_object_id=%s "
                "AND delegation_status='accepted' ORDER BY created_at DESC",
                (str(tenant_id), parent.binding_id, str(actor_object_id)),
            )
            candidates = tuple(self._record_version(row) for row in cursor.fetchall())
        for delegation in candidates:
            if (
                parent.delegable
                and delegation_is_active(delegation, at=at)
                and delegation.scope == parent.scope
                and set(delegation.target_goal_ids).issubset(parent.target_goal_ids)
                and set(required_goal_ids).issubset(delegation.target_goal_ids)
                and self._references_visible(tenant_id, principal, snapshot, delegation)
            ):
                return delegation
        return None

    def _validate(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        delegation: Delegation,
        parent: AuthorityBindingVersion,
        *,
        at: datetime,
        require_active: bool = True,
    ) -> None:
        if delegation.parent_binding_id != parent.binding_id:
            raise DelegationConflict("Delegation parent changed")
        if require_active and (not parent.delegable or not authority_is_active(parent, at=at)):
            raise DelegationConflict("Parent authority is not delegable and active")
        if delegation.delegator_object_id != parent.subject_object_id:
            raise DelegationConflict("Delegator does not own parent authority")
        if delegation.scope != parent.scope:
            raise DelegationConflict("Delegation cannot change authority scope")
        if not set(delegation.target_goal_ids).issubset(parent.target_goal_ids):
            raise DelegationConflict("Delegation cannot broaden Goal authority")
        if parent.valid_from is not None and (
            delegation.valid_from is None or delegation.valid_from < parent.valid_from
        ):
            raise DelegationConflict("Delegation cannot begin before parent authority")
        if parent.valid_to is not None and (
            delegation.valid_to is None or delegation.valid_to > parent.valid_to
        ):
            raise DelegationConflict("Delegation cannot outlive parent authority")
        if require_active and delegation.valid_to is not None and delegation.valid_to <= at:
            raise DelegationConflict("Delegation has already expired")
        if not self._references_visible(tenant_id, principal, snapshot, delegation):
            raise DelegationConflict("Delegation references are absent or inaccessible")

    def _references_visible(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        delegation: Delegation,
    ) -> bool:
        goals = self._goals.load(
            tenant_id,
            principal,
            snapshot,
            goal_ids=delegation.target_goal_ids,
            limit=len(delegation.target_goal_ids),
        )
        if {goal.goal_id for goal in goals.goals} != set(delegation.target_goal_ids):
            return False
        for object_id in (delegation.delegator_object_id, delegation.delegate_object_id):
            person = self._objects.get(tenant_id, object_id, principal)
            if person is None or person.kind != ObjectKind.PERSON:
                return False
        return True

    @staticmethod
    def _validate_parent(
        cursor: Any,
        tenant_id: TenantId,
        parent: AuthorityBindingVersion,
        *,
        at: datetime,
        require_active: bool,
    ) -> None:
        cursor.execute(
            "SELECT record,version,created_at FROM semantic_runs.authority_binding_versions "
            "WHERE tenant_id=%s AND binding_id=%s ORDER BY version DESC LIMIT 1",
            (str(tenant_id), parent.binding_id),
        )
        row = cursor.fetchone()
        if row is None:
            raise DelegationConflict("Parent authority is absent")
        current = PostgresAuthorityBindingStore._record_version(row)
        if current != parent or (
            require_active and (not current.delegable or not authority_is_active(current, at=at))
        ):
            raise DelegationConflict("Parent authority is no longer delegable and current")

    @staticmethod
    def _lock(cursor: Any, tenant_id: TenantId) -> None:
        ObjectPublicationFence.acquire(cursor, tenant_id, shared=True)
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("fyralis-authority:" + str(tenant_id),),
        )

    @staticmethod
    def _current_version(cursor: Any, tenant_id: TenantId, delegation_id: str) -> int:
        cursor.execute(
            "SELECT COALESCE(max(version),0) AS version "
            "FROM semantic_runs.delegation_versions WHERE tenant_id=%s AND delegation_id=%s",
            (str(tenant_id), delegation_id),
        )
        return int(cursor.fetchone()["version"])

    @staticmethod
    def _insert(cursor: Any, tenant_id: TenantId, value: Delegation, version: int) -> None:
        ObjectPublicationFence.check(
            cursor, tenant_id, value.model_dump(mode="json"), DelegationConflict
        )
        cursor.execute(
            "INSERT INTO semantic_runs.delegation_versions "
            "(tenant_id,delegation_id,version,parent_binding_id,delegator_object_id,"
            "delegate_object_id,delegation_status,target_goal_ids,record) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                str(tenant_id),
                value.delegation_id,
                version,
                value.parent_binding_id,
                str(value.delegator_object_id),
                str(value.delegate_object_id),
                value.status,
                list(value.target_goal_ids),
                Jsonb(value.model_dump(mode="json")),
            ),
        )

    @staticmethod
    def _insert_command(
        cursor: Any,
        tenant_id: TenantId,
        principal: PrincipalContext,
        command_id: str,
        delegation_id: str,
        version: int,
        digest: str,
    ) -> None:
        cursor.execute(
            "INSERT INTO semantic_runs.delegation_commands "
            "(tenant_id,principal_id,command_id,delegation_id,version,request_digest) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            (
                str(tenant_id),
                str(principal.principal_id),
                command_id,
                delegation_id,
                version,
                digest,
            ),
        )

    @staticmethod
    def _command(
        cursor: Any, tenant_id: TenantId, principal: PrincipalContext, command_id: str
    ) -> dict[str, Any] | None:
        cursor.execute(
            "SELECT delegation_id,version,request_digest "
            "FROM semantic_runs.delegation_commands "
            "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
            (str(tenant_id), str(principal.principal_id), command_id),
        )
        row = cursor.fetchone()
        return None if row is None else dict(row)

    @staticmethod
    def _version(
        cursor: Any, tenant_id: TenantId, delegation_id: str, version: int
    ) -> DelegationVersion:
        cursor.execute(
            "SELECT record,version,created_at FROM semantic_runs.delegation_versions "
            "WHERE tenant_id=%s AND delegation_id=%s AND version=%s",
            (str(tenant_id), delegation_id, version),
        )
        row = cursor.fetchone()
        if row is None:
            raise DelegationConflict("Delegation command receipt is absent")
        return PostgresDelegationStore._record_version(row)

    @staticmethod
    def _record_version(row: dict[str, Any]) -> DelegationVersion:
        record = dict(row["record"])
        record["target_goal_ids"] = tuple(record["target_goal_ids"])
        for field in ("valid_from", "valid_to", "accepted_at", "revoked_at"):
            if isinstance(record.get(field), str):
                record[field] = datetime.fromisoformat(record[field].replace("Z", "+00:00"))
        return DelegationVersion.model_validate(
            {**record, "version": row["version"], "created_at": row["created_at"]}
        )


__all__ = ["DelegationConflict", "PostgresDelegationStore"]
