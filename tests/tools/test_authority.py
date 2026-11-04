from pathlib import Path

import pytest

from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectPublicationFence
from fyralis.tools import PostgresActionExecutor, PostgresToolAuthority, ToolDispatcher
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P, request, setup


def test_host_issuance_revocation_rotation_and_confirmed_dispatch(action_database):
    with action_database() as conn:
        conn.execute(Path("migrations/tool_execution/004_authority.sql").read_text())
    _, state, binding = setup("write")
    authority = PostgresToolAuthority(
        action_database,
        can_manage=lambda p, t: p == P and t == P.tenant_id,
        publication_fence=ObjectPublicationFence(),
    )
    connection = state["connection"]
    grant = state["grant"].model_copy(update={"issuer_id": str(P.principal_id)})
    authority.put_connection(P, connection)
    authority.put_grant(P, grant, expected=None)
    dispatcher = ToolDispatcher(
        connections=lambda cid: authority.connection(P.tenant_id, cid),
        grants=authority.grant,
        effects=PostgresActionExecutor(action_database),
        clock=FrozenClock(NOW),
    )
    dispatcher.register(binding)
    assert dispatcher.invoke(P, request(command="host-issued")).status == "completed"
    revoked = grant.model_copy(update={"revoked": True})
    authority.put_grant(P, revoked, expected=grant)
    assert not dispatcher.discover(P)
    assert dispatcher.invoke(P, request(command="revoked")).feedback.code == "not_authorized"
    with pytest.raises(ValueError, match="changed"):
        authority.put_grant(P, grant, expected=None)
    authority.put_grant(P, grant, expected=revoked)
    authority.put_connection(P, connection.model_copy(update={"generation": 2}))
    assert not dispatcher.discover(P)
    renewed = grant.model_copy(update={"grant_id": "g2", "connection_generation": 2})
    authority.put_grant(P, renewed, expected=grant)
    assert dispatcher.invoke(P, request(command="renewed")).status == "completed"
    assert state["calls"] == ["host-issued", "renewed"]


def test_public_fence_uses_writer_connection_before_lock_and_preserves_replay(connection_factory):
    action_database = connection_factory
    _, state, _ = setup("write")
    grant = state["grant"].model_copy(update={"issuer_id": str(P.principal_id)})
    calls = []

    class RecordedConnection:
        def __init__(self):
            self.connection = action_database()

        def __enter__(self):
            self.connection.__enter__()
            return self

        def __exit__(self, *args):
            return self.connection.__exit__(*args)

        def execute(self, query, parameters=None):
            text = str(query)
            if "pg_advisory_xact_lock" in text:
                calls.append("registry" if str(parameters[0]).startswith("registry:") else "grant")
            return self.connection.execute(query, parameters)

    class Fence(ObjectPublicationFence):
        def acquire(self, connection, tenant, *, shared=False):
            assert shared
            self.connection = connection
            super().acquire(connection, tenant, shared=shared)

        def check(self, connection, tenant, payload, conflict):
            assert connection is self.connection
            calls.append("check")
            super().check(connection, tenant, payload, conflict)

    authority = PostgresToolAuthority(
        RecordedConnection,
        can_manage=lambda p, t: p == P and t == P.tenant_id,
        publication_fence=Fence(),
    )
    authority.put_grant(P, grant, expected=None)
    assert calls == ["registry", "grant", "check", "registry"]
    assert authority.grant(P, grant.tool) == grant
    calls.clear()
    authority.put_grant(P, grant, expected=None)
    assert calls == ["registry", "grant"]
    with action_database() as conn:
        assert conn.execute("SELECT count(*) FROM tool_execution.authority_events").fetchone() == (
            1,
        )


def test_public_fence_failure_rolls_back_grant_and_event(connection_factory):
    action_database = connection_factory
    _, state, _ = setup("write")
    grant = state["grant"].model_copy(update={"issuer_id": str(P.principal_id)})

    class RejectingFence(ObjectPublicationFence):
        def check(self, *args):
            super().check(*args)
            raise ValueError("injected prepublication conflict")

    authority = PostgresToolAuthority(
        action_database,
        can_manage=lambda p, t: p == P and t == P.tenant_id,
        publication_fence=RejectingFence(),
    )
    with pytest.raises(ValueError, match="injected prepublication conflict"):
        authority.put_grant(P, grant, expected=None)
    assert authority.grant(P, grant.tool) is None
    with action_database() as conn:
        assert conn.execute("SELECT count(*) FROM tool_execution.authority_events").fetchone() == (
            0,
        )
