import asyncio
import json
import urllib.error
import urllib.request
from types import SimpleNamespace

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.semantic_loop import InlineSearchQuestions


def _callback(calls: list[InlineSearchQuestions]):
    def execute(value: InlineSearchQuestions) -> object:
        calls.append(value)
        return SimpleNamespace(
            model_dump=lambda **_: {
                "ordinal": len(calls),
                "questions": list(value.questions),
                "remaining_search_rounds": 2 - len(calls),
            }
        )

    return execute


async def _exercise(server: CodexSearchMcpServer) -> None:
    async with (
        httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http_client,
        streamable_http_client(server.url, http_client=http_client) as streams,
        ClientSession(*streams) as session,
    ):
        await session.initialize()
        tools = await session.list_tools()
        assert [item.name for item in tools.tools] == ["search_memory"]
        first = await session.call_tool("search_memory", {"questions": ["What changed for Atlas?"]})
        await asyncio.sleep(0.02)
        second = await session.call_tool(
            "search_memory", {"questions": ["What evidence establishes the owner?"]}
        )
        assert not first.is_error
        assert not second.is_error
        for field in ("tenant", "principal", "snapshot", "sql", "filter", "limit"):
            rejected = await session.call_tool(
                "search_memory",
                {"questions": ["unsafe"], field: "override"},
            )
            assert rejected.is_error


def test_private_mcp_exposes_only_search_and_stays_alive_between_calls() -> None:
    calls: list[InlineSearchQuestions] = []
    with CodexSearchMcpServer(_callback(calls)) as server:  # type: ignore[arg-type]
        assert server.url.startswith("http://127.0.0.1:")
        asyncio.run(_exercise(server))
    assert [item.questions for item in calls] == [
        ("What changed for Atlas?",),
        ("What evidence establishes the owner?",),
    ]


@pytest.mark.parametrize("authorization", [None, "Bearer wrong"])
def test_private_mcp_rejects_missing_or_wrong_bearer(authorization: str | None) -> None:
    with CodexSearchMcpServer(_callback([])) as server:  # type: ignore[arg-type]
        body = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
        ).encode()
        request = urllib.request.Request(
            server.url,
            data=body,
            headers={
                "Content-Type": "application/json",
                **({} if authorization is None else {"Authorization": authorization}),
            },
        )
        with pytest.raises(urllib.error.HTTPError) as captured:
            urllib.request.urlopen(request, timeout=2)
        assert captured.value.code == 401


def test_concurrent_server_instances_have_independent_ports_and_tokens() -> None:
    first = CodexSearchMcpServer(_callback([]))  # type: ignore[arg-type]
    second = CodexSearchMcpServer(_callback([]))  # type: ignore[arg-type]
    with first, second:
        assert first.port != second.port
        assert first.token != second.token
        assert first.token_environment_variable != second.token_environment_variable


def test_private_mcp_emits_safe_lifecycle_call_and_debug_result_events() -> None:
    events: list[dict[str, object]] = []
    results: list[dict[str, object]] = []
    calls: list[InlineSearchQuestions] = []
    server = CodexSearchMcpServer(
        _callback(calls),  # type: ignore[arg-type]
        event_sink=events.append,
        tool_result_sink=results.append,
        event_context={"preliminary_run_id": "run-1", "scenario_id": "loop-3"},
    )
    token = server.token
    with server:
        asyncio.run(_exercise(server))

    kinds = [item["event"] for item in events]
    assert kinds[0:2] == ["server_starting", "server_ready"]
    assert kinds.count("tool_call_started") == 2
    assert kinds.count("tool_call_completed") == 2
    assert kinds.count("tool_call_rejected") == 6
    assert kinds[-2:] == ["server_stopping", "server_stopped"]
    assert len([r for r in results if r["event"] == "tool_request_started"]) == 8
    assert len([r for r in results if r["event"] == "tool_request_finished"]) == 8
    search_results = [r for r in results if r["event"] == "tool_result"]
    assert len(search_results) == 2
    assert search_results[0]["result"] == {
        "ordinal": 1,
        "questions": ["What changed for Atlas?"],
        "remaining_search_rounds": 1,
    }
    rendered = json.dumps({"events": events, "results": results})
    assert token not in rendered
    assert "authorization" not in rendered.casefold()


