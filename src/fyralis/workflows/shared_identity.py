"""Minimal linkage; identity, State and batch outcomes retain their authoritative receipts."""

from typing import Any

from psycopg.types.json import Jsonb

from fyralis.foundation import TenantId
from fyralis.workflows.batch_store import ConnectionFactory


class SharedIdentitySessions:
    def __init__(self, connect: ConnectionFactory) -> None:
        self.connect = connect

    def find(self, tenant: TenantId, request: dict[str, Any]) -> str | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT batch_id FROM workflow_assimilation.shared_identity_sessions "
                "WHERE tenant_id=%s AND request_json=%s",
                (str(tenant), Jsonb(request)),
            ).fetchone()
        return None if row is None else str(row[0])

    def find_any(self, tenant: TenantId, requests: tuple[dict[str, Any], ...]) -> str | None:
        """Find known historical command shapes in one metadata read, in caller order."""
        if not requests:
            return None
        with self.connect() as connection:
            row = connection.execute(
                "SELECT session.batch_id FROM unnest(%s::jsonb[]) WITH ORDINALITY "
                "AS candidate(request_json,ordinal) JOIN "
                "workflow_assimilation.shared_identity_sessions AS session "
                "ON session.tenant_id=%s AND session.request_json=candidate.request_json "
                "ORDER BY candidate.ordinal LIMIT 1",
                ([Jsonb(request) for request in requests], str(tenant)),
            ).fetchone()
        return None if row is None else str(row[0])

    def load(self, tenant: TenantId, batch_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT request_json,snapshot_json,lookups_json,searches_json,"
                "final_json,recovery_json "
                "FROM workflow_assimilation.shared_identity_sessions WHERE tenant_id=%s "
                "AND batch_id=%s",
                (str(tenant), batch_id),
            ).fetchone()
        return (
            None
            if row is None
            else dict(
                zip(
                    ("request", "snapshot", "lookups", "searches", "final", "recovery"),
                    row,
                    strict=True,
                )
            )
        )

    def begin(
        self, tenant: TenantId, batch_id: str, request: dict[str, Any], snapshot: dict[str, Any]
    ) -> dict[str, Any]:
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO workflow_assimilation.shared_identity_sessions "
                "(tenant_id,batch_id,request_json,snapshot_json) VALUES (%s,%s,%s,%s) ON "
                "CONFLICT DO NOTHING",
                (str(tenant), batch_id, Jsonb(request), Jsonb(snapshot)),
            )
        saved = self.load(tenant, batch_id)
        assert saved is not None
        if saved["request"] != request:
            raise ValueError("shared batch request/provenance changed")
        return saved

    def record_lookup(
        self, tenant: TenantId, batch_id: str, source: str, names: tuple[str, ...]
    ) -> None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT lookups_json FROM workflow_assimilation.shared_identity_sessions "
                "WHERE tenant_id=%s AND batch_id=%s FOR UPDATE",
                (str(tenant), batch_id),
            ).fetchone()
            assert row is not None
            value = row[0]
            value[source] = list(dict.fromkeys((*value.get(source, []), *names)))
            if len(value[source]) > 64:
                raise ValueError("shared source lookup budget exhausted")
            connection.execute(
                "UPDATE workflow_assimilation.shared_identity_sessions SET lookups_json=%s "
                "WHERE tenant_id=%s AND batch_id=%s",
                (Jsonb(value), str(tenant), batch_id),
            )

    def record_search(self, tenant: TenantId, batch_id: str, value: dict[str, Any]) -> None:
        with self.connect() as connection:
            connection.execute(
                "UPDATE workflow_assimilation.shared_identity_sessions "
                "SET searches_json=searches_json || %s WHERE tenant_id=%s AND batch_id=%s",
                (Jsonb([value]), str(tenant), batch_id),
            )

    def record_final(self, tenant: TenantId, batch_id: str, value: dict[str, Any]) -> None:
        with self.connect() as connection:
            row = connection.execute(
                "UPDATE workflow_assimilation.shared_identity_sessions SET final_json=%s "
                "WHERE tenant_id=%s AND batch_id=%s AND (final_json IS NULL OR "
                "final_json=%s) RETURNING batch_id",
                (Jsonb(value), str(tenant), batch_id, Jsonb(value)),
            ).fetchone()
            if row is None:
                raise ValueError("shared final response changed")

    def record_recovery(self, tenant: TenantId, batch_id: str, value: dict[str, Any]) -> None:
        """Single tenant-owned coordinator; identity receipts remain commit authority."""
        with self.connect() as connection:
            row = connection.execute(
                "SELECT recovery_json FROM workflow_assimilation.shared_identity_sessions "
                "WHERE tenant_id=%s AND batch_id=%s FOR UPDATE",
                (str(tenant), batch_id),
            ).fetchone()
            if row is None:
                raise ValueError("shared batch session is missing")
            # Identity/State checkpoint writes must not erase the rebased turn journal.
            preserved = {key: item for key, item in row[0].items() if key == "workspace"}
            connection.execute(
                "UPDATE workflow_assimilation.shared_identity_sessions SET recovery_json=%s "
                "WHERE tenant_id=%s AND batch_id=%s",
                (Jsonb({**value, **preserved}), str(tenant), batch_id),
            )

    def update_workspace(
        self,
        tenant: TenantId,
        batch_id: str,
        expected_revision: int | None,
        expected_digest: str | None,
        workspace: dict[str, Any],
    ) -> None:
        """Commit one host-owned workspace transition without losing other recovery data."""
        with self.connect() as connection:
            row = connection.execute(
                "SELECT recovery_json FROM workflow_assimilation.shared_identity_sessions "
                "WHERE tenant_id=%s AND batch_id=%s FOR UPDATE",
                (str(tenant), batch_id),
            ).fetchone()
            if row is None:
                raise ValueError("shared batch session is missing")
            recovery = row[0]
            old = recovery.get("workspace")
            if (None if old is None else old.get("revision")) != expected_revision or (
                None if old is None else old.get("digest")
            ) != expected_digest:
                raise ValueError("stale semantic workspace revision")
            recovery["workspace"] = workspace
            connection.execute(
                "UPDATE workflow_assimilation.shared_identity_sessions SET recovery_json=%s "
                "WHERE tenant_id=%s AND batch_id=%s",
                (Jsonb(recovery), str(tenant), batch_id),
            )
