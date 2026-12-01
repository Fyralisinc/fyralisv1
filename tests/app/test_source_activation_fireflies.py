from __future__ import annotations

from datetime import UTC, datetime
from typing import cast

import pytest
from pydantic import SecretStr

from fyralis.app.source_activation_fireflies import FirefliesActivationBindingProviderV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.connectors.fireflies import (
    FirefliesAcquisitionError,
    FirefliesCoverageModeV1,
    FirefliesInstallationConfigV1,
)
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)


class State:
    def __init__(self) -> None:
        self.installations: list[AcquisitionInstallationV1] = []
        self.resources: list[AcquisitionResourceV1] = []

    def register_installation(
        self, installation: AcquisitionInstallationV1, *, now: datetime
    ) -> None:
        assert now.tzinfo is not None
        self.installations.append(installation)

    def register_resource(self, resource: AcquisitionResourceV1, *, now: datetime) -> None:
        assert now.tzinfo is not None
        self.resources.append(resource)

    def registered_resource(
        self,
        _installation: AcquisitionInstallationV1,
        *,
        resource_id: str,
        lane: object,
    ) -> AcquisitionResourceV1 | None:
        return next(
            (
                item
                for item in self.resources
                if item.resource_id == resource_id and item.lane is lane
            ),
            None,
        )

    def completed_cycle_attempts(
        self,
        _installation: AcquisitionInstallationV1,
        _resource: AcquisitionResourceV1,
    ) -> tuple[object, ...]:
        return (object(),)


def _configuration() -> FirefliesInstallationConfigV1:
    return FirefliesInstallationConfigV1(
        tenant_id="tenant-a",
        source_instance_id="fireflies:a",
        connector_installation_id="fireflies-installation-a",
        installation_generation=2,
        enabled=True,
        credential_reference=EnvironmentSecretReferenceV1(variable_name="FIREFLIES_TOKEN"),
        expected_user_id="user-a",
        coverage_mode=FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE,
    )


def _lifecycle() -> SourceConnectionLifecycleV1:
    value = SourceConnectionLifecycleV1(
        connector_installation_id="fireflies-installation-a",
        installation_generation=2,
        canary_item_limit=10,
    )
    value.record_authorization_ready(
        installation_generation=2,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://fireflies/a"),
    )
    value.record_authority_verified(
        installation_generation=2,
        authority_reference="user-a",
    )
    value.record_scope_selected(
        installation_generation=2,
        scope_ids=("coverage:principal_accessible",),
    )
    value.record_bounded_canary_passed(installation_generation=2, item_count=4)
    value.record_ready(installation_generation=2)
    value.activate(installation_generation=2)
    return value


def test_provider_registers_one_backfill_and_one_live_resource_per_generation() -> None:
    configuration = _configuration()
    lifecycle = _lifecycle()
    state = State()
    provider = FirefliesActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        load_enabled=lambda: configuration,
        load_lifecycle=lambda _configuration: lifecycle,
        resolve_credential=lambda _configuration: SourceRuntimeCredentialV1(
            secret=SecretStr("fireflies-test-token")
        ),
        credential_reference="secret://fireflies/a",
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        backfill_start=datetime(2026, 10, 1, tzinfo=UTC),
        backfill_end=datetime(2026, 11, 7, tzinfo=UTC),
        owner_id="worker-a",
        now=lambda: datetime(2026, 11, 7, tzinfo=UTC),
    )

    first = provider()
    second = provider()

    assert len(first) == len(second) == 1
    assert first[0].lifecycle is lifecycle
    assert first[0].runner is second[0].runner
    assert len(state.installations) == 1
    assert [resource.lane.value for resource in state.resources] == ["backfill", "live"]


def test_provider_waits_until_enabled_artifact_and_lifecycle_exist() -> None:
    state = State()
    provider = FirefliesActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        load_enabled=lambda: None,
        load_lifecycle=lambda _configuration: None,
        resolve_credential=lambda _configuration: SourceRuntimeCredentialV1(
            secret=SecretStr("unused")
        ),
        credential_reference="secret://fireflies/a",
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        backfill_start=datetime(2026, 10, 1, tzinfo=UTC),
        backfill_end=datetime(2026, 11, 7, tzinfo=UTC),
        owner_id="worker-a",
    )

    assert provider() == ()
    assert state.installations == []


def test_provider_rejects_unreviewed_credential_or_coverage() -> None:
    configuration = _configuration()
    state = State()
    provider = FirefliesActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        load_enabled=lambda: configuration,
        load_lifecycle=lambda _configuration: _lifecycle(),
        resolve_credential=lambda _configuration: SourceRuntimeCredentialV1(
            secret=SecretStr("unused")
        ),
        credential_reference="secret://fireflies/other",
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        backfill_start=datetime(2026, 10, 1, tzinfo=UTC),
        backfill_end=datetime(2026, 11, 7, tzinfo=UTC),
        owner_id="worker-a",
    )

    with pytest.raises(FirefliesAcquisitionError, match="reviewed lifecycle"):
        provider()
