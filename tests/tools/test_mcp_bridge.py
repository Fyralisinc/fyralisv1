import asyncio
import hashlib
from dataclasses import replace

from mcp.client._memory import InMemoryTransport
from mcp.client.session import ClientSession
from mcp.server.mcpserver import MCPServer

from fyralis.connectors.operations.mcp import McpOperation, McpSessionTransport, mcp_bindings
from fyralis.tools import canonical_json
from tests.tools.test_dispatch import Input, Output, P, request, setup


def test_real_mcp_protocol_discovery_schema_pin_and_native_dispatch():
    server = MCPServer("qualified-fixture")
    calls = []

    @server.tool()
    def read_issue(resource_id: str, count: int) -> Output:
        calls.append(resource_id)
        return Output(text=f"{resource_id}:{count}")

    async def run():
        async with InMemoryTransport(server) as streams, ClientSession(*streams) as session:
            await session.initialize()
            transport = McpSessionTransport(session, asyncio.get_running_loop())
            offered = await asyncio.to_thread(transport.list_tools)
            remote = next(t for t in offered if t["name"] == "read_issue")
            dispatcher, state, native = setup()
            operation = McpOperation(
                ref=native.ref.model_copy(update={"version": 2}),
                remote_name="read_issue",
                description="Read an installed finding through MCP",
                effect="read",
                input_type=Input,
                output_type=Output,
                input_schema_sha256=hashlib.sha256(
                    canonical_json(remote["inputSchema"]).encode()
                ).hexdigest(),
                resolve=native.resolve,
            )
            bindings = await asyncio.to_thread(mcp_bindings, "jira", transport, (operation,))
            state["grant"] = state["grant"].model_copy(update={"tool": operation.ref})
            dispatcher.register(bindings[0])
            result = await asyncio.to_thread(
                dispatcher.invoke,
                P,
                request(command="mcp-read").model_copy(update={"tool": operation.ref}),
            )
            assert result.status == "completed" and result.data_json == '{"text":"F-1:1"}', result
            assert calls == ["F-1"]
            try:
                await asyncio.to_thread(
                    mcp_bindings,
                    "jira",
                    transport,
                    (replace(operation, input_schema_sha256="wrong"),),
                )
            except ValueError as error:
                assert "changed" in str(error)
            else:
                raise AssertionError("A changed MCP schema must require requalification")

    asyncio.run(run())
