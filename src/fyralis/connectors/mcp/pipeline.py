from __future__ import annotations

import hashlib

from fyralis.connectors.mcp.client import (
    McpIngestionError,
    McpProtocolClient,
    McpResourceProtocolClient,
)
from fyralis.connectors.mcp.types import (
    McpCapturedExchangeV1,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
    McpToolCallPlanV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV3,
    RawObjectStore,
    capture_raw_page_v3,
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
    exchange = await execute_mcp_tool_call_v1(authority, plan, client)
    return capture_mcp_exchange_v1(authority, plan, exchange, objects=objects, broker=broker)


def capture_mcp_exchange_v1(
    authority: McpInstallationAuthorityV1,
    plan: McpToolCallPlanV1,
    exchange: McpCapturedExchangeV1,
    *,
    objects: RawObjectStore,
    broker: RawBroker,
) -> McpIngestionReceiptV1:
    """Assign raw custody to an already executed and fully qualified logical exchange."""
    expected_authority = (
        authority.tenant_id,
        authority.source_instance_id,
        authority.connector_installation_id,
        authority.installation_generation,
        authority.source_type,
        authority.server_url,
    )
    exchange_authority = (
        exchange.tenant_id,
        exchange.source_instance_id,
        exchange.connector_installation_id,
        exchange.installation_generation,
        exchange.source_type,
        exchange.server_url,
    )
    if expected_authority != exchange_authority:
        raise McpIngestionError("MCP exchange authority changed before custody")
    if (
        exchange.resource_kind != plan.resource_kind
        or exchange.resource_id != plan.resource_id
        or exchange.tool_definition.name != plan.tool_name
        or exchange.arguments != plan.arguments
        or exchange.observed_at != plan.observed_at
    ):
        raise McpIngestionError("MCP exchange does not match its custody plan")
    if (
        authority.expected_tool_profile_digest is not None
        and exchange.tool_profile_digest != authority.expected_tool_profile_digest
    ):
        raise McpIngestionError("MCP exchange tool profile changed before custody")
    raw = exchange.serialize()
    command = RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=plan.capture_id,
        captured_at=plan.observed_at,
        ingress_kind="mcp_tool_call",
        resource_kind=plan.resource_kind,
        resource_id=plan.resource_id,
        stream_name=plan.raw_stream_name,
    )
    custody = capture_raw_page_v3(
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
        catalog_digest=exchange.tool_catalog_digest,
        profile_digest=exchange.tool_profile_digest,
        exchange_digest=hashlib.sha256(raw).hexdigest(),
        observed_at=plan.observed_at,
        custody=custody,
    )


async def execute_mcp_tool_call_v1(
    authority: McpInstallationAuthorityV1,
    plan: McpToolCallPlanV1,
    client: McpProtocolClient,
) -> McpCapturedExchangeV1:
    """Execute and validate one logical MCP call without assigning custody.

    Governed source workers use this boundary when their existing cursor-last state machine owns
    raw custody. Ordinary one-shot ingestion should use ``capture_mcp_tool_call_v1``.
    """
    if not authority.enabled:
        raise McpIngestionError("MCP installation is disabled")
    if plan.tool_name not in authority.allowed_tool_names:
        raise McpIngestionError("MCP tool is outside installation authority")
    expected_stream = f"fyralis.v1.raw.{authority.source_type}"
    if plan.raw_stream_name != expected_stream:
        raise McpIngestionError("MCP call is assigned to the wrong source raw stream")

    execution = await client.execute(plan.tool_name, dict(plan.arguments))
    if (
        authority.expected_tool_profile_digest is not None
        and execution.catalog.profile_digest(authority.allowed_tool_names)
        != authority.expected_tool_profile_digest
    ):
        raise McpIngestionError("MCP tool profile changed from the approved version")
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
        tool_profile_digest=execution.catalog.profile_digest(authority.allowed_tool_names),
        tool_definition=definitions[0],
        resource_kind=plan.resource_kind,
        resource_id=plan.resource_id,
        arguments=plan.arguments,
        result=execution.result,
        derived_structured_content=execution.derived_structured_content,
        observed_at=plan.observed_at,
    )
    return exchange


async def execute_mcp_resource_read_v1(
    authority: McpInstallationAuthorityV1,
    plan: McpToolCallPlanV1,
    client: McpResourceProtocolClient,
) -> McpCapturedExchangeV1:
    """Execute one exact MCP ``resources/read`` operation in the custody envelope."""
    if not authority.enabled:
        raise McpIngestionError("MCP installation is disabled")
    if plan.tool_name != "resources/read" or set(plan.arguments) != {"uri"}:
        raise McpIngestionError("MCP resource read plan is malformed")
    uri = plan.arguments["uri"]
    if type(uri) is not str or not uri:
        raise McpIngestionError("MCP resource URI is malformed")
    if plan.raw_stream_name != f"fyralis.v1.raw.{authority.source_type}":
        raise McpIngestionError("MCP resource read is assigned to the wrong raw stream")

    execution = await client.read_resource(uri)
    if (
        authority.expected_tool_profile_digest is not None
        and execution.catalog.profile_digest(authority.allowed_tool_names)
        != authority.expected_tool_profile_digest
    ):
        raise McpIngestionError("MCP tool profile changed from the approved version")
    result_bytes = _result_bytes(execution.result)
    if len(result_bytes) > authority.max_result_bytes:
        raise McpIngestionError("MCP resource result exceeded the approved byte bound")
    definition = McpToolDefinitionV1(
        name="resources/read",
        description="Read one exact MCP resource URI",
        input_schema={
            "type": "object",
            "properties": {"uri": {"type": "string"}},
            "required": ["uri"],
        },
        output_schema={"type": "object"},
        annotations={"readOnlyHint": True},
    )
    return McpCapturedExchangeV1(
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
        tool_profile_digest=execution.catalog.profile_digest(authority.allowed_tool_names),
        tool_definition=definition,
        resource_kind=plan.resource_kind,
        resource_id=plan.resource_id,
        arguments=plan.arguments,
        result=execution.result,
        derived_structured_content=execution.derived_structured_content,
        observed_at=plan.observed_at,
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
