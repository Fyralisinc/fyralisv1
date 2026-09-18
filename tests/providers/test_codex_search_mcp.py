import asyncio
import hashlib
import json
import urllib.error
import urllib.request
from types import SimpleNamespace

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.semantic_loop import InlineCodeSearchToolRequestV2, InlineSearchQuestions


def _code_callback(calls: list[object]):
    def execute(value: object) -> object:
        calls.append(value)
        return SimpleNamespace(
            model_dump=lambda **_: {
                "schema_version": "github-code-context-result-v1",
                "repository_ids_searched": [501],
                "excerpts": [],
            }
        )

    return execute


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


def test_private_mcp_exposes_optional_code_search_with_strict_question_only_input() -> None:
    memory_calls: list[InlineSearchQuestions] = []
    code_calls: list[object] = []
    receipts: list[dict[str, object]] = []
    with CodexSearchMcpServer(
        _callback(memory_calls),  # type: ignore[arg-type]
        execute_code_search=_code_callback(code_calls),  # type: ignore[arg-type]
        code_receipt_sink=receipts.append,
        event_context={"semantic_run_id": "run-1"},
    ) as server:

        async def invoke() -> None:
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                tools = await session.list_tools()
                assert [item.name for item in tools.tools] == ["search_memory", "search_code"]
                result = await session.call_tool(
                    "search_code", {"questions": ["Where is checkpoint recovery implemented?"]}
                )
                assert not result.is_error
                rejected = await session.call_tool(
                    "search_code",
                    {"questions": ["unsafe"], "repository_id": 999},
                )
                assert rejected.is_error
                second = await session.call_tool(
                    "search_code", {"questions": ["Which tests cover checkpoint recovery?"]}
                )
                exhausted = await session.call_tool(
                    "search_code", {"questions": ["Which callers use checkpoint recovery?"]}
                )
                assert not second.is_error
                assert exhausted.is_error

        asyncio.run(invoke())

    assert len(code_calls) == 2
    assert len(receipts) == 2
    assert receipts[0] == {
        "schema_version": "github-code-context-use-v1",
        "mcp_session_id": receipts[0]["mcp_session_id"],
        "tool_call_ordinal": 1,
        "semantic_run_id": "run-1",
        "code_request_digest": None,
        "code_result_digest": receipts[0]["code_result_digest"],
        "code_excerpt_count": 0,
        "code_repository_count": 1,
        "code_excerpt_characters": 0,
    }
    assert "checkpoint recovery" not in json.dumps(receipts).casefold()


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
                        "retrieval_routes": ["lexical"],
                        "relationships": [],
                        "truncated": False,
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
                assert (
                    await session.call_tool(
                        "search_code_v2",
                        {
                            "needs": [
                                {
                                    "question": "unsafe nested scope",
                                    "evidence_handles": ["ev-pr-94"],
                                    "commit": "0" * 40,
                                }
                            ]
                        },
                    )
                ).is_error
                assert (
                    await session.call_tool(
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
                ).is_error

        asyncio.run(invoke())

    assert len(requests) == 1
    assert requests[0].needs[0].question == "What changed in retry handling?"
    assert requests[0].needs[0].evidence_handles == ("ev-pr-94",)
    assert receipts == [
        {
            "schema_version": "github-code-context-use-v3",
            "code_tool_version": "search_code_v2",
            "mcp_session_id": receipts[0]["mcp_session_id"],
            "tool_call_ordinal": 1,
            "semantic_run_id": "run-2",
            "provider_attempt_number": 3,
            "code_request_digest": "d" * 64,
            "code_result_digest": "e" * 64,
            "code_excerpt_count": 1,
            "code_repository_count": 1,
            "code_excerpt_characters": len(source_text),
            "code_excerpts": [
                {
                    "provider_repository_id": 501,
                    "repository_commit_sha": "a" * 40,
                    "code_generation_id": "gix_v1_" + "b" * 64,
                    "path": "src/retry.py",
                    "start_line": 10,
                    "end_line": 18,
                    "content_digest": hashlib.sha256(source_text.encode()).hexdigest(),
                }
            ],
        }
    ]
    rendered = json.dumps(receipts)
    assert "ev-pr-94" not in rendered
    assert source_text not in rendered


def test_v2_code_search_rejects_malformed_excerpt_provenance_before_receipt() -> None:
    receipts: list[dict[str, object]] = []
    source_text = "private source"

    def execute(_: InlineCodeSearchToolRequestV2) -> object:
        return SimpleNamespace(
            model_dump=lambda **_: {
                "schema_version": "github-effective-code-context-v2",
                "repository_ids_searched": [501],
                "excerpts": [
                    {
                        "provider_repository_id": 501,
                        "repository_commit_sha": "not-a-commit",
                        "code_generation_id": "gix_v1_" + "b" * 64,
                        "path": "src/retry.py",
                        "start_line": 10,
                        "end_line": 18,
                        "content_digest": hashlib.sha256(source_text.encode()).hexdigest(),
                        "text": source_text,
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
    ) as server:

        async def invoke() -> None:
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                result = await session.call_tool(
                    "search_code_v2",
                    {
                        "needs": [
                            {
                                "question": "What changed?",
                                "evidence_handles": ["ev-pr-94"],
                            }
                        ]
                    },
                )
                assert result.is_error

        asyncio.run(invoke())

    assert receipts == []


def test_private_mcp_rejects_competing_v1_and_v2_code_executors() -> None:
    with pytest.raises(ValueError, match="mutually exclusive"):
        CodexSearchMcpServer(
            _callback([]),  # type: ignore[arg-type]
            execute_code_search=_code_callback([]),  # type: ignore[arg-type]
            execute_code_search_v2=lambda _: SimpleNamespace(model_dump=lambda **_: {}),
        )


def test_code_search_fails_when_its_use_receipt_cannot_be_recorded() -> None:
    def fail_receipt(_: dict[str, object]) -> None:
        raise OSError("private filesystem detail")

    with CodexSearchMcpServer(
        _callback([]),  # type: ignore[arg-type]
        execute_code_search=_code_callback([]),  # type: ignore[arg-type]
        code_receipt_sink=fail_receipt,
    ) as server:

        async def invoke() -> None:
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                result = await session.call_tool(
                    "search_code", {"questions": ["Where is checkpoint recovery?"]}
                )
                assert result.is_error
                assert "private filesystem detail" not in str(result.content)

        asyncio.run(invoke())
