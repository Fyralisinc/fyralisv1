"""Provider-free proof through registered SDK tools, with canonical numeric callbacks intact."""

import asyncio

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.foundation import EvidenceId
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.learning_material import material_context
from fyralis.retrieval import EvidenceHydration, SourceReadPage
from tests.support.providers_codex_cli import _request
from tests.support.semantic_loop_learning_maintenance_review import fixture


def test_native_learning_choices_bind_scope_retry_and_reauthorize():
    calls = []
    allowed = True
    original = _request().context

    def source(payload):
        calls.append(dict(payload))
        if not allowed:
            raise ValueError("Source is no longer authorized")
        offset = payload["offset"]
        return SourceReadPage(
            source_locator=payload["source_locator"],
            snapshot=original.snapshot,
            offset=offset,
            total_records=2,
            next_offset=1 if offset == 0 else None,
            evidence_ids=(EvidenceId("source"),),
            context=EvidenceHydration(
                evidence=original.visible_evidence,
                objects=original.resolved_objects,
                sources=original.source_context,
            ),
        ).model_dump(mode="json")

    def history(payload):
        calls.append(dict(payload))
        if not allowed:
            raise ValueError("History is no longer authorized")
        cursor = payload["after_sequence"]
        return {
            "seed_id": payload["seed_id"],
            "entries": [],
            "object_id": "owner",
            "after_sequence": cursor,
            "next_after_sequence": 6 if cursor == 0 else None,
        }

    def capabilities(payload):
        calls.append(dict(payload))
        offset, limit = payload["query"]["offset"], payload["query"].get("limit", 8)
        end = min(5, offset + limit)
        return {
            "capabilities": list(range(offset, end)),
            "next_offset": end if end < 5 else None,
            "complete": end == 5,
            "omissions": [],
        }

    def inquiries(payload):
        calls.append(dict(payload))
        offset = payload["offset"]
        return {"items": [offset, offset + 1], "next_offset": 2 if offset == 0 else None}

    async def drive(server):
        nonlocal allowed
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            tools = {tool.name: tool.input_schema for tool in (await sdk.list_tools()).tools}
            for name in ("read_learning_history", "read_learning_source"):
                assert "continuation" in tools[name]["properties"]
                assert not {"offset", "after_sequence"} & tools[name]["properties"].keys()
            for name, selector, next_field in (
                ("read_learning_history", {"entry_version_id": "S1"}, "next_after_sequence"),
                ("read_learning_source", {"source_locator": "jira://fixture/ONE"}, "next_offset"),
            ):
                base = {"seed_id": "question", **selector}
                first = await sdk.call_tool(name, base)
                assert not first.is_error, first
                choice = first.structured_content["continuation"]
                assert isinstance(choice, str) and first.structured_content[next_field] is not None
                before = len(calls)
                foreign = await sdk.call_tool(
                    name, {**base, "seed_id": "other", "continuation": choice}
                )
                assert foreign.is_error and len(calls) == before
                assert "continuation issued" in " ".join(
                    getattr(item, "text", "") for item in foreign.content
                )
                second = await sdk.call_tool(name, {**base, "continuation": choice})
                retry = await sdk.call_tool(name, {**base, "continuation": choice})
                assert not second.is_error and retry.structured_content == second.structured_content
                assert second.structured_content["continuation"] is None
                allowed = False
                denied = await sdk.call_tool(name, {**base, "continuation": choice})
                assert denied.is_error
                allowed = True
                restored = await sdk.call_tool(name, {**base, "continuation": choice})
                assert (
                    not restored.is_error
                    and restored.structured_content == second.structured_content
                )
            first_lookup = await sdk.call_tool(
                "lookup_investigations",
                {
                    "query": {
                        "seed_id": "question",
                        "question": "Who can resolve compatibility?",
                        "limit": 2,
                    }
                },
            )
            lookup_choice = first_lookup.structured_content["continuation"]
            assert first_lookup.structured_content["items"] == [0, 1] and lookup_choice
            second_lookup = await sdk.call_tool(
                "lookup_investigations", {"query": {"continuation": lookup_choice}}
            )
            repeated_lookup = await sdk.call_tool(
                "lookup_investigations", {"query": {"continuation": lookup_choice}}
            )
            assert second_lookup.structured_content == repeated_lookup.structured_content
            assert second_lookup.structured_content["items"] == [2, 3]
            assert second_lookup.structured_content["continuation"] is None
            query = {"limit": 2}
            first = await sdk.call_tool(
                "read_learning_capabilities", {"seed_id": "question", "query": query}
            )
            choice = first.structured_content["continuation"]
            assert first.structured_content["capabilities"] == [0, 1] and choice
            before = len(calls)
            foreign = await sdk.call_tool(
                "read_learning_capabilities",
                {"seed_id": "question", "query": {"limit": 3, "continuation": choice}},
            )
            assert foreign.is_error and len(calls) == before
            assert "host restores the original query" in " ".join(
                getattr(item, "text", "") for item in foreign.content
            )
            second = await sdk.call_tool(
                "read_learning_capabilities",
                {"seed_id": "question", "query": {"continuation": choice}},
            )
            retry = await sdk.call_tool(
                "read_learning_capabilities",
                {"seed_id": "question", "query": {"continuation": choice}},
            )
            assert second.structured_content == retry.structured_content
            assert second.structured_content["capabilities"] == [2, 3]
            last = await sdk.call_tool(
                "read_learning_capabilities",
                {
                    "seed_id": "question",
                    "query": {**query, "continuation": second.structured_content["continuation"]},
                },
            )
            assert last.structured_content["capabilities"] == [4]
            assert (
                last.structured_content["complete"]
                and last.structured_content["continuation"] is None
            )

    with CodexSearchMcpServer(
        None,
        lookup_investigations=inquiries,
        learning_pass_tools={
            "read_learning_history": history,
            "read_learning_source": source,
            "read_learning_capabilities": capabilities,
        },
    ) as server:
        asyncio.run(drive(server))
    assert any(call.get("after_sequence") == 6 for call in calls)
    assert any(call.get("offset") == 1 for call in calls)


