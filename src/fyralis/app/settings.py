from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from fyralis import __version__
from fyralis.app.commands import ROLE_SPECS, DeploymentGate, RuntimeRole


def _required(environment: Mapping[str, str], name: str) -> str:
    value = environment.get(name)
    if value is None or not value:
        raise ValueError(f"{name} is required")
    return value


def _boolean(environment: Mapping[str, str], name: str) -> bool:
    value = _required(environment, name)
    if value == "true":
        return True
    if value == "false":
        return False
    raise ValueError(f"{name} must be exactly 'true' or 'false'")


@dataclass(frozen=True)
class RoleSettings:
    role: RuntimeRole
    release_version: str
    role_enabled: bool
    source_intake_enabled: bool
    route_release_enabled: bool
    think_enabled: bool
    database_connections_per_pod: int

    @property
    def execution_enabled(self) -> bool:
        if not self.role_enabled:
            return False
        gate = ROLE_SPECS[self.role].deployment_gate
        if gate is DeploymentGate.SOURCE_INTAKE:
            return self.source_intake_enabled
        if gate is DeploymentGate.THINK:
            return self.think_enabled
        return True


def load_role_settings(
    expected_role: RuntimeRole,
    environment: Mapping[str, str],
) -> RoleSettings:
    actual_role = _required(environment, "FYRALIS_ROLE")
    if actual_role != expected_role.value:
        raise ValueError(
            f"FYRALIS_ROLE must be {expected_role.value!r} for this command, got {actual_role!r}"
        )

    release_version = _required(environment, "FYRALIS_RELEASE_VERSION")
    if release_version != __version__:
        raise ValueError(
            f"FYRALIS_RELEASE_VERSION must match the installed release {__version__!r}"
        )

    raw_connections = _required(environment, "FYRALIS_DATABASE_CONNECTIONS_PER_POD")
    expected_connections = ROLE_SPECS[expected_role].database_connections_per_pod
    if raw_connections != str(expected_connections):
        raise ValueError(
            "FYRALIS_DATABASE_CONNECTIONS_PER_POD must match the role contract "
            f"({expected_connections})"
        )

    return RoleSettings(
        role=expected_role,
        release_version=release_version,
        role_enabled=_boolean(environment, "FYRALIS_ROLE_ENABLED"),
        source_intake_enabled=_boolean(environment, "FYRALIS_SOURCE_INTAKE_ENABLED"),
        route_release_enabled=_boolean(environment, "FYRALIS_ROUTE_RELEASE_ENABLED"),
        think_enabled=_boolean(environment, "FYRALIS_THINK_ENABLED"),
        database_connections_per_pod=expected_connections,
    )
