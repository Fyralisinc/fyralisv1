import asyncio
import hashlib
from datetime import UTC, datetime

import pytest
from mcp_types import Implementation, InitializeResult, ServerCapabilities

from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
    capture_mcp_tool_call_v1,
    deserialize_mcp_exchange_v1,
    execute_mcp_resource_read_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.mcp.client import _derive_structured_content, _negotiate
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore


class _Client:
    def __init__(self, execution: McpExecutionV1) -> None:
        self.execution = execution
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def discover(self) -> McpToolCatalogV1:
        return self.execution.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        self.calls.append((tool_name, arguments))
        return self.execution

    async def read_resource(self, uri: str) -> McpExecutionV1:
        self.calls.append(("resources/read", {"uri": uri}))
        return self.execution


class _Session:
    def __init__(self) -> None:
        self.discover_calls = 0
        self.initialize_calls = 0
        self.protocol_version = "2026-07-28"
        self.server_info = Implementation(name="github-mcp-server", version="2.0.2")

    async def discover(self) -> object:
        self.discover_calls += 1
        return object()

    async def initialize(self) -> InitializeResult:
        self.initialize_calls += 1
        return InitializeResult(
            protocolVersion="2025-11-25",
            capabilities=ServerCapabilities(),
            serverInfo=Implementation(name="legacy", version="1"),
        )


def _catalog() -> McpToolCatalogV1:
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="fixture",
        server_version="1.0",
        tools=(
            McpToolDefinitionV1(
                name="read_records",
                description="Read records",
                input_schema={
                    "type": "object",
                    "properties": {"container": {"type": "string"}},
                    "required": ["container"],
                },
                annotations={"readOnlyHint": True},
            ),
        ),
    )


def _authority(**changes: object) -> McpInstallationAuthorityV1:
    values: dict[str, object] = {
        "enabled": True,
        "tenant_id": "tenant-a",
        "source_instance_id": "fixture:one",
        "connector_installation_id": "fixture-installation",
        "installation_generation": 1,
        "source_type": "slack",
        "server_url": "https://mcp.example.test/mcp",
        "credential_reference": "secret://environment/FIXTURE_MCP_TOKEN",
        "allowed_tool_names": ("read_records",),
    }
    values.update(changes)
    return McpInstallationAuthorityV1(**values)


def _plan(authority: McpInstallationAuthorityV1) -> McpToolCallPlanV1:
    observed = datetime(2026, 11, 3, 8, tzinfo=UTC)
    arguments = {"container": "C123"}
    return McpToolCallPlanV1(
        capture_id=mcp_capture_id_v1(
            authority,
            resource_kind="fixture_records",
            resource_id="container/C123",
            tool_name="read_records",
            arguments=arguments,
            observed_at=observed,
        ),
        resource_kind="fixture_records",
        resource_id="container/C123",
        raw_stream_name="fyralis.v1.raw.slack",
        tool_name="read_records",
        arguments=arguments,
        observed_at=observed,
    )


def test_mcp_call_is_discovered_bounded_and_custodied_before_publication() -> None:
    catalog = _catalog()
    client = _Client(
        McpExecutionV1(
            catalog=catalog,
            result={
                "content": [{"type": "text", "text": "record one"}],
                "structuredContent": {"records": [{"id": "one"}]},
                "isError": False,
            },
        )
    )
    authority = _authority(
        expected_tool_profile_digest=catalog.profile_digest(("read_records",))
    )
    plan = _plan(authority)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    receipt = asyncio.run(
        capture_mcp_tool_call_v1(authority, plan, client, objects=objects, broker=broker)
    )

    assert client.calls == [("read_records", {"container": "C123"})]
    raw = objects.read(receipt.custody.object_receipt.object_key)
    exchange = deserialize_mcp_exchange_v1(raw)
    assert exchange.tool_catalog_digest == catalog.digest
    assert exchange.result["structuredContent"] == {"records": [{"id": "one"}]}
    assert receipt.exchange_digest == hashlib.sha256(raw).hexdigest()
    assert broker.publish_count == 1


def test_mcp_call_can_be_validated_before_governed_worker_assigns_custody() -> None:
    catalog = _catalog()
    client = _Client(
        McpExecutionV1(
            catalog=catalog,
            result={"structuredContent": {"records": []}, "isError": False},
        )
    )
    authority = _authority(
        expected_tool_profile_digest=catalog.profile_digest(("read_records",))
    )

    exchange = asyncio.run(execute_mcp_tool_call_v1(authority, _plan(authority), client))

    assert exchange.tool_catalog_digest == catalog.digest
    assert exchange.result["structuredContent"] == {"records": []}