def test_private_mcp_logs_callback_failure_and_shutdown_without_secret() -> None:
    events: list[dict[str, object]] = []

    def fail(_: InlineSearchQuestions) -> object:
        raise RuntimeError("database details must stay private")

    server = CodexSearchMcpServer(fail, event_sink=events.append)  # type: ignore[arg-type]
    token = server.token
    with server:

        async def invoke() -> None:
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                result = await session.call_tool("search_memory", {"questions": ["What failed?"]})
                assert result.is_error

        asyncio.run(invoke())

    rejected = next(item for item in events if item["event"] == "tool_call_rejected")
    assert rejected["error_code"] == "search_memory_rejected"
    assert events[-1]["event"] == "server_stopped"
    assert token not in json.dumps(events)


def test_private_mcp_debug_result_sink_is_disabled_by_default() -> None:
    calls: list[InlineSearchQuestions] = []
    with CodexSearchMcpServer(_callback(calls)) as server:  # type: ignore[arg-type]
        asyncio.run(_exercise(server))
    assert len(calls) == 2


@pytest.mark.parametrize("tool", ["prepare_learning_question", "search_state_history"])
@pytest.mark.parametrize("malformed", [False, True])
def test_native_material_json_roundtrip_preserves_resumed_inquiry(tool, malformed):
    from fyralis.providers.learning_handles import LearningHandles
    from fyralis.providers.learning_material import material_context
    from fyralis.semantic_loop.scientific_learning import LearningInvestigationContext
    from tests.support.providers_learning_material import request_with_entries

    request = request_with_entries().model_copy(
        update={
            "investigation": LearningInvestigationContext(
                investigation_id="inquiry",
                question="Did the receiver remain assigned?",
                resolution_need="Dated confirmation after the block.",
                focus_object_ids=("project",),
            )
        }
    )
    view = LearningHandles().issue(material_context(request).model_dump(mode="json"))
    if malformed:
        view["inquiry"]["focus_object_ids"] = [3]
    callbacks = {tool: lambda _: view}
    with CodexSearchMcpServer(None, learning_pass_tools=callbacks) as server:

        async def invoke():
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                args = {"seed_id": "seed"}
                if tool == "search_state_history":
                    args["questions"] = ["Did responsibility persist?"]
                result = await session.call_tool(tool, args)
                assert result.is_error == malformed, result
                if not malformed:
                    assert result.structured_content == view
                    assert result.content[0].text == "Learning result is in structuredContent."

        asyncio.run(invoke())


def test_batch_identity_tools_use_resolvable_strict_schemas():
    calls = []

    def lookup(value):
        calls.append(value)
        return {"sources": []}

    def apply(value):
        calls.append(value)
        return {"state_ready": True}

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            tools = await session.list_tools()
            assert {t.name for t in tools.tools} == {
                "search_memory",
                "lookup_objects",
                "apply_identity_decisions",
            }
            result = await session.call_tool(
                "lookup_objects", {"lookup": {"sources": [{"source": "S1", "names": ["Lantern"]}]}}
            )
            assert not result.is_error, result
            bad = await session.call_tool(
                "apply_identity_decisions",
                {"batch": {"sources": [], "finish": True}, "tenant": "forged"},
            )
            assert bad.is_error
            result = await session.call_tool(
                "apply_identity_decisions", {"batch": {"sources": [], "finish": True}}
            )
            assert not result.is_error, result
            assert result.structured_content["state_ready"]
            assert len(calls) == 2

    with CodexSearchMcpServer(
        _callback([]), identity_batch_tools={"lookup": lookup, "apply": apply}
    ) as server:
        asyncio.run(exercise(server))


def test_search_delivers_context_refresh_after_execution():
    calls = []
    receipts = []

    def refresh():
        assert calls, "Search must run before the context is refreshed"
        return {"new_state_entry": "Tidal entry"} if len(calls) == 1 else {}

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            first = await session.call_tool("search_memory", {"questions": ["find Tidal"]})
            second = await session.call_tool("search_memory", {"questions": ["check Tidal"]})
            assert first.structured_content["context_delta"] == {"new_state_entry": "Tidal entry"}
            assert second.structured_content["context_delta"] == {}

    with CodexSearchMcpServer(
        _callback(calls), refresh_context=refresh, tool_result_sink=receipts.append
    ) as server:
        asyncio.run(exercise(server))
    assert any(
        r.get("result", {}).get("context_delta") == {"new_state_entry": "Tidal entry"}
        for r in receipts
    )


