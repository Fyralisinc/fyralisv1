import unicodedata
import uuid
from typing import Annotated

from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    validate_trial_base_url,
)
from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
NotionObjectId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")]
PositiveInteger = Annotated[int, Field(ge=1)]


def canonical_notion_object_id(value: str) -> str:
    compact = value.replace("-", "")
    if len(compact) == 32:
        try:
            return str(uuid.UUID(hex=compact))
        except ValueError:
            pass
    return value


class NotionRuntimeCredentialV1(Contract):
    secret: SecretStr


class NotionTrustedPageV1(Contract):
    page_id: NotionObjectId
    display_name: NonBlank
    access: AccessLabel

    @field_validator("page_id")
    @classmethod
    def normalize_page_id(cls, value: str) -> str:
        return canonical_notion_object_id(value)


class NotionTrustedDataSourceV1(Contract):
    data_source_id: NotionObjectId
    display_name: NonBlank
    access: AccessLabel

    @field_validator("data_source_id")
    @classmethod
    def normalize_data_source_id(cls, value: str) -> str:
        return canonical_notion_object_id(value)


class NotionDataSourceAuthorityV1(Contract):
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    workspace_id: NonBlank
    selected_data_sources: Annotated[
        tuple[NotionTrustedDataSourceV1, ...], Field(min_length=1, max_length=100_000)
    ]

    @field_validator(
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "workspace_id",
    )
    @classmethod
    def normalize_authority_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Notion data-source authority identity cannot be blank")
        return normalized

    @field_validator("selected_data_sources")
    @classmethod
    def data_sources_are_unique_and_sorted(
        cls, values: tuple[NotionTrustedDataSourceV1, ...]
    ) -> tuple[NotionTrustedDataSourceV1, ...]:
        identifiers = [value.data_source_id for value in values]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("selected Notion data sources must be unique")
        return tuple(sorted(values, key=lambda value: value.data_source_id))

    @model_validator(mode="after")
    def data_source_access_matches_tenant(self) -> "NotionDataSourceAuthorityV1":
        if any(item.access.tenant_id != self.tenant_id for item in self.selected_data_sources):
            raise ValueError("Notion data-source access must match the installation tenant")
        return self


class NotionInstallationAuthorityV1(Contract):
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    workspace_id: NonBlank
    selected_pages: Annotated[
        tuple[NotionTrustedPageV1, ...], Field(min_length=1, max_length=100_000)
    ]

    @field_validator(
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "workspace_id",
    )
    @classmethod
    def normalize_authority_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Notion authority identity cannot be blank")
        return normalized

    @field_validator("selected_pages")
    @classmethod
    def pages_are_unique_and_sorted(
        cls, values: tuple[NotionTrustedPageV1, ...]
    ) -> tuple[NotionTrustedPageV1, ...]:
        identifiers = [value.page_id for value in values]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("selected Notion pages must be unique")
        return tuple(sorted(values, key=lambda value: value.page_id))

    @model_validator(mode="after")
    def page_access_matches_tenant(self) -> "NotionInstallationAuthorityV1":
        if any(page.access.tenant_id != self.tenant_id for page in self.selected_pages):
            raise ValueError("Notion page access must match the installation tenant")
        return self


class NotionTrialLimitsV1(Contract):
    acquisition_workers: Annotated[int, Field(ge=1, le=16)] = 1
    page_size: Annotated[int, Field(ge=1, le=100)] = 100
    max_depth: Annotated[int, Field(ge=1, le=100)] = 32
    max_pages: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_block_pages: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    max_blocks: Annotated[int, Field(ge=1, le=10_000_000)] = 2_000_000
    max_requests: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    max_characters_per_page: Annotated[int, Field(ge=1, le=100_000_000)] = 10_000_000


class NotionInstallationConfigV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    enabled: bool = False
    base_url: NonBlank
    expected_workspace_identity: NonBlank
    authorized_bot_id: NonBlank | None = None
    credential_reference: EnvironmentSecretReferenceV1
    allowed_page_ids: Annotated[frozenset[NotionObjectId], Field(min_length=1, max_length=100_000)]
    selected_pages: Annotated[tuple[NotionTrustedPageV1, ...], Field(max_length=100_000)] = ()
    notion_version: Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
    http_limits: SourceHttpLimitsV1
    limits: NotionTrialLimitsV1

    @field_validator(
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "expected_workspace_identity",
    )
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Notion identity cannot be blank")
        return normalized

    @field_validator("allowed_page_ids")
    @classmethod
    def normalize_page_ids(cls, values: frozenset[str]) -> frozenset[str]:
        normalized: set[str] = set()
        for value in values:
            compact = value.replace("-", "")
            if len(compact) == 32:
                try:
                    value = str(uuid.UUID(hex=compact))
                except ValueError:
                    normalized.add(value)
                    continue
            normalized.add(value)
        return frozenset(normalized)

    @field_validator("base_url")
    @classmethod
    def base_url_is_safe(cls, value: str) -> str:
        return validate_trial_base_url(value)

    @model_validator(mode="after")
    def selected_authority_matches_scope(self) -> "NotionInstallationConfigV1":
        if not self.selected_pages:
            return self
        if frozenset(item.page_id for item in self.selected_pages) != self.allowed_page_ids:
            raise ValueError("Notion selected page authority differs from reviewed scope")
        if any(item.access.tenant_id != self.tenant_id for item in self.selected_pages):
            raise ValueError("Notion selected page access differs from tenant")
        return self


class NotionCaptureSummaryV1(Contract):
    workspace_identity: NonBlank
    pages: Annotated[int, Field(ge=0)]
    block_pages: Annotated[int, Field(ge=0)]
    blocks_seen: Annotated[int, Field(ge=0)]


class NotionNormalizationSummaryV1(Contract):
    staged: Annotated[int, Field(ge=0)]
    duplicates: Annotated[int, Field(ge=0)]
    skip_reasons: tuple[str, ...]
    truncation_reasons: tuple[str, ...]


class NotionDiscoveryConfigV1(Contract):
    expected_workspace_id: NonBlank | None = None
    authorized_bot_id: NonBlank | None = None
    base_url: NonBlank
    notion_version: Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
    http_limits: SourceHttpLimitsV1
    max_search_pages: Annotated[int, Field(ge=1, le=10_000)] = 100
    page_size: Annotated[int, Field(ge=1, le=100)] = 100

    @field_validator("base_url")
    @classmethod
    def base_url_is_safe(cls, value: str) -> str:
        return validate_trial_base_url(value)


class NotionDiscoveredPageV1(Contract):
    page_id: NotionObjectId
    display_name: NonBlank
    url: NonBlank
    parent_data_source_id: NotionObjectId | None = None
    database_id: NotionObjectId | None = None


class NotionDiscoveredDataSourceV1(Contract):
    data_source_id: NotionObjectId
    database_id: NotionObjectId
    database_display_name: NonBlank
    display_name: NonBlank
    url: NonBlank | None = None


class NotionDiscoveryResultV1(Contract):
    authorized_bot_id: NonBlank | None = None
    workspace_identity: NonBlank
    workspace_name: NonBlank | None
    pages: tuple[NotionDiscoveredPageV1, ...]
    data_sources: tuple[NotionDiscoveredDataSourceV1, ...] = ()
