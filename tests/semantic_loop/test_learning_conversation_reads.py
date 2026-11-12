"""Native Learning -> CLI callback -> real MCP -> complete source -> durable replay."""

import asyncio

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from tests.providers.test_learning_selection_preparation import _drive
from tests.retrieval.test_thread_context import message
from tests.semantic_loop.test_learning_local_settlement import _case, _output
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_scientific_learning import ScientificModel


@pytest.mark.parametrize("standalone", [False, True])
def test_native_conversation_read_corrects_scope_and_replays_without_models(
    connection_factory, instant, evidence_ledger, object_registry, tenant, standalone
):
    records = [
        message(evidence_ledger, tenant, str(i), f"Reported progress {i}.") for i in range(10, 24)
    ]
    locator = records[0].candidate.source_locator

    class Model(ScientificModel):
        def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
            ids = select(self.discover_learning(request))
            question = prepare(ids[0])

            def invoke(tools):
                options = (
                    {
                        "learning_search": lambda **kwargs: {},
                        "submit_learning": lambda _: {},
                        "learning_read_source": question.read_source,
                    }
                    if standalone
                    else {"learning_pass_tools": tools}
                )
                with CodexSearchMcpServer(None, **options) as server:

                    async def read():
                        async with (
                            httpx2.AsyncClient(
                                headers={"Authorization": f"Bearer {server.token}"}
                            ) as http,
                            streamable_http_client(server.url, http_client=http) as streams,
                            ClientSession(*streams) as sdk,
                        ):
                            await sdk.initialize()
                            tools_list = await sdk.list_tools()
                            schema = next(
                                t.input_schema
                                for t in tools_list.tools
                                if t.name == "read_learning_source"
                            )
                            assert schema["properties"]["scope"]["enum"] == ["item", "conversation"]
                            seed_args = {}
                            if not standalone:
                                selected = await sdk.call_tool(
                                    "select_learning_questions", {"result": {"seeds": []}}
                                )
                                seed_args = {"seed_id": selected.structured_content["seed_ids"][0]}
                            page = await sdk.call_tool(
                                "read_learning_source",
                                {
                                    **seed_args,
                                    "source_locator": locator,
                                    "scope": "conversation",
                                },
                            )
                            assert not page.is_error, page
                            first = page.structured_content
                            assert (
                                first["total_records"] == 14
                                and first["read_scope"] == "conversation"
                            )
                            wrong = await sdk.call_tool(
                                "read_learning_source",
                                {
                                    **seed_args,
                                    "source_locator": locator,
                                    "continuation": first["continuation"],
                                },
                            )
                            assert (
                                wrong.is_error
                                or wrong.structured_content.get("status") == "rejected"
                            )
                            text = []
                            while True:
                                value = page.structured_content
                                text.extend(e["content"] for e in value["context"]["evidence"])
                                if value["continuation"] is None:
                                    break
                                page = await sdk.call_tool(
                                    "read_learning_source",
                                    {
                                        **seed_args,
                                        "source_locator": locator,
                                        "scope": "conversation",
                                        "continuation": value["continuation"],
                                    },
                                )
                                assert not page.is_error, page
                            assert text == [r.candidate.content for r in records]
                            item = await sdk.call_tool(
                                "read_learning_source",
                                {
                                    **seed_args,
                                    "source_locator": locator,
                                },
                            )
                            assert item.structured_content["total_records"] == 1

                    asyncio.run(read())

            _drive(invoke, lambda _: ids, lambda _: question)
            assert {p.read_scope for p in question.current().source_read_pages} == {
                "item",
                "conversation",
            }
            question.explain(
                "Retain reported progress; this authored fixture settles the local question."
            )
            question.submit(_output(question.current(), "resolve_investigation"))

    loop, frontier, request, _ = _case(
        connection_factory, instant, evidence_ledger, object_registry, tenant, Model()
    )
    result = loop.run_pass_with_tools(frontier, request)
    assert result.status == "completed"

    class Forbidden(Model):
        def run_learning_pass_with_tools(self, *args, **kwargs):
            raise AssertionError("Cold replay must not call a model")

    cold = restart(loop)
    cold._model = Forbidden()
    assert cold.run_pass_with_tools(frontier, request).replayed
