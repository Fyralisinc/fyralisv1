from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest

from fyralis.app.mcp_near_live_runtime import (
    McpNearLiveDriverResourceV1,
    McpNearLiveInstallationConfigV1,
    McpNearLiveRuntimeConfigV1,
    compose_mcp_near_live_worker,
    run_mcp_near_live_worker,
)
from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    AcquisitionOwnerV1,
    CapabilityOwnershipV1,
    CapabilityProfileBindingV1,
    CapabilityQualificationV1,
    NativePathStatusV1,
    QualificationLevelV1,
    SourceCapabilityOwnershipV1,
)
from fyralis.connectors.mcp.runtime import (
    McpCyclePlanV1,
    McpSourceV1,
    PostgresMcpCycleStore,
)
from fyralis.connectors.mcp.source_policies import (
    McpSourcePolicyV1,
    build_mcp_source_cycle_plan_v1,
    mcp_source_policy_v1,
)
from fyralis.foundation import SourceInstanceId, TenantId

NOW = datetime(2026, 11, 4, 10, tzinfo=UTC)


def _installation(source: McpSourceV1, *, enabled: bool = False) -> McpNearLiveInstallationConfigV1:
    return McpNearLiveInstallationConfigV1(
        source=source,
        enabled=enabled,
        tenant_id=TenantId("tenant-a"),
        source_instance_id=SourceInstanceId(f"{source.value}:tenant-a"),
        connector_installation_id=f"{source.value}-installation",
        installation_generation=3,
        authority_digest=hashlib.sha256(source.value.encode()).hexdigest(),
        selected_tool_profile_digest=hashlib.sha256(f"{source.value}:profile".encode()).hexdigest(),
        credential_reference=f"vault://mcp/{source.value}/credential",
    )


def _ownership(
    source: McpSourceV1,
    *,
    level: QualificationLevelV1 = QualificationLevelV1.LIVE,
    profile_digest: str | None = None,
) -> SourceCapabilityOwnershipV1:
    selected_profile = (
        profile_digest or hashlib.sha256(f"{source.value}:profile".encode()).hexdigest()
    )
    runtime_capabilities = {
        AcquisitionCapabilityV1.RESOURCE_DISCOVERY,
        AcquisitionCapabilityV1.HISTORICAL_BACKFILL,
        AcquisitionCapabilityV1.INCREMENTAL_SCAN,
        AcquisitionCapabilityV1.ITEM_HYDRATION,
        AcquisitionCapabilityV1.RECONCILIATION,
    }
    rows: list[CapabilityOwnershipV1] = []
    for capability in AcquisitionCapabilityV1:
        if capability is AcquisitionCapabilityV1.CANONICAL_WRITER:
            rows.append(
                CapabilityOwnershipV1(
                    capability=capability,
                    active_owner=AcquisitionOwnerV1.SHARED_PIPELINE,
                    native_path_status=NativePathStatusV1.NOT_APPLICABLE,
                )
            )
            continue
        qualification = None
        if capability in runtime_capabilities:
            qualification = CapabilityQualificationV1(
                qualification_id=f"{source.value}-{capability.value}-live-v1",
                source=source.value,
                capability=capability,
                level=level,
                profiles=(
                    CapabilityProfileBindingV1(
                        service=source.value,
                        profile_digest=selected_profile,
                    ),
                ),
                parity_proven=False,
                proof_reference=f"proof://{source.value}/{capability.value}",
                proof_digest="a" * 64,
            )
        rows.append(
            CapabilityOwnershipV1(
                capability=capability,
                active_owner=(
                    AcquisitionOwnerV1.MCP
                    if qualification is not None and level is QualificationLevelV1.LIVE
                    else AcquisitionOwnerV1.NATIVE
                ),
                shadow_owner=(
                    AcquisitionOwnerV1.MCP
                    if qualification is not None and level is QualificationLevelV1.PROVIDER_FREE
                    else None
                ),
                qualifications=(() if qualification is None else (qualification,)),
                selected_mcp_qualification_id=(
                    None if qualification is None else qualification.qualification_id
                ),
                native_path_status=NativePathStatusV1.PRESERVED,
            )
        )
    return SourceCapabilityOwnershipV1(source=source.value, capabilities=tuple(rows))


def _ownership_registry() -> dict[McpSourceV1, SourceCapabilityOwnershipV1]:
    return {source: _ownership(source) for source in McpSourceV1}


def _configuration(
    *,
    enabled: bool,
    enabled_sources: tuple[McpSourceV1, ...] = (),
) -> McpNearLiveRuntimeConfigV1:
    return McpNearLiveRuntimeConfigV1(
        enabled=enabled,
        database_credential_reference="vault://fyralis/mcp-runtime-database-url",
        installations=tuple(
            _installation(source, enabled=source in enabled_sources) for source in McpSourceV1
        ),
    )


def _plan(
    installation: McpNearLiveInstallationConfigV1,
    policy: McpSourcePolicyV1,
    now: datetime,
) -> McpCyclePlanV1:
    return build_mcp_source_cycle_plan_v1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        source=installation.source,
        authority_digest=installation.authority_digest,
        resource_roots=(f"{installation.source.value}/known-root",),
        opened_at=now,
        lane=policy.lanes[0].policy.lane,
    )


