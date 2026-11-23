import asyncio
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from contextlib import suppress
from types import SimpleNamespace

import httpx2
import pytest
from jsonschema import Draft202012Validator
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.learning_wire import (
    learning_effect_schema,
    learning_publication_review_schema,
)
from fyralis.semantic_loop import InlineSearchQuestions, SemanticHostDefect
from fyralis.semantic_loop import InlineCodeSearchToolRequestV2, InlineSearchQuestions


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
    assert [item.breadth for item in calls] == ["focused", "focused"]


def test_private_mcp_exposes_evidence_scoped_v2_code_search_without_v1() -> None:
    requests: list[InlineCodeSearchToolRequestV2] = []
    receipts: list[dict[str, object]] = []
    source_text = "private source must not enter the receipt"

    def execute(value: InlineCodeSearchToolRequestV2) -> object:
        requests.append(value)
        return SimpleNamespace(
            model_dump=lambda **_: {
                "schema_version": "github-effective-code-context-v2",
                "repository_ids_searched": [501],
                "needs": [
                    {
                        "need_ordinal": 1,
                        "question": "What changed in retry handling?",
                        "evidence_count": 1,
                        "snapshot_kind": "pull_request_head_overlay",
                        "pull_number": 94,
                        "unmerged": True,
                        "excerpt_count": 1,
                        "truncated": False,
                        "unavailable_reason": None,
                    }
                ],
                "excerpts": [
                    {
                        "provider_repository_id": 501,
                        "repository_commit_sha": "a" * 40,
                        "code_generation_id": "gix_v1_" + "b" * 64,
                        "path": "src/retry.py",
                        "start_line": 10,
                        "end_line": 18,
                        "content_digest": hashlib.sha256(source_text.encode()).hexdigest(),
                        "text": source_text,
                        "matched_question_ordinals": [1],
                    }
                ],
                "total_excerpt_characters": len(source_text),
                "request_digest": "d" * 64,
                "result_digest": "e" * 64,
            }
        )

    with CodexSearchMcpServer(
        _callback([]),  # type: ignore[arg-type]
        execute_code_search_v2=execute,  # type: ignore[arg-type]
        code_receipt_sink=receipts.append,
        event_context={"semantic_run_id": "run-2", "provider_attempt_number": 3},
    ) as server:

        async def invoke() -> None:
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                tools = await session.list_tools()
                assert [item.name for item in tools.tools] == [
                    "search_memory",
                    "search_code_v2",
                ]
                result = await session.call_tool(
                    "search_code_v2",
                    {
                        "needs": [
                            {
                                "question": "What changed in retry handling?",
                                "evidence_handles": ["ev-pr-94"],
                            }
                        ]
                    },
                )
                assert not result.is_error
                rejected = await session.call_tool(
                    "search_code_v2",
                    {
                        "needs": [
                            {
                                "question": "unsafe",
                                "evidence_handles": ["ev-pr-94"],
                            }
                        ],
                        "repository_id": 999,
                    },
                )
                assert rejected.is_error

        asyncio.run(invoke())

    assert requests[0].needs[0].evidence_handles == ("ev-pr-94",)
    assert receipts[0]["code_tool_version"] == "search_code_v2"
    assert receipts[0]["code_excerpt_count"] == 1
    rendered = json.dumps(receipts)
    assert "ev-pr-94" not in rendered
    assert "What changed in retry handling?" not in rendered
    assert source_text not in rendered


