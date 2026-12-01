import asyncio
import hashlib
from dataclasses import replace

from mcp.client._memory import InMemoryTransport
from mcp.client.session import ClientSession
from mcp.server.mcpserver import MCPServer

from fyralis.connectors.operations.mcp import (
    McpOperation,
    McpReadInstallation,
    McpSessionTransport,
    mcp_bindings,
    mcp_read_bindings,
    mcp_resource_id,
)
from fyralis.foundation import FrozenClock
from fyralis.tools import ToolDispatcher, canonical_json
from tests.tools.test_dispatch import NOW, Input, Output, P, request, setup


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


def test_one_configured_mcp_read_on_two_accounts_keeps_grants_and_records_distinct():
    seen = []

    def sandbox(account):
        server = MCPServer(account)

        @server.tool()
        def ledger_row(record_id: str, cursor: str | None = None) -> Output:
            seen.append((account, record_id, cursor))
            return Output(text=f"{account}:{record_id}:{cursor or 'first'}")

        return server

    async def run():
        async with (
            InMemoryTransport(sandbox("north")) as north_streams,
            ClientSession(*north_streams) as north_session,
            InMemoryTransport(sandbox("south")) as south_streams,
            ClientSession(*south_streams) as south_session,
        ):
            await north_session.initialize()
            await south_session.initialize()
            loop = asyncio.get_running_loop()
            north, south = (
                McpSessionTransport(session, loop) for session in (north_session, south_session)
            )
            (remote,) = await asyncio.to_thread(north.list_tools)
            _, fixture, native = setup()

            def digest(schema):
                return hashlib.sha256(canonical_json(schema).encode()).hexdigest()

            spec = McpReadInstallation(
                definition=native.ref,
                remote_name="ledger_row",
                description="Read the account's approved ledger record",
                input_schema_sha256=digest(remote["inputSchema"]),
                output_schema_sha256=digest(remote["outputSchema"]),
                resource_argument="record_id",
                resource_labels={"100": frozenset()},
            )
            accounts = {"north": north, "south": south}
            connections, grants = {}, {}
            dispatcher = ToolDispatcher(
                connections=connections.get,
                grants=lambda _p, ref: grants.get(ref),
                clock=FrozenClock(NOW),
            )
            for account, transport in accounts.items():
                connections[account] = fixture["connection"].model_copy(
                    update={"connection_id": account}
                )
                (binding,) = await asyncio.to_thread(
                    mcp_read_bindings, connections[account], transport, (spec,)
                )
                dispatcher.register(binding)
                grants[binding.ref] = fixture["grant"].model_copy(
                    update={
                        "connection_id": account,
                        "tool": binding.ref,
                        "resource_ids": frozenset({mcp_resource_id(account, "100")}),
                    }
                )

            def call(account, selected):
                offer = next(
                    tool for tool in dispatcher.discover(P) if tool.connection_id == account
                )
                invocation = request(
                    canonical_json({"record_id": selected, "cursor": "later"})
                ).model_copy(update={"tool": offer.tool})
                return dispatcher.invoke(P, invocation, resource_ids=frozenset({selected}))

            wrong = await asyncio.to_thread(call, "north", mcp_resource_id("south", "100"))
            assert wrong.status == "rejected" and not seen
            for account in accounts:
                result = await asyncio.to_thread(call, account, mcp_resource_id(account, "100"))
                assert result.status == "completed" and result.data_json == canonical_json(
                    {"text": f"{account}:100:later"}
                )
                assert result.resources[0].connection_id == account
            assert seen == [("north", "100", "later"), ("south", "100", "later")]
            drifted = spec.model_copy(update={"output_schema_sha256": "0" * 64})
            try:
                await asyncio.to_thread(mcp_read_bindings, connections["north"], north, (drifted,))
            except ValueError as error:
                assert "schema is missing or changed" in str(error)
            else:
                raise AssertionError("An output schema change must require qualification")
            north_ref = next(
                tool.tool for tool in dispatcher.discover(P) if tool.connection_id == "north"
            )
            connections["north"] = connections["north"].model_copy(update={"generation": 2})
            grants[north_ref] = grants[north_ref].model_copy(update={"connection_generation": 2})
            before = list(seen)
            assert all(tool.connection_id != "north" for tool in dispatcher.discover(P))
            rotated = await asyncio.to_thread(
                dispatcher.invoke,
                P,
                request(
                    canonical_json(
                        {
                            "record_id": mcp_resource_id("north", "100"),
                        }
                    )
                ).model_copy(update={"tool": north_ref}),
            )
            assert rotated.feedback.code == "connection_changed" and seen == before

    asyncio.run(run())