@pytest.mark.parametrize("mode", ["plain", "native", "shared_batch"])
def test_search_delivery_has_one_material_copy_and_preserves_full_audit(mode):
    """Exercise SDK plus our extension; SDK-only conversion misses the real wire view."""
    import copy

    receipts = []
    old_text = "Sara owns the harness alignment; its status is In Progress."
    state_answer = "Sara's assignment/status is In Progress; research remains open."
    raw = {
        "search": {
            "ordinal": 1,
            "results": {
                "visible_evidence": [
                    {
                        "handle": "E1",
                        "content": old_text,
                        "author_locator": "U12",
                        "source_locator": "jira/LNS-22",
                        "heading_path": ["Harness"],
                    }
                ],
                "resolved_objects": [{"handle": "P1", "canonical_name": "Sara"}],
                "current_propositions": [{"handle": "M1", "meaning": "Supported memory"}],
                "evidence_candidates": ["E1"],
            },
            "truncated": True,
            "omissions": ["Evidence budget"],
        },
        "identity_evidence_ids": {"E1": "canonical-E1"},
        "remaining_search_rounds": 0,
        "result_digest": "d" * 64,
    }
    delta = {
        "objects": {
            "upsert": [
                {
                    "object": "P1",
                    "current_beliefs": [
                        {
                            "belief": "status",
                            "stable_question": "What is Sara's assignment/status?",
                            "current_answer": state_answer,
                        }
                    ],
                }
            ],
            "remove": [],
        },
        "evidence": {"upsert": [{"handle": "E1", "content": old_text}], "remove": []},
    }
    original = copy.deepcopy(raw)

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            result = await session.call_tool("search_memory", {"questions": ["Find Sara's status"]})
            assert not result.is_error
            data = result.structured_content
            serialized = json.dumps(result.model_dump(mode="json"))
            assert serialized.count(old_text) == 1
            assert data["identity_evidence_ids"] == raw["identity_evidence_ids"]
            assert data["result_digest"] == raw["result_digest"]
            assert data["search"]["truncated"]
            assert data["search"]["omissions"] == ["Evidence budget"]
            assert data["search"]["results"]["current_propositions"]
            if mode == "plain":
                assert data == raw
            else:
                assert next(iter(data)) == "context_delta"
                assert serialized.index(state_answer) < serialized.index(old_text)
                assert serialized.count(state_answer) == 1
                assert "visible_evidence" not in data["search"]["results"]
                assert "resolved_objects" not in data["search"]["results"]
                assert data["context_delta"] == delta
                assert data["search"]["results"]["source_metadata"] == [
                    {
                        "handle": "E1",
                        "author_locator": "U12",
                        "source_locator": "jira/LNS-22",
                        "heading_path": ["Harness"],
                    }
                ]

    with CodexSearchMcpServer(
        lambda _: SimpleNamespace(model_dump=lambda **_: copy.deepcopy(raw)),
        refresh_context=(lambda: delta) if mode != "plain" else None,
        identity_batch_tools={"lookup": lambda _: {}, "apply": lambda _: {}}
        if mode == "shared_batch"
        else None,
        tool_result_sink=receipts.append,
    ) as server:
        asyncio.run(exercise(server))
    assert raw == original
    assert (
        next(r for r in receipts if r["event"] == "tool_result")["result"]["search"]
        == original["search"]
    )


def test_goal_lookup_gateway_refreshes_issued_context_and_scopes_rejection():
    calls = []

    def lookup(query):
        calls.append(query)
        if query.get("cursor") == "invented":
            raise ValueError("Goal cursor was not issued")
        return {
            "goals": [{"handle": "goal-issued"}],
            "next_cursor": "opaque-next",
            "complete": False,
        }

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            listed = await session.list_tools()
            assert {item.name for item in listed.tools} == {"search_memory", "lookup_goals"}
            page = await session.call_tool("lookup_goals", {"query": {"cursor": None}})
            assert not page.is_error
            assert page.structured_content["next_cursor"] == "opaque-next"
            assert page.structured_content["context_delta"] == {"goals": ["goal-issued"]}
            rejected = await session.call_tool("lookup_goals", {"query": {"cursor": "invented"}})
            assert rejected.structured_content["status"] == "rejected"
            assert "context_delta" not in rejected.structured_content
            bad_envelope = await session.call_tool("lookup_goals", {"query": {}, "tenant": "other"})
            assert bad_envelope.is_error

    with CodexSearchMcpServer(
        _callback([]),
        lookup_goals=lookup,
        refresh_context=lambda: {
            "goals": ["goal-issued"],
            "goal_lookup_results": {"prior_pages": ["already delivered"]},
        },
    ) as server:
        asyncio.run(exercise(server))
    assert len(calls) == 2


