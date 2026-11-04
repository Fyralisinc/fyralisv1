from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, JsonValue, field_validator, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
)
from fyralis.foundation import Contract

NonBlank = Annotated[str, Field(min_length=1, max_length=4_096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

ASHBY_MCP_READ_TOOLS = (
    "get_candidate",
    "get_interview_details",
    "get_interview_plan",
    "get_record_details",
)

AshbyMcpRecruitingSurfaceV1 = Literal[
    "applications_and_stages",
    "candidates_feedback_and_notes",
    "interview_plans",
    "interviews_and_hiring_teams",
    "job_postings",
    "jobs_and_hiring_teams",
    "offers",
]
AshbyMcpReadToolV1 = Literal[
    "get_candidate",
    "get_interview_details",
    "get_interview_plan",
    "get_record_details",
]

_SURFACE_TOOLS: dict[AshbyMcpRecruitingSurfaceV1, frozenset[str]] = {
    "applications_and_stages": frozenset({"get_record_details"}),
    "candidates_feedback_and_notes": frozenset({"get_candidate"}),
    "interview_plans": frozenset({"get_interview_plan"}),
    "interviews_and_hiring_teams": frozenset({"get_interview_details"}),
    "job_postings": frozenset({"get_record_details"}),
    "jobs_and_hiring_teams": frozenset({"get_record_details"}),
    "offers": frozenset({"get_record_details"}),
}


class AshbyMcpApprovedReadV1(Contract):
    """One externally approved call against a live-discovered Ashby tool schema.

    Ashby's Open Beta documentation does not publish stable inputs or outputs. Arguments are
    therefore authority supplied and profile-pinned, not constructed from guessed provider fields.
    """

    call_id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,127}$")]
    surface: AshbyMcpRecruitingSurfaceV1
    resource_id: NonBlank
    tool_name: AshbyMcpReadToolV1
    arguments: dict[str, JsonValue]

    @model_validator(mode="after")
    def tool_matches_surface(self) -> AshbyMcpApprovedReadV1:
        if self.tool_name not in _SURFACE_TOOLS[self.surface]:
            raise ValueError("Ashby MCP tool is incompatible with its recruiting surface")
        return self

    @field_validator("arguments")
    @classmethod
    def arguments_contain_no_obvious_secret_fields(
        cls, arguments: dict[str, JsonValue]
    ) -> dict[str, JsonValue]:
        forbidden = {"authorization", "password", "secret", "token"}

        def contains_secret_key(value: JsonValue) -> bool:
            if isinstance(value, dict):
                return any(
                    key.casefold() in forbidden or contains_secret_key(child)
                    for key, child in value.items()
                )
            if isinstance(value, list):
                return any(contains_secret_key(child) for child in value)
            return False

        if contains_secret_key(arguments):
            raise ValueError("Ashby MCP approved arguments cannot contain credentials")
        return arguments


class AshbyMcpInstallationAuthorityV1(Contract):
    schema_version: Literal["ashby-mcp-installation-authority-v1"] = (
        "ashby-mcp-installation-authority-v1"
    )
    mcp: McpInstallationAuthorityV1
    expected_organization_id: NonBlank
    expected_principal_id: NonBlank
    verified_organization_id: NonBlank
    verified_principal_id: NonBlank
    approved_reads: Annotated[
        tuple[AshbyMcpApprovedReadV1, ...], Field(min_length=1, max_length=512)
    ]
    max_requests: Annotated[int, Field(ge=1, le=512)] = 128
    max_argument_bytes: Annotated[int, Field(ge=256, le=1_048_576)] = 65_536

    @model_validator(mode="after")
    def authority_is_exact_and_user_scoped(self) -> AshbyMcpInstallationAuthorityV1:
        mcp = self.mcp
        if mcp.source_type != "ashby":
            raise ValueError("Ashby MCP authority requires the Ashby source type")
        if mcp.protocol_mode != "modern":
            raise ValueError("Ashby MCP authority requires modern Streamable HTTP")
        if mcp.server_url != "https://mcp.ashbyhq.com/mcp/v1":
            raise ValueError("Ashby MCP authority requires the official hosted endpoint")
        if mcp.allowed_tool_names != ASHBY_MCP_READ_TOOLS:
            raise ValueError("Ashby MCP authority requires the exact approved read-tool set")
        if mcp.expected_tool_profile_digest is None:
            raise ValueError("Ashby MCP authority requires a pinned read-tool profile")
        if self.verified_organization_id != self.expected_organization_id:
            raise ValueError("Ashby MCP verified organization does not match expected organization")
        if self.verified_principal_id != self.expected_principal_id:
            raise ValueError("Ashby MCP verified principal does not match expected principal")
        call_ids = [item.call_id for item in self.approved_reads]
        operations = [
            (
                item.surface,
                item.resource_id,
                item.tool_name,
                json.dumps(
                    item.arguments, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                ),
            )
            for item in self.approved_reads
        ]
        if len(call_ids) != len(set(call_ids)) or len(operations) != len(set(operations)):
            raise ValueError("Ashby MCP authority repeated an approved read")
        if len(self.approved_reads) > self.max_requests:
            raise ValueError("Ashby MCP approved reads exceed the request bound")
        if any(
            len(
                json.dumps(
                    item.arguments,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            )
            > self.max_argument_bytes
            for item in self.approved_reads
        ):
            raise ValueError("Ashby MCP approved arguments exceed the byte bound")
        return self


class AshbyMcpReadDispositionV1(Contract):
    approved_read: AshbyMcpApprovedReadV1
    surface: AshbyMcpRecruitingSurfaceV1
    status: Literal["custodied_unmapped"] = "custodied_unmapped"
    exchange_digest: Sha256Hex

    @model_validator(mode="after")
    def surface_matches_approved_read(self) -> AshbyMcpReadDispositionV1:
        if self.surface != self.approved_read.surface:
            raise ValueError("Ashby MCP disposition surface changed")
        return self


class AshbyMcpSnapshotManifestV1(Contract):
    schema_version: Literal["ashby-mcp-snapshot-manifest-v1"] = "ashby-mcp-snapshot-manifest-v1"
    installation_generation: Annotated[int, Field(ge=1)]
    expected_organization_id: NonBlank
    expected_principal_id: NonBlank
    verified_organization_id: NonBlank
    verified_principal_id: NonBlank
    coverage_scope: Literal["verified_user"] = "verified_user"
    tool_catalog_digest: Sha256Hex
    tool_profile_digest: Sha256Hex
    exchange_digests: tuple[Sha256Hex, ...]
    surfaces: tuple[AshbyMcpRecruitingSurfaceV1, ...]
    semantic_mapping_qualified: Literal[False] = False
    organization_complete: Literal[False] = False
    inventory_complete: Literal[False] = False
    lifecycle_complete: Literal[False] = False


class AshbyMcpRunResultV1(Contract):
    catalog: McpToolCatalogV1
    manifest: AshbyMcpSnapshotManifestV1
    dispositions: tuple[AshbyMcpReadDispositionV1, ...]
    exchanges: tuple[McpCapturedExchangeV1, ...]
    call_receipts: tuple[tuple[NonBlank, McpIngestionReceiptV1], ...]


class AshbyMcpReplayResultV1(Contract):
    manifest: AshbyMcpSnapshotManifestV1
    dispositions: tuple[AshbyMcpReadDispositionV1, ...]
    exchanges: tuple[McpCapturedExchangeV1, ...]


def ashby_mcp_exchange_digest_v1(exchange: McpCapturedExchangeV1) -> str:
    return hashlib.sha256(exchange.serialize()).hexdigest()


__all__ = [
    "ASHBY_MCP_READ_TOOLS",
    "AshbyMcpApprovedReadV1",
    "AshbyMcpInstallationAuthorityV1",
    "AshbyMcpReadDispositionV1",
    "AshbyMcpRecruitingSurfaceV1",
    "AshbyMcpReplayResultV1",
    "AshbyMcpRunResultV1",
    "AshbyMcpSnapshotManifestV1",
    "ashby_mcp_exchange_digest_v1",
]
