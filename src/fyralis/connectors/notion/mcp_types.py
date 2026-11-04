from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AwareDatetime, Field, JsonValue, SecretStr, field_validator, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    mcp_capture_id_v1,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

from .types import canonical_notion_object_id

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class NotionMcpAuthProfile(StrEnum):
    OAUTH_FULL_DISCOVERY = "oauth_full_discovery"
    WORKSPACE_TOKEN_GOVERNED = "workspace_token_governed"


class NotionMcpCategory(StrEnum):
    IDENTITY = "identity"
    PAGES = "pages"
    PAGE_METADATA = "page_metadata"
    DATABASES = "databases"
    DATABASE_ROWS = "database_rows"
    DIRECTORY = "directory"
    COLLABORATION = "collaboration"
    BACKLINKS = "backlinks"
    VERSION_HISTORY = "version_history"
    MEETING_NOTES = "meeting_notes"
    FILES = "files"
    SIDEBAR = "sidebar"
    SEARCH = "search"
    CONNECTED_SOURCES = "connected_sources"
    SKILLS_AND_AGENTS = "skills_and_agents"


class NotionMcpCoverageDisposition(StrEnum):
    COMPLETE = "complete"
    BOUNDED_COMPLETE = "bounded_complete"
    INCOMPLETE = "incomplete"
    UNAVAILABLE = "unavailable"
    PLAN_REQUIRED = "plan_required"
    PERMISSION_RESTRICTED = "permission_restricted"
    FAILED = "failed"
    NOT_REQUESTED = "not_requested"


class NotionMcpDiscoveryPolicyV1(Contract):
    ingest_private_sidebar: bool = True
    ingest_shared_sidebar: bool = True
    ingest_favorites: bool = True
    ingest_recent: bool = True
    ingest_comments: bool = True
    ingest_files: bool = True
    ingest_version_history: bool = True
    ingest_meeting_notes: bool = True
    ingest_connected_sources: bool = False
    ingest_skills_and_agents: bool = True


