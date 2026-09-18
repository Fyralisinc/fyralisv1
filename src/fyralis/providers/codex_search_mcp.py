from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import socket
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime
from threading import Lock, Thread
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.extension import Extension
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolRequestParams, CallToolResult, TextContent
from pydantic import BaseModel, ConfigDict, Field
from uvicorn import Config, Server

from fyralis.foundation import FyralisError
from fyralis.semantic_loop import (
    InlineCodeSearchExecutorV2,
    InlineCodeSearchToolRequestV2,
    InlineSearchExecutor,
    InlineSearchQuestions,
)

_HOST = "127.0.0.1"
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_COMMIT_SHA = re.compile(r"^[a-f0-9]{40}$")
_GENERATION_ID = re.compile(r"^gix_v1_[a-f0-9]{64}$")
McpEventSink = Callable[[dict[str, object]], None]


class _CodeSearchNeedArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    question: Annotated[str, Field(min_length=1, max_length=512)]
    evidence_handles: Annotated[list[str], Field(min_length=1, max_length=8)]


class _StrictSearchArguments(Extension):
    """Reject fields the SDK's generated function schema would otherwise ignore."""

    identifier = "dev.fyralis/private-search-strict-input"

    def __init__(self, rejected: Callable[[str], None]) -> None:
        self._rejected = rejected

    async def intercept_tool_call(
        self,
        params: CallToolRequestParams,
        ctx: ServerRequestContext[Any, Any],
        call_next: CallNext,
    ) -> HandlerResult:
        expected = {
            "search_memory": {"questions"},
            "search_code_v2": {"needs"},
        }.get(params.name)
        if expected is not None and set(params.arguments or {}) != expected:
            self._rejected(f"{params.name}_invalid_arguments")
            return CallToolResult(
                content=[TextContent(type="text", text=f"{params.name}_invalid_arguments")],
                is_error=True,
            )
        return await call_next(ctx)


class _BearerAuthApp:
    def __init__(
        self,
        app: Callable[..., Awaitable[None]],
        token: str,
        rejected: Callable[[str], None],
    ) -> None:
        self._app = app
        self._token = token
        self._rejected = rejected

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[..., Awaitable[dict[str, Any]]],
        send: Callable[..., Awaitable[None]],
    ) -> None:
        if scope.get("type") == "http":
            headers = {
                key.decode("latin-1").casefold(): value.decode("latin-1")
                for key, value in scope.get("headers", ())
            }
            supplied = headers.get("authorization", "")
            expected = f"Bearer {self._token}"
            if not hmac.compare_digest(supplied.encode(), expected.encode()):
                self._rejected("unauthorized")
                await send(
                    {
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [(b"content-type", b"application/json")],
                    }
                )
                await send(
                    {
                        "type": "http.response.body",
                        "body": b'{"error":"unauthorized"}',
                    }
                )
                return
        await self._app(scope, receive, send)


