from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from pydantic import Field, JsonValue, model_validator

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
    FirefliesPrincipalV1,
    FirefliesTranscriptReferenceV1,
)

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

FIREFLIES_MCP_TOOLS = (
    "fireflies_get_summary",
    "fireflies_get_transcript",
    "fireflies_get_transcripts",
    "fireflies_get_user",
)

FIREFLIES_MCP_QUALIFICATION_FIELDS = (
    "transcript.id",
    "transcript.title",
    "transcript.organizer_email",
    "transcript.user.user_id",
    "transcript.speakers",
    "transcript.participants",
    "transcript.fireflies_users",
    "transcript.workspace_users",
    "transcript.duration",
    "transcript.dateString",
    "transcript.date",
    "transcript.sentences[].index",
    "transcript.sentences[].speaker_name",
    "transcript.sentences[].speaker_id",
    "transcript.sentences[].text",
    "transcript.sentences[].raw_text",
    "transcript.sentences[].start_time",
    "transcript.sentences[].end_time",
    "transcript.meeting_attendees",
    "transcript.meeting_attendance",
    "transcript.calendar_id",
    "transcript.cal_id",
    "transcript.calendar_type",
    "transcript.meeting_info",
    "transcript.meeting_link",
    "transcript.channels",
    "transcript.privacy",
    "transcript.is_live",
    "summary.action_items",
    "summary.keywords",
    "summary.outline",
    "summary.overview",
    "summary.topics_discussed",
    "summary.meeting_type",
)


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
            raise ValueError("Fireflies MCP authority requires the exact stable read-only tool set")
        if mcp.expected_tool_profile_digest is None:
            raise ValueError("Fireflies MCP authority requires a pinned read-tool profile")
        if source.coverage_mode is not FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE:
            raise ValueError("Fireflies MCP currently qualifies principal-accessible coverage only")
        return self


class FirefliesMcpQualificationConfigV1(Contract):
    """Protected runner configuration; discovery alone may precede profile pinning."""

    schema_version: Literal["fireflies-mcp-qualification-config-v1"] = (
        "fireflies-mcp-qualification-config-v1"
    )
    source: FirefliesInstallationConfigV1
    mcp: McpInstallationAuthorityV1

    @model_validator(mode="after")
    def qualification_authority_is_bounded(self) -> FirefliesMcpQualificationConfigV1:
        source = self.source
        mcp = self.mcp
        if (
            source.tenant_id != mcp.tenant_id
            or source.source_instance_id != mcp.source_instance_id
            or source.connector_installation_id != mcp.connector_installation_id
            or source.installation_generation != mcp.installation_generation
            or source.enabled != mcp.enabled
        ):
            raise ValueError("Fireflies qualification authorities do not match")
        if mcp.source_type != "fireflies" or mcp.server_url != "https://api.fireflies.ai/mcp":
            raise ValueError("Fireflies qualification requires the official hosted endpoint")
        if mcp.allowed_tool_names != FIREFLIES_MCP_TOOLS:
            raise ValueError("Fireflies qualification requires the exact stable read-only tools")
        if source.coverage_mode is not FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE:
            raise ValueError("Fireflies qualification is principal-accessible only")
        return self

    def pinned_authority(self) -> FirefliesMcpInstallationAuthorityV1:
        return FirefliesMcpInstallationAuthorityV1(source=self.source, mcp=self.mcp)


class FirefliesMcpFieldAvailabilityV1(Contract):
    schema_version: Literal["fireflies-mcp-field-availability-v1"] = (
        "fireflies-mcp-field-availability-v1"
    )
    available: tuple[NonBlank, ...]
    unavailable: tuple[NonBlank, ...]

    @model_validator(mode="after")
    def fields_are_a_partition(self) -> FirefliesMcpFieldAvailabilityV1:
        expected = set(FIREFLIES_MCP_QUALIFICATION_FIELDS)
        if set(self.available) | set(self.unavailable) != expected:
            raise ValueError("Fireflies MCP field availability is incomplete")
        if set(self.available) & set(self.unavailable):
            raise ValueError("Fireflies MCP field availability overlaps")
        if self.available != tuple(sorted(self.available)) or self.unavailable != tuple(
            sorted(self.unavailable)
        ):
            raise ValueError("Fireflies MCP field availability must be sorted")
        return self


class FirefliesMcpTranscriptV1(Contract):
    """One exact MCP transcript/summary observation without invented GraphQL fields."""

    reference: FirefliesTranscriptReferenceV1
    transcript_content: dict[str, JsonValue]
    summary_content: dict[str, JsonValue]
    field_availability: FirefliesMcpFieldAvailabilityV1
    content_digest: Sha256Hex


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


class FirefliesMcpFieldComparisonV1(Contract):
    field: NonBlank
    status: Literal["match", "mismatch", "unavailable", "unsupported"]
    native_digest: Sha256Hex | None = None
    mcp_digest: Sha256Hex | None = None


class FirefliesMcpComparisonV1(Contract):
    schema_version: Literal["fireflies-mcp-native-comparison-v1"] = (
        "fireflies-mcp-native-comparison-v1"
    )
    transcript_id: NonBlank
    fields: tuple[FirefliesMcpFieldComparisonV1, ...]
    parity_proven: Literal[False] = False


def fireflies_mcp_exchange_digest_v1(exchange: McpCapturedExchangeV1) -> str:
    return hashlib.sha256(exchange.serialize()).hexdigest()


__all__ = [
    "FIREFLIES_MCP_QUALIFICATION_FIELDS",
    "FIREFLIES_MCP_TOOLS",
    "FirefliesMcpComparisonV1",
    "FirefliesMcpCycleManifestV1",
    "FirefliesMcpFieldAvailabilityV1",
    "FirefliesMcpFieldComparisonV1",
    "FirefliesMcpInstallationAuthorityV1",
    "FirefliesMcpQualificationConfigV1",
    "FirefliesMcpRunResultV1",
    "FirefliesMcpTranscriptV1",
    "fireflies_mcp_exchange_digest_v1",
]
