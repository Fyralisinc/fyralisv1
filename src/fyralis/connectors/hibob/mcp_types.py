from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, JsonValue, field_validator, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
)
from fyralis.foundation import Contract

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class HiBobMcpVerifiedOAuthPrincipalV1(Contract):
    """Identity proven by trusted OAuth onboarding, never by MCP result content."""

    company_id: NonBlank
    principal_id: NonBlank
    email: Annotated[str, Field(min_length=3, max_length=320)]

    @field_validator("email")
    @classmethod
    def email_is_canonical(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized != value or normalized.count("@") != 1:
            raise ValueError("HiBob OAuth principal email must be canonical")
        return value


class HiBobMcpApprovedCallV1(Contract):
    """One exact read call approved from an authenticated, externally reviewed catalog."""

    call_id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,127}$")]
    tool_name: NonBlank
    arguments: dict[str, JsonValue]
    resource_kind: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,127}$")]
    resource_id: NonBlank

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
            raise ValueError("HiBob MCP approved arguments cannot contain credentials")
        return arguments


class HiBobMcpQualificationLimitsV1(Contract):
    max_requests: Annotated[int, Field(ge=1, le=256)] = 32
    max_argument_bytes: Annotated[int, Field(ge=2, le=1_048_576)] = 65_536


class HiBobMcpInstallationAuthorityV1(Contract):
    schema_version: Literal["hibob-mcp-installation-authority-v1"] = (
        "hibob-mcp-installation-authority-v1"
    )
    mcp: McpInstallationAuthorityV1
    authorization_mode: Literal["employee_oauth"] = "employee_oauth"
    reviewed_server_url: NonBlank
    expected_company_id: NonBlank
    verified_oauth_principal: HiBobMcpVerifiedOAuthPrincipalV1
    approved_read_tool_names: Annotated[tuple[NonBlank, ...], Field(min_length=1)]
    approved_calls: Annotated[tuple[HiBobMcpApprovedCallV1, ...], Field(min_length=1)]
    limits: HiBobMcpQualificationLimitsV1 = HiBobMcpQualificationLimitsV1()

    @field_validator("approved_read_tool_names")
    @classmethod
    def read_tools_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("HiBob approved read tools must be unique")
        return tuple(sorted(values))

    @model_validator(mode="after")
    def authority_is_exact_and_read_profile_is_pinned(self) -> HiBobMcpInstallationAuthorityV1:
        mcp = self.mcp
        if mcp.source_type != "hibob":
            raise ValueError("HiBob MCP authority requires the HiBob source type")
        if mcp.protocol_mode != "modern":
            raise ValueError("HiBob MCP authority requires modern Streamable HTTP")
        if mcp.server_url != self.reviewed_server_url:
            raise ValueError("HiBob MCP endpoint changed from reviewed authority")
        if mcp.expected_tool_profile_digest is None:
            raise ValueError("HiBob MCP authority requires a pinned selected tool profile")
        if mcp.allowed_tool_names != self.approved_read_tool_names:
            raise ValueError("HiBob MCP tools must equal the externally approved read profile")
        if self.expected_company_id != self.verified_oauth_principal.company_id:
            raise ValueError("HiBob expected company does not match the verified OAuth principal")

        call_ids = [call.call_id for call in self.approved_calls]
        if len(call_ids) != len(set(call_ids)):
            raise ValueError("HiBob approved call IDs must be unique")
        resources = [(call.resource_kind, call.resource_id) for call in self.approved_calls]
        if len(resources) != len(set(resources)):
            raise ValueError("HiBob approved call resources must be unique")
        for call in self.approved_calls:
            if call.tool_name not in self.approved_read_tool_names:
                raise ValueError("HiBob call tool is outside the approved read profile")
            argument_bytes = json.dumps(
                call.arguments,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
            if len(argument_bytes) > self.limits.max_argument_bytes:
                raise ValueError("HiBob approved call arguments exceed the configured byte bound")
        return self


class HiBobMcpQualificationManifestV1(Contract):
    schema_version: Literal["hibob-mcp-qualification-manifest-v1"] = (
        "hibob-mcp-qualification-manifest-v1"
    )
    installation_generation: Annotated[int, Field(ge=1)]
    company_id: NonBlank
    principal_id: NonBlank
    principal_email: Annotated[str, Field(min_length=3, max_length=320)]
    tool_catalog_digest: Sha256Hex
    tool_profile_digest: Sha256Hex
    call_ids: tuple[NonBlank, ...]
    exchange_digests: tuple[Sha256Hex, ...]
    disposition: Literal["captured_pending_live_schema_qualification"] = (
        "captured_pending_live_schema_qualification"
    )
    lifecycle_complete: Literal[False] = False
    semantic_mapping_qualified: Literal[False] = False


class HiBobMcpQualifiedCaptureV1(Contract):
    call_id: NonBlank
    exchange: McpCapturedExchangeV1
    receipt: McpIngestionReceiptV1


class HiBobMcpQualificationResultV1(Contract):
    manifest: HiBobMcpQualificationManifestV1
    captures: tuple[HiBobMcpQualifiedCaptureV1, ...]


class HiBobMcpReplayedCaptureV1(Contract):
    call_id: NonBlank
    exchange: McpCapturedExchangeV1


class HiBobMcpReplayResultV1(Contract):
    manifest: HiBobMcpQualificationManifestV1
    captures: tuple[HiBobMcpReplayedCaptureV1, ...]


def hibob_mcp_exchange_digest_v1(exchange: McpCapturedExchangeV1) -> str:
    return hashlib.sha256(exchange.serialize()).hexdigest()


__all__ = [
    "HiBobMcpApprovedCallV1",
    "HiBobMcpInstallationAuthorityV1",
    "HiBobMcpQualificationLimitsV1",
    "HiBobMcpQualificationManifestV1",
    "HiBobMcpQualificationResultV1",
    "HiBobMcpQualifiedCaptureV1",
    "HiBobMcpReplayResultV1",
    "HiBobMcpReplayedCaptureV1",
    "HiBobMcpVerifiedOAuthPrincipalV1",
    "hibob_mcp_exchange_digest_v1",
]
