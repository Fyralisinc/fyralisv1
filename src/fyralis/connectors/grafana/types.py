from __future__ import annotations

import hashlib
import json
import unicodedata
from enum import StrEnum
from typing import Annotated, Literal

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


class GrafanaRawPageKindV1(StrEnum):
    ALERT_RULES = "alert_rules"
    ANNOTATIONS = "annotations"
    DASHBOARDS = "dashboards"
    FOLDERS = "folders"


class GrafanaWebhookConfigV1(Contract):
    enabled: bool = False
    signing_secret_reference: EnvironmentSecretReferenceV1 | None = None
    signature_header: Annotated[
        str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9-]+$")
    ] = "X-Grafana-Alerting-Signature"
    timestamp_header: Annotated[
        str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9-]+$")
    ] = "X-Fyralis-Timestamp"
    replay_window_seconds: Annotated[int, Field(ge=30, le=900)] = 300

    @model_validator(mode="after")
    def enabled_webhook_has_secret(self) -> GrafanaWebhookConfigV1:
        if self.enabled and self.signing_secret_reference is None:
            raise ValueError("enabled Grafana webhook requires a signing-secret reference")
        if self.signature_header.casefold() == self.timestamp_header.casefold():
            raise ValueError("Grafana webhook signature and timestamp headers must differ")
        return self


class GrafanaAnnotationScopeV1(Contract):
    dashboard_uid: ProviderUid | None = None
    tags: Annotated[tuple[NonBlank, ...], Field(max_length=32)] = ()

    @field_validator("tags")
    @classmethod
    def tags_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(_normalized_identity(value, label="annotation tag") for value in values)
        if len(normalized) != len(set(normalized)):
            raise ValueError("Grafana annotation tags contain a duplicate")
        return tuple(sorted(normalized))

    @model_validator(mode="after")
    def scope_is_bounded(self) -> GrafanaAnnotationScopeV1:
        if self.dashboard_uid is None and not self.tags:
            raise ValueError("Grafana annotation scope requires a dashboard or tag")
        return self


class GrafanaResourceAudienceV1(Contract):
    resource_kind: Literal["alert_rule", "dashboard", "folder"]
    resource_uid: ProviderUid
    required_compartments: Annotated[frozenset[NonBlank], Field(min_length=1)]

    @field_validator("required_compartments")
    @classmethod
    def compartments_are_normalized(cls, values: frozenset[str]) -> frozenset[str]:
        return frozenset(
            _normalized_identity(value, label="audience compartment") for value in values
        )


