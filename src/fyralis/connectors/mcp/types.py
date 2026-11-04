from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import parse_qsl, urlsplit

from pydantic import AwareDatetime, Field, JsonValue, SecretStr, field_validator, model_validator

from fyralis.connectors.runtime import RawCustodyReceiptV3
from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
CaptureId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]


class McpInstallationAuthorityV1(Contract):
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    source_type: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
    protocol_mode: Literal["legacy", "modern"] = "legacy"
    server_url: NonBlank
    credential_reference: Annotated[str, Field(pattern=r"^secret://[^\s]{1,500}$")]
    allowed_tool_names: Annotated[tuple[NonBlank, ...], Field(min_length=1)]
    expected_tool_profile_digest: Sha256Hex | None = None
    max_result_bytes: Annotated[int, Field(ge=1024, le=268_435_456)] = 8_388_608

    @field_validator("tenant_id", "source_instance_id", "connector_installation_id", "source_type")
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("MCP authority identity cannot be blank")
        return normalized

    @field_validator("server_url")
    @classmethod
    def server_is_https_or_loopback(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
        ):
            raise ValueError("MCP server URL must be an unambiguous HTTP(S) URL")
        if parsed.query and parse_qsl(parsed.query, keep_blank_values=True) != [("tools", "all")]:
            raise ValueError("MCP server URL query is not an approved catalog mode")
        if parsed.scheme == "http" and parsed.hostname not in {"127.0.0.1", "::1", "localhost"}:
            raise ValueError("plain HTTP MCP is restricted to loopback")
        return value.rstrip("/")

    @field_validator("allowed_tool_names")
    @classmethod
    def tools_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("MCP allowed tools must be unique")
        return tuple(sorted(values))


class McpRuntimeCredentialV1(Contract):
    bearer_token: SecretStr


class McpToolDefinitionV1(Contract):
    name: NonBlank
    title: str | None = None
    description: str | None = None
    input_schema: dict[str, JsonValue]
    output_schema: dict[str, JsonValue] | None = None
    annotations: dict[str, JsonValue] | None = None


class McpToolCatalogV1(Contract):
    protocol_version: NonBlank
    server_name: NonBlank
    server_version: NonBlank
    tools: Annotated[tuple[McpToolDefinitionV1, ...], Field(min_length=1)]

    @field_validator("tools")
    @classmethod
    def tools_are_unique_and_sorted(
        cls, values: tuple[McpToolDefinitionV1, ...]
    ) -> tuple[McpToolDefinitionV1, ...]:
        names = [value.name for value in values]
        if len(names) != len(set(names)):
            raise ValueError("MCP catalog contains duplicate tool names")
        return tuple(sorted(values, key=lambda value: value.name))

    @property
    def digest(self) -> str:
        return hashlib.sha256(_canonical_json(self.model_dump(mode="json"))).hexdigest()

    def profile_digest(self, allowed_tool_names: tuple[str, ...]) -> str:
        selected = tuple(tool for tool in self.tools if tool.name in allowed_tool_names)
        if {tool.name for tool in selected} != set(allowed_tool_names):
            raise ValueError("MCP catalog omitted an allowed tool")
        profile = {
            "protocol_version": self.protocol_version,
            "server_name": self.server_name,
            "server_version": self.server_version,
            "tools": [tool.model_dump(mode="json") for tool in selected],
        }
        return hashlib.sha256(_canonical_json(profile)).hexdigest()


class McpToolCallPlanV1(Contract):
    capture_id: CaptureId
    resource_kind: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,127}$")]
    resource_id: Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
    raw_stream_name: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,127}$")]
    tool_name: NonBlank
    arguments: dict[str, JsonValue]
    observed_at: AwareDatetime


class McpExecutionV1(Contract):
    catalog: McpToolCatalogV1
    result: dict[str, JsonValue]
    derived_structured_content: JsonValue | None = None


class McpCapturedExchangeV1(Contract):
    schema_version: Literal["mcp-captured-exchange-v1"] = "mcp-captured-exchange-v1"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    source_type: NonBlank
    server_url: NonBlank
    protocol_version: NonBlank
    server_name: NonBlank
    server_version: NonBlank
    tool_catalog_digest: Sha256Hex
    tool_profile_digest: Sha256Hex
    tool_definition: McpToolDefinitionV1
    resource_kind: NonBlank
    resource_id: NonBlank
    arguments: dict[str, JsonValue]
    result: dict[str, JsonValue]
    derived_structured_content: JsonValue | None = None
    observed_at: AwareDatetime

    @model_validator(mode="after")
    def result_is_bounded_logical_call(self) -> McpCapturedExchangeV1:
        if self.tool_definition.name == "":
            raise ValueError("MCP exchange requires a tool")
        return self

    def serialize(self) -> bytes:
        return _canonical_json(self.model_dump(mode="json"))


class McpIngestionReceiptV1(Contract):
    schema_version: Literal["mcp-ingestion-receipt-v1"] = "mcp-ingestion-receipt-v1"
    capture_id: CaptureId
    resource_kind: NonBlank
    resource_id: NonBlank
    tool_name: NonBlank
    catalog_digest: Sha256Hex
    profile_digest: Sha256Hex
    exchange_digest: Sha256Hex
    observed_at: AwareDatetime
    custody: RawCustodyReceiptV3


def mcp_capture_id_v1(
    authority: McpInstallationAuthorityV1,
    *,
    resource_kind: str,
    resource_id: str,
    tool_name: str,
    arguments: dict[str, JsonValue],
    observed_at: datetime,
) -> str:
    value = {
        "tenant_id": str(authority.tenant_id),
        "source_instance_id": str(authority.source_instance_id),
        "connector_installation_id": authority.connector_installation_id,
        "installation_generation": authority.installation_generation,
        "resource_kind": resource_kind,
        "resource_id": resource_id,
        "tool_name": tool_name,
        "arguments": arguments,
        "observed_at": observed_at.isoformat(),
    }
    return hashlib.sha256(_canonical_json(value)).hexdigest()[:32]


def _canonical_json(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
