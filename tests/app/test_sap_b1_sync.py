"""Worker orchestration laws; native acquisition and app proofs live separately."""

from types import SimpleNamespace

import pytest

from fyralis.app.sap_b1_sync import SapB1SyncRunnerV1
from fyralis.connectors.runtime import AcquisitionLaneV1, AcquisitionStateConflict


def executor(events, *, complete=False, lane=AcquisitionLaneV1.LIVE):
    resource = SimpleNamespace(resource_id="Items", lane=lane)
    position = SimpleNamespace(cycle_complete=complete)

    def process_one(**arguments):
        events.append(("capture", arguments))
        return SimpleNamespace(cursor=SimpleNamespace(cycle_complete=True))

    return SimpleNamespace(
        state=SimpleNamespace(
            registered_resources=lambda installation: (resource,),
            cursor=lambda installation, row: position,
        ),
        installation=object(),
        config=SimpleNamespace(resource="Items"),
        process_one=process_one,
    )


@pytest.mark.parametrize("complete", [False, True])
def test_recovery_precedes_scan_and_each_capture_is_delivered_then_grounded(complete):
    events = []
    runner = SapB1SyncRunnerV1(
        (executor(events, complete=complete),),
        lambda: events.append("delivery"),
        lambda: events.append("ground+fresh-auth"),
    )
    result = runner.run_cycle()
    assert events == [
        "delivery",
        "ground+fresh-auth",
        ("capture", {"resource_id": "Items", "start_new_cycle": complete}),
        "delivery",
        "ground+fresh-auth",
    ]
    assert result.pages == 1 and result.completed_resources == ("Items",) and not result.stopped


def test_completed_backfill_stays_done_and_shutdown_does_no_work():
    events = []
    runner = SapB1SyncRunnerV1(
        (executor(events, complete=True, lane=AcquisitionLaneV1.BACKFILL),),
        lambda: events.append("delivery"),
        lambda: events.append("ground"),
    )
    assert runner.run_cycle().pages == 0
    assert events == ["delivery", "ground"]
    events.clear()
    runner.shutdown_requested = lambda: True
    assert runner.run_cycle().stopped
    assert events == []


def test_recovery_failure_stops_before_provider_and_shutdown_keeps_pending_grounding():
    events = []

    def failed_delivery():
        raise AcquisitionStateConflict("native pause")

    runner = SapB1SyncRunnerV1(
        (executor(events),), failed_delivery, lambda: events.append("ground")
    )
    with pytest.raises(AcquisitionStateConflict, match="native pause"):
        runner.run_cycle()
    assert events == []
    runner.deliver_pending = lambda: events.append("delivery")
    runner.shutdown_requested = lambda: bool(events)
    assert runner.run_cycle().stopped
    assert events == ["delivery"]


def test_explicit_page_bound_preserves_unfinished_native_cursor():
    events = []
    source = executor(events)

    def more(**arguments):
        events.append("capture")
        return SimpleNamespace(cursor=SimpleNamespace(cycle_complete=False))

    source.process_one = more
    runner = SapB1SyncRunnerV1(
        (source,), lambda: events.append("delivery"), lambda: events.append("ground"), max_pages=1
    )
    with pytest.raises(AcquisitionStateConflict, match="resume unfinished scan"):
        runner.run_cycle()
    assert events == ["delivery", "ground", "capture", "delivery", "ground"]


def test_verified_cycle_shutdown_does_not_read_previous_coverage():
    events = []
    runner = SapB1SyncRunnerV1(
        (executor(events, complete=True),),
        lambda: events.append("delivery"),
        lambda: events.append("ground"),
        shutdown_requested=lambda: True,
    )
    result = runner.run_verified_cycle(())
    assert result.transport.stopped
    assert result.coverage.state == "incomplete"
    assert not result.coverage.verified_collection_eligible
    assert events == []