def test_failed_shutdown_closes_listener_and_keeps_thread_fence():
    import socket

    server = CodexSearchMcpServer(_callback([]))
    listener = socket.socket()
    server._socket = listener
    server._server = SimpleNamespace(should_exit=False)
    thread = SimpleNamespace(join=lambda _: None, is_alive=lambda: True)
    server._thread = thread
    with pytest.raises(RuntimeError, match="failed to stop"):
        server.close()
    assert listener.fileno() == -1
    assert server._server.should_exit
    assert server._thread is thread
    with pytest.raises(RuntimeError, match="already started"):
        server.start()


def test_readiness_failure_preserves_primary_error_when_cleanup_also_fails(monkeypatch):
    import fyralis.providers.codex_search_mcp as module

    class UnreadyThread:
        def __init__(self, **kwargs):
            pass

        def start(self):
            pass

        def is_alive(self):
            return True

        def join(self, timeout):
            pass

    monotonic = iter((0, 31, 32))
    monkeypatch.setattr(module, "Thread", UnreadyThread)
    monkeypatch.setattr(module.time, "monotonic", lambda: next(monotonic))
    server = CodexSearchMcpServer(_callback([]))
    with pytest.raises(RuntimeError, match="failed to become ready") as error:
        server.start()
    assert any("failed to stop" in note for note in error.value.__notes__)
    assert server._socket is None


def test_dependency_load_failure_closes_listener(monkeypatch):
    import fyralis.providers.codex_search_mcp as module

    def fail(_):
        raise RuntimeError("protocol dependency failed")

    monkeypatch.setattr(module.Config, "load", fail)
    server = CodexSearchMcpServer(_callback([]))
    with pytest.raises(RuntimeError, match="protocol dependency failed"):
        server.start()
    assert server._socket is None
    assert server._thread is None


@pytest.mark.parametrize("prepared", [False, True])
def test_goal_batch_gateway_calls_host_once_and_refreshes_once(prepared):
    calls, refreshes, receipts = [], [], []
    queries = [{"owner": "owner-1", "limit": 1}, {"goal": "goal-2"}]
    pages = [
        {"goals": ["goal-1"], "complete": False, "next_cursor": "cursor-1"},
        {"history": ["version-2", "version-1"], "complete": True},
    ]

    def lookup(query):
        calls.append(query)
        return {
            "results": pages,
            **({"context_delta": {"goals": ["goal-1", "goal-2"]}} if prepared else {}),
        }

    def refresh():
        refreshes.append(True)
        return {"goals": ["goal-1", "goal-2"], "goal_lookup_results": pages}

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            listed = await session.list_tools()
            tool = next(item for item in listed.tools if item.name == "lookup_goals")
            assert "Batch independent scopes" in tool.description
            result = await session.call_tool("lookup_goals", {"query": {"queries": queries}})
            assert not result.is_error
            assert result.structured_content == {
                "results": pages,
                "context_delta": {"goals": ["goal-1", "goal-2"]},
            }

    with CodexSearchMcpServer(
        _callback([]),
        lookup_goals=lookup,
        goal_lookup_batch_enabled=True,
        refresh_context=refresh,
        tool_result_sink=receipts.append,
    ) as server:
        asyncio.run(exercise(server))
    assert calls == [{"queries": queries}]
    assert len(refreshes) == (0 if prepared else 1)
    assert len([r for r in receipts if r["event"] == "goal_lookup_result"]) == 1


def test_legacy_goal_session_does_not_advertise_or_execute_batch():
    calls = []

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            listed = await session.list_tools()
            tool = next(item for item in listed.tools if item.name == "lookup_goals")
            assert "Batch independent scopes" not in tool.description
            result = await session.call_tool(
                "lookup_goals", {"query": {"queries": [{"owner": "owner-1"}]}}
            )
            assert result.structured_content["status"] == "rejected"
            assert "context_delta" not in result.structured_content

    with CodexSearchMcpServer(
        _callback([]), lookup_goals=lambda query: calls.append(query)
    ) as server:
        asyncio.run(exercise(server))
    assert calls == []
