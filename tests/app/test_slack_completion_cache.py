"""Slack completion reuse must preserve current-cycle and authority fences."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest

import fyralis.app.source_activation_slack as native
from fyralis.connectors.runtime import AcquisitionLaneV1

NOW = datetime(2026, 11, 16, tzinfo=UTC)


def _case(monkeypatch, count=1116):
    counts = {"work": 0, "inventory": 0, "probe": 0, "snapshots": 0}
    resources = [
        SimpleNamespace(
            resource_id=f"channel/C/window/{i}", lane=AcquisitionLaneV1.BACKFILL, range_end=NOW
        )
        for i in range(count)
    ]
    status = {r.resource_id: True for r in resources}
    errors = {"worker": None, "probe": None}
    versions = {r.resource_id: 1 for r in resources}
    clock = [NOW]

    def inventory(_installation):
        counts["inventory"] += 1
        return tuple(resources)

    def work(**_kwargs):
        counts["work"] += 1
        if errors["worker"]:
            raise errors["worker"]

    def probe(_state, _installation, resource):
        def check():
            counts["probe"] += 1
            if errors["probe"]:
                raise errors["probe"]
            return status[resource.resource_id]

        return check

    monkeypatch.setattr(native, "durable_cycle_complete_probe_v1", probe)

    def snapshots(_installation):
        counts["snapshots"] += 1
        return tuple(
            SimpleNamespace(
                resource_id=r.resource_id,
                lane=r.lane,
                cursor_version=versions[r.resource_id],
                cycle_complete=status[r.resource_id],
            )
            for r in resources
        )

    state = SimpleNamespace(registered_resources=inventory, registered_resource_cursors=snapshots)

    def build():
        return native.SlackNativeAcquisitionRunnerV1(
            state=cast(Any, state),
            installation=cast(Any, object()),
            authority=cast(Any, SimpleNamespace(restricted_conversations=())),
            worker=cast(Any, SimpleNamespace(process_one=work)),
            initial_range_end=NOW,
            now=lambda: clock[0],
        )

    return build, counts, resources, status, errors, versions, clock


def test_1116_completed_windows_are_proven_once_per_runner(monkeypatch):
    build, counts, *_ = _case(monkeypatch)
    completed = []
    runner = build()
    for _ in range(2):
        runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    assert counts == {"work": 2, "inventory": 2, "probe": 1116, "snapshots": 2}
    assert completed == [True, True]


def test_new_incomplete_child_and_current_cursor_reset_never_reuse_prior_proof(monkeypatch):
    build, counts, resources, status, _, versions, _ = _case(monkeypatch, 2)
    runner = build()
    completed = []

    def callback():
        completed.append(True)

    runner.process_once(on_initial_backfill_complete=callback)
    child = SimpleNamespace(
        resource_id="thread/C/1",
        lane=AcquisitionLaneV1.BACKFILL,
        range_end=NOW + timedelta(seconds=1),
    )
    resources.append(child)
    status[child.resource_id] = False
    versions[child.resource_id] = 0
    runner.process_once(on_initial_backfill_complete=callback)
    runner.process_once(on_initial_backfill_complete=callback)
    assert counts["probe"] == 4  # false pagination is checked on every unit
    status[child.resource_id] = True
    versions[child.resource_id] = 1
    runner.process_once(on_initial_backfill_complete=callback)
    assert counts["probe"] == 5
    original = resources[0].resource_id
    status[original] = False
    versions[original] = 2
    runner.process_once(on_initial_backfill_complete=callback)
    assert completed == [True] * 4  # reset blocks the initial completion callback
    status[original] = True
    runner.process_once(on_initial_backfill_complete=callback)
    assert counts["probe"] == 8  # incomplete is not cached, including both initial/all checks


def test_callback_failure_retries_and_restart_and_worker_fence_remain_live(monkeypatch):
    build, counts, _, _, errors, *_ = _case(monkeypatch, 2)
    runner = build()

    def failure():
        raise RuntimeError("synthetic callback failure")

    with pytest.raises(RuntimeError, match="callback"):
        runner.process_once(on_initial_backfill_complete=failure)
    runner.process_once(on_initial_backfill_complete=lambda: None)
    assert counts["probe"] == 2
    build().process_once(on_initial_backfill_complete=lambda: None)
    assert counts["probe"] == 4
    errors["worker"] = PermissionError("synthetic current-generation fence")
    with pytest.raises(PermissionError, match="generation"):
        runner.process_once(on_initial_backfill_complete=lambda: None)
    assert counts["work"] == 4 and counts["probe"] == 4


def test_probe_exceptions_are_not_cached(monkeypatch):
    build, counts, _, _, errors, *_ = _case(monkeypatch, 1)
    runner = build()
    errors["probe"] = ValueError("synthetic custody invariant")
    with pytest.raises(ValueError, match="custody"):
        runner.process_once(on_initial_backfill_complete=lambda: None)
    errors["probe"] = None
    runner.process_once(on_initial_backfill_complete=lambda: None)
    runner.process_once(on_initial_backfill_complete=lambda: None)
    assert counts["probe"] == 2


def test_missing_current_cursor_cannot_borrow_a_cached_completion(monkeypatch):
    build, counts, *_ = _case(monkeypatch, 1)
    runner = build()
    runner.process_once(on_initial_backfill_complete=lambda: None)
    runner.state.registered_resource_cursors = lambda _installation: ()
    completed = []
    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    assert not completed and counts["probe"] == 1
