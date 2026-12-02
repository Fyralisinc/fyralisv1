import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from psycopg import sql
from psycopg.errors import InsufficientPrivilege

from fyralis.app.analytics_preferences import (
    AnalyticsPreferenceConflict,
    AnalyticsPreferences,
    PreferenceFinding,
)
from fyralis.foundation import PrincipalContext


def test_preferences_survive_restart_respect_scope_and_recover_after_conflict(connection_factory):
    executive = PrincipalContext(tenant_id="jagadamba", principal_id="executive", policy_version=1)
    colleague = executive.model_copy(update={"principal_id": "colleague"})
    other_tenant = executive.model_copy(update={"tenant_id": "other-tenant"})
    now = datetime(2026, 12, 2, 12, tzinfo=UTC)
    findings = [
        PreferenceFinding(
            finding_id="overdue-a", category="overdue_transfer", amount="7.5", unit="t"
        ),
        PreferenceFinding(
            finding_id="overdue-b", category="overdue_transfer", amount="12", unit="t"
        ),
        PreferenceFinding(
            finding_id="overdue-c",
            category="overdue_transfer",
            amount="25",
            unit="t",
            status="resolved",
        ),
    ]
    allowed = True

    def access(principal, domain):
        if not allowed or domain != "inventory":
            raise PermissionError("Analytics grant required")
        return findings if principal == executive else ()

    def open_service():
        return AnalyticsPreferences(connection_factory, access, clock=lambda: now)

    service = open_service()

    def change(revision, operation, **fields):
        command = service.parse_command(
            json.dumps(
                {
                    "command_id": f"{operation}-{revision}",
                    "expected_revision": revision,
                    "operation": operation,
                    **fields,
                }
            )
        )
        return service.change(executive, "inventory", command)

    assert service.read(executive, "inventory").revision == 0
    watched = change(0, "watch", preset="overdue_transfer", threshold="10.00")
    assert watched.revision == 1
    assert [watch.matching_findings for watch in watched.watchlist] == [("overdue-b",)]
    assert change(0, "watch", preset="overdue_transfer", threshold="10.00") == watched
    with pytest.raises(AnalyticsPreferenceConflict, match="different"):
        change(0, "watch", preset="overdue_transfer", threshold="0")
    with pytest.raises(AnalyticsPreferenceConflict, match="changed"):
        change(0, "note", finding_id="overdue-b", note="Use the latest version")
    assert change(1, "note", finding_id="overdue-b", note="Awaiting depot update").revision == 2
    assert (
        change(
            2, "remind", finding_id="overdue-b", at=(now + timedelta(hours=1)).isoformat()
        ).revision
        == 3
    )
    assert (
        change(
            3, "snooze", finding_id="overdue-b", until=(now + timedelta(hours=2)).isoformat()
        ).revision
        == 4
    )
    with pytest.raises(PermissionError):
        change(4, "note", finding_id="invented-finding", note="Denied")

    service = open_service()
    now += timedelta(hours=1, minutes=30)
    current = service.read(executive, "inventory")
    assert current.findings[0].note == "Awaiting depot update"
    assert not current.findings[0].due
    now += timedelta(hours=1)
    assert service.read(executive, "inventory").findings[0].due
    assert change(4, "remind", finding_id="overdue-b", at=None).findings[0].due is False
    assert service.read(colleague, "inventory").revision == 0
    assert service.read(other_tenant, "inventory").revision == 0

    findings.pop(1)
    view = service.read(executive, "inventory")
    assert view.findings == ()
    assert view.watchlist[0].matching_findings == ()
    with pytest.raises(PermissionError):
        change(5, "note", finding_id="overdue-b", note=None)
    allowed = False
    with pytest.raises(PermissionError):
        service.read(executive, "inventory")
    with pytest.raises(PermissionError):
        change(5, "unwatch", preset="overdue_transfer")
    allowed = True
    assert change(5, "unwatch", preset="overdue_transfer").watchlist == ()

    findings.append(
        PreferenceFinding(
            finding_id="overdue-d", category="overdue_transfer", amount="999", unit="ea"
        )
    )
    with pytest.raises(ValueError, match="threshold unit"):
        change(6, "watch", preset="overdue_transfer", threshold="1")
    each = change(6, "watch", preset="overdue_transfer", threshold="1", unit="ea")
    assert each.watchlist[0].matching_findings == ("overdue-d",)
    tonnes = change(7, "watch", preset="overdue_transfer", threshold="1", unit="t")
    assert tonnes.watchlist[0].matching_findings == ("overdue-a",)


def test_analytics_preference_rls_requires_tenant_and_person(connection_factory):
    role = sql.Identifier("preferences_" + uuid4().hex)
    with connection_factory() as connection:
        # Keep the temporary role and all grants in a transaction owned by this test.
        connection.execute(sql.SQL("CREATE ROLE {}").format(role))
        connection.execute(sql.SQL("GRANT USAGE ON SCHEMA tool_execution TO {}").format(role))
        connection.execute(
            sql.SQL(
                "GRANT SELECT, INSERT ON tool_execution.analytics_preference_events TO {}"
            ).format(role)
        )
        insert = """INSERT INTO tool_execution.analytics_preference_events
                    (tenant_id, principal_id, domain, revision, command_id, intent_digest,
                     preference_state, created_at)
                    VALUES (%s, %s, 'inventory', 1, 'command', %s, '{}', now())"""
        digest = "0" * 64
        connection.execute(insert, ("jagadamba", "executive", digest))
        connection.execute(insert, ("jagadamba", "colleague", digest))
        connection.execute(insert, ("other-tenant", "executive", digest))
        connection.execute(sql.SQL("SET LOCAL ROLE {}").format(role))
        select = "SELECT tenant_id, principal_id FROM tool_execution.analytics_preference_events"
        assert connection.execute(select).fetchall() == []
        connection.execute("SELECT set_config('fyralis.tenant_id', 'jagadamba', true)")
        assert connection.execute(select).fetchall() == []
        connection.execute("SELECT set_config('fyralis.principal_id', 'executive', true)")
        assert connection.execute(select).fetchall() == [("jagadamba", "executive")]
        with pytest.raises(InsufficientPrivilege), connection.transaction():
            connection.execute(insert, ("other-tenant", "executive", "1" * 64))
        connection.rollback()
