from __future__ import annotations

import signal
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import Event

from fyralis.app.commands import RuntimeRole
from fyralis.app.document_route_runtime_environment import (
    compose_environment_document_routes_role_process,
)
from fyralis.app.github_code_runtime import compose_github_code_role_process
from fyralis.app.ingestion_process_selection import (
    compose_configured_evidence_coordinator_process,
)
from fyralis.app.notion_aggregate_runtime_environment import (
    compose_environment_notion_aggregate_role_process,
)
from fyralis.app.source_document_projection_runtime_environment import (
    compose_environment_source_document_projection_role_process,
)
from fyralis.app.source_evidence_runtime_environment import (
    compose_environment_native_evidence_role_process,
)
from fyralis.app.source_poll_runtime_environment import (
    compose_environment_source_poll_role_process,
)
from fyralis.app.source_prethink import compose_managed_prethink_role_process
from fyralis.app.source_raw_normalizer_runtime_environment import (
    compose_environment_source_raw_normalizer_role_process,
)
from fyralis.app.source_webhook_runtime_environment import (
    compose_environment_source_webhook_probe_process,
    compose_environment_source_webhook_role_process,
)
from fyralis.app.worker import RoleProcess, compose_role_process
from fyralis.foundation import SystemClock


@dataclass
class LocalRoleLifecycle:
    idle_wait_seconds: float = 1.0
    _shutdown: Event = field(default_factory=Event, init=False, repr=False)

    def __post_init__(self) -> None:
        if not 0.01 <= self.idle_wait_seconds <= 60:
            raise ValueError("local role idle wait must be between 0.01 and 60 seconds")

    def request_shutdown(self) -> None:
        self._shutdown.set()

    def shutdown_requested(self) -> bool:
        return self._shutdown.is_set()

    def idle_wait(self) -> None:
        self._shutdown.wait(self.idle_wait_seconds)

    @contextmanager
    def installed_shutdown_handlers(self) -> Iterator[None]:
        signals = (signal.SIGINT, signal.SIGTERM)
        previous = {item: signal.getsignal(item) for item in signals}

        def request_shutdown(_signum: int, _frame: object) -> None:
            self.request_shutdown()

        installed: list[signal.Signals] = []
        try:
            for item in signals:
                signal.signal(item, request_shutdown)
                installed.append(item)
            yield
        finally:
            for item in reversed(installed):
                signal.signal(item, previous[item])


def compose_local_role_process(
    role: RuntimeRole,
    environment: Mapping[str, str],
    *,
    lifecycle: LocalRoleLifecycle,
    readiness_probe: bool = False,
) -> RoleProcess:
    """Bind only locally qualified runtime workloads; every other role remains fail closed."""

    if role is RuntimeRole.CODE_INDEX:
        return compose_github_code_role_process(
            environment,
            clock=SystemClock(),
            shutdown_requested=lifecycle.shutdown_requested,
            idle_wait=lifecycle.idle_wait,
            readiness=lambda: True,
            readiness_probe=readiness_probe,
        )
    if role is RuntimeRole.IDENTITY_REPAIR_REDRIVE:
        return compose_managed_prethink_role_process(
            environment,
            clock=SystemClock(),
            shutdown_requested=lifecycle.shutdown_requested,
            idle_wait=lifecycle.idle_wait,
            readiness=lambda: True,
        )
    if role is RuntimeRole.WEBHOOK_API:
        if readiness_probe:
            return compose_environment_source_webhook_probe_process(environment)
        return compose_environment_source_webhook_role_process(
            environment,
            now=SystemClock().now,
            shutdown_requested=lifecycle.shutdown_requested,
            readiness=lambda: True,
        )
    if role is RuntimeRole.POLL_BACKFILL:
        return compose_environment_source_poll_role_process(
            environment,
            clock=SystemClock(),
            shutdown_requested=lifecycle.shutdown_requested,
            idle_wait=lifecycle.idle_wait,
            readiness=lambda: True,
        )
    if role is RuntimeRole.RAW_NORMALIZER:
        return compose_environment_source_raw_normalizer_role_process(
            environment,
            now=SystemClock().now,
            shutdown_requested=lifecycle.shutdown_requested,
            idle_wait=lifecycle.idle_wait,
            readiness=lambda: True,
        )
    if role is not RuntimeRole.EVIDENCE_COORDINATOR:
        return compose_role_process(role, environment)
    return compose_configured_evidence_coordinator_process(
        environment,
        normalized_delivery=lambda selected: compose_environment_native_evidence_role_process(
            selected,
            clock=SystemClock(),
            shutdown_requested=lifecycle.shutdown_requested,
            idle_wait=lifecycle.idle_wait,
            readiness=lambda: True,
        ),
        notion_aggregate=lambda selected: compose_environment_notion_aggregate_role_process(
            selected,
            clock=SystemClock(),
            shutdown_requested=lifecycle.shutdown_requested,
            idle_wait=lifecycle.idle_wait,
            readiness=lambda: True,
        ),
        document_routes=lambda selected: compose_environment_document_routes_role_process(
            selected,
            clock=SystemClock(),
            shutdown_requested=lifecycle.shutdown_requested,
            idle_wait=lifecycle.idle_wait,
            readiness=lambda: True,
        ),
        document_projection=lambda selected: (
            compose_environment_source_document_projection_role_process(
                selected,
                clock=SystemClock(),
                shutdown_requested=lifecycle.shutdown_requested,
                idle_wait=lifecycle.idle_wait,
                readiness=lambda: True,
            )
        ),
    )


__all__ = ["LocalRoleLifecycle", "compose_local_role_process"]
