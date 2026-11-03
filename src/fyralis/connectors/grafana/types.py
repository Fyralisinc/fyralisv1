from __future__ import annotations

import hashlib
import json
import unicodedata
from enum import StrEnum
from typing import Annotated

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    validate_trial_base_url,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]
ProviderUid = Annotated[str, Field(min_length=1, max_length=2048, pattern=r"\S")]
ApiNamespace = Annotated[
    str,
    Field(min_length=1, max_length=254, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$"),
]


class GrafanaApiProfileV1(StrEnum):
    APP_PLATFORM_V1 = "app_platform_v1"
    LEGACY_V11 = "legacy_v11"


class GrafanaCapabilityV1(StrEnum):
    ALERT_RULE_INVENTORY = "alert_rule_inventory"
    DASHBOARD_INVENTORY = "dashboard_inventory"
    FOLDER_INVENTORY = "folder_inventory"


class GrafanaAcquisitionLimitsV1(Contract):
    page_size: Annotated[int, Field(ge=1, le=1_000)] = 100
    max_pages: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_folders: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    max_dashboards: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    max_alert_rules: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    max_requests: Annotated[int, Field(ge=3, le=1_000_000)] = 30_003


def _normalized_identity(value: str, *, label: str) -> str:
    normalized = unicodedata.normalize("NFC", value)
    if (
        not normalized.strip()
        or len(normalized) > 4096
        or any(ord(character) < 32 for character in normalized)
    ):
        raise ValueError(f"Grafana {label} is malformed")
    return normalized


def _selected_uids(values: tuple[str, ...]) -> tuple[str, ...]:
    normalized = tuple(_normalized_identity(value, label="resource UID") for value in values)
    if len(normalized) != len(set(normalized)):
        raise ValueError("Grafana selected resource UIDs contain a duplicate")
    return tuple(sorted(normalized))


class GrafanaInstallationConfigV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    enabled: bool = False
    base_url: NonBlank
    credential_reference: EnvironmentSecretReferenceV1
    expected_organization_id: PositiveInteger
    expected_organization_name: NonBlank
    api_profile: GrafanaApiProfileV1
    expected_major_version: PositiveInteger
    api_namespace: ApiNamespace = "default"
    selected_folder_uids: Annotated[tuple[ProviderUid, ...], Field(max_length=100_000)] = ()
    selected_dashboard_uids: Annotated[tuple[ProviderUid, ...], Field(max_length=100_000)] = ()
    selected_alert_rule_uids: Annotated[tuple[ProviderUid, ...], Field(max_length=100_000)] = ()
    limits: GrafanaAcquisitionLimitsV1 = GrafanaAcquisitionLimitsV1()
    http_limits: SourceHttpLimitsV1 = SourceHttpLimitsV1()

    @field_validator("base_url")
    @classmethod
    def base_url_is_exact_origin(cls, value: str) -> str:
        return validate_trial_base_url(value)

    @field_validator(
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "expected_organization_name",
    )
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        return _normalized_identity(value, label="installation identity")

    @field_validator(
        "selected_folder_uids",
        "selected_dashboard_uids",
        "selected_alert_rule_uids",
    )
    @classmethod
    def selection_is_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        return _selected_uids(values)

    @model_validator(mode="after")
    def profile_and_selection_are_explicit(self) -> GrafanaInstallationConfigV1:
        if self.api_profile is GrafanaApiProfileV1.APP_PLATFORM_V1:
            if self.expected_major_version not in {12, 13}:
                raise ValueError("Grafana App Platform profile requires Grafana 12 or 13")
        elif self.expected_major_version != 11:
            raise ValueError("Grafana legacy-v11 profile requires Grafana 11")
        if not (
            self.selected_folder_uids
            or self.selected_dashboard_uids
            or self.selected_alert_rule_uids
        ):
            raise ValueError("Grafana installation requires at least one selected resource")
        return self


def grafana_authority_digest_v1(configuration: GrafanaInstallationConfigV1) -> str:
    basis = {
        "api_namespace": configuration.api_namespace,
        "api_profile": configuration.api_profile,
        "connector_installation_id": configuration.connector_installation_id,
        "expected_major_version": configuration.expected_major_version,
        "expected_organization_id": configuration.expected_organization_id,
        "expected_organization_name": configuration.expected_organization_name,
        "installation_generation": configuration.installation_generation,
        "selected_alert_rule_uids": configuration.selected_alert_rule_uids,
        "selected_dashboard_uids": configuration.selected_dashboard_uids,
        "selected_folder_uids": configuration.selected_folder_uids,
        "source_instance_id": configuration.source_instance_id,
        "tenant_id": configuration.tenant_id,
    }
    raw = json.dumps(basis, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


class GrafanaServerIdentityV1(Contract):
    version: NonBlank
    major_version: PositiveInteger
    organization_id: PositiveInteger
    organization_name: NonBlank
    api_profile: GrafanaApiProfileV1


class GrafanaFolderReferenceV1(Contract):
    uid: ProviderUid
    title: NonBlank


class GrafanaDashboardReferenceV1(Contract):
    uid: ProviderUid
    title: NonBlank
    folder_uid: ProviderUid | None


class GrafanaAlertRuleReferenceV1(Contract):
    uid: ProviderUid
    title: NonBlank
    folder_uid: ProviderUid
    rule_group: NonBlank


class GrafanaResourceDiscoveryV1(Contract):
    server: GrafanaServerIdentityV1
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    capabilities: tuple[GrafanaCapabilityV1, ...]
    capability_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    folders: tuple[GrafanaFolderReferenceV1, ...]
    dashboards: tuple[GrafanaDashboardReferenceV1, ...]
    alert_rules: tuple[GrafanaAlertRuleReferenceV1, ...]
    pages: Annotated[int, Field(ge=2)]
