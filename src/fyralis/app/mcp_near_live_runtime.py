from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Protocol

from pydantic import Field, field_validator, model_validator

from fyralis.connectors import (
    AcquisitionCapabilityV1,
    AcquisitionOwnerV1,
    ConnectionFactory,
    McpCyclePlanV1,
    McpSourcePolicyV1,
    McpSourceV1,
    PostgresMcpCycleStore,
    QualificationLevelV1,
    SourceCapabilityOwnershipV1,
    mcp_source_policy_v1,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

CredentialLoader = Callable[[str], str]
DatabaseConnectionFactory = Callable[[str], ConnectionFactory]
McpCyclePlanFactory = Callable[
    ["McpNearLiveInstallationConfigV1", McpSourcePolicyV1, datetime], McpCyclePlanV1
]
CredentialReference = Annotated[
    str,
    Field(
        min_length=1,
        max_length=512,
        pattern=r"^[a-z][a-z0-9+.-]*://[A-Za-z0-9][A-Za-z0-9+._:/-]*$",
    ),
]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]


class McpNearLiveInstallationConfigV1(Contract):
    """Secret-free binding for one exact source installation generation."""

    source: McpSourceV1
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Sha256Hex
    selected_tool_profile_digest: Sha256Hex
    credential_reference: CredentialReference


class McpNearLiveRuntimeConfigV1(Contract):
    """Operational gates and references for the seven-source MCP worker."""

    enabled: bool = False
    database_credential_reference: CredentialReference
    installations: tuple[McpNearLiveInstallationConfigV1, ...]

    @field_validator("installations")
    @classmethod
    def installations_are_complete_and_canonical(
        cls,
        values: tuple[McpNearLiveInstallationConfigV1, ...],
    ) -> tuple[McpNearLiveInstallationConfigV1, ...]:
        by_source = {item.source: item for item in values}
        if len(values) != len(McpSourceV1) or set(by_source) != set(McpSourceV1):
            raise ValueError("configuration requires exactly one installation for every MCP source")
        return tuple(by_source[source] for source in McpSourceV1)

    @model_validator(mode="after")
    def enabled_runtime_has_work(self) -> McpNearLiveRuntimeConfigV1:
        if self.enabled and not any(item.enabled for item in self.installations):
            raise ValueError(
                "enabled MCP runtime requires at least one enabled source installation"
            )
        return self


class McpNearLiveSourceDriver(Protocol):
    """One source-specific, bounded cycle step; provider semantics stay source-owned."""

    source: McpSourceV1

    def process_one(
        self,
        plan: McpCyclePlanV1,
        store: PostgresMcpCycleStore,
    ) -> object | None: ...


def _no_op() -> None:
    return None


@dataclass(frozen=True)
class McpNearLiveDriverResourceV1:
    driver: McpNearLiveSourceDriver
    close: Callable[[], None] = _no_op


McpNearLiveDriverFactory = Callable[
    [McpNearLiveInstallationConfigV1, str], McpNearLiveDriverResourceV1
]


@dataclass(frozen=True)
class _RegisteredDriver:
    installation: McpNearLiveInstallationConfigV1
    driver: McpNearLiveSourceDriver


@dataclass
class McpNearLiveWorker:
    enabled: bool
    _registrations: tuple[_RegisteredDriver, ...] = ()
    _store: PostgresMcpCycleStore | None = None
    _plan_factory: McpCyclePlanFactory | None = None
    _clock: Callable[[], datetime] | None = None
    _resources: ExitStack = field(default_factory=ExitStack)
    _next_registration: int = 0
    _closed: bool = False

    def process_one(self) -> object | None:
        """Run at most one source cycle step."""

        if not self.enabled:
            return None
        if self._closed:
            raise RuntimeError("MCP near-live worker is closed")
        if self._store is None or self._plan_factory is None or self._clock is None:
            raise RuntimeError("enabled MCP near-live worker is incomplete")
        registration = self._registrations[self._next_registration]
        self._next_registration = (self._next_registration + 1) % len(self._registrations)
        policy = mcp_source_policy_v1(registration.installation.source)
        plan = self._plan_factory(registration.installation, policy, self._clock())
        _assert_plan_matches_installation(plan, registration.installation, policy)
        return registration.driver.process_one(plan, self._store)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._resources.close()