def test_configuration_names_exactly_one_installation_for_every_supported_source() -> None:
    configuration = _configuration(enabled=False)

    assert tuple(item.source for item in configuration.installations) == tuple(McpSourceV1)
    assert all(item.enabled is False for item in configuration.installations)
    assert set(configuration.model_dump()) == {
        "enabled",
        "database_credential_reference",
        "installations",
    }
    assert set(configuration.installations[0].model_dump()) == {
        "source",
        "enabled",
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "installation_generation",
        "authority_digest",
        "selected_tool_profile_digest",
        "credential_reference",
    }

    with pytest.raises(ValueError, match="exactly one installation"):
        McpNearLiveRuntimeConfigV1(
            enabled=False,
            database_credential_reference="vault://database",
            installations=configuration.installations[:-1],
        )
    with pytest.raises(ValueError, match="exactly one installation"):
        McpNearLiveRuntimeConfigV1(
            enabled=False,
            database_credential_reference="vault://database",
            installations=(*configuration.installations[:-1], configuration.installations[0]),
        )
    with pytest.raises(ValueError, match="String should match pattern"):
        McpNearLiveInstallationConfigV1.model_validate(
            {
                **_installation(McpSourceV1.JIRA).model_dump(),
                "credential_reference": "literal-secret",
            }
        )


def test_disabled_runtime_returns_before_secret_client_or_database_construction() -> None:
    def unexpected(*args: object, **kwargs: object) -> Any:
        raise AssertionError("disabled composition constructed a dependency")

    worker = compose_mcp_near_live_worker(
        _configuration(enabled=False),
        load_secret=unexpected,
        connect_factory=unexpected,
        driver_factories=cast(Any, unexpected),
        ownership_manifests=cast(Any, unexpected),
        plan_factory=unexpected,
        clock=lambda: NOW,
    )

    assert worker.enabled is False
    assert worker.process_one() is None


def test_enabled_runtime_requires_an_explicit_driver_registration_for_every_source() -> None:
    with pytest.raises(ValueError, match="driver registry"):
        compose_mcp_near_live_worker(
            _configuration(enabled=True, enabled_sources=(McpSourceV1.JIRA,)),
            load_secret=lambda _: "secret",
            connect_factory=lambda _: cast(Any, object()),
            driver_factories={},
            ownership_manifests=_ownership_registry(),
            plan_factory=_plan,
            clock=lambda: NOW,
        )


def test_process_one_runs_one_bounded_source_cycle_and_uses_postgres_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[object] = []
    connection_factory = cast(Any, object())

    class Store:
        def __init__(self, connect: object) -> None:
            events.append(("store", connect))

    monkeypatch.setattr("fyralis.app.mcp_near_live_runtime.PostgresMcpCycleStore", Store)

    class Driver:
        def __init__(self, source: McpSourceV1) -> None:
            self.source = source

        def process_one(self, plan: McpCyclePlanV1, store: PostgresMcpCycleStore) -> str:
            events.append(("process", self.source, plan.source, store))
            return self.source.value

    def factory(
        installation: McpNearLiveInstallationConfigV1, credential: str
    ) -> McpNearLiveDriverResourceV1:
        events.append(("driver", installation.source, credential))
        return McpNearLiveDriverResourceV1(driver=Driver(installation.source))

    factories = {source: factory for source in McpSourceV1}

    def connect_factory(credential: str) -> Any:
        events.append(("database", credential))
        return connection_factory

    worker = compose_mcp_near_live_worker(
        _configuration(
            enabled=True,
            enabled_sources=(McpSourceV1.JIRA, McpSourceV1.SLACK),
        ),
        load_secret=lambda reference: f"secret-for:{reference}",
        connect_factory=connect_factory,
        driver_factories=factories,
        ownership_manifests=_ownership_registry(),
        plan_factory=_plan,
        clock=lambda: NOW,
    )

    assert worker.enabled is True
    assert worker.process_one() == "jira"
    assert [event for event in events if cast(tuple[Any, ...], event)[0] == "process"] == [
        ("process", McpSourceV1.JIRA, McpSourceV1.JIRA, cast(Any, worker)._store)
    ]
    assert worker.process_one() == "slack"
    assert sum(cast(tuple[Any, ...], event)[0] == "process" for event in events) == 2
    assert [
        cast(tuple[Any, ...], event)[1]
        for event in events
        if cast(tuple[Any, ...], event)[0] == "driver"
    ] == [McpSourceV1.JIRA, McpSourceV1.SLACK]
    assert events[0] == (
        "database",
        "secret-for:vault://fyralis/mcp-runtime-database-url",
    )
    assert events[1] == ("store", connection_factory)


