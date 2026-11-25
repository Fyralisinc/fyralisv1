"""Server-owned connection/grant installation. No credential or browser issuance endpoint."""

from collections.abc import Callable
from typing import Any, Protocol

from psycopg import Connection

from fyralis.foundation import PrincipalContext, TenantId
from fyralis.tools.contracts import ToolConnection, ToolGrant, ToolRef


class ToolPublicationFence(Protocol):
    """Host-supplied dependency fence, using the grant's own transaction."""

    def acquire(self, cursor: Any, tenant: TenantId, *, shared: bool = False) -> None: ...

    def check(
        self, cursor: Any, tenant: TenantId, payload: Any, conflict: type[Exception]
    ) -> None: ...


class PostgresToolAuthority:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        can_manage: Callable[[PrincipalContext, TenantId], bool],
        publication_fence: ToolPublicationFence,
    ):
        self.connect, self.can_manage = connect, can_manage
        self.publication_fence = publication_fence

    def connection(self, tenant: TenantId, connection_id: str) -> ToolConnection | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM tool_execution.connections "
                "WHERE tenant_id=%s AND connection_id=%s",
                (str(tenant), connection_id),
            ).fetchone()
        return ToolConnection.model_validate_json(row[0]) if row else None

    def grant(self, principal: PrincipalContext, tool: ToolRef) -> ToolGrant | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM tool_execution.grants WHERE tenant_id=%s "
                "AND principal_id=%s AND tool_id=%s AND tool_version=%s",
                (str(principal.tenant_id), str(principal.principal_id), tool.tool_id, tool.version),
            ).fetchone()
        return ToolGrant.model_validate_json(row[0]) if row else None

    def disconnected_since(
        self, principal: PrincipalContext, connection_id: str, generation: int
    ) -> bool:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT EXISTS (SELECT 1 FROM tool_execution.authority_events "
                "WHERE tenant_id=%s AND kind='connection' "
                "AND payload_json::jsonb->>'connection_id'=%s "
                "AND (payload_json::jsonb->>'generation')::bigint>%s "
                "AND payload_json::jsonb->>'active'='false')",
                (str(principal.tenant_id), connection_id, generation),
            ).fetchone()
        assert row is not None
        return bool(row[0])

    def put_connection(self, issuer: PrincipalContext, connection: ToolConnection) -> None:
        if not self.can_manage(issuer, connection.tenant_id):
            raise PermissionError("Connection installation requires host management authority")
        with self.connect() as conn:
            key = (str(connection.tenant_id), connection.connection_id)
            conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (repr(key),))
            row = conn.execute(
                "SELECT payload_json FROM tool_execution.connections "
                "WHERE tenant_id=%s AND connection_id=%s FOR UPDATE",
                key,
            ).fetchone()
            if row:
                old = ToolConnection.model_validate_json(row[0])
                if old == connection:
                    return
                if connection.generation != old.generation + 1:
                    raise ValueError("Changed connections must advance exactly one generation")
            elif connection.generation != 1:
                raise ValueError("New connections begin at generation one")
            conn.execute(
                "INSERT INTO tool_execution.connections VALUES (%s,%s,%s) "
                "ON CONFLICT(tenant_id,connection_id) DO UPDATE SET "
                "payload_json=EXCLUDED.payload_json",
                (*key, connection.model_dump_json()),
            )
            conn.execute(
                "INSERT INTO tool_execution.authority_events "
                "(tenant_id,issuer_id,kind,payload_json) "
                "VALUES (%s,%s,'connection',%s)",
                (str(connection.tenant_id), str(issuer.principal_id), connection.model_dump_json()),
            )

    def put_grant(
        self, issuer: PrincipalContext, grant: ToolGrant, *, expected: ToolGrant | None
    ) -> None:
        if (
            not self.can_manage(issuer, grant.tenant_id)
            or str(issuer.principal_id) != grant.issuer_id
        ):
            raise PermissionError("Grant issuance requires its authenticated host manager")
        with self.connect() as conn:
            self.publication_fence.acquire(conn, grant.tenant_id, shared=True)
            key = (
                str(grant.tenant_id),
                str(grant.principal_id),
                grant.tool.tool_id,
                grant.tool.version,
            )
            conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (repr(key),))
            row = conn.execute(
                "SELECT payload_json FROM tool_execution.grants WHERE tenant_id=%s "
                "AND principal_id=%s AND tool_id=%s AND tool_version=%s FOR UPDATE",
                key,
            ).fetchone()
            old = ToolGrant.model_validate_json(row[0]) if row else None
            if old == grant:
                return
            if old != expected:
                raise ValueError("Grant changed; review the current issuance before replacing it")
            self.publication_fence.check(
                conn, grant.tenant_id, grant.model_dump(mode="json"), ValueError
            )
            conn.execute(
                "INSERT INTO tool_execution.grants VALUES (%s,%s,%s,%s,%s) "
                "ON CONFLICT(tenant_id,principal_id,tool_id,tool_version) "
                "DO UPDATE SET payload_json=EXCLUDED.payload_json",
                (*key, grant.model_dump_json()),
            )
            conn.execute(
                "INSERT INTO tool_execution.authority_events "
                "(tenant_id,issuer_id,kind,payload_json) "
                "VALUES (%s,%s,'grant',%s)",
                (str(grant.tenant_id), str(issuer.principal_id), grant.model_dump_json()),
            )