class CodexSearchMcpServer:
    """One loopback-only MCP Search gateway owned by one Codex provider session."""

    def __init__(
        self,
        execute_search: InlineSearchExecutor,
        *,
        execute_code_search_v2: InlineCodeSearchExecutorV2 | None = None,
        event_sink: McpEventSink | None = None,
        tool_result_sink: McpEventSink | None = None,
        code_receipt_sink: McpEventSink | None = None,
        event_context: dict[str, object] | None = None,
        maximum_code_searches: int = 2,
    ) -> None:
        if not 1 <= maximum_code_searches <= 4:
            raise ValueError("code Search call limit must be bounded")
        self.token = secrets.token_urlsafe(32)
        self.token_environment_variable = f"FYRALIS_MCP_TOKEN_{secrets.token_hex(8).upper()}"
        self.session_id = f"mcp_{secrets.token_hex(12)}"
        self._execute_search = execute_search
        self._execute_code_search_v2 = execute_code_search_v2
        self._event_sink = event_sink
        self._tool_result_sink = tool_result_sink
        self._code_receipt_sink = code_receipt_sink
        self._event_context = dict(event_context or {})
        self._execution_lock = Lock()
        self._call_ordinal = 0
        self._code_call_count = 0
        self._completed_code_call_count = 0
        self._maximum_code_searches = maximum_code_searches
        self._socket: socket.socket | None = None
        self._server: Server | None = None
        self._thread: Thread | None = None
        self._mcp = MCPServer(
            "fyralis-private-search",
            instructions="Read-only access to the current Fyralis semantic Search session.",
            extensions=[_StrictSearchArguments(self._reject)],
            log_level="ERROR",
        )

        @self._mcp.tool(
            name="search_memory",
            description=(
                "Search the authorized frozen Fyralis memory using one to four focused semantic "
                "questions. Authority, scope, limits, and ranking are fixed by Fyralis."
            ),
            structured_output=True,
        )
        def search_memory(
            questions: Annotated[
                tuple[Annotated[str, Field(min_length=1, max_length=1_000)], ...],
                Field(min_length=1, max_length=4),
            ],
        ) -> dict[str, object]:
            with self._execution_lock:
                self._call_ordinal += 1
                ordinal = self._call_ordinal
                started = time.monotonic()
                normalized = tuple(" ".join(item.split()) for item in questions)
                self._emit(
                    "tool_call_started",
                    tool_call_ordinal=ordinal,
                    questions=normalized,
                )
                try:
                    value = InlineSearchQuestions(questions=questions)
                    result = self._execute_search(value)
                    payload = result.model_dump(mode="json")
                    elapsed = max(0, round((time.monotonic() - started) * 1_000))
                    summary = _result_summary(payload)
                    self._emit(
                        "tool_call_completed",
                        tool_call_ordinal=ordinal,
                        questions=normalized,
                        elapsed_milliseconds=elapsed,
                        **summary,
                    )
                    self._emit_tool_result(
                        {
                            "event": "tool_result",
                            "mcp_session_id": self.session_id,
                            "tool_call_ordinal": ordinal,
                            "questions": normalized,
                            "result": payload,
                            **self._event_context,
                        }
                    )
                    return payload
                except (FyralisError, ValueError, RuntimeError) as error:
                    code = getattr(error, "code", None)
                    safe_code = code if isinstance(code, str) and code else "search_memory_rejected"
                    self._emit(
                        "tool_call_rejected",
                        tool_call_ordinal=ordinal,
                        questions=normalized,
                        elapsed_milliseconds=max(0, round((time.monotonic() - started) * 1_000)),
                        error_code=safe_code[:160],
                    )
                    raise ToolError(safe_code[:160]) from None

        if self._execute_code_search_v2 is not None:

            @self._mcp.tool(
                name="search_code_v2",
                description=(
                    "Search exact authorized default or unmerged pull-request code using one to "
                    "four focused needs. Each need must cite Evidence handles issued in this turn; "
                    "Fyralis—not question text—selects Repository and snapshot. Results are "
                    "supporting context, not canonical Evidence."
                ),
                structured_output=True,
            )
            def search_code_v2(
                needs: Annotated[
                    list[_CodeSearchNeedArguments],
                    Field(min_length=1, max_length=4),
                ],
            ) -> dict[str, object]:
                assert self._execute_code_search_v2 is not None
                value = InlineCodeSearchToolRequestV2.model_validate(
                    {"needs": [item.model_dump(mode="python") for item in needs]}, strict=False
                )
                normalized = tuple(" ".join(item.question.split()) for item in value.needs)
                return self._execute_code_tool(normalized, value)

    def _execute_code_tool(
        self,
        normalized_questions: tuple[str, ...],
        value: InlineCodeSearchToolRequestV2,
    ) -> dict[str, object]:
        with self._execution_lock:
            self._call_ordinal += 1
            ordinal = self._call_ordinal
            started = time.monotonic()
            if self._code_call_count >= self._maximum_code_searches:
                self._emit(
                    "code_tool_call_rejected",
                    tool_call_ordinal=ordinal,
                    code_tool_name="search_code_v2",
                    error_code="search_code_budget_exhausted",
                )
                raise ToolError("search_code_budget_exhausted")
            self._code_call_count += 1
            self._emit(
                "code_tool_call_started",
                tool_call_ordinal=ordinal,
                code_tool_name="search_code_v2",
                questions=normalized_questions,
            )
            try:
                assert self._execute_code_search_v2 is not None
                result = self._execute_code_search_v2(value)
                payload = result.model_dump(mode="json")
                if not isinstance(payload, dict):
                    raise ValueError("code search returned an invalid result")
                summary = _code_result_summary(payload)
                receipt_summary = dict(summary)
                receipt_summary["code_needs"] = _code_need_provenance(payload)
                receipt_summary["code_excerpts"] = _code_excerpt_provenance(payload)
                self._emit(
                    "code_tool_call_completed",
                    tool_call_ordinal=ordinal,
                    code_tool_name="search_code_v2",
                    questions=normalized_questions,
                    elapsed_milliseconds=max(0, round((time.monotonic() - started) * 1_000)),
                    **summary,
                )
                self._emit_code_receipt(ordinal, receipt_summary)
                self._completed_code_call_count += 1
                return payload
            except (FyralisError, ValueError, RuntimeError, OSError) as error:
                code = getattr(error, "code", None)
                safe_code = code if isinstance(code, str) and code else "search_code_v2_rejected"
                self._emit(
                    "code_tool_call_rejected",
                    tool_call_ordinal=ordinal,
                    code_tool_name="search_code_v2",
                    questions=normalized_questions,
                    elapsed_milliseconds=max(0, round((time.monotonic() - started) * 1_000)),
                    error_code=safe_code[:160],
                )
                raise ToolError(safe_code[:160]) from None

    @property
    def port(self) -> int:
        if self._socket is None:
            raise RuntimeError("MCP server has not started")
        return int(self._socket.getsockname()[1])

    @property
    def code_call_count(self) -> int:
        return self._completed_code_call_count

    @property
    def url(self) -> str:
        return f"http://{_HOST}:{self.port}/mcp"

    def start(self) -> CodexSearchMcpServer:
        if self._thread is not None:
            raise RuntimeError("MCP server already started")
        self._emit("server_starting")
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((_HOST, 0))
        listener.listen(128)
        self._socket = listener
        app = _BearerAuthApp(self._mcp.streamable_http_app(host=_HOST), self.token, self._reject)
        self._server = Server(
            Config(
                app,
                host=_HOST,
                port=self.port,
                log_level="error",
                access_log=False,
                lifespan="on",
                timeout_graceful_shutdown=2,
            )
        )
        self._thread = Thread(
            target=self._server.run,
            kwargs={"sockets": [listener]},
            name="fyralis-codex-search-mcp",
            daemon=True,
        )
        self._thread.start()
        if not self._server.started:
            for _ in range(500):
                if self._server.started or not self._thread.is_alive():
                    break
                self._thread.join(0.01)
        if not self._server.started:
            self.close(reason="readiness_failure")
            raise RuntimeError("MCP server failed to become ready")
        self._emit("server_ready", server_port=self.port)
        return self

    def close(self, *, reason: str = "provider_completed") -> None:
        self._emit("server_stopping", shutdown_reason=reason)
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(5)
            if self._thread.is_alive():
                raise RuntimeError("MCP server failed to stop")
        if self._socket is not None:
            self._socket.close()
        self._thread = None
        self._server = None
        self._socket = None
        self._emit("server_stopped", shutdown_reason=reason)

    def __enter__(self) -> CodexSearchMcpServer:
        return self.start()

    def __exit__(self, exc_type: object, *_: object) -> None:
        reason = "provider_completed" if exc_type is None else _shutdown_reason(exc_type)
        self.close(reason=reason)

    def _reject(self, code: str) -> None:
        self._emit("tool_call_rejected", error_code=code[:160])

    def _emit(self, event: str, **fields: object) -> None:
        if self._event_sink is None:
            return
        value = {
            "event": event,
            "observed_at": datetime.now(UTC).isoformat(),
            "mcp_session_id": self.session_id,
            **self._event_context,
            **fields,
        }
        with suppress(Exception):
            self._event_sink(value)

    def _emit_tool_result(self, value: dict[str, object]) -> None:
        if self._tool_result_sink is not None:
            with suppress(Exception):
                self._tool_result_sink(value)

    def _emit_code_receipt(self, ordinal: int, summary: dict[str, object]) -> None:
        if self._code_receipt_sink is None:
            return
        value = {
            "schema_version": "github-code-context-use-v4",
            "code_tool_version": "search_code_v2",
            "mcp_session_id": self.session_id,
            "tool_call_ordinal": ordinal,
            **self._event_context,
            **summary,
        }
        self._code_receipt_sink(value)


