"""Grafana machine-credential onboarding through the native read client."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_onboarding_machine import (
    MachineCredentialFieldV1,
    MachineCredentialProviderResultV1,
    MachineCredentialScopeV1,
)
from fyralis.connectors import (
    EnvironmentSecretReferenceV1,
    GrafanaAnnotationScopeV1,
    GrafanaInstallationConfigV1,
    GrafanaReadOnlyClientV1,
    GrafanaServerIdentityV1,
    GrafanaWebhookConfigV1,
    SourceRuntimeCredentialV1,
)
from fyralis.foundation import SourceInstanceId, TenantId

ResolveSecret = Callable[[SourceSecretReferenceV1], SecretStr]
WriteConfiguration = Callable[[GrafanaInstallationConfigV1], None]
LoadConfiguration = Callable[[], GrafanaInstallationConfigV1]

GRAFANA_ONBOARDING_FIELDS_V1 = (
    MachineCredentialFieldV1("base_url", "Grafana URL", "url", "https://company.grafana.net"),
)


@dataclass(frozen=True, slots=True)
class _VerifiedInventory:
    configuration: GrafanaInstallationConfigV1
    resources: Mapping[str, tuple[str, str]]


class GrafanaMachineCredentialOperationsV1:
    def __init__(
        self,
        *,
        tenant_id: str,
        source_instance_id: str,
        connector_installation_id: str,
        installation_generation: int,
        credential_variable_name: str,
        webhook_signing_secret_variable_name: str,
        resolve_secret: ResolveSecret,
        write_disabled: WriteConfiguration,
        write_enabled: WriteConfiguration,
        load_disabled: LoadConfiguration | None = None,
    ) -> None:
        self._tenant_id = tenant_id
        self._source_instance_id = source_instance_id
        self._connector_installation_id = connector_installation_id
        self._generation = installation_generation
        self._credential_variable_name = credential_variable_name
        self._webhook_signing_secret_variable_name = (
            webhook_signing_secret_variable_name
        )
        self._resolve_secret = resolve_secret
        self._write_disabled = write_disabled
        self._write_enabled = write_enabled
        self._load_disabled = load_disabled
        self._configuration: GrafanaInstallationConfigV1 | None = None
        self._verified: _VerifiedInventory | None = None

    def recover(
        self,
        _reference: SourceSecretReferenceV1,
        values: Mapping[str, str],
        authority_reference: str,
        scope_ids: tuple[str, ...],
        _canary_item_count: int | None,
    ) -> None:
        if not scope_ids:
            return
        if self._load_disabled is None:
            raise ValueError("Grafana reviewed disabled configuration is unavailable")
        configuration = self._load_disabled()
        if configuration.base_url != values["base_url"]:
            raise ValueError("Grafana recovered URL differs")
        if authority_reference != f"org:{configuration.expected_organization_id}":
            raise ValueError("Grafana recovered organization differs")
        if scope_ids != self._selected(configuration):
            raise ValueError("Grafana recovered selection differs")
        self._configuration = configuration

    def verify(
        self, reference: SourceSecretReferenceV1, values: Mapping[str, str]
    ) -> MachineCredentialProviderResultV1:
        credential = SourceRuntimeCredentialV1(secret=self._resolve_secret(reference))
        server, namespace = GrafanaReadOnlyClientV1.discover_installation(
            base_url=values["base_url"], credential=credential
        )
        provisional = self._configuration_from_identity(
            base_url=values["base_url"],
            server=server,
            namespace=namespace,
            selected=("folder:__fyralis_onboarding_discovery__",),
            resources={
                "folder:__fyralis_onboarding_discovery__": (
                    "folder",
                    "__fyralis_onboarding_discovery__",
                )
            },
        )
        discovery = self._client(provisional, reference).discover_resources()
        resources = {
            **{f"folder:{item.uid}": ("folder", item.uid) for item in discovery.folders},
            **{f"dashboard:{item.uid}": ("dashboard", item.uid) for item in discovery.dashboards},
            **{f"alert:{item.uid}": ("alert", item.uid) for item in discovery.alert_rules},
        }
        scopes = tuple(
            sorted(
                (
                    *(
                        MachineCredentialScopeV1(f"folder:{item.uid}", f"Folder — {item.title}")
                        for item in discovery.folders
                    ),
                    *(
                        MachineCredentialScopeV1(
                            f"dashboard:{item.uid}", f"Dashboard — {item.title}"
                        )
                        for item in discovery.dashboards
                    ),
                    *(
                        MachineCredentialScopeV1(f"alert:{item.uid}", f"Alert rule — {item.title}")
                        for item in discovery.alert_rules
                    ),
                ),
                key=lambda item: item.scope_id,
            )
        )
        if not scopes:
            raise ValueError("Grafana discovery returned no selectable resources")
        self._verified = _VerifiedInventory(configuration=provisional, resources=resources)
        return MachineCredentialProviderResultV1(
            authority_reference=f"org:{discovery.server.organization_id}", scopes=scopes
        )

    def bind_scope(
        self,
        reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        values: Mapping[str, str],
    ) -> None:
        del reference, values
        verified = self._verified
        if verified is None:
            raise ValueError("Grafana verified inventory is unavailable")
        expected = f"org:{verified.configuration.expected_organization_id}"
        if authority_reference != expected:
            raise ValueError("Grafana organization authority changed")
        configuration = self._configuration_from_identity(
            base_url=verified.configuration.base_url,
            server=verified.configuration,
            namespace=verified.configuration.api_namespace,
            selected=scope_ids,
            resources=verified.resources,
        )
        self._write_disabled(configuration)
        self._configuration = configuration

    def run_canary(
        self,
        reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        item_limit: int,
    ) -> int:
        configuration = self._require_configuration(authority_reference, scope_ids)
        client = self._client(configuration, reference)
        client.verify_installation()
        first = scope_ids[0]
        if first.startswith("folder:"):
            page = client.fetch_folder_page()
        elif first.startswith("dashboard:"):
            page = client.fetch_dashboard_page()
        else:
            page = client.fetch_alert_rule_page()
        return min(int(page.item_count), item_limit)

    def activate(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        configuration = self._require_configuration(authority_reference, scope_ids)
        self._write_enabled(configuration.model_copy(update={"enabled": True}))

    def disconnect(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        self._require_configuration(authority_reference, scope_ids)

    def _configuration_from_identity(
        self,
        *,
        base_url: str,
        server: GrafanaServerIdentityV1 | GrafanaInstallationConfigV1,
        namespace: str,
        selected: tuple[str, ...],
        resources: Mapping[str, tuple[str, str]],
    ) -> GrafanaInstallationConfigV1:
        if isinstance(server, GrafanaInstallationConfigV1):
            organization_id = server.expected_organization_id
            organization_name = server.expected_organization_name
            major_version = server.expected_major_version
            api_profile = server.api_profile
        else:
            organization_id = server.organization_id
            organization_name = server.organization_name
            major_version = server.major_version
            api_profile = server.api_profile
        if not selected or not set(selected) <= set(resources):
            raise ValueError("Grafana selection is outside the verified inventory")
        return GrafanaInstallationConfigV1(
            tenant_id=TenantId(self._tenant_id),
            source_instance_id=SourceInstanceId(self._source_instance_id),
            connector_installation_id=self._connector_installation_id,
            installation_generation=self._generation,
            enabled=False,
            base_url=base_url,
            credential_reference=EnvironmentSecretReferenceV1(
                variable_name=self._credential_variable_name
            ),
            expected_organization_id=organization_id,
            expected_organization_name=organization_name,
            api_profile=api_profile,
            expected_major_version=major_version,
            api_namespace=namespace,
            selected_folder_uids=tuple(
                value
                for key, (kind, value) in resources.items()
                if key in selected and kind == "folder"
            ),
            selected_dashboard_uids=tuple(
                value
                for key, (kind, value) in resources.items()
                if key in selected and kind == "dashboard"
            ),
            selected_alert_rule_uids=tuple(
                value
                for key, (kind, value) in resources.items()
                if key in selected and kind == "alert"
            ),
            annotation_scopes=tuple(
                GrafanaAnnotationScopeV1(dashboard_uid=value)
                for key, (kind, value) in resources.items()
                if key in selected and kind == "dashboard"
            ),
            webhook=GrafanaWebhookConfigV1(
                enabled=True,
                signing_secret_reference=EnvironmentSecretReferenceV1(
                    variable_name=self._webhook_signing_secret_variable_name
                ),
                signature_header="X-Grafana-Alerting-Signature",
                timestamp_header="X-Grafana-Alerting-Signature-Timestamp",
            ),
        )

    @staticmethod
    def _selected(configuration: GrafanaInstallationConfigV1) -> tuple[str, ...]:
        return tuple(
            sorted(
                [f"folder:{item}" for item in configuration.selected_folder_uids]
                + [f"dashboard:{item}" for item in configuration.selected_dashboard_uids]
                + [f"alert:{item}" for item in configuration.selected_alert_rule_uids]
            )
        )

    def _client(
        self, configuration: GrafanaInstallationConfigV1, reference: SourceSecretReferenceV1
    ) -> GrafanaReadOnlyClientV1:
        return GrafanaReadOnlyClientV1(
            configuration.model_copy(update={"enabled": True}),
            SourceRuntimeCredentialV1(secret=self._resolve_secret(reference)),
        )

    def _require_configuration(
        self, authority_reference: str, scope_ids: tuple[str, ...]
    ) -> GrafanaInstallationConfigV1:
        configuration = self._configuration
        if configuration is None:
            raise ValueError("Grafana disabled configuration is unavailable")
        expected = f"org:{configuration.expected_organization_id}"
        selected = self._selected(configuration)
        if authority_reference != expected or scope_ids != selected:
            raise ValueError("Grafana reviewed authority changed")
        return configuration


__all__ = [
    "GRAFANA_ONBOARDING_FIELDS_V1",
    "GrafanaMachineCredentialOperationsV1",
]
