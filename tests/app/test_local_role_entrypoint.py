from __future__ import annotations

import signal
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from io import StringIO
from typing import Any, cast

import pytest

from fyralis.app.cli import main
from fyralis.app.commands import RuntimeRole
from fyralis.app.local_role_entrypoint import (
    LocalRoleLifecycle,
    compose_local_role_process,
)
from fyralis.app.settings import load_role_settings
from fyralis.app.worker import PollingRoleRuntime, RoleProcess, RoleRuntimeUnavailableError


def _environment(role: RuntimeRole, *, enabled: bool = True) -> dict[str, str]:
    return {
        "FYRALIS_ROLE": role.value,
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": "true" if enabled else "false",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
    }


def test_github_prethink_binds_the_existing_identity_role(monkeypatch: pytest.MonkeyPatch) -> None:
    role = RuntimeRole.IDENTITY_REPAIR_REDRIVE
    environment = _environment(role)
    lifecycle = LocalRoleLifecycle()
    selected = cast(RoleProcess, object())
    observed: dict[str, Any] = {}

    def compose(received, **values):
        assert received is environment
        observed.update(values)
        return selected

    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.compose_managed_prethink_role_process", compose
    )
    assert compose_local_role_process(role, environment, lifecycle=lifecycle) is selected
    assert observed["shutdown_requested"] == lifecycle.shutdown_requested
    assert observed["idle_wait"] == lifecycle.idle_wait


def test_default_evidence_coordinator_remains_runtime_unavailable() -> None:
    process = compose_local_role_process(
        RuntimeRole.EVIDENCE_COORDINATOR,
        _environment(RuntimeRole.EVIDENCE_COORDINATOR),
        lifecycle=LocalRoleLifecycle(idle_wait_seconds=0.01),
    )

    with pytest.raises(RoleRuntimeUnavailableError):
        process.run()


def test_explicit_notion_workload_binds_environment_runtime_and_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    environment = {
        **_environment(RuntimeRole.EVIDENCE_COORDINATOR),
        "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD": "notion-aggregate",
    }
    lifecycle = LocalRoleLifecycle(idle_wait_seconds=0.01)
    selected = cast(RoleProcess, object())
    observed: dict[str, Any] = {}

    def compose(received: Mapping[str, str], **values: Any) -> RoleProcess:
        observed["environment"] = received
        observed.update(values)
        return selected

    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.compose_environment_notion_aggregate_role_process",
        compose,
    )

    result = compose_local_role_process(
        RuntimeRole.EVIDENCE_COORDINATOR,
        environment,
        lifecycle=lifecycle,
    )

    assert result is selected
    assert observed["environment"] is environment
    assert observed["shutdown_requested"] == lifecycle.shutdown_requested
    assert observed["idle_wait"] == lifecycle.idle_wait
    assert observed["readiness"]() is True
    assert observed["clock"].now().tzinfo is not None


def test_explicit_document_projection_binds_environment_runtime_and_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    environment = {
        **_environment(RuntimeRole.EVIDENCE_COORDINATOR),
        "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD": "document-projection",
    }
    lifecycle = LocalRoleLifecycle(idle_wait_seconds=0.01)
    selected = cast(RoleProcess, object())
    observed: dict[str, Any] = {}

    def compose(received: Mapping[str, str], **values: Any) -> RoleProcess:
        observed["environment"] = received
        observed.update(values)
        return selected

    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.compose_environment_source_document_projection_role_process",
        compose,
    )

    result = compose_local_role_process(
        RuntimeRole.EVIDENCE_COORDINATOR,
        environment,
        lifecycle=lifecycle,
    )

    assert result is selected
    assert observed["environment"] is environment
    assert observed["shutdown_requested"] == lifecycle.shutdown_requested
    assert observed["idle_wait"] == lifecycle.idle_wait
    assert observed["readiness"]() is True
    assert observed["clock"].now().tzinfo is not None