def _shutdown_reason(exc_type: object) -> str:
    name = getattr(exc_type, "__name__", "provider_failure")
    return "provider_timeout" if name == "CodexCliTimeout" else "provider_failure"


def _result_summary(payload: dict[str, object]) -> dict[str, object]:
    search = payload.get("search")
    if not isinstance(search, dict):
        return {"tool_result_digest": _digest(payload)}
    results = search.get("results")
    context = results if isinstance(results, dict) else {}
    handles: list[str] = []
    for key in (
        "resolved_objects",
        "source_context",
        "current_propositions",
        "historical_predecessors",
        "directly_affected_propositions",
        "visible_evidence",
    ):
        values = context.get(key)
        if not isinstance(values, list):
            continue
        for item in values:
            if isinstance(item, dict) and isinstance(item.get("handle"), dict):
                token = item["handle"].get("token")
                if isinstance(token, str):
                    handles.append(token)
    for key in ("evidence_candidates", "counterevidence_candidates"):
        values = context.get(key)
        if not isinstance(values, list):
            continue
        for item in values:
            if isinstance(item, dict) and isinstance(item.get("token"), str):
                handles.append(item["token"])
    needs = search.get("information_needs")
    coverage = []
    if isinstance(needs, list):
        coverage = [
            {
                "ordinal": item.get("ordinal"),
                "relevant_handle_count": len(item.get("relevant_handles", [])),
                "unavailable_pathways": item.get("unavailable_pathways", []),
                "omissions": item.get("omissions", []),
                "truncated": item.get("truncated", False),
            }
            for item in needs
            if isinstance(item, dict)
        ]
    return {
        "remaining_search_rounds": payload.get("remaining_search_rounds"),
        "new_result_count": search.get("new_result_count"),
        "new_evidence_count": len(context.get("visible_evidence", [])),
        "new_object_count": len(context.get("resolved_objects", [])),
        "new_source_count": len(context.get("source_context", [])),
        "new_handles": list(dict.fromkeys(handles)),
        "request_digest": payload.get("request_digest"),
        "search_result_digest": payload.get("result_digest"),
        "tool_result_digest": payload.get("tool_result_digest") or _digest(payload),
        "coverage": coverage,
    }