def test_worker_rejects_a_plan_that_does_not_match_registered_installation() -> None:
    class Driver:
        source = McpSourceV1.JIRA

        def process_one(self, plan: McpCyclePlanV1, store: PostgresMcpCycleStore) -> None:
            raise AssertionError("mismatched plan reached driver")

    def wrong_plan(
        installation: McpNearLiveInstallationConfigV1,
        policy: McpSourcePolicyV1,
        now: datetime,
    ) -> McpCyclePlanV1:
        slack = _installation(McpSourceV1.SLACK, enabled=True)
        return _plan(slack, mcp_source_policy_v1(McpSourceV1.SLACK), now)

    worker = compose_mcp_near_live_worker(
        _configuration(enabled=True, enabled_sources=(McpSourceV1.JIRA,)),
        load_secret=lambda _: "secret",
        connect_factory=lambda _: cast(Any, object()),
        driver_factories={
            source: (lambda installation, credential: McpNearLiveDriverResourceV1(driver=Driver()))
            for source in McpSourceV1
        },
        ownership_manifests=_ownership_registry(),
        plan_factory=wrong_plan,
        clock=lambda: NOW,
    )

    with pytest.raises(RuntimeError, match="plan does not match"):
        worker.process_one()


def test_worker_rejects_a_plan_that_substitutes_source_owned_cadence() -> None:
    class Driver:
        source = McpSourceV1.JIRA

        def process_one(self, plan: McpCyclePlanV1, store: PostgresMcpCycleStore) -> None:
            raise AssertionError("policy drift reached driver")

    def drifted_plan(
        installation: McpNearLiveInstallationConfigV1,
        policy: McpSourcePolicyV1,
        now: datetime,
    ) -> McpCyclePlanV1:
        plan = _plan(installation, policy, now)
        drifted_lane = plan.lane_policy.model_copy(
            update={"stable_interval": plan.lane_policy.stable_interval + timedelta(seconds=1)}
        )
        return plan.model_copy(update={"lane_policy": drifted_lane})

    worker = compose_mcp_near_live_worker(
        _configuration(enabled=True, enabled_sources=(McpSourceV1.JIRA,)),
        load_secret=lambda _: "secret",
        connect_factory=lambda _: cast(Any, object()),
        driver_factories={
            source: (lambda installation, credential: McpNearLiveDriverResourceV1(driver=Driver()))
            for source in McpSourceV1
        },
        ownership_manifests=_ownership_registry(),
        plan_factory=drifted_plan,
        clock=lambda: NOW,
    )

    with pytest.raises(RuntimeError, match="registered source policy"):
        worker.process_one()


def test_enabled_runtime_requires_capability_ownership_for_every_enabled_source() -> None:
    ownership = _ownership_registry()
    ownership.pop(McpSourceV1.JIRA)

    with pytest.raises(ValueError, match="ownership registry"):
        compose_mcp_near_live_worker(
            _configuration(enabled=True, enabled_sources=(McpSourceV1.JIRA,)),
            load_secret=lambda _: "secret",
            connect_factory=lambda _: cast(Any, object()),
            driver_factories=cast(Any, {source: object() for source in McpSourceV1}),
            ownership_manifests=ownership,
            plan_factory=_plan,
            clock=lambda: NOW,
        )


def test_provider_free_shadow_cannot_activate_mcp_runtime() -> None:
    ownership = _ownership_registry()
    ownership[McpSourceV1.JIRA] = _ownership(
        McpSourceV1.JIRA,
        level=QualificationLevelV1.PROVIDER_FREE,
    )

    with pytest.raises(ValueError, match="active MCP owner"):
        compose_mcp_near_live_worker(
            _configuration(enabled=True, enabled_sources=(McpSourceV1.JIRA,)),
            load_secret=lambda _: "secret",
            connect_factory=lambda _: cast(Any, object()),
            driver_factories=cast(Any, {source: object() for source in McpSourceV1}),
            ownership_manifests=ownership,
            plan_factory=_plan,
            clock=lambda: NOW,
        )


def test_runtime_rejects_live_qualification_for_a_different_tool_profile() -> None:
    ownership = _ownership_registry()
    ownership[McpSourceV1.JIRA] = _ownership(
        McpSourceV1.JIRA,
        profile_digest="f" * 64,
    )

    with pytest.raises(ValueError, match="tool profile"):
        compose_mcp_near_live_worker(
            _configuration(enabled=True, enabled_sources=(McpSourceV1.JIRA,)),
            load_secret=lambda _: "secret",
            connect_factory=lambda _: cast(Any, object()),
            driver_factories=cast(Any, {source: object() for source in McpSourceV1}),
            ownership_manifests=ownership,
            plan_factory=_plan,
            clock=lambda: NOW,
        )


def test_worker_loop_owns_cleanup_and_does_not_swallow_driver_failure() -> None:
    events: list[str] = []

    class Worker:
        enabled = True

        def process_one(self) -> None:
            events.append("process")
            raise LookupError("driver failed")

        def close(self) -> None:
            events.append("close")

    with pytest.raises(LookupError, match="driver failed"):
        run_mcp_near_live_worker(
            cast(Any, Worker()),
            shutdown_requested=lambda: False,
            idle_wait=lambda: events.append("idle"),
        )

    assert events == ["process", "close"]
