from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
)
from fyralis.foundation import Contract

from .types import (
    FirefliesCoverageModeV1,
    FirefliesInstallationConfigV1,
    FirefliesMeetingDossierV1,
    FirefliesPrincipalV1,
    FirefliesTranscriptReferenceV1,
)

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

FIREFLIES_MCP_TOOLS = ("get_transcript", "get_transcripts", "get_user")


class FirefliesMcpInstallationAuthorityV1(Contract):
    schema_version: Literal["fireflies-mcp-installation-authority-v1"] = (
        "fireflies-mcp-installation-authority-v1"
    )
    source: FirefliesInstallationConfigV1
    mcp: McpInstallationAuthorityV1

    @model_validator(mode="after")
    def authorities_are_consistent(self) -> FirefliesMcpInstallationAuthorityV1:
        source = self.source
        mcp = self.mcp
        if (
            source.tenant_id != mcp.tenant_id
            or source.source_instance_id != mcp.source_instance_id
            or source.connector_installation_id != mcp.connector_installation_id
            or source.installation_generation != mcp.installation_generation
            or source.enabled != mcp.enabled
        ):
            raise ValueError("Fireflies authority does not match generic MCP authority")
        if mcp.source_type != "fireflies":
            raise ValueError("Fireflies MCP authority requires the Fireflies source type")
        if mcp.server_url != "https://api.fireflies.ai/mcp":
            raise ValueError("Fireflies MCP authority requires the official hosted endpoint")
        if mcp.allowed_tool_names != FIREFLIES_MCP_TOOLS:
            raise ValueError("Fireflies MCP authority requires the exact read-only tool set")
        if mcp.expected_tool_profile_digest is None:
            raise ValueError("Fireflies MCP authority requires a pinned read-tool profile")
        if source.coverage_mode is not FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE:
            raise ValueError("Fireflies MCP currently qualifies principal-accessible coverage only")
        return self


class FirefliesMcpTranscriptV1(Contract):
    reference: FirefliesTranscriptReferenceV1
    native_capture: bytes
    dossier: FirefliesMeetingDossierV1


class FirefliesMcpCycleManifestV1(Contract):
    schema_version: Literal["fireflies-mcp-cycle-manifest-v1"] = "fireflies-mcp-cycle-manifest-v1"
    installation_generation: Annotated[int, Field(ge=1)]
    principal_user_id: NonBlank
    tool_catalog_digest: Sha256Hex
    tool_profile_digest: Sha256Hex
    exchange_digests: tuple[Sha256Hex, ...]
    transcript_ids: tuple[NonBlank, ...]
    complete: bool


class FirefliesMcpRunResultV1(Contract):
    catalog: McpToolCatalogV1
    principal: FirefliesPrincipalV1
    manifest: FirefliesMcpCycleManifestV1
    transcripts: tuple[FirefliesMcpTranscriptV1, ...]
    exchanges: tuple[McpCapturedExchangeV1, ...]
    call_receipts: tuple[tuple[NonBlank, McpIngestionReceiptV1], ...]


def fireflies_mcp_exchange_digest_v1(exchange: McpCapturedExchangeV1) -> str:
    return hashlib.sha256(exchange.serialize()).hexdigest()


__all__ = [
    "FIREFLIES_MCP_TOOLS",
    "FirefliesMcpCycleManifestV1",
    "FirefliesMcpInstallationAuthorityV1",
    "FirefliesMcpRunResultV1",
    "FirefliesMcpTranscriptV1",
    "fireflies_mcp_exchange_digest_v1",
]
