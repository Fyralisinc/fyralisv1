from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
)
from fyralis.foundation import Contract

from .types import (
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarEventReferenceV1,
    GoogleCalendarInstallationConfigV1,
    _email_address,
)

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

GOOGLE_CALENDAR_MCP_URL = "https://calendarmcp.googleapis.com/mcp/v1"
GOOGLE_CALENDAR_MCP_TOOLS = (
    "get_event",
    "list_calendars",
    "list_events",
    "search_events",
)


class GoogleCalendarMcpInstallationAuthorityV1(Contract):
    schema_version: Literal["google-calendar-mcp-installation-authority-v1"] = (
        "google-calendar-mcp-installation-authority-v1"
    )
    source: GoogleCalendarInstallationConfigV1
    mcp: McpInstallationAuthorityV1
    verified_principal_email: Annotated[str, Field(min_length=3, max_length=320)]

    @field_validator("verified_principal_email")
    @classmethod
    def principal_is_canonical_email(cls, value: str) -> str:
        return _email_address(value)

    @model_validator(mode="after")
    def authorities_are_consistent(self) -> GoogleCalendarMcpInstallationAuthorityV1:
        source = self.source
        mcp = self.mcp
        if (
            source.tenant_id != mcp.tenant_id
            or source.source_instance_id != mcp.source_instance_id
            or source.connector_installation_id != mcp.connector_installation_id
            or source.installation_generation != mcp.installation_generation
            or source.enabled != mcp.enabled
        ):
            raise ValueError("Google Calendar authority does not match generic MCP authority")
        if source.authorization_mode is not GoogleCalendarAuthorizationModeV1.USER_OAUTH:
            raise ValueError("Google Calendar MCP currently qualifies user OAuth only")
        if mcp.source_type != "google_calendar":
            raise ValueError("Google Calendar MCP authority requires the Calendar source type")
        if mcp.server_url != GOOGLE_CALENDAR_MCP_URL:
            raise ValueError("Google Calendar MCP authority requires the official hosted endpoint")
        if mcp.allowed_tool_names != GOOGLE_CALENDAR_MCP_TOOLS:
            raise ValueError("Google Calendar MCP authority requires the exact read-only tool set")
        if mcp.expected_tool_profile_digest is None:
            raise ValueError("Google Calendar MCP authority requires a pinned read-tool profile")
        subject = source.selected_subjects[0]
        if self.verified_principal_email != subject.email_address:
            raise ValueError(
                "Google Calendar MCP verified principal does not match source authority"
            )
        if all(
            calendar.calendar_id != self.verified_principal_email
            for calendar in subject.selected_calendars
        ):
            raise ValueError("Google Calendar MCP principal calendar must be explicitly selected")
        return self


class GoogleCalendarMcpCalendarV1(Contract):
    calendar_id: NonBlank
    summary: str
    description: str
    time_zone: NonBlank


class GoogleCalendarMcpCalendarSnapshotV1(Contract):
    calendar: GoogleCalendarMcpCalendarV1
    events: tuple[GoogleCalendarEventReferenceV1, ...]


class GoogleCalendarMcpCycleManifestV1(Contract):
    schema_version: Literal["google-calendar-mcp-cycle-manifest-v1"] = (
        "google-calendar-mcp-cycle-manifest-v1"
    )
    installation_generation: Annotated[int, Field(ge=1)]
    principal_email: Annotated[str, Field(min_length=3, max_length=320)]
    tool_catalog_digest: Sha256Hex
    tool_profile_digest: Sha256Hex
    exchange_digests: tuple[Sha256Hex, ...]
    calendar_ids: tuple[NonBlank, ...]
    event_ids: tuple[NonBlank, ...]
    coverage: Literal["bounded_snapshot"] = "bounded_snapshot"
    complete: Literal[False] = False


class GoogleCalendarMcpRunResultV1(Contract):
    catalog: McpToolCatalogV1
    manifest: GoogleCalendarMcpCycleManifestV1
    calendars: tuple[GoogleCalendarMcpCalendarSnapshotV1, ...]
    exchanges: tuple[McpCapturedExchangeV1, ...]
    call_receipts: tuple[tuple[NonBlank, McpIngestionReceiptV1], ...]


class GoogleCalendarMcpLookupResultV1(Contract):
    calendar_id: NonBlank
    events: tuple[GoogleCalendarEventReferenceV1, ...]
    exchanges: tuple[McpCapturedExchangeV1, ...]
    call_receipts: tuple[tuple[NonBlank, McpIngestionReceiptV1], ...]


def google_calendar_mcp_exchange_digest_v1(exchange: McpCapturedExchangeV1) -> str:
    return hashlib.sha256(exchange.serialize()).hexdigest()


__all__ = [
    "GOOGLE_CALENDAR_MCP_TOOLS",
    "GOOGLE_CALENDAR_MCP_URL",
    "GoogleCalendarMcpCalendarSnapshotV1",
    "GoogleCalendarMcpCalendarV1",
    "GoogleCalendarMcpCycleManifestV1",
    "GoogleCalendarMcpInstallationAuthorityV1",
    "GoogleCalendarMcpLookupResultV1",
    "GoogleCalendarMcpRunResultV1",
    "google_calendar_mcp_exchange_digest_v1",
]
