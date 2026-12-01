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


def test_goal_filtered_list_keeps_other_goals_out_of_pagination_and_reauthorizes(work_database):
    """A busy company must not hide the selected Goal behind the 100-row read window."""
    svc, state, model = service(work_database, [])
    authority = {"allowed": True}
    svc.authorize_input = lambda principal, item: authority["allowed"]
    # These sort before the target cases. Filtering after the bounded SQL window would
    # either return another Goal or report no target work even though it exists.
    for index in range(101):
        svc.submit(
            P,
            frame(
                command_id=f"goal-filter-a-other-{index:03}",
                goal_id="other-goal",
                goal_version="v1",
            ).request,
        )
    source = WorkInput(
        key="goal-filter-source",
        kind="evidence",
        reference="native-goal-original",
        version="v1",
        content_json='{"original":"retained"}',
        access=AccessLabel(tenant_id=P.tenant_id),
    )
    originals = [
        svc.submit(
            P,
            frame(
                command_id=f"goal-filter-z-target-{index}",
                goal_id="target-goal",
                goal_version="v1",
            ).request,
            inputs=(source,),
        )
        for index in range(2)
    ]
    observed_reads = []
    native_read = svc.read

    def record_read(principal, work_id):
        observed_reads.append(work_id)
        return native_read(principal, work_id)

    svc.read = record_read
    first = svc.list(P, goal_id="target-goal", limit=1)
    assert first["items"] == [originals[0].model_dump(mode="json")]
    second = svc.list(P, goal_id="target-goal", cursor=first["next_cursor"], limit=1)
    assert second["items"] == [originals[1].model_dump(mode="json")]
    assert observed_reads == [item.request.command_id for item in originals]
    assert svc.list(P, goal_id="target-goal", cursor=second["next_cursor"], limit=1)["items"] == []

    authority["allowed"] = False
    assert svc.list(P, goal_id="target-goal")["items"] == []
    authority["allowed"] = True
    restored = svc.list(P, goal_id="target-goal")
    assert restored["items"] == [item.model_dump(mode="json") for item in originals]
    assert state["calls"] == [] and model.contexts == []
