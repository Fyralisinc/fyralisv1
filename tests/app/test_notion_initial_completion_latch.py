"""A successful initial completeness proof is reused while lifecycle callbacks stay live."""

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest

import fyralis.app.source_activation_notion as native


def _runner(monkeypatch, *, complete=True):
    counts = {"inventory": 0, "probe": 0, "work": 0}
    status = {"complete": complete, "error": None}
    resources = tuple(range(44))

    def inventory(_installation):
        counts["inventory"] += 1
        return resources

    def probe(*_args):
        def check():
            counts["probe"] += 1
            return status["complete"]

        return check

    def work(**_kwargs):
        counts["work"] += 1
        if status["error"] is not None:
            raise status["error"]

    monkeypatch.setattr(native, "durable_cycle_complete_probe_v1", probe)

    def build():
        return native.NotionNativeAcquisitionRunnerV1(
            state=cast(Any, SimpleNamespace(registered_resources=inventory)),
            installation=cast(Any, object()),
            worker=cast(Any, SimpleNamespace(process_one=work)),
            now=lambda: datetime(2026, 11, 16, tzinfo=UTC),
        )

    return build, counts, status


def test_successful_initial_callback_does_not_repeat_live_history_scan(monkeypatch):
    build, counts, _ = _runner(monkeypatch)
    completed = []
    runner = build()
    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    assert counts == {"inventory": 1, "probe": 44, "work": 2}
    assert completed == [True, True]
    build().process_once(on_initial_backfill_complete=lambda: completed.append(True))
    assert counts == {"inventory": 2, "probe": 88, "work": 3}
    assert completed == [True, True, True]


def test_incomplete_children_continue_to_probe_until_actual_completion(monkeypatch):
    build, counts, status = _runner(monkeypatch, complete=False)
    runner = build()
    completed = []
    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    assert not completed
    status["complete"] = True
    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    assert completed == [True, True]
    assert counts == {"inventory": 2, "probe": 45, "work": 3}


def test_callback_failure_does_not_latch_completion(monkeypatch):
    build, counts, _ = _runner(monkeypatch)
    runner = build()

    def failed_callback():
        raise RuntimeError("synthetic callback persistence failure")

    with pytest.raises(RuntimeError, match="callback persistence"):
        runner.process_once(on_initial_backfill_complete=failed_callback)
    runner.process_once(on_initial_backfill_complete=lambda: None)
    runner.process_once(on_initial_backfill_complete=lambda: None)
    assert counts == {"inventory": 2, "probe": 88, "work": 3}


def test_completed_runner_still_invokes_worker_authority_and_stale_fences(monkeypatch):
    build, counts, status = _runner(monkeypatch)
    runner = build()
    runner.process_once(on_initial_backfill_complete=lambda: None)
    status["error"] = PermissionError("synthetic current authority rejection")
    with pytest.raises(PermissionError, match="authority"):
        runner.process_once(on_initial_backfill_complete=lambda: None)
    assert counts == {"inventory": 1, "probe": 44, "work": 2}


def test_real_supervisor_same_generation_resume_reuses_proof_and_restores_health(monkeypatch):
    from fyralis.app.source_activation_supervisor import (
        SourceAcquisitionBindingV1,
        SourceActivationSupervisorV1,
    )
    from fyralis.app.source_connection_lifecycle import (
        SourceConnectionLifecycleV1,
        SourceConnectionStateV1,
        SourceSecretReferenceV1,
    )

    build, counts, _ = _runner(monkeypatch)
    runner = build()
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id="notion-latch", installation_generation=1, canary_item_limit=1
    )
    lifecycle.record_authorization_ready(
        installation_generation=1,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/notion/token"),
    )
    lifecycle.record_authority_verified(installation_generation=1, authority_reference="workspace")
    lifecycle.record_scope_selected(installation_generation=1, scope_ids=("page:one",))
    lifecycle.record_bounded_canary_passed(installation_generation=1, item_count=1)
    lifecycle.record_ready(installation_generation=1)
    lifecycle.activate(installation_generation=1)
    supervisor = SourceActivationSupervisorV1((SourceAcquisitionBindingV1(lifecycle, runner),))
    assert supervisor.process_once() == 1
    assert lifecycle.snapshot.state is SourceConnectionStateV1.HEALTHY
    assert supervisor.process_once() == 1
    lifecycle.pause(installation_generation=1)
    assert supervisor.process_once() == 0
    lifecycle.resume_to_ready(installation_generation=1)
    lifecycle.activate(installation_generation=1)
    assert supervisor.process_once() == 1
    assert lifecycle.snapshot.state is SourceConnectionStateV1.HEALTHY
    assert counts == {"inventory": 1, "probe": 44, "work": 3}
