from __future__ import annotations

import hashlib

from fyralis.connectors.mcp.client import McpIngestionError, McpProtocolClient
from fyralis.connectors.mcp.types import (
    McpCapturedExchangeV1,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
    McpToolCallPlanV1,
)
from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV2,
    RawObjectStore,
    capture_raw_page_v2,
)


class _CapturedPage:
    def __init__(self, generation: int, raw: bytes) -> None:
        self.installation_generation = generation
        self.raw_response = raw
        self.raw_digest = hashlib.sha256(raw).hexdigest()


async def capture_mcp_tool_call_v1(
    authority: McpInstallationAuthorityV1,
    plan: McpToolCallPlanV1,
    client: McpProtocolClient,
    *,
    objects: RawObjectStore,
    broker: RawBroker,
) -> McpIngestionReceiptV1:
    if not authority.enabled:
        raise McpIngestionError("MCP installation is disabled")
    if plan.tool_name not in authority.allowed_tool_names:
        raise McpIngestionError("MCP tool is outside installation authority")
    expected_stream = f"fyralis.v1.raw.{authority.source_type}"
    if plan.raw_stream_name != expected_stream:
        raise McpIngestionError("MCP call is assigned to the wrong source raw stream")

    execution = await client.execute(plan.tool_name, dict(plan.arguments))
    if (
        authority.expected_tool_catalog_digest is not None
        and execution.catalog.digest != authority.expected_tool_catalog_digest
    ):
        raise McpIngestionError("MCP tool catalog changed from the approved version")
    definitions = [item for item in execution.catalog.tools if item.name == plan.tool_name]
    if len(definitions) != 1:
        raise McpIngestionError("MCP tool is absent or ambiguous in the discovered catalog")
    result_bytes = _result_bytes(execution.result)
    if len(result_bytes) > authority.max_result_bytes:
        raise McpIngestionError("MCP tool result exceeded the approved byte bound")

    exchange = McpCapturedExchangeV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type=authority.source_type,
        server_url=authority.server_url,
        protocol_version=execution.catalog.protocol_version,
        server_name=execution.catalog.server_name,
        server_version=execution.catalog.server_version,
        tool_catalog_digest=execution.catalog.digest,
        tool_definition=definitions[0],
        resource_kind=plan.resource_kind,
        resource_id=plan.resource_id,
        arguments=plan.arguments,
        result=execution.result,
        observed_at=plan.observed_at,
    )
    raw = exchange.serialize()
    command = RawCaptureCommandV2(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=plan.capture_id,
        ingress_kind="mcp_tool_call",
        resource_kind=plan.resource_kind,
        resource_id=plan.resource_id,
        stream_name=plan.raw_stream_name,
    )
    custody = capture_raw_page_v2(
        command,
        _CapturedPage(authority.installation_generation, raw),
        objects=objects,
        broker=broker,
    )
    return McpIngestionReceiptV1(
        capture_id=plan.capture_id,
        resource_kind=plan.resource_kind,
        resource_id=plan.resource_id,
        tool_name=plan.tool_name,
        catalog_digest=execution.catalog.digest,
        exchange_digest=hashlib.sha256(raw).hexdigest(),
        observed_at=plan.observed_at,
        custody=custody,
    )


def deserialize_mcp_exchange_v1(raw: bytes) -> McpCapturedExchangeV1:
    return McpCapturedExchangeV1.model_validate_json(raw, strict=True)


def _result_bytes(result: object) -> bytes:
    import json

    return json.dumps(
        result,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
