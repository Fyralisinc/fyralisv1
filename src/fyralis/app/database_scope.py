"""Application transaction scope for publication and shared-worker ownership.

Stores still own their SQL and use their existing connection context managers. During
publication those contexts borrow one connection and use savepoints; none can commit
or close the outer transaction. Outside publication they remain independent.
"""

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta
from typing import Any, cast

from psycopg import Connection

from fyralis.foundation import Clock, EvidenceId, PrincipalContext, SystemClock
from fyralis.semantic_loop import SemanticRunLeaseLost


def reset_pool_connection(connection: Connection[Any]) -> None:
    """Return idle host sessions in the transaction mode stores expect."""
    connection.autocommit = False


_REVISION_TRIGGER_SHA256 = "4910745869afc64aad8f5d358232725bf2b810c3325a5288b661a4627794d905"
_MARKER_GUARD_SHA256 = "950dd32e8743be3cf0e0af2dc8ba115e2763f255fbb887bcd65bf731dc165da7"


class RuntimeDatabaseScope:
    def __init__(self, connect: Callable[[], Connection[Any]], clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()
        self._connection: ContextVar[Connection[Any] | None] = ContextVar(
            "publication_connection", default=None
        )
        self._publication_token: ContextVar[object | None] = ContextVar(
            "publication_token", default=None
        )
        self._owner: ContextVar[tuple[str, str] | None] = ContextVar(
            "shared_worker_owner", default=None
        )
        self._revision: ContextVar[str | None] = ContextVar("sap_revision_read", default=None)

    def connect(self) -> Connection[Any]:
        # Existing store factories declare Connection, but consume its context-manager
        # interface. Yield the real psycopg connection, never a proxy for SQL operations.
        return cast(Connection[Any], self._borrow())

    def snapshot_connect(self) -> Connection[Any]:
        return cast(Connection[Any], self._borrow(repeatable_read=True))

    @property
    def manages_snapshot(self) -> bool:
        return (
            self.in_publication or self._owner.get() is not None or self._revision.get() is not None
        )

    @contextmanager
    def reconciliation_revision(
        self,
        principal: PrincipalContext,
        old: EvidenceId | None,
        new: EvidenceId | None,
        lease: dict[str, Any],
    ) -> Iterator[tuple[EvidenceId | None, EvidenceId | None]]:
        """Internal leased SAP item-history reads; never an ordinary-read capability.

        Every connection installs a transaction-local purpose. SQL independently checks
        the lease, accepted custody and current successor authority on every read and
        publication. Missing/lost context denies history rather than inheriting it.
        """
        if old is None or new is None:
            with self._revision_purpose(None):
                yield old, new
            return
        with self._connect() as connection:
            row = connection.execute(
                """SELECT head.current_head_evidence_id
                FROM evidence.items previous
                JOIN evidence.items next ON next.tenant_id=previous.tenant_id
                  AND next.evidence_id=%s AND next.source_instance_id=previous.source_instance_id
                  AND next.source_item_key=previous.source_item_key
                JOIN evidence.source_descriptors descriptor
                  ON descriptor.tenant_id=previous.tenant_id
                 AND descriptor.source_instance_id=previous.source_instance_id
                 AND descriptor.descriptor_version=previous.source_descriptor_version
                JOIN evidence.source_items head ON head.tenant_id=previous.tenant_id
                  AND head.source_instance_id=previous.source_instance_id
                  AND head.source_item_key=previous.source_item_key
                WHERE previous.tenant_id=%s AND previous.evidence_id=%s
                  AND descriptor.source_type='sap_b1'""",
                (str(new), str(principal.tenant_id), str(old)),
            ).fetchone()
        if row is None:
            with self._revision_purpose(None):
                yield old, new
            return
        if lease["kind"] == "route":
            new = EvidenceId(row[0])
        payload = {
            **lease,
            "tenant": str(principal.tenant_id),
            "viewer": str(principal.principal_id),
            "groups": sorted(principal.compartments),
            "old": str(old),
            "new": str(new),
            "principal_digest": hashlib.sha256(
                json.dumps(
                    principal.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
                ).encode()
            ).hexdigest(),
        }
        with self._revision_purpose(json.dumps(payload, sort_keys=True)):
            yield old, new

    @contextmanager
    def _revision_purpose(self, purpose: str | None) -> Iterator[None]:
        token = self._revision.set(purpose)
        existing = self._connection.get()
        if existing is not None:
            self._publication_token.set(object())
            existing.execute(
                "SELECT set_config('fyralis.sap_reconciliation',%s,true)", (purpose or "",)
            )
        try:
            yield
        finally:
            self._revision.reset(token)
            if existing is not None:
                self._publication_token.set(object())
                existing.execute(
                    "SELECT set_config('fyralis.sap_reconciliation',%s,true)",
                    (self._revision.get() or "",),
                )

    def _set_revision(self, connection: Connection[Any]) -> None:
        if (purpose := self._revision.get()) is not None:
            connection.execute(
                "SELECT set_config('fyralis.sap_reconciliation',%s,true)", (purpose,)
            )

    @property
    def in_publication(self) -> bool:
        return self._connection.get() is not None

    @property
    def publication_token(self) -> object | None:
        return self._publication_token.get()

    def canonical_read_stamp(self, tenant: str) -> str:
        """Conservatively detect visible canonical/authority changes before read reuse.

        Transaction-local revision markers replace whole-history tuple scans and shared
        writer locks. Their visible sum detects late commits even below a newer ID.
        Definitions and
        complete, enabled trigger coverage are checked independently: a new table or
        disabled/replaced maintenance function cannot silently leave an old stamp valid.
        This stamp never grants authority; callers still reauthorize their exact reads.
        """
        if not self.in_publication:
            raise RuntimeError("canonical read stamp requires a publication snapshot")
        schemas = ["evidence", "objects", "memory", "semantic_runs"]
        with self.connect() as connection:
            tables = connection.execute(
                "SELECT n.nspname,c.relname,c.oid,c.relfilenode,c.xmin::text,"
                "EXISTS(SELECT 1 FROM pg_attribute a WHERE a.attrelid=c.oid "
                "AND a.attname='tenant_id' AND NOT a.attisdropped) "
                "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname=ANY(%s) AND c.relkind='r' ORDER BY 1,2",
                (schemas,),
            ).fetchall()
            functions = connection.execute(
                "SELECT n.nspname,p.proname,p.oid,p.xmin::text,CASE WHEN "
                "n.nspname='semantic_runs' AND p.proname IN "
                "('bump_canonical_read_version','guard_canonical_read_version') "
                "THEN p.prosrc END FROM pg_proc p "
                "JOIN pg_namespace n ON n.oid=p.pronamespace "
                "WHERE n.nspname=ANY(%s) ORDER BY 1,2",
                (schemas,),
            ).fetchall()
            helpers = {
                name: (oid, body)
                for schema, name, oid, _version, body in functions
                if body is not None
            }
            expected_helpers = {
                "bump_canonical_read_version": _REVISION_TRIGGER_SHA256,
                "guard_canonical_read_version": _MARKER_GUARD_SHA256,
            }
            if helpers.keys() != expected_helpers.keys() or any(
                hashlib.sha256(helpers[name][1].encode()).hexdigest() != digest
                for name, digest in expected_helpers.items()
            ):
                raise RuntimeError("canonical read revision migration/function is not current")
            helper_oid = helpers["bump_canonical_read_version"][0]
            guard_oid = helpers["guard_canonical_read_version"][0]
            triggers = connection.execute(
                "SELECT t.tgrelid,t.tgname,t.tgtype,t.tgenabled,t.tgfoid,"
                "encode(t.tgargs,'hex'),t.tgoldtable,t.tgnewtable,t.tgqual::text,t.xmin::text "
                "FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid "
                "JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname=ANY(%s) AND NOT t.tgisinternal ORDER BY 1,2",
                (schemas,),
            ).fetchall()
            by_table: dict[int, list[tuple[Any, ...]]] = {}
            for oid, *trigger in triggers:
                if trigger[0].startswith(("canonical_read_revision_", "canonical_read_marker_")):
                    by_table.setdefault(oid, []).append(tuple(trigger[:-1]))
            for schema, table, oid, _node, _version, scoped in tables:
                if (schema, table) == ("semantic_runs", "canonical_read_versions"):
                    expected_guards = [
                        (
                            "canonical_read_marker_immutable",
                            31,
                            "A",
                            guard_oid,
                            "",
                            None,
                            None,
                            None,
                        ),
                        (
                            "canonical_read_marker_no_truncate",
                            34,
                            "A",
                            guard_oid,
                            "",
                            None,
                            None,
                            None,
                        ),
                    ]
                    if by_table.get(oid) != expected_guards:
                        raise RuntimeError("canonical read marker protection is not current")
                    continue
                argument = (b"tenant\0" if scoped else b"global\0").hex()
                expected = [
                    (
                        "canonical_read_revision_delete",
                        8,
                        "A",
                        helper_oid,
                        argument,
                        "previous_rows",
                        None,
                        None,
                    ),
                    (
                        "canonical_read_revision_insert",
                        4,
                        "A",
                        helper_oid,
                        argument,
                        None,
                        "changed_rows",
                        None,
                    ),
                    (
                        "canonical_read_revision_truncate",
                        32,
                        "A",
                        helper_oid,
                        argument,
                        None,
                        None,
                        None,
                    ),
                    (
                        "canonical_read_revision_update",
                        16,
                        "A",
                        helper_oid,
                        argument,
                        "previous_rows",
                        "changed_rows",
                        None,
                    ),
                ]
                if by_table.get(oid) != expected:
                    raise RuntimeError(
                        f"canonical read revision coverage is not current: {schema}.{table}"
                    )
            rows = connection.execute(
                "SELECT tenant_id,sum(revision)::text "
                "FROM semantic_runs.canonical_read_versions "
                "WHERE tenant_id IN ('',%s) GROUP BY tenant_id ORDER BY tenant_id",
                (tenant,),
            ).fetchall()
        return hashlib.sha256(repr((tables, functions, triggers, rows)).encode()).hexdigest()

    @contextmanager
    def _borrow(self, *, repeatable_read: bool = False) -> Iterator[Connection[Any]]:
        existing = self._connection.get()
        if existing is not None:
            try:
                with existing.transaction():
                    yield existing
            except BaseException:
                self._publication_token.set(object())
                raise
            return
        with self._connect() as connection:
            if repeatable_read and (
                self._owner.get() is not None or self._revision.get() is not None
            ):
                # The lease row lock requires a read-write transaction.
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            self._check_owner(connection)
            self._set_revision(connection)
            yield connection

    def _check_owner(self, connection: Connection[Any]) -> None:
        owner = self._owner.get()
        if owner is None:
            return
        row = connection.execute(
            "SELECT lease_owner FROM workflow_assimilation.tenant_leases "
            "WHERE tenant_id=%s AND lease_owner=%s AND lease_until>%s "
            "FOR SHARE",
            (*owner, self._clock.now()),
        ).fetchone()
        if row is None:
            raise SemanticRunLeaseLost("shared worker ownership expired or changed")

    def lease_deadline(self, duration: timedelta) -> datetime:
        return self._clock.now() + duration

    def renew_owned(self, duration: timedelta) -> None:
        """Extend the tenant and its still-owned source routes after an external wait."""
        owner = self._owner.get()
        if owner is None:
            raise RuntimeError("shared worker ownership is not active")
        if duration <= timedelta(0):
            raise ValueError("shared worker lease duration must be positive")
        with self._connect() as connection:
            deadline = self.lease_deadline(duration)
            row = connection.execute(
                "UPDATE workflow_assimilation.tenant_leases "
                "SET lease_until=%s WHERE tenant_id=%s AND lease_owner=%s "
                "RETURNING lease_owner",
                (deadline, *owner),
            ).fetchone()
            if row is None:
                raise SemanticRunLeaseLost("shared worker ownership expired or changed")
            connection.execute(
                "UPDATE evidence.route_outbox SET lease_until=%s "
                "WHERE tenant_id=%s AND claimed_by=%s AND status='processing'",
                (deadline, *owner),
            )

    @contextmanager
    def owned(self, tenant: str, owner: str) -> Iterator[None]:
        token = self._owner.set((tenant, owner))
        try:
            yield
        finally:
            self._owner.reset(token)

    @contextmanager
    def borrow_publication(self, connection: Connection[Any]) -> Iterator[None]:
        """Let nested stores use an existing publisher's transaction and lease."""
        existing = self._connection.get()
        if existing is not None:
            if existing is not connection:
                raise RuntimeError("Publication already owns another connection")
            with self.publication():
                yield
            return
        self._check_owner(connection)
        token = self._connection.set(connection)
        publication_token = self._publication_token.set(object())
        try:
            yield
        finally:
            self._publication_token.reset(publication_token)
            self._connection.reset(token)

    @contextmanager
    def publication(self, *, repeatable_read: bool = False) -> Iterator[None]:
        existing = self._connection.get()
        if existing is not None:
            # A caller may own the batch publication while the semantic kernel
            # retains its local savepoint. The outer caller alone commits.
            try:
                with existing.transaction():
                    yield
            except BaseException:
                # A savepoint rollback can remove rows used by a prepared context while
                # keeping the same connection. Such a handoff must no longer be accepted.
                self._publication_token.set(object())
                raise
            return
        with self._connect() as connection, connection.transaction():
            if repeatable_read:
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            self._set_revision(connection)
            with self.borrow_publication(connection):
                yield