def _code_result_summary(payload: dict[str, object]) -> dict[str, object]:
    excerpts = payload.get("excerpts")
    repositories = payload.get("repository_ids_searched")
    return {
        "code_request_digest": payload.get("request_digest"),
        "code_result_digest": payload.get("result_digest") or _digest(payload),
        "code_excerpt_count": len(excerpts) if isinstance(excerpts, list) else 0,
        "code_repository_count": len(repositories) if isinstance(repositories, list) else 0,
        "code_excerpt_characters": payload.get("total_excerpt_characters", 0),
    }


def _code_need_provenance(payload: dict[str, object]) -> list[dict[str, object]]:
    needs = payload.get("needs")
    excerpts = payload.get("excerpts")
    if not isinstance(needs, list) or not 1 <= len(needs) <= 4:
        raise ValueError("V2 code context need provenance is missing")
    if not isinstance(excerpts, list):
        raise ValueError("V2 code context need provenance is missing")
    provenance: list[dict[str, object]] = []
    expected_excerpt_counts: list[int] = []
    for expected_ordinal, value in enumerate(needs, 1):
        if not isinstance(value, dict):
            raise ValueError("V2 code context need provenance is invalid")
        ordinal = value.get("need_ordinal")
        snapshot_kind = value.get("snapshot_kind")
        pull_number = value.get("pull_number")
        unmerged = value.get("unmerged")
        excerpt_count = value.get("excerpt_count")
        truncated = value.get("truncated")
        unavailable_reason = value.get("unavailable_reason")
        overlay = snapshot_kind == "pull_request_head_overlay"
        if (
            type(ordinal) is not int
            or ordinal != expected_ordinal
            or not isinstance(snapshot_kind, str)
            or snapshot_kind not in {"default_branch", "pull_request_head_overlay"}
            or type(unmerged) is not bool
            or unmerged != overlay
            or (overlay and (type(pull_number) is not int or pull_number < 1))
            or (not overlay and pull_number is not None)
            or type(excerpt_count) is not int
            or excerpt_count < 0
            or type(truncated) is not bool
            or (
                unavailable_reason is not None
                and (
                    not isinstance(unavailable_reason, str)
                    or unavailable_reason not in {"no_match", "budget_exhausted"}
                )
            )
            or (excerpt_count and unavailable_reason is not None)
            or (not excerpt_count and unavailable_reason is None)
        ):
            raise ValueError("V2 code context need provenance is invalid")
        provenance.append(
            {
                "need_ordinal": ordinal,
                "snapshot_kind": snapshot_kind,
                "pull_number": pull_number,
                "unmerged": unmerged,
                "excerpt_count": excerpt_count,
                "truncated": truncated,
                "unavailable_reason": unavailable_reason,
            }
        )
        expected_excerpt_counts.append(excerpt_count)
    observed_counts = {ordinal: 0 for ordinal in range(1, len(needs) + 1)}
    for excerpt in excerpts:
        if not isinstance(excerpt, dict):
            raise ValueError("V2 code context need provenance is invalid")
        matched = excerpt.get("matched_question_ordinals")
        if (
            not isinstance(matched, list)
            or not matched
            or matched != sorted(set(matched))
            or any(type(value) is not int or value not in observed_counts for value in matched)
        ):
            raise ValueError("V2 code context need provenance is invalid")
        for ordinal in matched:
            observed_counts[ordinal] += 1
    if any(
        observed_counts[ordinal] != expected
        for ordinal, expected in enumerate(expected_excerpt_counts, 1)
    ):
        raise ValueError("V2 code context need provenance is invalid")
    return provenance