def test_search_breadth_defaults_focused_and_can_expand_the_same_question() -> None:
    calls: list[InlineSearchQuestions] = []

    async def invoke(server: CodexSearchMcpServer) -> None:
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            focused = await session.call_tool("search_memory", {"questions": ["Atlas approval?"]})
            expanded = await session.call_tool(
                "search_memory",
                {"questions": ["Atlas approval?"], "breadth": "expanded"},
            )
            assert not focused.is_error
            assert not expanded.is_error

    with CodexSearchMcpServer(_callback(calls)) as server:  # type: ignore[arg-type]
        asyncio.run(invoke(server))

    assert [item.effective_breadth for item in calls] == ["focused", "expanded"]
    from fyralis.semantic_loop import SemanticExecutionConfig

    config = SemanticExecutionConfig()
    assert (config.search_max_results, config.search_max_characters) == (40, 40_000)
    assert calls[0].budget_limits(40, 40_000) == (16, 16_000)
    assert calls[1].budget_limits(40, 40_000) == (40, 40_000)
    assert calls[0].budget_limits(3, 5000) == (3, 5000)
    assert calls[1].budget_limits(3, 5000) == (3, 5000)
    old = InlineSearchQuestions(questions=("old receipt",))
    assert old.budget_limits(20, 20_000) == (20, 20_000)
    assert calls[0].question_keys() != calls[1].question_keys()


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
    assert len(results) == 2
    assert results[0]["result"] == {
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
def test_native_material_json_roundtrip_preserves_resumed_inquiry(tool, malformed, tmp_path):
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
    received = []

    def callback(payload):
        received.append(payload)
        return view

    callbacks = {tool: callback}
    journal = []
    with CodexSearchMcpServer(
        None, learning_pass_tools=callbacks, tool_result_sink=journal.append
    ) as server:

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
                    args["source_reads"] = ["jira://offline/DEMO-112"]
                result = await session.call_tool(tool, args)
                assert result.is_error == malformed, result
                recorded_args = next(e for e in journal if e["event"] == "learning_tool_arguments")
                recorded_result = next(e for e in journal if e["event"] == "learning_tool_result")
                assert recorded_args["arguments"]["seed_id"] == "seed"
                assert recorded_args["tool_call_ordinal"] == recorded_result["tool_call_ordinal"]
                assert recorded_args["mcp_session_id"] == recorded_result["mcp_session_id"]
                if tool == "search_state_history":
                    assert tuple(received[0]["source_reads"]) == ("jira://offline/DEMO-112",)
                if not malformed:
                    assert result.structured_content == view
                    assert result.content[0].text == "Learning result is in structuredContent."

        if not malformed:
            asyncio.run(invoke())
        else:
            args = {"seed_id": "seed"}
            if tool == "search_state_history":
                args.update(
                    questions=["Did responsibility persist?"],
                    source_reads=["jira://offline/DEMO-112"],
                )
            _assert_material_host_fault_aborts_client(server, tool, args, tmp_path)
            recorded_args = next(e for e in journal if e["event"] == "learning_tool_arguments")
            recorded_result = next(e for e in journal if e["event"] == "learning_tool_result")
            assert recorded_args["arguments"]["seed_id"] == "seed"
            assert recorded_args["tool_call_ordinal"] == recorded_result["tool_call_ordinal"]
            assert recorded_args["mcp_session_id"] == recorded_result["mcp_session_id"]
            if tool == "search_state_history":
                assert tuple(received[0]["source_reads"]) == ("jira://offline/DEMO-112",)


def _assert_material_host_fault_aborts_client(server, tool, arguments, tmp_path):
    """Invalid trusted DTOs must terminate before a model can receive repair feedback."""
    marker = tmp_path / "received-invalid-host-view"
    events = []
    code = """
import asyncio, json, os
from pathlib import Path
import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
async def run():
    async with (
        httpx2.AsyncClient(headers={"Authorization": "Bearer " + os.environ["TEST_TOKEN"]}) as http,
        streamable_http_client(os.environ["TEST_URL"], http_client=http) as streams,
        ClientSession(*streams) as sdk,
    ):
        await sdk.initialize()
        await sdk.call_tool(os.environ["TEST_TOOL"], json.loads(os.environ["TEST_ARGS"]))
        Path(os.environ["TEST_MARKER"]).touch()
asyncio.run(run())
"""
    started = time.monotonic()
    with pytest.raises(SemanticHostDefect, match="invalid host view"):
        _run_process(
            (sys.executable, "-c", code),
            "",
            tmp_path,
            15,
            child_environment={
                "TEST_TOKEN": server.token,
                "TEST_URL": server.url,
                "TEST_TOOL": tool,
                "TEST_ARGS": json.dumps(arguments),
                "TEST_MARKER": str(marker),
            },
            diagnostic_sink=events.append,
            abort=server.raise_if_host_defect,
        )
    assert time.monotonic() - started < 10
    assert not marker.exists()
    pid = next(event["pid"] for event in events if event["event"] == "process_started")
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


@pytest.mark.parametrize("publication_review", [False, True])
def test_registered_learning_submission_schema_is_exact_to_phase(publication_review):
    with CodexSearchMcpServer(
        None, learning_pass_tools={}, learning_pass_publication_review=publication_review
    ) as server:

        async def invoke():
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                tools = await session.list_tools()
                schema = next(
                    tool.input_schema["properties"]["result"]
                    for tool in tools.tools
                    if tool.name == "submit_learning_result"
                )
                expected = (
                    learning_publication_review_schema()
                    if publication_review
                    else learning_effect_schema()
                )
                assert schema == expected
                metadata = {
                    "decision": "review_inquiry_publication",
                    "novelty_reason": None,
                    "reuse_investigation_id": None,
                }
                ordinary = {"decision": "no_candidate", "reason": "Retain the evidence gap."}
                assert Draft202012Validator(schema).is_valid(metadata) == publication_review
                assert Draft202012Validator(schema).is_valid(ordinary) != publication_review

        asyncio.run(invoke())


def test_batch_identity_tools_use_resolvable_strict_schemas():
    calls = []
    receipts = []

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
        _callback([]),
        identity_batch_tools={"lookup": lookup, "apply": apply},
        tool_result_sink=receipts.append,
    ) as server:
        asyncio.run(exercise(server))
    assert receipts[0]["event"] == "identity_batch_lookup"
    assert receipts[0]["arguments"] == {
        "lookup": {"sources": [{"source": "S1", "names": ["Lantern"]}]}
    }
    assert receipts[0]["result"] == {"sources": []}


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
    assert receipts[0]["result"]["search"] == original["search"]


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
        _callback([]), lookup_goals=lookup, refresh_context=lambda: {"goals": ["goal-issued"]}
    ) as server:
        asyncio.run(exercise(server))
    assert len(calls) == 2


