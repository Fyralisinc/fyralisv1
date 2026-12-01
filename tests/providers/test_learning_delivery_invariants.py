"""Stateful delivery laws: control feedback does not acquire unrelated material ownership."""

import asyncio
import copy

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.learning_material import LEARNING_DELIVERY_TOOLS
from fyralis.semantic_loop import SemanticHostDefect
from tests.providers.test_learning_delivery_budget import _large_view, collect_material


def test_selection_correction_is_independent_of_pending_material_then_completes():
    view = _large_view()
    selected, submitted = [], []
    rejection = {
        "status": "rejected",
        "reason": "Question selection already acknowledged; do not replace it",
    }

    def select(payload):
        selected.append(payload)
        if len(selected) > 1:
            return copy.deepcopy(rejection)
        return {"seed_ids": ["seed"], "prepared_question": copy.deepcopy(view)}

    callbacks = {
        "select_learning_questions": select,
        "submit_learning_result": lambda payload: (
            submitted.append(payload) or {"status": "accepted", "seed_id": "seed"}
        ),
        "learning_submission_schema": lambda _: {"type": "object"},
        "_material_authorize": lambda _: {"binding": "native-question"},
    }
    with CodexSearchMcpServer(None, learning_pass_tools=callbacks) as server:

        async def actor():
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
                streamable_http_client(server.url, http_client=http) as streams,
                ClientSession(*streams, read_timeout_seconds=3) as sdk,
            ):
                await sdk.initialize()
                first = await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
                assert first.structured_content["continuation"]
                assert server._pending_material()
                scopes = set(server._material_views)
                mistaken = await sdk.call_tool(
                    "select_learning_questions",
                    {"result": {"seeds": []}},
                )
                assert not mistaken.is_error and mistaken.structured_content == rejection
                assert set(server._material_views) == scopes and server._pending_material()
                assert server._host_defect is None
                corrected = await collect_material(sdk, first)
                assert corrected["seed_ids"] == ["seed"]
                assert corrected["prepared_question"] == view
                assert not server._pending_material()
                result = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": "seed",
                        "result": {
                            "decision": "no_candidate",
                            "reason": "The evidence is bounded.",
                        },
                    },
                )
                assert not result.is_error and result.structured_content["status"] == "accepted"
                assert len(selected) == 2 and len(submitted) == 1

        asyncio.run(actor())


def test_all_learning_tools_return_argument_correction_beside_pending_material():
    """Exercise the shared SDK route, including failures with no question arguments."""
    view = _large_view()
    calls = []

    def unexpected(payload):
        calls.append(payload)
        if "invalid_envelope" in payload:
            # Submission/publication intentionally delegate typed correction to
            # the native owner rather than ending at SDK argument validation.
            return {"status": "rejected", "reason": "Correct the issued submission contract"}
        raise AssertionError("Invalid arguments must not reach a native callback")

    callbacks = dict.fromkeys(LEARNING_DELIVERY_TOOLS - {"lookup_investigations"}, unexpected)
    callbacks.update(
        {
            "prepare_learning_question": lambda _: copy.deepcopy(view),
            "learning_submission_schema": lambda _: {"type": "object"},
            "capability_publication_schema": lambda _: {"type": "object"},
            "_material_authorize": lambda _: {"binding": "native-question"},
        }
    )
    with CodexSearchMcpServer(
        None,
        learning_pass_tools=callbacks,
        lookup_investigations=unexpected,
    ) as server:

        async def actor():
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
                streamable_http_client(server.url, http_client=http) as streams,
                ClientSession(*streams, read_timeout_seconds=3) as sdk,
            ):
                await sdk.initialize()
                first = await sdk.call_tool("prepare_learning_question", {"seed_id": "seed"})
                scopes = set(server._material_views)
                assert server._pending_material()
                registered = {t.name for t in (await sdk.list_tools()).tools}
                assert LEARNING_DELIVERY_TOOLS <= registered  # noqa: SIM300
                for tool in sorted(LEARNING_DELIVERY_TOOLS):
                    rejected = await sdk.call_tool(tool, {"unexpected": True})
                    assert rejected.is_error or rejected.structured_content["status"] == "rejected"
                    assert server._host_defect is None and set(server._material_views) == scopes
                    assert all("invalid_envelope" in call for call in calls)
                assert await collect_material(sdk, first) == view
                assert not server._pending_material()

        asyncio.run(actor())


def test_oversized_delivery_requires_native_owner_not_selection_order(monkeypatch):
    packet = {"seed_ids": ["unrelated-first", "actual"], "entries": ["body " * 20_000]}
    with CodexSearchMcpServer(
        None,
        learning_pass_tools={"select_learning_questions": lambda _: packet},
    ) as server:

        def fail(error):
            raise error

        monkeypatch.setattr(server, "_abort_host_defect", fail)
        with pytest.raises(SemanticHostDefect, match="no native read owner"):
            server._finalize_learning_response(
                CallToolResult(content=[], structured_content=packet),
                "select_learning_questions",
            )
        assert not server._material_views


def test_selection_pages_follow_prepared_owner_without_counting_seed_order():
    view = _large_view()
    view["seed_id"] = "prepared-owner"
    selected = {"seed_ids": ["another-question", "prepared-owner"], "prepared_question": view}
    authorized = []

    def authorize(payload):
        authorized.append(payload)
        assert payload["seed_id"] == "prepared-owner"
        return {"binding": "prepared-question"}

    with CodexSearchMcpServer(
        None,
        learning_pass_tools={
            "select_learning_questions": lambda _: copy.deepcopy(selected),
            "_material_authorize": authorize,
        },
    ) as server:

        async def actor():
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
                streamable_http_client(server.url, http_client=http) as streams,
                ClientSession(*streams, read_timeout_seconds=3) as sdk,
            ):
                await sdk.initialize()
                first = await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
                page = first.structured_content
                assert page["seed_id"] == "prepared-owner"
                wrong = await sdk.call_tool(
                    "prepare_learning_question",
                    {
                        "seed_id": "another-question",
                        "continuation": page["continuation"],
                    },
                )
                assert wrong.is_error
                assert await collect_material(sdk, first) == {
                    "seed_id": "prepared-owner",
                    **selected,
                }
                assert len(authorized) > 1 and server._host_defect is None

        asyncio.run(actor())