def grafana_annotation_scope_resource_id_v1(scope: GrafanaAnnotationScopeV1) -> str:
    raw = json.dumps(
        scope.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return f"annotation-scope:{hashlib.sha256(raw).hexdigest()[:32]}"


class GrafanaAcquisitionLimitsV1(Contract):
    page_size: Annotated[int, Field(ge=1, le=1_000)] = 100
    max_pages: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_folders: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    max_dashboards: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    max_alert_rules: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    max_requests: Annotated[int, Field(ge=3, le=1_000_000)] = 30_003
    annotation_page_size: Annotated[int, Field(ge=1, le=2_000)] = 100
    max_annotation_slice_milliseconds: Annotated[int, Field(ge=1_000, le=2_592_000_000)] = (
        86_400_000
    )
    minimum_annotation_slice_milliseconds: Annotated[int, Field(ge=1, le=60_000)] = 1_000

    @model_validator(mode="after")
    def annotation_slice_bounds_are_coherent(self) -> GrafanaAcquisitionLimitsV1:
        if self.minimum_annotation_slice_milliseconds > self.max_annotation_slice_milliseconds:
            raise ValueError("Grafana minimum annotation slice exceeds maximum slice")
        return self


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
    annotation_scopes: Annotated[
        tuple[GrafanaAnnotationScopeV1, ...], Field(max_length=10_000)
    ] = ()
    resource_audiences: Annotated[
        tuple[GrafanaResourceAudienceV1, ...], Field(max_length=200_000)
    ] = ()
    organization_annotation_required_compartments: frozenset[NonBlank] | None = None
    webhook: GrafanaWebhookConfigV1 = GrafanaWebhookConfigV1()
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

    @field_validator("resource_audiences")
    @classmethod
    def audiences_are_unique_and_sorted(
        cls, values: tuple[GrafanaResourceAudienceV1, ...]
    ) -> tuple[GrafanaResourceAudienceV1, ...]:
        identities = tuple((value.resource_kind, value.resource_uid) for value in values)
        if len(identities) != len(set(identities)):
            raise ValueError("Grafana resource audiences contain a duplicate")
        return tuple(sorted(values, key=lambda value: (value.resource_kind, value.resource_uid)))

    @field_validator("organization_annotation_required_compartments")
    @classmethod
    def organization_audience_is_normalized(
        cls, values: frozenset[str] | None
    ) -> frozenset[str] | None:
        if values is None:
            return None
        if not values:
            raise ValueError("Grafana organization annotation audience cannot be empty")
        return frozenset(
            _normalized_identity(value, label="audience compartment") for value in values
        )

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
        selected_dashboards = set(self.selected_dashboard_uids)
        if any(
            scope.dashboard_uid is not None and scope.dashboard_uid not in selected_dashboards
            for scope in self.annotation_scopes
        ):
            raise ValueError("Grafana annotation dashboard is not selected")
        identities = {(scope.dashboard_uid, scope.tags) for scope in self.annotation_scopes}
        if len(identities) != len(self.annotation_scopes):
            raise ValueError("Grafana annotation scopes contain a duplicate")
        for audience in self.resource_audiences:
            selected = {
                "alert_rule": self.selected_alert_rule_uids,
                "dashboard": self.selected_dashboard_uids,
                "folder": self.selected_folder_uids,
            }[audience.resource_kind]
            if audience.resource_uid not in selected:
                raise ValueError("Grafana audience must reference a selected resource")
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
        "annotation_scopes": [
            scope.model_dump(mode="json") for scope in configuration.annotation_scopes
        ],
        "webhook": configuration.webhook.model_dump(mode="json"),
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


class GrafanaRawPageV1(Contract):
    schema_version: Literal["grafana-raw-page-v1"] = "grafana-raw-page-v1"
    installation_generation: PositiveInteger
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    kind: GrafanaRawPageKindV1
    resource_id: Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
    request_cursor: Annotated[str, Field(max_length=4096, pattern=r"\S")] | None = None
    next_cursor: Annotated[str, Field(max_length=4096, pattern=r"\S")] | None = None
    window_from_milliseconds: Annotated[int, Field(ge=0)] | None = None
    window_to_milliseconds: Annotated[int, Field(ge=0)] | None = None
    item_count: Annotated[int, Field(ge=0)]
    saturated: bool = False
    raw_response: bytes
    raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def raw_page_is_coherent(self) -> GrafanaRawPageV1:
        if hashlib.sha256(self.raw_response).hexdigest() != self.raw_digest:
            raise ValueError("Grafana raw-page digest does not match response bytes")
        has_from = self.window_from_milliseconds is not None
        has_to = self.window_to_milliseconds is not None
        if has_from != has_to:
            raise ValueError("Grafana raw-page time window must be complete")
        if self.kind is GrafanaRawPageKindV1.ANNOTATIONS:
            if not has_from or self.window_from_milliseconds >= self.window_to_milliseconds:  # type: ignore[operator]
                raise ValueError("Grafana annotation page requires an increasing time window")
            if self.next_cursor is not None:
                raise ValueError("Grafana annotation pages do not use provider cursors")
        elif has_from or self.saturated:
            raise ValueError("Grafana configuration page cannot carry annotation window state")
        return self


class GrafanaVerifiedWebhookV1(Contract):
    schema_version: Literal["grafana-verified-webhook-v1"] = "grafana-verified-webhook-v1"
    installation_generation: PositiveInteger
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    ingress_request_id: Annotated[str, Field(min_length=1, max_length=128, pattern=r"\S")]
    signature_timestamp: PositiveInteger
    received_at_seconds: PositiveInteger
    signed_payload_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    delivery_identity_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    raw_body: bytes
    raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def body_digest_matches(self) -> GrafanaVerifiedWebhookV1:
        if hashlib.sha256(self.raw_body).hexdigest() != self.raw_digest:
            raise ValueError("Grafana verified webhook body digest does not match bytes")
        return self


class GrafanaAlertLifecycleV1(StrEnum):
    FIRING = "firing"
    RESOLVED = "resolved"


class GrafanaAlertRevisionDispositionV1(StrEnum):
    ADVANCE = "advance"
    CONFLICT = "conflict"
    DUPLICATE = "duplicate"
    STALE = "stale"


class GrafanaAnnotationRevisionDispositionV1(StrEnum):
    ADVANCE = "advance"
    CONFLICT = "conflict"
    DUPLICATE = "duplicate"
    STALE = "stale"


class GrafanaAlertOccurrenceV1(Contract):
    schema_version: Literal["grafana-alert-occurrence-v1"] = "grafana-alert-occurrence-v1"
    organization_id: PositiveInteger
    rule_uid: ProviderUid
    fingerprint: NonBlank
    starts_at: NonBlank
    occurrence_id: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    lifecycle: GrafanaAlertLifecycleV1
    ends_at: NonBlank
    labels: dict[str, str]
    annotations: dict[str, str]
    generator_url: NonBlank
    dashboard_url: str
    panel_url: str
    dashboard_uid: ProviderUid | None
    panel_id: Annotated[int, Field(ge=0)] | None
    delivery_revision: PositiveInteger
    content_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    semantic_revision_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GrafanaAnnotationRevisionV1(Contract):
    schema_version: Literal["grafana-annotation-revision-v1"] = "grafana-annotation-revision-v1"
    organization_id: PositiveInteger
    annotation_id: NonBlank
    occurrence_id: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    time_milliseconds: Annotated[int, Field(ge=0)]
    time_end_milliseconds: Annotated[int, Field(ge=0)]
    text: NonBlank
    tags: tuple[str, ...]
    dashboard_uid: ProviderUid | None
    panel_id: Annotated[int, Field(ge=0)] | None
    user_id: Annotated[int, Field(ge=0)] | None
    user_name: str | None
    alert_id: Annotated[int, Field(ge=0)] | None
    alert_name: str | None
    new_state: str | None
    previous_state: str | None
    poll_revision: PositiveInteger
    content_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def interval_is_increasing(self) -> GrafanaAnnotationRevisionV1:
        if self.time_end_milliseconds < self.time_milliseconds:
            raise ValueError("Grafana annotation interval ends before it starts")
        return self


class GrafanaOperationalResourceKindV1(StrEnum):
    ALERT_RULE = "alert_rule"
    DASHBOARD = "dashboard"
    FOLDER = "folder"


class GrafanaOperationalResourceRevisionV1(Contract):
    schema_version: Literal["grafana-operational-resource-revision-v1"] = (
        "grafana-operational-resource-revision-v1"
    )
    organization_id: PositiveInteger
    kind: GrafanaOperationalResourceKindV1
    uid: ProviderUid
    title: NonBlank
    folder_uid: ProviderUid | None
    rule_group: str | None
    labels: dict[str, str]
    annotations: dict[str, str]
    provider_detail_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    poll_revision: PositiveInteger
    content_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
