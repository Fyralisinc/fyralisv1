import pytest

from fyralis.app import erp_synthetic_poll_role
from fyralis.app.commands import RuntimeRole
from fyralis.app.worker import PollingRoleRuntime


def test_retained_workload_dispatches_once_through_existing_poll_backfill_role(monkeypatch):
    composed = []
    original = erp_synthetic_poll_role.compose_ingestion_role_process

    def observe(*args, **kwargs):
        process = original(*args, **kwargs)
        composed.append(process)
        return process

    monkeypatch.setattr(erp_synthetic_poll_role, "compose_ingestion_role_process", observe)
    calls = []
    expected = object()
    assert (
        erp_synthetic_poll_role.run_erp_synthetic_poll_role_v1(
            lambda: calls.append("capture") or expected, readiness=lambda: True
        )
        is expected
    )
    assert calls == ["capture"] and len(composed) == 1
    assert composed[0].settings.role is RuntimeRole.POLL_BACKFILL
    assert isinstance(composed[0].runtime, PollingRoleRuntime)
    assert composed[0].settings.execution_enabled and not composed[0].settings.think_enabled


def test_retained_workload_fault_propagates_without_role_retry():
    calls = []

    def fail():
        calls.append("capture")
        raise RuntimeError("injected bounded capture failure")

    with pytest.raises(RuntimeError, match="bounded capture failure"):
        erp_synthetic_poll_role.run_erp_synthetic_poll_role_v1(fail, readiness=lambda: True)
    assert calls == ["capture"]


def test_readiness_blocks_capture_until_dependencies_are_ready():
    events = []
    outcomes = iter((False, True))

    def readiness():
        ready = next(outcomes)
        events.append(("ready", ready))
        return ready

    assert (
        erp_synthetic_poll_role.run_erp_synthetic_poll_role_v1(
            lambda: events.append(("capture", True)) or "done", readiness=readiness
        )
        == "done"
    )
    assert events == [("ready", False), ("ready", True), ("capture", True)]


def test_readiness_failure_prevents_provider_callback():
    calls = []

    def readiness():
        raise RuntimeError("injected native readiness failure")

    with pytest.raises(RuntimeError, match="native readiness failure"):
        erp_synthetic_poll_role.run_erp_synthetic_poll_role_v1(
            lambda: calls.append("provider"), readiness=readiness
        )
    assert calls == []