def test_modern_protocol_mode_uses_discovery_needed_for_typed_outputs() -> None:
    session = _Session()

    negotiated = asyncio.run(_negotiate(session, "modern"))  # type: ignore[arg-type]

    assert negotiated == ("2026-07-28", "github-mcp-server", "2.0.2")
    assert session.discover_calls == 1
    assert session.initialize_calls == 0


def test_resource_read_uses_the_same_catalog_bound_custody_envelope() -> None:
    catalog = _catalog()
    client = _Client(
        McpExecutionV1(
            catalog=catalog,
            result={"contents": [{"uri": "repo://acme/widgets/file", "text": "exact"}]},
        )
    )
    authority = _authority(
        expected_tool_profile_digest=catalog.profile_digest(("read_records",))
    )
    observed = datetime(2026, 11, 3, 8, tzinfo=UTC)
    arguments = {"uri": "repo://acme/widgets/file"}
    plan = McpToolCallPlanV1(
        capture_id=mcp_capture_id_v1(
            authority,
            resource_kind="fixture_resource",
            resource_id="repository/501/resource/file",
            tool_name="resources/read",
            arguments=arguments,
            observed_at=observed,
        ),
        resource_kind="fixture_resource",
        resource_id="repository/501/resource/file",
        raw_stream_name="fyralis.v1.raw.slack",
        tool_name="resources/read",
        arguments=arguments,
        observed_at=observed,
    )

    exchange = asyncio.run(execute_mcp_resource_read_v1(authority, plan, client))

    assert client.calls == [("resources/read", arguments)]
    assert exchange.tool_definition.name == "resources/read"
    assert exchange.result["contents"][0]["text"] == "exact"  # type: ignore[index]


def test_json_text_result_is_derived_without_mutating_exact_provider_result() -> None:
    raw = {"content": [{"type": "text", "text": '{"records":[{"id":"one"}]}'}]}

    derived = _derive_structured_content(raw)  # type: ignore[arg-type]

    assert derived == {"records": [{"id": "one"}]}
    assert "structuredContent" not in raw


def test_profile_digest_ignores_unrelated_server_tools_but_binds_selected_definition() -> None:
    catalog = _catalog()
    original = catalog.profile_digest(("read_records",))
    with_unrelated_tool = catalog.model_copy(
        update={
            "tools": (
                *catalog.tools,
                McpToolDefinitionV1(
                    name="unrelated_admin_tool",
                    input_schema={"type": "object"},
                ),
            )
        }
    )
    changed_selected_tool = catalog.model_copy(
        update={
            "tools": (
                catalog.tools[0].model_copy(
                    update={"input_schema": {"type": "object", "required": ["new"]}}
                ),
            )
        }
    )

    assert with_unrelated_tool.profile_digest(("read_records",)) == original
    assert changed_selected_tool.profile_digest(("read_records",)) != original


def test_mcp_replay_with_same_plan_is_idempotent() -> None:
    catalog = _catalog()
    client = _Client(
        McpExecutionV1(
            catalog=catalog,
            result={"content": [{"type": "text", "text": "same"}], "isError": False},
        )
    )
    authority = _authority()
    plan = _plan(authority)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    first = asyncio.run(
        capture_mcp_tool_call_v1(authority, plan, client, objects=objects, broker=broker)
    )
    second = asyncio.run(
        capture_mcp_tool_call_v1(authority, plan, client, objects=objects, broker=broker)
    )

    assert first == second
    assert objects.write_count == 1
    assert broker.publish_count == 1


@pytest.mark.parametrize(
    "authority_change, plan_change, message",
    [
        ({"enabled": False}, {}, "disabled"),
        ({"allowed_tool_names": ("different",)}, {}, "outside installation authority"),
        ({}, {"raw_stream_name": "fyralis.v1.raw.jira"}, "wrong source raw stream"),
        ({"expected_tool_profile_digest": "0" * 64}, {}, "profile changed"),
        ({"max_result_bytes": 1024}, {}, "result exceeded"),
    ],
)
def test_mcp_pipeline_fails_closed(
    authority_change: dict[str, object], plan_change: dict[str, object], message: str
) -> None:
    catalog = _catalog()
    text = "x" * 2_000 if authority_change.get("max_result_bytes") else "small"
    client = _Client(
        McpExecutionV1(
            catalog=catalog,
            result={"content": [{"type": "text", "text": text}], "isError": False},
        )
    )
    authority = _authority(**authority_change)
    plan = _plan(authority).model_copy(update=plan_change)

    with pytest.raises(McpIngestionError, match=message):
        asyncio.run(
            capture_mcp_tool_call_v1(
                authority,
                plan,
                client,
                objects=InMemoryRawObjectStore(),
                broker=InMemoryRawBroker(),
            )
        )
