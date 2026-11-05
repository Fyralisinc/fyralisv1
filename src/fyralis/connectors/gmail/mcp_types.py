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
from fyralis.foundation import Contract, PrincipalId

from .types import GmailAuthorizationModeV1, GmailInstallationConfigV1

NonBlank = Annotated[str, Field(min_length=1, max_length=4_096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

GMAIL_MCP_TOOLS = ("get_message", "get_thread", "list_labels", "search_threads")


class GmailMcpInstallationAuthorityV1(Contract):
    schema_version: Literal["gmail-mcp-installation-authority-v1"] = (
        "gmail-mcp-installation-authority-v1"
    )
    source: GmailInstallationConfigV1
    mcp: McpInstallationAuthorityV1
    verified_mailbox_address: Annotated[str, Field(min_length=3, max_length=320)]
    verified_owner_principal_id: PrincipalId

    @model_validator(mode="after")
    def authorities_are_consistent(self) -> GmailMcpInstallationAuthorityV1:
        source = self.source
        mcp = self.mcp
        if (
            source.tenant_id != mcp.tenant_id
            or source.source_instance_id != mcp.source_instance_id
            or source.connector_installation_id != mcp.connector_installation_id
            or source.installation_generation != mcp.installation_generation
            or source.enabled != mcp.enabled
        ):
            raise ValueError("Gmail authority does not match generic MCP authority")
        if source.authorization_mode is not GmailAuthorizationModeV1.USER_OAUTH:
            raise ValueError("Gmail MCP currently qualifies exactly one user OAuth mailbox")
        if len(source.selected_mailboxes) != 1:
            raise ValueError("Gmail MCP currently qualifies exactly one user OAuth mailbox")
        mailbox = source.selected_mailboxes[0]
        if self.verified_mailbox_address != mailbox.email_address:
            raise ValueError("Gmail MCP verified mailbox does not match source authority")
        if self.verified_owner_principal_id != mailbox.owner_principal_id:
            raise ValueError("Gmail MCP verified principal does not match source authority")
        if source.query is not None:
            raise ValueError("Gmail MCP cannot prove an arbitrary thread query at message scope")
        if source.include_spam_trash:
            raise ValueError("Gmail MCP cannot reproduce native spam-and-trash selection")
        if mcp.source_type != "gmail":
            raise ValueError("Gmail MCP authority requires the Gmail source type")
        if mcp.protocol_mode != "modern":
            raise ValueError("Gmail MCP authority requires modern Streamable HTTP")
        if mcp.server_url != "https://gmailmcp.googleapis.com/mcp/v1":
            raise ValueError("Gmail MCP authority requires the official hosted endpoint")
        if mcp.allowed_tool_names != GMAIL_MCP_TOOLS:
            raise ValueError("Gmail MCP authority requires the exact read-only tool set")
        if mcp.expected_tool_profile_digest is None:
            raise ValueError("Gmail MCP authority requires a pinned read-tool profile")
        return self


class GmailMcpLabelV1(Contract):
    label_id: NonBlank
    name: NonBlank
    text_color: str | None = None
    background_color: str | None = None
    threads_total: Annotated[int, Field(ge=0)] | None = None
    threads_unread: Annotated[int, Field(ge=0)] | None = None


class GmailMcpAttachmentV1(Contract):
    attachment_id: NonBlank
    mime_type: NonBlank
    filename: Annotated[str, Field(max_length=4_096)]


class GmailMcpMessageV1(Contract):
    message_id: NonBlank
    snippet: Annotated[str, Field(max_length=1_000_000)] | None = None
    subject: Annotated[str, Field(max_length=1_000_000)] | None = None
    sender: Annotated[str, Field(max_length=320)] | None = None
    to_recipients: tuple[Annotated[str, Field(min_length=3, max_length=320)], ...] = ()
    cc_recipients: tuple[Annotated[str, Field(min_length=3, max_length=320)], ...] = ()
    date: Annotated[str, Field(max_length=100)] | None = None
    plaintext_body: Annotated[str, Field(max_length=64_000_000)] | None = None
    html_body: Annotated[str, Field(max_length=64_000_000)] | None = None
    attachment_ids: tuple[NonBlank, ...] = ()
    attachments: tuple[GmailMcpAttachmentV1, ...] = ()
    label_ids: tuple[NonBlank, ...] = ()

    @model_validator(mode="after")
    def attachments_match_ids(self) -> GmailMcpMessageV1:
        ids = tuple(item.attachment_id for item in self.attachments)
        if len(ids) != len(set(ids)) or len(self.attachment_ids) != len(set(self.attachment_ids)):
            raise ValueError("Gmail MCP message repeated an attachment identity")
        if ids and set(ids) != set(self.attachment_ids):
            raise ValueError("Gmail MCP message attachment metadata does not match IDs")
        if len(self.label_ids) != len(set(self.label_ids)):
            raise ValueError("Gmail MCP message repeated a label identity")
        return self


class GmailMcpThreadV1(Contract):
    thread_id: NonBlank
    messages: tuple[GmailMcpMessageV1, ...]

    @model_validator(mode="after")
    def messages_are_unique(self) -> GmailMcpThreadV1:
        ids = [item.message_id for item in self.messages]
        if len(ids) != len(set(ids)):
            raise ValueError("Gmail MCP thread repeated a message identity")
        return self


class GmailMcpCycleManifestV1(Contract):
    schema_version: Literal["gmail-mcp-cycle-manifest-v1"] = "gmail-mcp-cycle-manifest-v1"
    installation_generation: Annotated[int, Field(ge=1)]
    verified_mailbox_address: Annotated[str, Field(min_length=3, max_length=320)]
    verified_owner_principal_id: PrincipalId
    tool_catalog_digest: Sha256Hex
    tool_profile_digest: Sha256Hex
    exchange_digests: tuple[Sha256Hex, ...]
    label_ids: tuple[NonBlank, ...]
    selected_label_ids: tuple[NonBlank, ...]
    search_query: Annotated[str, Field(max_length=4_096)] | None
    thread_ids: tuple[NonBlank, ...]
    message_ids: tuple[NonBlank, ...]
    query_exhausted: bool
    lifecycle_complete: Literal[False] = False


class GmailMcpRunResultV1(Contract):
    catalog: McpToolCatalogV1
    manifest: GmailMcpCycleManifestV1
    labels: tuple[GmailMcpLabelV1, ...]
    threads: tuple[GmailMcpThreadV1, ...]
    messages: tuple[GmailMcpMessageV1, ...]
    exchanges: tuple[McpCapturedExchangeV1, ...]
    call_receipts: tuple[tuple[NonBlank, McpIngestionReceiptV1], ...]


def gmail_mcp_exchange_digest_v1(exchange: McpCapturedExchangeV1) -> str:
    return hashlib.sha256(exchange.serialize()).hexdigest()


__all__ = [
    "GMAIL_MCP_TOOLS",
    "GmailMcpAttachmentV1",
    "GmailMcpCycleManifestV1",
    "GmailMcpInstallationAuthorityV1",
    "GmailMcpLabelV1",
    "GmailMcpMessageV1",
    "GmailMcpRunResultV1",
    "GmailMcpThreadV1",
    "gmail_mcp_exchange_digest_v1",
]