def test_cold_native_preparation_reissues_saved_history_and_source_pages():
    from fyralis.semantic_loop.scientific_learning import LearningHistoryReadReceipt

    request, _ = fixture()
    owner = request.trajectories[0].entries[0].object_id
    request = request.model_copy(
        update={
            "history_read_receipts": (
                LearningHistoryReadReceipt(
                    object_id=owner,
                    after_sequence=0,
                    next_after_sequence=6,
                    entry_version_ids=("observed-v2",),
                ),
            )
        }
    )
    view = material_context(request).model_dump(mode="json")
    view["source_read_progress"] = [
        {
            "source_locator": "jira://fixture/ONE",
            "next_offset": 2,
            "total_records": 3,
            "available_page_offsets": [0, 1],
        }
    ]
    calls = []

    def history(payload):
        calls.append(payload)
        return {
            "seed_id": payload["seed_id"],
            "entries": [],
            "object_id": str(owner),
            "after_sequence": payload["after_sequence"],
            "next_after_sequence": None,
        }

    async def drive(server, old_choice=None):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            prepared = await sdk.call_tool(
                "prepare_learning_question", {"seed_id": request.seed_id}
            )
            assert not prepared.is_error, prepared
            progress = prepared.structured_content["history_read_receipts"][0]
            source = prepared.structured_content["source_read_progress"][0]
            assert source["continuation"] and len(source["pages"]) == 2
            if old_choice:
                denied = await sdk.call_tool(
                    "read_learning_history",
                    {
                        "seed_id": request.seed_id,
                        "entry_version_id": progress["entry_version_id"],
                        "continuation": old_choice,
                    },
                )
                assert denied.is_error
            page = await sdk.call_tool(
                "read_learning_history",
                {
                    "seed_id": request.seed_id,
                    "entry_version_id": progress["entry_version_id"],
                    "continuation": progress["continuation"],
                },
            )
            assert not page.is_error and page.structured_content["after_sequence"] == 6
            return progress["continuation"]

    tools = {"prepare_learning_question": lambda _: view, "read_learning_history": history}
    with CodexSearchMcpServer(None, learning_pass_tools=tools) as first:
        choice = asyncio.run(drive(first))
    with CodexSearchMcpServer(None, learning_pass_tools=tools) as fresh:
        replacement = asyncio.run(drive(fresh, choice))
    assert replacement != choice and len(calls) == 2


def test_native_goal_choices_retry_pages_and_reject_replaced_scope():
    scope = "snapshot-and-body-one"
    calls = []

    def current(_):
        return {"original_sources": [{"handle": "e1", "read_scope": scope, "next_offset": 0}]}

    def source(payload):
        calls.append(dict(payload))
        return {
            "handle": payload["source"],
            "read_scope": scope,
            "offset": payload["offset"],
            "content": f"exact page {payload['offset']}",
            "next_offset": 1 if payload["offset"] == 0 else None,
        }

    async def drive(server):
        nonlocal scope
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            prepared = await sdk.call_tool("read_goal_reasoning", {})
            choice = prepared.structured_content["original_sources"][0]["continuation"]
            first = await sdk.call_tool(
                "read_goal_source", {"source": "e1", "continuation": choice}
            )
            choice = first.structured_content["continuation"]
            second = await sdk.call_tool(
                "read_goal_source", {"source": "e1", "continuation": choice}
            )
            retry = await sdk.call_tool(
                "read_goal_source", {"source": "e1", "continuation": choice}
            )
            assert second.structured_content == retry.structured_content
            assert second.structured_content["content"] == "exact page 1"
            scope = "replacement-snapshot-and-body"
            prepared = await sdk.call_tool("read_goal_reasoning", {"view": "restore"})
            before = len(calls)
            stale = await sdk.call_tool(
                "read_goal_source", {"source": "e1", "continuation": choice}
            )
            assert stale.is_error and len(calls) == before
            assert "continuation issued" in " ".join(
                getattr(item, "text", "") for item in stale.content
            )
            new_choice = prepared.structured_content["original_sources"][0]["continuation"]
            corrected = await sdk.call_tool(
                "read_goal_source", {"source": "e1", "continuation": new_choice}
            )
            assert (
                not corrected.is_error and corrected.structured_content["content"] == "exact page 0"
            )

    with CodexSearchMcpServer(
        None, goal_reasoning_tools={"read_goal_reasoning": current, "read_goal_source": source}
    ) as server:
        asyncio.run(drive(server))
