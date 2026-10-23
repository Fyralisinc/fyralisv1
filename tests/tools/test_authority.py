from pathlib import Path

import pytest

from fyralis.foundation import FrozenClock
from fyralis.tools import PostgresActionExecutor, PostgresToolAuthority, ToolDispatcher
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P, request, setup


def test_host_issuance_revocation_rotation_and_confirmed_dispatch(action_database):
    with action_database() as conn:
        conn.execute(Path("migrations/tool_execution/004_authority.sql").read_text())
    _, state, binding = setup("write")
    authority = PostgresToolAuthority(
        action_database, can_manage=lambda p, t: p == P and t == P.tenant_id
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