def _code_excerpt_provenance(payload: dict[str, object]) -> list[dict[str, object]]:
    repositories = payload.get("repository_ids_searched")
    excerpts = payload.get("excerpts")
    request_digest = payload.get("request_digest")
    result_digest = payload.get("result_digest")
    total_characters = payload.get("total_excerpt_characters")
    if (
        payload.get("schema_version") != "github-effective-code-context-v2"
        or not isinstance(repositories, list)
        or not repositories
        or not isinstance(excerpts, list)
        or not isinstance(request_digest, str)
        or _SHA256.fullmatch(request_digest) is None
        or not isinstance(result_digest, str)
        or _SHA256.fullmatch(result_digest) is None
        or type(total_characters) is not int
        or total_characters < 0
    ):
        raise ValueError("V2 code context is missing provenance")
    repository_ids = set()
    for value in repositories:
        if type(value) is not int or value < 1:
            raise ValueError("V2 code context Repository provenance is invalid")
        repository_ids.add(value)
    if len(repository_ids) != len(repositories) or repositories != sorted(repository_ids):
        raise ValueError("V2 code context Repository provenance is duplicated")

    provenance: list[dict[str, object]] = []
    observed_characters = 0
    for value in excerpts:
        if not isinstance(value, dict):
            raise ValueError("V2 code excerpt provenance is invalid")
        repository_id = value.get("provider_repository_id")
        commit_sha = value.get("repository_commit_sha")
        generation_id = value.get("code_generation_id")
        path = value.get("path")
        start_line = value.get("start_line")
        end_line = value.get("end_line")
        content_digest = value.get("content_digest")
        text = value.get("text")
        if type(repository_id) is not int or repository_id not in repository_ids:
            raise ValueError("V2 code excerpt Repository provenance is invalid")
        if not isinstance(commit_sha, str) or _COMMIT_SHA.fullmatch(commit_sha) is None:
            raise ValueError("V2 code excerpt commit provenance is invalid")
        if not isinstance(generation_id, str) or _GENERATION_ID.fullmatch(generation_id) is None:
            raise ValueError("V2 code excerpt generation provenance is invalid")
        if not isinstance(path, str) or not path or len(path) > 4_096:
            raise ValueError("V2 code excerpt path provenance is invalid")
        if (
            type(start_line) is not int
            or type(end_line) is not int
            or start_line < 1
            or end_line < start_line
        ):
            raise ValueError("V2 code excerpt line provenance is invalid")
        if not isinstance(content_digest, str) or _SHA256.fullmatch(content_digest) is None:
            raise ValueError("V2 code excerpt digest provenance is invalid")
        if (
            not isinstance(text, str)
            or not text
            or hashlib.sha256(text.encode("utf-8")).hexdigest() != content_digest
        ):
            raise ValueError("V2 code excerpt content provenance is invalid")
        observed_characters += len(text)
        provenance.append(
            {
                "provider_repository_id": repository_id,
                "repository_commit_sha": commit_sha,
                "code_generation_id": generation_id,
                "path": path,
                "start_line": start_line,
                "end_line": end_line,
                "content_digest": content_digest,
            }
        )
    if observed_characters != total_characters:
        raise ValueError("V2 code excerpt character provenance is invalid")
    return provenance


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
