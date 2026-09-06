import unicodedata
import uuid
from typing import Annotated

from pydantic import Field, field_validator

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    validate_trial_base_url,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
NotionObjectId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")]
PositiveInteger = Annotated[int, Field(ge=1)]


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
    credential_reference: EnvironmentSecretReferenceV1
    allowed_page_ids: Annotated[frozenset[NotionObjectId], Field(min_length=1, max_length=100_000)]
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


class NotionDiscoveryResultV1(Contract):
    workspace_identity: NonBlank
    workspace_name: NonBlank | None
    pages: tuple[NotionDiscoveredPageV1, ...]