def test_raw_normalizer_uses_native_source_runtime_and_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lifecycle = LocalRoleLifecycle(idle_wait_seconds=0.01)
    selected = cast(RoleProcess, object())
    observed: dict[str, Any] = {}

    def compose(received: Mapping[str, str], **values: Any) -> RoleProcess:
        observed["environment"] = received
        observed.update(values)
        return selected

    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.compose_environment_source_raw_normalizer_role_process",
        compose,
    )
    environment = _environment(RuntimeRole.RAW_NORMALIZER)

    result = compose_local_role_process(
        RuntimeRole.RAW_NORMALIZER,
        environment,
        lifecycle=lifecycle,
    )

    assert result is selected
    assert observed["environment"] is environment
    assert observed["shutdown_requested"] == lifecycle.shutdown_requested
    assert observed["idle_wait"] == lifecycle.idle_wait
    assert observed["readiness"]() is True
    assert observed["now"]().tzinfo is not None


def test_webhook_role_uses_native_source_runtime_and_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lifecycle = LocalRoleLifecycle(idle_wait_seconds=0.01)
    selected = cast(RoleProcess, object())
    observed: dict[str, Any] = {}

    def compose(received: Mapping[str, str], **values: Any) -> RoleProcess:
        observed["environment"] = received
        observed.update(values)
        return selected

    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.compose_environment_source_webhook_role_process",
        compose,
    )
    environment = _environment(RuntimeRole.WEBHOOK_API)

    result = compose_local_role_process(
        RuntimeRole.WEBHOOK_API,
        environment,
        lifecycle=lifecycle,
    )

    assert result is selected
    assert observed["environment"] is environment
    assert observed["shutdown_requested"] == lifecycle.shutdown_requested
    assert observed["readiness"]() is True
    assert observed["now"]().tzinfo is not None


def test_poll_role_uses_native_source_runtime_and_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lifecycle = LocalRoleLifecycle(idle_wait_seconds=0.01)
    selected = cast(RoleProcess, object())
    observed: dict[str, Any] = {}

    def compose(received: Mapping[str, str], **values: Any) -> RoleProcess:
        observed["environment"] = received
        observed.update(values)
        return selected

    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.compose_environment_source_poll_role_process",
        compose,
    )
    environment = _environment(RuntimeRole.POLL_BACKFILL)

    result = compose_local_role_process(
        RuntimeRole.POLL_BACKFILL,
        environment,
        lifecycle=lifecycle,
    )

    assert result is selected
    assert observed["environment"] is environment
    assert observed["shutdown_requested"] == lifecycle.shutdown_requested
    assert observed["idle_wait"] == lifecycle.idle_wait
    assert observed["readiness"]() is True


def test_lifecycle_shutdown_interrupts_bounded_idle_wait() -> None:
    lifecycle = LocalRoleLifecycle(idle_wait_seconds=30)
    lifecycle.request_shutdown()

    lifecycle.idle_wait()

    assert lifecycle.shutdown_requested() is True


def test_lifecycle_installs_shutdown_handlers_and_restores_previous_handlers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lifecycle = LocalRoleLifecycle(idle_wait_seconds=0.01)
    previous = {signal.SIGINT: object(), signal.SIGTERM: object()}
    current = dict(previous)

    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.signal.getsignal",
        lambda item: current[item],
    )

    def install(item: signal.Signals, handler: object) -> None:
        current[item] = handler

    monkeypatch.setattr("fyralis.app.local_role_entrypoint.signal.signal", install)

    with lifecycle.installed_shutdown_handlers():
        handler = current[signal.SIGTERM]
        assert callable(handler)
        handler(signal.SIGTERM, None)
        assert lifecycle.shutdown_requested() is True

    assert current == previous