def test_cleanup_failure_preserves_primary_provider_failure(monkeypatch) -> None:
    server = CodexSearchMcpServer(_callback([]))

    def fail_close(**_):
        raise RuntimeError("MCP server failed to stop")

    monkeypatch.setattr(server, "close", fail_close)
    original = TimeoutError("provider deadline")
    server.__exit__(type(original), original, None)
    assert original.__notes__ == ["MCP cleanup also failed: MCP server failed to stop"]
    with pytest.raises(RuntimeError, match="MCP server failed to stop"):
        server.__exit__(None, None, None)


def test_provider_timeout_drains_active_mcp_callback_before_recovery() -> None:
    from threading import Event, Thread, Timer

    entered, release, finished = Event(), Event(), Event()
    events: list[dict[str, object]] = []

    def execute(value):
        entered.set()
        assert release.wait(15), "test must release its active callback"
        finished.set()
        return _callback([])(value)

    server = CodexSearchMcpServer(execute, event_sink=events.append).start()

    async def invoke():
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            await session.call_tool("search_memory", {"questions": ["Inspect the original"]})

    def client():
        with suppress(BaseException):
            asyncio.run(invoke())

    thread = Thread(target=client, daemon=True)
    thread.start()
    assert entered.wait(10)
    timer = Timer(6, release.set)
    timer.start()
    timeout = TimeoutError("provider deadline")
    try:
        server.__exit__(type(timeout), timeout, None)
        assert finished.is_set(), "recovery must not race its unfinished host callback"
        assert not getattr(timeout, "__notes__", ())
        assert events[-1]["event"] == "server_stopped"
    finally:
        release.set()
        timer.join()
        thread.join(5)
        if server._thread is not None:
            server.close()


def test_evidence_read_errors_are_actionable_safe_and_recorded():
    from fyralis.providers.evidence_navigation import EvidenceNavigation

    records = {"evidence": [{"handle": "h_visible", "content": "authorized source"}]}
    navigation = EvidenceNavigation(records, lambda: records)
    receipts = []
    events = []

    async def invoke(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            for arguments in (
                {"evidence": "secret unissued input"},
                {"reads": "secret malformed input"},
                {"reads": [{"evidence": "secret unissued input", "start": 0, "end": 1}]},
                {"reads": [{"evidence": "h_visible", "start": -1, "end": 999}]},
            ):
                result = await session.call_tool("read_evidence", arguments)
                assert (
                    result.is_error
                    or result.structured_content["error"] == "evidence_read_rejected"
                )
                assert "secret" not in json.dumps(result.model_dump())
                assert "authorized source" not in json.dumps(result.model_dump())
            valid = await session.call_tool(
                "read_evidence", {"reads": [{"evidence": "h_visible", "part": "start"}]}
            )
            assert not valid.is_error
            overlong = await session.call_tool(
                "read_evidence", {"reads": [{"evidence": "h_visible", "part": "full"}]}
            )
            assert not overlong.is_error
            assert overlong.structured_content["reads"][0]["end"] == len("authorized source")

    with CodexSearchMcpServer(
        _callback([]),
        identity_batch_tools={"lookup": lambda _: {}, "apply": lambda _: {}},
        evidence_navigation=navigation,
        tool_result_sink=receipts.append,
        event_sink=events.append,
    ) as server:
        asyncio.run(invoke(server))
    failures = [r for r in receipts if r["event"] == "evidence_read_rejected"]
    assert len(failures) == 4
    assert "secret" not in json.dumps(failures)
    assert "authorized source" not in json.dumps(failures)
