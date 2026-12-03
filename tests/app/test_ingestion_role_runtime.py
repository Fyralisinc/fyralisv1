from __future__ import annotations

import pytest

from fyralis.app.cli import main
from fyralis.app.commands import ROLE_SPECS, RuntimeRole
from fyralis.app.worker import (
    ProbeKind,
    RoleDisabledError,
    compose_ingestion_role_process,
)


def _environment(role: RuntimeRole, *, enabled: bool) -> dict[str, str]:
    return {
        "FYRALIS_ROLE": role.value,
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": "true" if enabled else "false",
        "FYRALIS_SOURCE_INTAKE_ENABLED": (
            "true" if enabled and role is RuntimeRole.POLL_BACKFILL else "false"
        ),
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": str(ROLE_SPECS[role].database_connections_per_pod),
    }


def _never_idle() -> None:
    raise AssertionError("busy role must not enter its idle wait")


@pytest.mark.parametrize(
    "role",
    (
        RuntimeRole.POLL_BACKFILL,
        RuntimeRole.RAW_NORMALIZER,
        RuntimeRole.EVIDENCE_COORDINATOR,
    ),
)
def test_enabled_ingestion_role_runs_until_requested_shutdown(role: RuntimeRole) -> None:
    processed: list[int] = []
    shutdown = False

    def process_one() -> object:
        nonlocal shutdown
        processed.append(len(processed) + 1)
        if len(processed) == 2:
            shutdown = True
        return object()

    process = compose_ingestion_role_process(
        role,
        _environment(role, enabled=True),
        process_one=process_one,
        shutdown_requested=lambda: shutdown,
        idle_wait=_never_idle,
        readiness=lambda: True,
    )

    assert process.probe(ProbeKind.READY).as_dict() == {
        "schema_version": "fyralis-role-probe-v1",
        "role": role.value,
        "kind": "ready",
        "ok": True,
        "status": "ready",
    }
    process.run()

    assert processed == [1, 2]


def test_idle_ingestion_role_waits_without_busy_spinning() -> None:
    shutdown = False
    polls = 0
    waits = 0

    def process_one() -> None:
        nonlocal polls
        polls += 1
        return None

    def idle_wait() -> None:
        nonlocal shutdown, waits
        waits += 1
        shutdown = True

    process = compose_ingestion_role_process(
        RuntimeRole.RAW_NORMALIZER,
        _environment(RuntimeRole.RAW_NORMALIZER, enabled=True),
        process_one=process_one,
        shutdown_requested=lambda: shutdown,
        idle_wait=idle_wait,
        readiness=lambda: True,
    )

    process.run()

    assert (polls, waits) == (1, 1)


def test_disabled_composed_role_remains_fail_closed() -> None:
    calls = 0

    def process_one() -> object:
        nonlocal calls
        calls += 1
        return object()

    process = compose_ingestion_role_process(
        RuntimeRole.EVIDENCE_COORDINATOR,
        _environment(RuntimeRole.EVIDENCE_COORDINATOR, enabled=False),
        process_one=process_one,
        shutdown_requested=lambda: False,
        idle_wait=_never_idle,
        readiness=lambda: True,
    )

    with pytest.raises(RoleDisabledError, match="disabled"):
        process.run()

    assert process.probe(ProbeKind.READY).status == "disabled"
    assert calls == 0


def test_ingestion_runtime_binding_rejects_non_ingestion_roles() -> None:
    def callback() -> None:
        return None

    with pytest.raises(ValueError, match="poll-backfill, raw-normalizer"):
        compose_ingestion_role_process(
            RuntimeRole.ASSIMILATION,
            _environment(RuntimeRole.ASSIMILATION, enabled=True),
            process_one=callback,
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )


def test_worker_failure_escapes_without_being_acknowledged_or_retried() -> None:
    closes = 0

    def fail() -> object:
        raise RuntimeError("worker failed before durable completion")

    def close() -> None:
        nonlocal closes
        closes += 1

    process = compose_ingestion_role_process(
        RuntimeRole.RAW_NORMALIZER,
        _environment(RuntimeRole.RAW_NORMALIZER, enabled=True),
        process_one=fail,
        shutdown_requested=lambda: False,
        idle_wait=_never_idle,
        readiness=lambda: True,
        close=close,
    )

    with pytest.raises(RuntimeError, match="before durable completion"):
        process.run()

    assert closes == 1


def test_ingestion_runtime_closes_once_after_clean_shutdown() -> None:
    closes = 0

    def close() -> None:
        nonlocal closes
        closes += 1

    process = compose_ingestion_role_process(
        RuntimeRole.RAW_NORMALIZER,
        _environment(RuntimeRole.RAW_NORMALIZER, enabled=True),
        process_one=lambda: None,
        shutdown_requested=lambda: True,
        idle_wait=_never_idle,
        readiness=lambda: True,
        close=close,
    )

    process.run()

    assert closes == 1


def test_composed_role_is_not_ready_until_its_dependencies_are_ready() -> None:
    shutdown = False
    polls = 0

    def process_one() -> None:
        nonlocal polls
        polls += 1

    def idle_wait() -> None:
        nonlocal shutdown
        shutdown = True

    process = compose_ingestion_role_process(
        RuntimeRole.RAW_NORMALIZER,
        _environment(RuntimeRole.RAW_NORMALIZER, enabled=True),
        process_one=process_one,
        shutdown_requested=lambda: shutdown,
        idle_wait=idle_wait,
        readiness=lambda: False,
    )

    probe = process.probe(ProbeKind.READY)
    process.run()

    assert probe.ok is False
    assert probe.status == "dependencies_unready"
    assert polls == 0


def test_cli_treats_clean_role_shutdown_as_success(monkeypatch: pytest.MonkeyPatch) -> None:
    process = compose_ingestion_role_process(
        RuntimeRole.RAW_NORMALIZER,
        _environment(RuntimeRole.RAW_NORMALIZER, enabled=True),
        process_one=lambda: None,
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    monkeypatch.setattr(
        "fyralis.app.local_role_entrypoint.compose_local_role_process",
        lambda _role, _environment, *, lifecycle: process,
    )

    assert (
        main(
            ["role", "run", RuntimeRole.RAW_NORMALIZER.value],
            environ=_environment(RuntimeRole.RAW_NORMALIZER, enabled=True),
        )
        == 0
    )
