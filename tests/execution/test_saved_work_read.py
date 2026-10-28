"""Native verifiers can read custody under a writer lock without settling expiry."""

from datetime import timedelta

import pytest

from fyralis.execution import PostgresWorkStore, WorkInput, WorkService
from fyralis.foundation import AccessLabel, FrozenClock
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P


def test_saved_reader_is_database_readonly_and_ordinary_read_still_expires(work_database):
    clock = FrozenClock(NOW)
    svc, state, model = service(work_database, [], clock=clock)
    req = frame(command_id="saved-reader-expiry").request
    saved = svc.submit(P, req)

    def readonly():
        conn = work_database()
        conn.execute("SET TRANSACTION READ ONLY")
        return conn

    reader = WorkService(
        PostgresWorkStore(readonly), svc.runner, authorize=lambda principal, request: True
    )
    clock._instant = req.deadline + timedelta(seconds=1)
    assert reader.read_saved(P, req.command_id) == saved
    with work_database() as conn, conn.transaction():
        conn.execute("SET LOCAL lock_timeout='250ms'")
        conn.execute(
            "SELECT work_id FROM tool_execution.work WHERE work_id=%s FOR UPDATE",
            (req.command_id,),
        )
        assert reader.read_saved(P, req.command_id) == saved
    expired = svc.read(P, req.command_id)
    assert expired.status == "needs_attention" and expired.version > saved.version
    assert state["calls"] == [] and model.contexts == []


def test_saved_reader_rechecks_native_input_authority_and_recovers_same_frame(work_database):
    svc, _, model = service(work_database, [])
    authority = {"allowed": True}
    svc.authorize_input = lambda principal, item: authority["allowed"]
    req = frame(command_id="saved-reader-authority").request
    saved = svc.submit(
        P,
        req,
        inputs=(
            WorkInput(
                key="source",
                kind="evidence",
                reference="native-original",
                version="v1",
                content_json='{"original":"retained"}',
                access=AccessLabel(tenant_id=P.tenant_id),
            ),
        ),
    )
    assert svc.read_saved(P, req.command_id) == saved
    authority["allowed"] = False
    with pytest.raises(PermissionError):
        svc.read_saved(P, req.command_id)
    authority["allowed"] = True
    assert svc.read_saved(P, req.command_id) == saved
    assert model.contexts == []