def test_cli_uses_local_entrypoint_for_run_and_restores_shutdown_handlers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    environment = _environment(RuntimeRole.EVIDENCE_COORDINATOR)

    class Lifecycle:
        @contextmanager
        def installed_shutdown_handlers(self) -> Iterator[None]:
            events.append("install-handlers")
            try:
                yield
            finally:
                events.append("restore-handlers")

    process = RoleProcess(
        settings=load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment),
        runtime=PollingRoleRuntime(
            process_one=lambda: None,
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
            close=lambda: events.append("close"),
        ),
    )
    monkeypatch.setattr("fyralis.app.local_role_entrypoint.LocalRoleLifecycle", Lifecycle)
    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.compose_local_role_process",
        lambda _role, _environment, *, lifecycle: events.append("compose") or process,
    )

    assert main(["role", "run", "evidence-coordinator"], environ=environment) == 0
    assert events == ["install-handlers", "compose", "close", "restore-handlers"]


def test_cli_ready_probe_closes_constructed_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[str] = []
    environment = _environment(RuntimeRole.EVIDENCE_COORDINATOR)
    process = RoleProcess(
        settings=load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment),
        runtime=PollingRoleRuntime(
            process_one=lambda: None,
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
            close=lambda: events.append("close"),
        ),
    )
    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.compose_local_role_process",
        lambda _role, _environment, *, lifecycle, readiness_probe=False: process,
    )
    output = StringIO()

    assert (
        main(
            ["role", "probe", "evidence-coordinator", "ready"],
            stdout=output,
            environ=environment,
        )
        == 0
    )
    assert events == ["close"]


def test_document_routes_binds_its_current_process_and_lifecycle(monkeypatch):
    environment = {
        **_environment(RuntimeRole.EVIDENCE_COORDINATOR),
        "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD": "document-routes",
    }
    lifecycle = LocalRoleLifecycle()
    selected = cast(RoleProcess, object())
    seen = {}

    def compose(received, **values):
        assert received is environment
        seen.update(values)
        return selected

    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.compose_environment_document_routes_role_process",
        compose,
    )
    assert (
        compose_local_role_process(
            RuntimeRole.EVIDENCE_COORDINATOR, environment, lifecycle=lifecycle
        )
        is selected
    )
    assert seen["shutdown_requested"] == lifecycle.shutdown_requested
    assert seen["idle_wait"] == lifecycle.idle_wait
    assert seen["readiness"]()


@pytest.mark.parametrize("probe", [False, True])
def test_native_code_entrypoint_forwards_probe_without_reloading_running_model(monkeypatch, probe):
    environment = _environment(RuntimeRole.CODE_INDEX)
    lifecycle = LocalRoleLifecycle()
    observed = {}
    selected = object()

    def compose(received, **kwargs):
        observed.update(kwargs)
        assert received is environment
        return selected

    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.compose_github_code_role_process", compose
    )
    assert (
        compose_local_role_process(
            RuntimeRole.CODE_INDEX,
            environment,
            lifecycle=lifecycle,
            readiness_probe=probe,
        )
        is selected
    )
    assert observed["readiness_probe"] is probe


def test_native_code_cli_preserves_five_second_cadence(monkeypatch):
    from fyralis.app.local_role_entrypoint import LocalRoleLifecycle as ActualLifecycle

    environment = _environment(RuntimeRole.CODE_INDEX)
    environment["FYRALIS_DATABASE_CONNECTIONS_PER_POD"] = "4"
    environment["FYRALIS_SOURCE_INTAKE_ENABLED"] = "true"
    observed = []

    def lifecycle(**kwargs):
        observed.append(kwargs["idle_wait_seconds"])
        return ActualLifecycle(**kwargs)

    process = RoleProcess(
        settings=load_role_settings(RuntimeRole.CODE_INDEX, environment),
        runtime=PollingRoleRuntime(
            process_one=lambda: None,
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        ),
    )
    monkeypatch.setattr("fyralis.app.local_role_entrypoint.LocalRoleLifecycle", lifecycle)
    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.compose_local_role_process", lambda *a, **k: process
    )
    assert main(["role", "run", "code-index"], environ=environment) == 0
    assert observed == [5.0]
