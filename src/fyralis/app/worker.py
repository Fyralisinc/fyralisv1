from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from fyralis.app.commands import RuntimeRole
from fyralis.app.settings import RoleSettings, load_role_settings


class ProbeKind(StrEnum):
    LIVE = "live"
    READY = "ready"


class RoleDisabledError(RuntimeError):
    pass


class RoleRuntimeUnavailableError(RuntimeError):
    pass


def _no_cleanup() -> None:
    return None


@dataclass(frozen=True)
class PollingRoleRuntime:
    process_one: Callable[[], object | None]
    shutdown_requested: Callable[[], bool]
    idle_wait: Callable[[], None]
    readiness: Callable[[], bool]
    close: Callable[[], None] = _no_cleanup

    def run(self) -> None:
        try:
            while not self.shutdown_requested():
                if not self.readiness():
                    self.idle_wait()
                    continue
                outcome = self.process_one()
                if outcome is None and not self.shutdown_requested():
                    self.idle_wait()
        finally:
            self.close()


@dataclass(frozen=True)
class RoleProbe:
    role: RuntimeRole
    kind: ProbeKind
    ok: bool
    status: str

    def as_dict(self) -> dict[str, object]:
        return {
            "schema_version": "fyralis-role-probe-v1",
            "role": self.role.value,
            "kind": self.kind.value,
            "ok": self.ok,
            "status": self.status,
        }


@dataclass(frozen=True)
class RoleProcess:
    settings: RoleSettings
    runtime: PollingRoleRuntime | None = None

    def run(self) -> None:
        if not self.settings.execution_enabled:
            raise RoleDisabledError(f"role {self.settings.role.value!r} is disabled")
        if self.runtime is None:
            raise RoleRuntimeUnavailableError(
                f"role {self.settings.role.value!r} has no bound runtime"
            )
        self.runtime.run()

    def close(self) -> None:
        if self.runtime is not None:
            self.runtime.close()

    def probe(self, kind: ProbeKind) -> RoleProbe:
        if kind is ProbeKind.LIVE:
            return RoleProbe(
                role=self.settings.role,
                kind=kind,
                ok=True,
                status="configured",
            )
        if not self.settings.execution_enabled:
            return RoleProbe(
                role=self.settings.role,
                kind=kind,
                ok=False,
                status="disabled",
            )
        if self.runtime is not None:
            ready = self.runtime.readiness()
            return RoleProbe(
                role=self.settings.role,
                kind=kind,
                ok=ready,
                status="ready" if ready else "dependencies_unready",
            )
        return RoleProbe(
            role=self.settings.role,
            kind=kind,
            ok=False,
            status="runtime_unavailable",
        )


def compose_role_process(
    role: RuntimeRole,
    environment: Mapping[str, str],
) -> RoleProcess:
    """Build only the fail-closed PR 1B process boundary; it performs no I/O."""

    return RoleProcess(settings=load_role_settings(role, environment))


def compose_ingestion_role_process(
    role: RuntimeRole,
    environment: Mapping[str, str],
    *,
    process_one: Callable[[], object | None],
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    close: Callable[[], None] = _no_cleanup,
) -> RoleProcess:
    if role not in {
        RuntimeRole.WEBHOOK_API,
        RuntimeRole.POLL_BACKFILL,
        RuntimeRole.RAW_NORMALIZER,
        RuntimeRole.EVIDENCE_COORDINATOR,
    }:
        raise ValueError(
            "ingestion runtime binding requires webhook-api, poll-backfill, raw-normalizer, "
            "or evidence-coordinator"
        )
    return RoleProcess(
        settings=load_role_settings(role, environment),
        runtime=PollingRoleRuntime(
            process_one=process_one,
            shutdown_requested=shutdown_requested,
            idle_wait=idle_wait,
            readiness=readiness,
            close=close,
        ),
    )
