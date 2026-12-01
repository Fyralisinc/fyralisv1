"""Explicit managed Notion resource grants; legacy V1 payloads/digests stay unchanged."""

from __future__ import annotations

import unicodedata
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    validate_trial_base_url,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

from .types import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    NotionTrialLimitsV1,
    NotionTrustedDataSourceV1,
    NotionTrustedPageV1,
)

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]


class ManagedNotionAuthorityV2(Contract):
    schema_version: Literal["notion-managed-authority-v2"] = "notion-managed-authority-v2"
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: int = Field(ge=1)
    workspace_id: NonBlank
    maximum_rows_per_data_source: int = Field(ge=1)
    selected_pages: Annotated[tuple[NotionTrustedPageV1, ...], Field(max_length=100_000)] = ()
    selected_data_sources: Annotated[
        tuple[NotionTrustedDataSourceV1, ...], Field(max_length=100_000)
    ] = ()

    @field_validator("tenant_id", "source_instance_id", "connector_installation_id", "workspace_id")
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        value = unicodedata.normalize("NFC", value)
        if not value.strip():
            raise ValueError("Notion managed authority identity cannot be blank")
        return value

    @field_validator("selected_pages")
    @classmethod
    def pages_are_unique(
        cls, values: tuple[NotionTrustedPageV1, ...]
    ) -> tuple[NotionTrustedPageV1, ...]:
        if len({item.page_id for item in values}) != len(values):
            raise ValueError("selected Notion pages must be unique")
        return tuple(sorted(values, key=lambda item: item.page_id))

    @field_validator("selected_data_sources")
    @classmethod
    def data_sources_are_unique(
        cls, values: tuple[NotionTrustedDataSourceV1, ...]
    ) -> tuple[NotionTrustedDataSourceV1, ...]:
        if len({item.data_source_id for item in values}) != len(values):
            raise ValueError("selected Notion data sources must be unique")
        return tuple(sorted(values, key=lambda item: item.data_source_id))

    @model_validator(mode="after")
    def resources_are_reviewed(self) -> ManagedNotionAuthorityV2:
        if not 1 <= len(self.selected_pages) + len(self.selected_data_sources) <= 100_000:
            raise ValueError(
                "Notion managed authority requires a bounded nonempty resource selection"
            )
        if any(item.access.tenant_id != self.tenant_id for item in self.selected_pages) or any(
            item.access.tenant_id != self.tenant_id for item in self.selected_data_sources
        ):
            raise ValueError("Notion resource access must match the installation tenant")
        return self


class ManagedNotionInstallationConfigV2(Contract):
    schema_version: Literal["notion-managed-installation-v2"] = "notion-managed-installation-v2"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: int = Field(ge=1)
    enabled: bool = False
    base_url: NonBlank
    expected_workspace_identity: NonBlank
    authorized_bot_id: NonBlank
    credential_reference: EnvironmentSecretReferenceV1
    selected_pages: Annotated[tuple[NotionTrustedPageV1, ...], Field(max_length=100_000)] = ()
    selected_data_sources: Annotated[
        tuple[NotionTrustedDataSourceV1, ...], Field(max_length=100_000)
    ] = ()
    notion_version: Literal["2025-09-03"] = "2025-09-03"
    http_limits: SourceHttpLimitsV1
    limits: NotionTrialLimitsV1

    @field_validator("base_url")
    @classmethod
    def base_url_is_safe(cls, value: str) -> str:
        return validate_trial_base_url(value)

    @field_validator("selected_pages")
    @classmethod
    def normalize_pages(
        cls, values: tuple[NotionTrustedPageV1, ...]
    ) -> tuple[NotionTrustedPageV1, ...]:
        return ManagedNotionAuthorityV2.pages_are_unique(values)

    @field_validator("selected_data_sources")
    @classmethod
    def normalize_sources(
        cls, values: tuple[NotionTrustedDataSourceV1, ...]
    ) -> tuple[NotionTrustedDataSourceV1, ...]:
        return ManagedNotionAuthorityV2.data_sources_are_unique(values)

    @model_validator(mode="after")
    def validate_resources(self) -> ManagedNotionInstallationConfigV2:
        managed_notion_authority_v2(self)
        return self

    @property
    def allowed_page_ids(self) -> frozenset[str]:
        return frozenset(item.page_id for item in self.selected_pages)

    @property
    def allowed_data_source_ids(self) -> frozenset[str]:
        return frozenset(item.data_source_id for item in self.selected_data_sources)

    @property
    def scope_ids(self) -> tuple[str, ...]:
        return managed_notion_scope_ids_v2(managed_notion_authority_v2(self))


def managed_notion_authority_v2(
    configuration: ManagedNotionInstallationConfigV2,
) -> ManagedNotionAuthorityV2:
    return ManagedNotionAuthorityV2(
        enabled=configuration.enabled,
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        workspace_id=configuration.expected_workspace_identity,
        maximum_rows_per_data_source=configuration.limits.max_pages
        * configuration.limits.page_size,
        selected_pages=configuration.selected_pages,
        selected_data_sources=configuration.selected_data_sources,
    )


def managed_notion_scope_ids_v2(authority: ManagedNotionAuthorityV2) -> tuple[str, ...]:
    return tuple(
        sorted(
            [f"page:{item.page_id}" for item in authority.selected_pages]
            + [f"data_source:{item.data_source_id}" for item in authority.selected_data_sources]
        )
    )


def managed_notion_page_view_v2(
    authority: ManagedNotionAuthorityV2,
) -> NotionInstallationAuthorityV1 | None:
    if not authority.selected_pages:
        return None
    return NotionInstallationAuthorityV1(
        enabled=authority.enabled,
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        workspace_id=authority.workspace_id,
        selected_pages=authority.selected_pages,
    )


def managed_notion_data_source_view_v2(
    authority: ManagedNotionAuthorityV2,
) -> NotionDataSourceAuthorityV1 | None:
    if not authority.selected_data_sources:
        return None
    return NotionDataSourceAuthorityV1(
        enabled=authority.enabled,
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        workspace_id=authority.workspace_id,
        selected_data_sources=authority.selected_data_sources,
    )
