from __future__ import annotations

import hashlib
import hmac
import json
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
from pydantic import BeforeValidator, Field
from uvicorn import Config, Server

from fyralis.foundation import FyralisError
from fyralis.objects import IdentityModelOutput, IdentityValidationError
from fyralis.semantic_loop import InlineSearchExecutor, InlineSearchQuestions

_HOST = "127.0.0.1"
McpEventSink = Callable[[dict[str, object]], None]


def _identity_json_input(value: object) -> IdentityModelOutput:
    # MCP validates decoded Python dictionaries; the frozen contract's tuple fields
    # intentionally use JSON-mode validation for wire arrays, as the CLI adapter does.
    if isinstance(value, IdentityModelOutput):
        return value
    return IdentityModelOutput.model_validate_json(json.dumps(value))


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
        expected = {"search_memory": {"questions"}, "apply_identity_decisions": {"decisions"}}
        if params.name in expected and set(params.arguments or {}) != expected[params.name]:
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
        event_sink: McpEventSink | None = None,
        tool_result_sink: McpEventSink | None = None,
        event_context: dict[str, object] | None = None,
        apply_identity: Callable[[IdentityModelOutput], dict[str, object]] | None = None,
    ) -> None:
        self.token = secrets.token_urlsafe(32)
        self.token_environment_variable = f"FYRALIS_MCP_TOKEN_{secrets.token_hex(8).upper()}"
        self.session_id = f"mcp_{secrets.token_hex(12)}"
        self._execute_search = execute_search
        self._event_sink = event_sink
        self._tool_result_sink = tool_result_sink
        self._event_context = dict(event_context or {})
        self._execution_lock = Lock()
        self._call_ordinal = 0
        self._socket: socket.socket | None = None
        self._server: Server | None = None
        self._thread: Thread | None = None
        self._mcp = MCPServer(
            "fyralis-private-search",
            instructions=(
                "Authorized Fyralis investigation tools. Identity decisions are writes."
                if apply_identity is not None
                else "Read-only access to the current Fyralis semantic Search session."
            ),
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

        if apply_identity is not None:

            @self._mcp.tool(
                name="apply_identity_decisions",
                description=(
                    "Submit source-grounded identity decisions for the incoming source. "
                    "Accepted decisions create or bind Objects; this is a write, not Search. "
                    "Returns trusted Object handles and refreshed reconciliation context. "
                    "Use supplied source quotes; do not calculate offsets."
                ),
                structured_output=True,
            )
            def apply_identity_decisions(
                decisions: Annotated[IdentityModelOutput, BeforeValidator(_identity_json_input)],
            ) -> dict[str, object]:
                with self._execution_lock:
                    self._emit("identity_call_started")
                    try:
                        result = apply_identity(decisions)
                    except IdentityValidationError as error:
                        self._emit(
                            "identity_call_rejected", error_code="identity_validation_failed"
                        )
                        # These are source-contract errors from the trusted executor. Preserve
                        # the useful reason for repair; never turn rejection into acceptance.
                        return {"status": "rejected", "reason": str(error), "accepted": False}
                    self._emit("identity_call_completed", tool_result_digest=_digest(result))
                    self._emit_tool_result(
                        {"event": "identity_result", "result": result, **self._event_context}
                    )
                    return result

    @property
    def port(self) -> int:
        if self._socket is None:
            raise RuntimeError("MCP server has not started")
        return int(self._socket.getsockname()[1])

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


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
