from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import NoReturn

from fyralis.app.commands import RuntimeRole
from fyralis.app.settings import RoleSettings, load_role_settings


class ProbeKind(StrEnum):
    LIVE = "live"
    READY = "ready"


class RoleDisabledError(RuntimeError):
    pass


class RoleRuntimeUnavailableError(RuntimeError):
    pass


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

    def run(self) -> NoReturn:
        if not self.settings.execution_enabled:
            raise RoleDisabledError(f"role {self.settings.role.value!r} is disabled")
        raise RoleRuntimeUnavailableError(
            f"role {self.settings.role.value!r} has no runnable PR 1B production runtime"
        )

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