class NotionMcpInstallationAuthorityV1(Contract):
    schema_version: Literal["notion-mcp-installation-authority-v1"] = (
        "notion-mcp-installation-authority-v1"
    )
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    auth_profile: NotionMcpAuthProfile
    expected_workspace_id: NonBlank
    expected_workspace_name: NonBlank | None = None
    expected_principal_id: NonBlank | None = None
    expected_principal_email: Annotated[
        str | None, Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    ] = None
    discovery_policy: NotionMcpDiscoveryPolicyV1 = NotionMcpDiscoveryPolicyV1()
    approved_connected_source_types: tuple[NonBlank, ...] = ()
    approved_seed_urls: tuple[NonBlank, ...] = ()
    maximum_resources: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    maximum_calls: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    maximum_file_bytes: Annotated[int, Field(ge=1, le=1_073_741_824)] = 52_428_800
    mcp: McpInstallationAuthorityV1

    @field_validator(
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "expected_workspace_id",
        "expected_workspace_name",
        "expected_principal_id",
    )
    @classmethod
    def normalize_identity(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = unicodedata.normalize("NFC", value).strip()
        if not normalized:
            raise ValueError("Notion MCP authority identity cannot be blank")
        return normalized

    @field_validator("expected_principal_email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        return None if value is None else value.strip().casefold()

    @field_validator("approved_connected_source_types")
    @classmethod
    def connected_sources_are_canonical(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        canonical = tuple(sorted(item.strip().casefold() for item in values))
        if len(canonical) != len(set(canonical)):
            raise ValueError("Notion connected-source types must be unique")
        return canonical

    @field_validator("approved_seed_urls")
    @classmethod
    def seeds_are_safe_and_canonical(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized: list[str] = []
        for value in values:
            parsed = urlsplit(value)
            if (
                parsed.scheme != "https"
                or parsed.hostname
                not in {"app.notion.com", "notion.so", "www.notion.so", "notion.site"}
                or parsed.username is not None
                or parsed.password is not None
                or parsed.fragment
            ):
                raise ValueError("Notion MCP seed must be an unambiguous HTTPS Notion URL")
            normalized.append(value)
        canonical = tuple(sorted(normalized))
        if len(canonical) != len(set(canonical)):
            raise ValueError("Notion MCP seeds must be unique")
        return canonical

    @model_validator(mode="after")
    def generic_authority_matches_notion_policy(self) -> NotionMcpInstallationAuthorityV1:
        generic = self.mcp
        if (
            generic.tenant_id != self.tenant_id
            or generic.source_instance_id != self.source_instance_id
            or generic.connector_installation_id != self.connector_installation_id
            or generic.installation_generation != self.installation_generation
            or generic.enabled != self.enabled
        ):
            raise ValueError("Notion MCP authority does not match generic MCP authority")
        if generic.source_type != "notion":
            raise ValueError("Notion MCP authority requires the Notion source type")
        if generic.server_url != "https://mcp.notion.com/mcp":
            raise ValueError("Notion MCP authority requires the official hosted endpoint")
        if self.auth_profile is NotionMcpAuthProfile.OAUTH_FULL_DISCOVERY:
            if self.expected_principal_id is None or self.expected_principal_email is None:
                raise ValueError("Notion OAuth authority requires the expected company principal")
        elif not self.approved_seed_urls:
            raise ValueError("Notion workspace-token ingestion requires approved seed URLs")
        if (
            self.discovery_policy.ingest_connected_sources
            and not self.approved_connected_source_types
        ):
            raise ValueError("Notion connected-source ingestion requires approved source types")
        return self


class NotionMcpIdentityV1(Contract):
    workspace_id: NonBlank
    workspace_name: str
    user_type: Literal["person", "bot"]
    user_id: NonBlank
    user_name: str
    user_email: str | None = None

    @field_validator("user_email")
    @classmethod
    def email_is_canonical(cls, value: str | None) -> str | None:
        return None if value is None else value.strip().casefold()


class NotionMcpCoverageV1(Contract):
    category: NotionMcpCategory
    disposition: NotionMcpCoverageDisposition
    tool_names: tuple[NonBlank, ...] = ()
    item_count: Annotated[int, Field(ge=0)] = 0
    documented_bound: Annotated[int | None, Field(ge=1)] = None
    reason: NonBlank | None = None

    @field_validator("tool_names")
    @classmethod
    def tools_are_canonical(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        canonical = tuple(sorted(values))
        if len(canonical) != len(set(canonical)):
            raise ValueError("Notion MCP coverage tools must be unique")
        return canonical

    @model_validator(mode="after")
    def limitation_has_reason(self) -> NotionMcpCoverageV1:
        if self.disposition not in {
            NotionMcpCoverageDisposition.COMPLETE,
            NotionMcpCoverageDisposition.BOUNDED_COMPLETE,
            NotionMcpCoverageDisposition.NOT_REQUESTED,
        } and self.reason is None:
            raise ValueError("limited Notion MCP coverage requires a reason")
        if (
            self.disposition is NotionMcpCoverageDisposition.BOUNDED_COMPLETE
            and self.documented_bound is None
        ):
            raise ValueError("bounded Notion MCP coverage requires its documented bound")
        return self


class NotionMcpResourceKind(StrEnum):
    PAGE = "page"
    FOLDER = "folder"
    DATABASE = "database"
    DATA_SOURCE = "data_source"
    VIEW = "view"
    BLOCK = "block"


class NotionMcpResourceReferenceV1(Contract):
    kind: NotionMcpResourceKind
    resource_id: NonBlank
    url: NonBlank | None = None
    parent_id: NonBlank | None = None

    @field_validator("resource_id", "parent_id")
    @classmethod
    def normalize_notion_id(cls, value: str | None) -> str | None:
        return None if value is None else canonical_notion_object_id(value)


class NotionMcpPageSnapshotV1(Contract):
    schema_version: Literal["notion-mcp-page-snapshot-v1"] = "notion-mcp-page-snapshot-v1"
    resource: NotionMcpResourceReferenceV1
    title: str
    url: str | None = None
    path: str | None = None
    last_edited_at: str | None = None
    icon: JsonValue | None = None
    cover: JsonValue | None = None
    content: str
    content_digest: Sha256Hex
    disclosed_references: tuple[NotionMcpResourceReferenceV1, ...]
    truncated: bool = False
    unknown_block_count: Annotated[int, Field(ge=0)] = 0
    unknown_block_ids: tuple[NonBlank, ...] = ()

    @field_validator("unknown_block_ids")
    @classmethod
    def unknown_blocks_are_unique(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("Notion MCP snapshot contains duplicate unknown blocks")
        return tuple(sorted(values))

    @model_validator(mode="after")
    def content_and_truncation_are_consistent(self) -> NotionMcpPageSnapshotV1:
        if hashlib.sha256(self.content.encode()).hexdigest() != self.content_digest:
            raise ValueError("Notion MCP snapshot content digest does not match content")
        if self.unknown_block_count < len(self.unknown_block_ids):
            raise ValueError("Notion MCP snapshot disclosed more unknown blocks than its count")
        if not self.truncated and (self.unknown_block_count or self.unknown_block_ids):
            raise ValueError("complete Notion MCP snapshot cannot contain unknown blocks")
        return self


class NotionMcpObservationV1(Contract):
    schema_version: Literal["notion-mcp-observation-v1"] = "notion-mcp-observation-v1"
    category: NotionMcpCategory
    tool_name: NonBlank
    stable_id: NonBlank
    parent_id: NonBlank | None = None
    connected_source_type: NonBlank | None = None
    payload: dict[str, JsonValue]
    semantic_digest: Sha256Hex

    @model_validator(mode="after")
    def digest_matches_semantic_payload(self) -> NotionMcpObservationV1:
        if _observation_digest(self.category, self.payload) != self.semantic_digest:
            raise ValueError("Notion MCP observation digest does not match its semantic payload")
        if (
            self.category is NotionMcpCategory.CONNECTED_SOURCES
            and self.connected_source_type is None
        ):
            raise ValueError("connected-source observations require their source type")
        return self


class NotionMcpCycleManifestV1(Contract):
    schema_version: Literal["notion-mcp-cycle-manifest-v1"] = "notion-mcp-cycle-manifest-v1"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    auth_profile: NotionMcpAuthProfile
    workspace_id: NonBlank
    principal_id: NonBlank
    observed_at: AwareDatetime
    tool_catalog_digest: Sha256Hex
    exchange_digests: tuple[Sha256Hex, ...]
    resources: tuple[NotionMcpResourceReferenceV1, ...]
    coverage: tuple[NotionMcpCoverageV1, ...]

    @field_validator("resources")
    @classmethod
    def resources_are_unique_and_sorted(
        cls, values: tuple[NotionMcpResourceReferenceV1, ...]
    ) -> tuple[NotionMcpResourceReferenceV1, ...]:
        keys = [(item.kind.value, item.resource_id) for item in values]
        if len(keys) != len(set(keys)):
            raise ValueError("Notion MCP cycle contains duplicate resources")
        return tuple(sorted(values, key=lambda item: (item.kind.value, item.resource_id)))

    @field_validator("coverage")
    @classmethod
    def coverage_is_total_and_sorted(
        cls, values: tuple[NotionMcpCoverageV1, ...]
    ) -> tuple[NotionMcpCoverageV1, ...]:
        categories = [item.category for item in values]
        if set(categories) != set(NotionMcpCategory) or len(categories) != len(NotionMcpCategory):
            raise ValueError("Notion MCP cycle must account for every requested category")
        return tuple(sorted(values, key=lambda item: item.category.value))

    @property
    def digest(self) -> str:
        raw = json.dumps(
            self.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        return hashlib.sha256(raw).hexdigest()


class NotionMcpRunResultV1(Contract):
    catalog: McpToolCatalogV1
    manifest: NotionMcpCycleManifestV1
    snapshots: tuple[NotionMcpPageSnapshotV1, ...]
    observations: tuple[NotionMcpObservationV1, ...] = ()
    exchanges: tuple[McpCapturedExchangeV1, ...]

    @field_validator("snapshots")
    @classmethod
    def snapshots_are_unique_and_sorted(
        cls, values: tuple[NotionMcpPageSnapshotV1, ...]
    ) -> tuple[NotionMcpPageSnapshotV1, ...]:
        keys = [(item.resource.kind.value, item.resource.resource_id) for item in values]
        if len(keys) != len(set(keys)):
            raise ValueError("Notion MCP run contains duplicate snapshots")
        return tuple(
            sorted(values, key=lambda item: (item.resource.kind.value, item.resource.resource_id))
        )

    @field_validator("observations")
    @classmethod
    def observations_are_canonical(
        cls, values: tuple[NotionMcpObservationV1, ...]
    ) -> tuple[NotionMcpObservationV1, ...]:
        keys = [
            (item.category.value, item.tool_name, item.parent_id or "", item.stable_id)
            for item in values
        ]
        if len(keys) != len(set(keys)):
            raise ValueError("Notion MCP run contains duplicate observations")
        return tuple(
            sorted(
                values,
                key=lambda item: (
                    item.category.value,
                    item.tool_name,
                    item.parent_id or "",
                    item.stable_id,
                ),
            )
        )


class NotionMcpOAuthTokensV1(Contract):
    access_token: SecretStr
    refresh_token: SecretStr
    token_type: Literal["Bearer", "bearer"]
    expires_at: datetime
    client_id: NonBlank
    workspace_id: NonBlank
    user_id: NonBlank

    @field_validator("expires_at")
    @classmethod
    def expiry_is_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Notion OAuth token expiry must be timezone-aware")
        return value


def notion_observation_digest_v1(
    category: NotionMcpCategory, payload: dict[str, JsonValue]
) -> str:
    return _observation_digest(category, payload)


def notion_mcp_capture_id_v1(
    authority: McpInstallationAuthorityV1,
    *,
    resource_kind: str,
    resource_id: str,
    tool_name: str,
    arguments: dict[str, JsonValue],
    observed_at: datetime,
    call_ordinal: int,
) -> str:
    """Bind repeated reads in one fixed-point cycle to distinct deterministic custody IDs."""
    if call_ordinal < 0:
        raise ValueError("Notion MCP call ordinal cannot be negative")
    logical_id = mcp_capture_id_v1(
        authority,
        resource_kind=resource_kind,
        resource_id=resource_id,
        tool_name=tool_name,
        arguments=arguments,
        observed_at=observed_at,
    )
    return hashlib.sha256(f"{logical_id}:{call_ordinal}".encode()).hexdigest()[:32]


def _observation_digest(
    category: NotionMcpCategory, payload: dict[str, JsonValue]
) -> str:
    semantic: JsonValue = payload
    if category is NotionMcpCategory.FILES:
        semantic = _without_temporary_urls(payload)
    raw = json.dumps(
        semantic,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(raw).hexdigest()


def _without_temporary_urls(value: JsonValue) -> JsonValue:
    if isinstance(value, dict):
        return {
            key: _without_temporary_urls(item)
            for key, item in value.items()
            if key.casefold() not in {"url", "download_url", "signed_url", "expiry_time"}
        }
    if isinstance(value, list):
        return [_without_temporary_urls(item) for item in value]
    return value