def compose_mcp_near_live_worker(
    configuration: McpNearLiveRuntimeConfigV1,
    *,
    load_secret: CredentialLoader,
    connect_factory: DatabaseConnectionFactory,
    driver_factories: Mapping[McpSourceV1, McpNearLiveDriverFactory],
    ownership_manifests: Mapping[McpSourceV1, SourceCapabilityOwnershipV1],
    plan_factory: McpCyclePlanFactory,
    clock: Callable[[], datetime],
) -> McpNearLiveWorker:
    """Compose no provider client or durable store until the global gate is enabled."""

    if not configuration.enabled:
        return McpNearLiveWorker(enabled=False)

    if set(driver_factories) != set(McpSourceV1):
        raise ValueError("MCP near-live driver registry must name every supported source")
    enabled_sources = {
        installation.source for installation in configuration.installations if installation.enabled
    }
    if not enabled_sources.issubset(ownership_manifests):
        raise ValueError("MCP near-live ownership registry must name every enabled source")

    for installation in configuration.installations:
        if installation.enabled:
            _assert_mcp_runtime_ownership(
                installation,
                ownership_manifests[installation.source],
            )

    resources = ExitStack()
    try:
        database_credential = _load_credential(
            load_secret,
            configuration.database_credential_reference,
        )
        connect = connect_factory(database_credential)
        store = PostgresMcpCycleStore(connect)
        registrations: list[_RegisteredDriver] = []
        for installation in configuration.installations:
            if not installation.enabled:
                continue
            credential = _load_credential(load_secret, installation.credential_reference)
            resource = driver_factories[installation.source](installation, credential)
            resources.callback(resource.close)
            if resource.driver.source is not installation.source:
                raise ValueError("MCP driver source does not match its registry key")
            registrations.append(
                _RegisteredDriver(
                    installation=installation,
                    driver=resource.driver,
                )
            )
        return McpNearLiveWorker(
            enabled=True,
            _registrations=tuple(registrations),
            _store=store,
            _plan_factory=plan_factory,
            _clock=clock,
            _resources=resources.pop_all(),
        )
    except BaseException:
        resources.close()
        raise


def run_mcp_near_live_worker(
    worker: McpNearLiveWorker,
    *,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
) -> None:
    """Own the worker lifecycle while leaving source and storage failures visible."""

    try:
        if not worker.enabled:
            return
        while not shutdown_requested():
            if worker.process_one() is None:
                idle_wait()
    finally:
        worker.close()


def _load_credential(load_secret: CredentialLoader, reference: str) -> str:
    credential = load_secret(reference)
    if not credential or not credential.strip():
        raise RuntimeError(f"credential reference is unavailable: {reference}")
    return credential


_MCP_RUNTIME_CAPABILITIES = (
    AcquisitionCapabilityV1.RESOURCE_DISCOVERY,
    AcquisitionCapabilityV1.HISTORICAL_BACKFILL,
    AcquisitionCapabilityV1.INCREMENTAL_SCAN,
    AcquisitionCapabilityV1.ITEM_HYDRATION,
    AcquisitionCapabilityV1.RECONCILIATION,
)


def _assert_mcp_runtime_ownership(
    installation: McpNearLiveInstallationConfigV1,
    manifest: SourceCapabilityOwnershipV1,
) -> None:
    if manifest.source != installation.source.value:
        raise ValueError("MCP capability ownership source differs from installation")
    for capability in _MCP_RUNTIME_CAPABILITIES:
        ownership = manifest.resolve(capability)
        if ownership.active_owner is not AcquisitionOwnerV1.MCP:
            raise ValueError(f"{capability.value} requires an active MCP owner")
        qualification = next(
            (
                item
                for item in ownership.qualifications
                if item.qualification_id == ownership.selected_mcp_qualification_id
            ),
            None,
        )
        if qualification is None or qualification.level is not QualificationLevelV1.LIVE:
            raise ValueError(f"{capability.value} requires a selected live MCP qualification")
        if not any(
            profile.service == installation.source.value
            and profile.profile_digest == installation.selected_tool_profile_digest
            for profile in qualification.profiles
        ):
            raise ValueError(f"{capability.value} qualification differs from selected tool profile")


def _assert_plan_matches_installation(
    plan: McpCyclePlanV1,
    installation: McpNearLiveInstallationConfigV1,
    policy: McpSourcePolicyV1,
) -> None:
    if (
        plan.source is not installation.source
        or plan.tenant_id != installation.tenant_id
        or plan.source_instance_id != installation.source_instance_id
        or plan.connector_installation_id != installation.connector_installation_id
        or plan.installation_generation != installation.installation_generation
        or plan.authority_digest != installation.authority_digest
    ):
        raise RuntimeError("MCP cycle plan does not match its registered installation authority")
    try:
        lane = policy.lane(plan.lane_policy.lane)
    except ValueError as error:
        raise RuntimeError("MCP cycle plan does not use a registered source-policy lane") from error
    if lane.policy != plan.lane_policy or lane.reconciliation != plan.reconciliation:
        raise RuntimeError("MCP cycle plan does not match its registered source policy")


__all__ = [
    "McpCyclePlanFactory",
    "McpNearLiveDriverFactory",
    "McpNearLiveDriverResourceV1",
    "McpNearLiveInstallationConfigV1",
    "McpNearLiveRuntimeConfigV1",
    "McpNearLiveSourceDriver",
    "McpNearLiveWorker",
    "compose_mcp_near_live_worker",
    "run_mcp_near_live_worker",
]
