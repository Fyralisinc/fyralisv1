from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class RuntimeRole(StrEnum):
    WEBHOOK_API = "webhook-api"
    POLL_BACKFILL = "poll-backfill"
    RAW_NORMALIZER = "raw-normalizer"
    EVIDENCE_COORDINATOR = "evidence-coordinator"
    IDENTITY_REPAIR_REDRIVE = "identity-repair-redrive"
    ASSIMILATION = "assimilation"
    RECONCILIATION = "reconciliation"
    CODE_INDEX = "code-index"


class DeploymentGate(StrEnum):
    SOURCE_INTAKE = "source_intake"
    THINK = "think"


class CredentialClass(StrEnum):
    DATABASE = "database"
    SOURCE = "source"
    RAW_CUSTODY = "raw_custody"
    RAW_TRANSPORT = "raw_transport"
    NORMALIZED_TRANSPORT = "normalized_transport"
    MODEL = "model"


@dataclass(frozen=True)
class RoleSpec:
    role: RuntimeRole
    deployment_gate: DeploymentGate | None
    credentials: frozenset[CredentialClass]
    database_connections_per_pod: int
    think_bearing: bool = False
    runtime_available: bool = False


_ROLE_SPECS: Final[dict[RuntimeRole, RoleSpec]] = {
    RuntimeRole.WEBHOOK_API: RoleSpec(
        role=RuntimeRole.WEBHOOK_API,
        deployment_gate=DeploymentGate.SOURCE_INTAKE,
        credentials=frozenset(
            {
                CredentialClass.DATABASE,
                CredentialClass.RAW_CUSTODY,
                CredentialClass.RAW_TRANSPORT,
            }
        ),
        database_connections_per_pod=1,
        runtime_available=True,
    ),
    RuntimeRole.POLL_BACKFILL: RoleSpec(
        role=RuntimeRole.POLL_BACKFILL,
        deployment_gate=DeploymentGate.SOURCE_INTAKE,
        credentials=frozenset(
            {
                CredentialClass.DATABASE,
                CredentialClass.SOURCE,
                CredentialClass.RAW_CUSTODY,
                CredentialClass.RAW_TRANSPORT,
            }
        ),
        database_connections_per_pod=2,
        runtime_available=True,
    ),
    RuntimeRole.RAW_NORMALIZER: RoleSpec(
        role=RuntimeRole.RAW_NORMALIZER,
        deployment_gate=None,
        credentials=frozenset(
            {
                CredentialClass.DATABASE,
                CredentialClass.RAW_CUSTODY,
                CredentialClass.RAW_TRANSPORT,
                CredentialClass.NORMALIZED_TRANSPORT,
            }
        ),
        database_connections_per_pod=1,
        runtime_available=True,
    ),
    RuntimeRole.EVIDENCE_COORDINATOR: RoleSpec(
        role=RuntimeRole.EVIDENCE_COORDINATOR,
        deployment_gate=None,
        credentials=frozenset({CredentialClass.DATABASE, CredentialClass.NORMALIZED_TRANSPORT}),
        database_connections_per_pod=1,
    ),
    RuntimeRole.IDENTITY_REPAIR_REDRIVE: RoleSpec(
        role=RuntimeRole.IDENTITY_REPAIR_REDRIVE,
        deployment_gate=None,
        credentials=frozenset({CredentialClass.DATABASE}),
        database_connections_per_pod=1,
    ),
    RuntimeRole.ASSIMILATION: RoleSpec(
        role=RuntimeRole.ASSIMILATION,
        deployment_gate=DeploymentGate.THINK,
        credentials=frozenset({CredentialClass.DATABASE, CredentialClass.MODEL}),
        database_connections_per_pod=1,
        think_bearing=True,
    ),
    RuntimeRole.RECONCILIATION: RoleSpec(
        role=RuntimeRole.RECONCILIATION,
        deployment_gate=DeploymentGate.THINK,
        credentials=frozenset({CredentialClass.DATABASE, CredentialClass.MODEL}),
        database_connections_per_pod=1,
        think_bearing=True,
    ),
    RuntimeRole.CODE_INDEX: RoleSpec(
        role=RuntimeRole.CODE_INDEX,
        deployment_gate=DeploymentGate.SOURCE_INTAKE,
        credentials=frozenset(
            {CredentialClass.DATABASE, CredentialClass.SOURCE, CredentialClass.RAW_CUSTODY}
        ),
        database_connections_per_pod=4,
        runtime_available=True,
    ),
}

ROLE_SPECS: Final[Mapping[RuntimeRole, RoleSpec]] = MappingProxyType(_ROLE_SPECS)


def approved_role_commands() -> tuple[str, ...]:
    commands = ["fyralis roles inspect"]
    for role in RuntimeRole:
        commands.extend(
            (
                f"fyralis role run {role.value}",
                f"fyralis role probe {role.value} live",
                f"fyralis role probe {role.value} ready",
            )
        )
    return tuple(commands)


def role_inspection() -> dict[str, object]:
    return {
        "schema_version": "fyralis-role-catalog-v1",
        "defaults": {
            "source_intake_enabled": False,
            "route_release_enabled": False,
            "think_enabled": False,
        },
        "roles": [
            {
                "name": spec.role.value,
                "deployment_gate": (
                    None if spec.deployment_gate is None else spec.deployment_gate.value
                ),
                "credential_classes": sorted(item.value for item in spec.credentials),
                "database_connections_per_pod": spec.database_connections_per_pod,
                "think_bearing": spec.think_bearing,
                "runtime_available": spec.runtime_available,
            }
            for spec in ROLE_SPECS.values()
        ],
        "migration": {
            "command": "fyralis migrations apply",
            "credential_classes": [CredentialClass.DATABASE.value],
            "database_connections_per_pod": 1,
            "runtime_available": True,
        },
    }
