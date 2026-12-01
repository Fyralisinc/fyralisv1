from __future__ import annotations

from datetime import UTC, datetime
from typing import cast

import pytest
from pydantic import SecretStr

from fyralis.app.source_activation_grafana import GrafanaActivationBindingProviderV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.connectors.grafana import (
    GrafanaAcquisitionError,
    GrafanaAnnotationScopeV1,
    GrafanaApiProfileV1,
    GrafanaInstallationConfigV1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceRuntimeCredentialV1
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


def _configuration() -> GrafanaInstallationConfigV1:
    return GrafanaInstallationConfigV1(
        tenant_id="tenant-a",
        source_instance_id="grafana:a",
        connector_installation_id="grafana-installation-a",
        installation_generation=2,
        enabled=True,
        base_url="https://grafana.example",
        credential_reference=EnvironmentSecretReferenceV1(variable_name="GRAFANA_TOKEN"),
        expected_organization_id=9,
        expected_organization_name="Example",
        api_profile=GrafanaApiProfileV1.APP_PLATFORM_V1,
        expected_major_version=13,
        api_namespace="stacks-9",
        selected_folder_uids=("folder-1",),
        selected_dashboard_uids=("dash-1",),
        selected_alert_rule_uids=("alert-1",),
        annotation_scopes=(GrafanaAnnotationScopeV1(dashboard_uid="dash-1"),),
    )


def _lifecycle() -> SourceConnectionLifecycleV1:
    value = SourceConnectionLifecycleV1(
        connector_installation_id="grafana-installation-a",
        installation_generation=2,
        canary_item_limit=10,
    )
    value.record_authorization_ready(
        installation_generation=2,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://grafana/a"),
    )
    value.record_authority_verified(
        installation_generation=2,
        authority_reference="org:9",
    )
    value.record_scope_selected(
        installation_generation=2,
        scope_ids=("alert:alert-1", "dashboard:dash-1", "folder:folder-1"),
    )
    value.record_bounded_canary_passed(installation_generation=2, item_count=4)
    value.record_ready(installation_generation=2)
    value.activate(installation_generation=2)
    return value


def _provider(
    state: State,
    *,
    configuration: GrafanaInstallationConfigV1 | None = None,
    lifecycle: SourceConnectionLifecycleV1 | None = None,
    credential_reference: str = "secret://grafana/a",
) -> GrafanaActivationBindingProviderV1:
    return GrafanaActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        load_enabled=lambda: configuration,
        load_lifecycle=lambda _configuration: lifecycle,
        resolve_credential=lambda _configuration: SourceRuntimeCredentialV1(
            secret=SecretStr("grafana-token")
        ),
        credential_reference=credential_reference,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        backfill_start=datetime(2026, 10, 1, tzinfo=UTC),
        backfill_end=datetime(2026, 11, 7, tzinfo=UTC),
        owner_id="worker-a",
        now=lambda: datetime(2026, 11, 7, tzinfo=UTC),
    )


def test_provider_registers_bounded_backfill_and_live_resources_once() -> None:
    state = State()
    provider = _provider(state, configuration=_configuration(), lifecycle=_lifecycle())

    first = provider()
    second = provider()

    assert len(first) == len(second) == 1
    assert first[0].runner is second[0].runner
    assert len(state.installations) == 1
    assert len(state.resources) == 8
    assert {resource.lane.value for resource in state.resources} == {"backfill", "live"}
    assert {resource.resource_id for resource in state.resources} >= {
        "folders:folder-1",
        "dashboards:dash-1",
        "alert_rules:alert-1",
    }


def test_provider_waits_for_enabled_artifact_and_lifecycle() -> None:
    state = State()
    assert _provider(state)() == ()
    assert _provider(state, configuration=_configuration())() == ()
    assert state.installations == []


def test_provider_rejects_unreviewed_credential_or_scope() -> None:
    state = State()
    provider = _provider(
        state,
        configuration=_configuration(),
        lifecycle=_lifecycle(),
        credential_reference="secret://grafana/other",
    )
    with pytest.raises(GrafanaAcquisitionError, match="reviewed lifecycle"):
        provider()
