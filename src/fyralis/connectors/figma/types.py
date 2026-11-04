from __future__ import annotations

import hashlib
import unicodedata
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, field_validator, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
FileKey = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{6,128}$")]
NodeId = Annotated[str, Field(pattern=r"^[0-9]{1,20}:[0-9]{1,20}$")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

FIGMA_MCP_ENDPOINT = "https://mcp.figma.com/mcp"
FIGMA_READ_TOOLS = (
    "get_code_connect_map",
    "get_design_context",
    "get_figjam",
    "get_metadata",
    "get_motion_context",
    "get_variable_defs",
)
FIGMA_COVERAGE_GAPS = (
    "version_history:not exposed by the selected MCP read profile",
    "binary_assets:durable bytes are not exposed; temporary asset URLs are not custody",
    "workspace_inventory:no authenticated-user or workspace file inventory is exposed",
    "get_libraries:installation-level schema not provider-free qualified",
    "list_file_shaders:resource-source traversal not provider-free qualified",
)
FigmaReadTool = Literal[
    "get_code_connect_map",
    "get_design_context",
    "get_figjam",
    "get_metadata",
    "get_motion_context",
    "get_variable_defs",
]


def figma_read_tools_v1(known_files: tuple[FigmaKnownFileV1, ...]) -> tuple[str, ...]:
    surfaces = {item.surface for item in known_files}
    tools: set[str] = set()
    if "design" in surfaces:
        tools.update(
            {
                "get_code_connect_map",
                "get_design_context",
                "get_metadata",
                "get_motion_context",
                "get_variable_defs",
            }
        )
    if "figjam" in surfaces:
        tools.add("get_figjam")
    return tuple(sorted(tools))


class FigmaMcpError(ValueError):
    """Credential-free rejection at the Figma semantic boundary."""


class FigmaKnownFileV1(Contract):
    file_key: FileKey
    surface: Literal["design", "figjam"]
    required_compartments: Annotated[frozenset[NonBlank], Field(min_length=1)]
    excluded_node_ids: tuple[NodeId, ...] = ()

    @field_validator("required_compartments")
    @classmethod
    def compartments_are_normalized(cls, values: frozenset[str]) -> frozenset[str]:
        normalized = frozenset(unicodedata.normalize("NFC", value).strip() for value in values)
        if "" in normalized:
            raise ValueError("Figma compartments cannot be blank")
        return normalized

    @field_validator("excluded_node_ids")
    @classmethod
    def exclusions_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("Figma node exclusions must be unique")
        return tuple(sorted(values))


class FigmaMcpInstallationAuthorityV1(Contract):
    schema_version: Literal["figma-mcp-installation-authority-v1"] = (
        "figma-mcp-installation-authority-v1"
    )
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    known_files: Annotated[tuple[FigmaKnownFileV1, ...], Field(min_length=1, max_length=500)]
    client_languages: Annotated[tuple[NonBlank, ...], Field(min_length=1, max_length=16)]
    client_frameworks: Annotated[tuple[NonBlank, ...], Field(min_length=1, max_length=16)]
    maximum_calls: Annotated[int, Field(ge=1, le=2_000)] = 1_500
    maximum_total_result_bytes: Annotated[int, Field(ge=1_024, le=4_294_967_296)] = 134_217_728
    maximum_items: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    maximum_subtrees_per_page: Annotated[int, Field(ge=1, le=2_000)] = 200
    maximum_traversal_depth: Annotated[int, Field(ge=1, le=32)] = 16
    mcp: McpInstallationAuthorityV1

    @field_validator("known_files")
    @classmethod
    def files_are_unique_and_sorted(
        cls, values: tuple[FigmaKnownFileV1, ...]
    ) -> tuple[FigmaKnownFileV1, ...]:
        keys = [value.file_key for value in values]
        if len(keys) != len(set(keys)):
            raise ValueError("Figma known file roots must be unique")
        return tuple(sorted(values, key=lambda value: value.file_key))

    @field_validator("client_languages", "client_frameworks")
    @classmethod
    def client_hints_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(sorted(unicodedata.normalize("NFC", item).strip() for item in values))
        if "" in normalized or len(normalized) != len(set(normalized)):
            raise ValueError("Figma client hints must be nonblank and unique")
        return normalized

    @model_validator(mode="after")
    def authority_is_exactly_bound(self) -> FigmaMcpInstallationAuthorityV1:
        mcp = self.mcp
        if (
            mcp.tenant_id != self.tenant_id
            or mcp.source_instance_id != self.source_instance_id
            or mcp.connector_installation_id != self.connector_installation_id
            or mcp.installation_generation != self.installation_generation
            or mcp.source_type != "figma"
            or mcp.server_url != FIGMA_MCP_ENDPOINT
        ):
            raise ValueError("Figma MCP authority does not match its source authority")
        if mcp.enabled != self.enabled:
            raise ValueError("Figma and shared MCP enabled state must agree")
        if mcp.allowed_tool_names != figma_read_tools_v1(self.known_files):
            raise ValueError("Figma MCP authority must admit only the selected read tools")
        if mcp.expected_tool_profile_digest is None:
            raise ValueError("Figma MCP authority requires a pinned selected-tool profile")
        minimum_calls = len(self.known_files)
        if minimum_calls > self.maximum_calls:
            raise ValueError("Figma known file roots exceed the approved call ceiling")
        return self

    def known_file(self, file_key: str) -> FigmaKnownFileV1:
        matches = [item for item in self.known_files if item.file_key == file_key]
        if len(matches) != 1:
            raise FigmaMcpError("Figma file is outside known-file authority")
        return matches[0]


class FigmaMcpSnapshotV1(Contract):
    schema_version: Literal["figma-mcp-snapshot-v1"] = "figma-mcp-snapshot-v1"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    file_key: FileKey
    node_id: NodeId | None
    surface: Literal["design", "figjam"]
    scope: Literal["file_root", "page", "subtree", "file_context"]
    tool_name: FigmaReadTool
    source_item_key: NonBlank
    content: str
    content_digest: Sha256Hex
    exchange_digest: Sha256Hex
    raw_object_key: Annotated[str, Field(pattern=r"^raw/v3/[a-f0-9]{64}$")]
    observed_at: AwareDatetime
    required_compartments: frozenset[NonBlank]
    pagination_disposition: Literal["not_supported_by_selected_tool"] = (
        "not_supported_by_selected_tool"
    )
    lifecycle_disposition: Literal["absence_is_not_deletion"] = "absence_is_not_deletion"


class FigmaKnownFileCoverageV1(Contract):
    file_key: FileKey
    surface: Literal["design", "figjam"]
    discovered_page_ids: tuple[NodeId, ...] = ()
    captured_source_item_keys: tuple[NonBlank, ...]
    explicitly_excluded_node_ids: tuple[NodeId, ...] = ()
    inaccessible_targets: tuple[NonBlank, ...] = ()
    bounded_failures: tuple[NonBlank, ...] = ()
    coverage_gaps: tuple[NonBlank, ...] = FIGMA_COVERAGE_GAPS
    applicability_dispositions: tuple[NonBlank, ...] = ()
    root_terminal: Literal[True] = True
    planned_traversal_exhausted: bool
    capture_complete: bool
    workspace_complete: Literal[False] = False
    version_history_complete: Literal[False] = False
    binary_asset_capture_complete: Literal[False] = False
    absence_is_deletion_evidence: Literal[False] = False
    deletion_claims: tuple[()] = ()

    @model_validator(mode="after")
    def completeness_matches_dispositions(self) -> FigmaKnownFileCoverageV1:
        if self.capture_complete and (
            not self.planned_traversal_exhausted
            or self.inaccessible_targets
            or self.bounded_failures
        ):
            raise ValueError("Figma known-file completeness contradicts failure dispositions")
        return self


class FigmaMcpRunV1(Contract):
    schema_version: Literal["figma-mcp-run-v1"] = "figma-mcp-run-v1"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    observed_at: AwareDatetime
    known_file_keys: tuple[FileKey, ...]
    exchanges: tuple[McpCapturedExchangeV1, ...]
    receipts: tuple[McpIngestionReceiptV1, ...]
    snapshots: tuple[FigmaMcpSnapshotV1, ...]
    coverage: tuple[FigmaKnownFileCoverageV1, ...]
    call_count: Annotated[int, Field(ge=1)]
    item_count: Annotated[int, Field(ge=0)]
    total_custodied_exchange_bytes: Annotated[int, Field(ge=1)]
    maximum_total_result_bytes: Annotated[int, Field(ge=1_024, le=4_294_967_296)]
    configured_roots_terminal: Literal[True] = True
    known_file_capture_complete: bool
    workspace_complete: Literal[False] = False
    lifecycle_disposition: Literal["absence_is_not_deletion"] = "absence_is_not_deletion"
    deletion_claims: tuple[()] = ()

    @model_validator(mode="after")
    def custody_and_coverage_are_complete(self) -> FigmaMcpRunV1:
        if len(self.exchanges) != len(self.receipts) or self.call_count != len(self.exchanges):
            raise ValueError("Figma run requires custody for every call")
        for exchange, receipt in zip(self.exchanges, self.receipts, strict=True):
            if hashlib.sha256(exchange.serialize()).hexdigest() != receipt.exchange_digest:
                raise ValueError("Figma run exchange custody digest changed")
        coverage_keys = tuple(item.file_key for item in self.coverage)
        if coverage_keys != self.known_file_keys:
            raise ValueError("Figma run coverage does not match its known-file set")
        if self.known_file_capture_complete != all(item.capture_complete for item in self.coverage):
            raise ValueError("Figma run completeness contradicts file coverage")
        if self.total_custodied_exchange_bytes > self.maximum_total_result_bytes:
            raise ValueError("Figma run exceeded its aggregate result-byte ceiling")
        return self
