from __future__ import annotations

import copy
import hashlib
import hmac
import json
import secrets
import socket
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from contextvars import ContextVar
from datetime import UTC, datetime
from threading import Event, Lock, Thread
from typing import Annotated, Any, Literal, NoReturn, cast

from mcp.server import MCPServer
from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.extension import Extension
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolRequestParams, CallToolResult, TextContent
from pydantic import BeforeValidator, Field, WithJsonSchema
from uvicorn import Config, Server

from fyralis.foundation import FyralisError
from fyralis.objects import IdentityModelOutput, IdentityValidationError
from fyralis.providers import goal_wire
from fyralis.providers.assimilation_handles import AssimilationHandles, AssimilationReferenceError
from fyralis.providers.evidence_navigation import EvidenceNavigation, EvidenceReadError
from fyralis.providers.identity_batch import IdentityBatchLookup, IdentityWireBatchDecisions
from fyralis.providers.learning_material import MaterialContext, MaterialRead
from fyralis.providers.learning_wire import learning_hypothesis_schema
from fyralis.semantic_loop import (
    InlineSearchExecutor,
    InlineSearchQuestions,
    QualificationToolStop,
    SemanticHostDefect,
    ToolRejection,
)

NATIVE_TOOL_CALL_LIMIT = 32
_HOST = "127.0.0.1"
_LEARNING_PASS_TOOL_LIMIT = 4 * 32  # Four investigations, each with up to three Search rounds.
McpEventSink = Callable[[dict[str, object]], None]
# Per-request state propagates into the MCP synchronous handler thread.
_TOOL_REQUEST: ContextVar[dict[str, Any] | None] = ContextVar("fyralis_tool_request", default=None)

_AMENDMENT_INPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "description": "Use exactly one returned digest. Keep edits inside replacements.",
    "properties": {
        "digest": {"type": "string", "description": "Digest of a settled draft."},
        "repair_digest": {"type": "string", "description": "Digest of a rejected proposal."},
        "replacements": {
            "type": "array",
            "items": {
                "anyOf": [
                    {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "array",
                                "items": {"anyOf": [{"type": "string"}, {"type": "integer"}]},
                                "minItems": 1,
                                "maxItems": 8,
                                "description": (
                                    "Path segments, not a dotted string. Start with response, "
                                    "source_reviews, or identity_batch."
                                ),
                            },
                            "value": {},
                            "remove": {"type": "boolean", "const": True},
                        },
                        "required": ["path"],
                        "oneOf": [{"required": ["value"]}, {"required": ["remove"]}],
                        "additionalProperties": False,
                    },
                    {
                        "type": "object",
                        "properties": {
                            "object": {"type": "string"},
                            "belief_index": {"type": "integer", "minimum": 0},
                            "belief": {},
                        },
                        "required": ["object", "belief_index", "belief"],
                        "additionalProperties": False,
                    },
                    {
                        "type": "object",
                        "properties": {
                            "evidence": {"type": "string"},
                            "candidate_index": {"type": "integer", "minimum": 0},
                            "candidate": {},
                        },
                        "required": ["evidence", "candidate_index", "candidate"],
                        "additionalProperties": False,
                    },
                ]
            },
        },
    },
    "oneOf": [{"required": ["digest"]}, {"required": ["repair_digest"]}],
    "additionalProperties": False,
}


def _identity_json_input(value: object) -> IdentityModelOutput:
    # MCP validates decoded Python dictionaries; the frozen contract's tuple fields
    # intentionally use JSON-mode validation for wire arrays, as the CLI adapter does.
    if isinstance(value, IdentityModelOutput):
        return value
    return IdentityModelOutput.model_validate_json(json.dumps(value))


def _batch_input(value: Any) -> IdentityWireBatchDecisions:
    return IdentityWireBatchDecisions.model_validate_json(json.dumps(value))


def _batch_lookup_input(value: Any) -> IdentityBatchLookup:
    return IdentityBatchLookup.model_validate_json(json.dumps(value))


class _StrictSearchArguments(Extension):
    """Reject fields the SDK's generated function schema would otherwise ignore."""

    identifier = "dev.fyralis/private-search-strict-input"

    def __init__(
        self,
        rejected: Callable[..., None],
        observe: Callable[[str, HandlerResult, float], None],
        started: Callable[[CallToolRequestParams], None],
    ) -> None:
        self._rejected = rejected
        self._observe = observe
        self._started = started
        self.references: AssimilationHandles | None = None
        self.invalid_learning_submit: Callable[[object], dict[str, object]] | None = None
        self.pass_arguments: dict[str, set[str]] | None = None
        self.pass_calls = 0
        self.pass_tool_limit = NATIVE_TOOL_CALL_LIMIT
        self.result_label = "Learning result is in structuredContent."
        self.budget_label = "Learning pass tool budget exhausted"

    async def intercept_tool_call(
        self,
        params: CallToolRequestParams,
        ctx: ServerRequestContext[Any, Any],
        call_next: CallNext,
    ) -> HandlerResult:
        token = _TOOL_REQUEST.set(
            {
                "id": "tool_" + secrets.token_hex(12),
                "name": params.name,
                "rejected": False,
                "finished": False,
            }
        )
        try:
            self._started(params)
            return self._with_budget(await self._intercept(params, ctx, call_next))
        finally:
            _TOOL_REQUEST.reset(token)

    def _with_budget(self, response: HandlerResult) -> HandlerResult:
        if self.references is None or not isinstance(response, CallToolResult):
            return response
        return response.model_copy(
            update={
                "structured_content": {
                    **(response.structured_content or {}),
                    "tool_budget": {
                        "max_calls": self.pass_tool_limit,
                        "calls_used": min(self.pass_calls, self.pass_tool_limit),
                        "remaining_calls": max(0, self.pass_tool_limit - self.pass_calls),
                    },
                }
            }
        )

    async def _intercept(
        self,
        params: CallToolRequestParams,
        ctx: ServerRequestContext[Any, Any],
        call_next: CallNext,
    ) -> HandlerResult:
        expected = {
            "search_memory": {"questions"},
            "apply_identity_decisions": {"decisions"},
            "lookup_objects": {"names"},
            "search_state_history": {"questions"},
            "submit_learning_result": {"result"},
        }
        if self.pass_arguments is not None:
            self.pass_calls += 1
            if self.pass_calls > self.pass_tool_limit:
                self._rejected(
                    "tool_budget_exhausted",
                    {
                        "code": "tool_budget_exhausted",
                        "path": "/",
                        "message": self.budget_label,
                        "next_action": "Finish using issued context; no tool calls remain.",
                    },
                )
                return CallToolResult(
                    content=[TextContent(type="text", text=self.budget_label)],
                    structured_content={
                        "code": "tool_budget_exhausted",
                        "next_action": "Finish using issued context; no tool calls remain.",
                    },
                    is_error=True,
                )
            expected = self.pass_arguments
        supplied = set(params.arguments or {})
        required = expected.get(params.name, set())
        optional = {
            "search_memory": {"breadth"},
        }.get(params.name, set())
        invalid = params.name in expected and not (required <= supplied <= required | optional)
        if invalid:
            feedback = {
                "code": f"{params.name}_invalid_arguments",
                "path": "/",
                "missing_fields": sorted(required - supplied),
                "unexpected_fields": sorted(supplied - required - optional),
                "next_action": (
                    "Supply the required fields and remove unexpected fields; keep "
                    "authority and scope host-owned."
                ),
            }
            self._rejected(f"{params.name}_invalid_arguments", feedback)
            if params.name == "submit_learning_result" and self.invalid_learning_submit is not None:
                result = self.invalid_learning_submit(params.arguments)
                return CallToolResult(
                    content=[
                        TextContent(
                            type="text",
                            text=self.result_label
                            if self.pass_arguments is not None
                            else json.dumps(result),
                        )
                    ],
                    structured_content=result,
                )
            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text=json.dumps(feedback),
                    )
                ],
                is_error=True,
            )
        started = time.monotonic()
        original = params.arguments
        try:
            if self.references is not None:
                params.arguments = self.references.decode(original or {})
            response = await call_next(ctx)
        except AssimilationReferenceError as error:
            self._rejected(error.feedback["code"], error.feedback)
            response = CallToolResult(
                content=[TextContent(type="text", text=json.dumps(error.feedback))],
                structured_content=error.feedback,
                is_error=True,
            )
        finally:
            params.arguments = original
        response = self._with_budget(response)
        if self.references is not None and isinstance(response, CallToolResult):
            payload = response.structured_content
            if payload is not None:
                # Rejections may describe bad references but cannot issue them.
                encode = (
                    self.references.display
                    if response.is_error or payload.get("error") or payload.get("code")
                    else self.references.issue
                )
                payload = encode(payload)
                response = response.model_copy(
                    update={
                        "structured_content": payload,
                        "content": [
                            TextContent(type="text", text="Result is in structuredContent.")
                        ],
                    }
                )
        if (
            params.name == "read_evidence"
            and isinstance(response, CallToolResult)
            and response.is_error
        ):
            response = response.model_copy(
                update={
                    "content": [
                        TextContent(
                            type="text",
                            text=(
                                "read_evidence requires reads with an issued evidence handle "
                                "and integer "
                                "start/end character offsets. Check navigation before retrying."
                            ),
                        )
                    ],
                }
            )
        self._observe(params.name, response, time.monotonic() - started)
        if (
            (self.pass_arguments is not None or params.name == "search_memory")
            and isinstance(response, CallToolResult)
            and not response.is_error
            and response.structured_content is not None
        ):
            # Native clients receive the typed material once, not duplicated as JSON text.
            label = (
                "Search result is in structuredContent. Merge context_delta when present."
                if params.name == "search_memory"
                else self.result_label
            )
            if response.structured_content.get("context_delta") == {}:
                label += " No context changes; retain all previously issued State and Evidence."
            if (
                params.name == "search_memory"
                and response.structured_content.get("remaining_search_rounds") == 0
            ):
                label += " No Search rounds remain; finish using issued context."
            response = response.model_copy(
                update={"content": [TextContent(type="text", text=label)]}
            )
        return response


def _reconciliation_search_view(payload: dict[str, Any]) -> dict[str, Any]:
    """Deliver canonical State/Evidence once; retain full Search receipts on the server."""
    view = {"context_delta": payload["context_delta"], **payload}
    search = payload.get("search")
    if isinstance(search, dict) and isinstance(search.get("results"), dict):
        # The initial reconciliation packet plus merged deltas already supplies these
        # exact sources and Objects. Keep ranking, coverage, propositions and identity IDs.
        view["search"] = {
            **search,
            "results": {
                key: value
                for key, value in search["results"].items()
                if key not in {"visible_evidence", "resolved_objects"}
            },
        }
        # Keep source metadata absent from the reconciliation renderer (for example
        # native authors, document headings and locators), without another body copy.
        repeated = {
            "content",
            "surface",
            "source_handle",
            "signal_type",
            "recorded_at",
            "source_item_key",
            "revision_key",
            "predecessor_revision_key",
            "quality_flags",
            "author_object_handle",
            "bound_object_handles",
            "references",
            "parent_item_id",
        }
        view["search"]["results"]["source_metadata"] = [
            {
                key: value
                for key, value in item.items()
                if key not in repeated and value is not None and value != []
            }
            for item in search["results"].get("visible_evidence", [])
        ]
    return view


class _BearerAuthApp:
    def __init__(
        self,
        app: Callable[..., Awaitable[None]],
        token: str,
        rejected: Callable[[str], None],
        response_bytes: Callable[[int], None],
    ) -> None:
        self._response_bytes = response_bytes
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

        async def measured_send(message: dict[str, Any]) -> None:
            await send(message)
            if message.get("type") == "http.response.body":
                self._response_bytes(len(message.get("body", b"")))

        await self._app(scope, receive, measured_send)


class CodexSearchMcpServer:
    """One loopback-only MCP Search gateway owned by one Codex provider session."""

    def __init__(
        self,
        execute_search: InlineSearchExecutor | None,
        *,
        refresh_context: Callable[[], dict[str, Any]] | None = None,
        evidence_navigation: EvidenceNavigation | None = None,
        read_document_sections: Callable[[tuple[str, ...]], dict[str, Any]] | None = None,
        event_sink: McpEventSink | None = None,
        tool_result_sink: McpEventSink | None = None,
        event_context: dict[str, object] | None = None,
        apply_identity: Callable[[IdentityModelOutput], dict[str, object]] | None = None,
        lookup_identity: Callable[[tuple[str, ...]], dict[str, object]] | None = None,
        learning_search: Callable[[tuple[str, ...]], dict[str, object]] | None = None,
        submit_learning: Callable[[object], dict[str, object]] | None = None,
        learning_pass_tools: dict[str, Callable[[dict[str, Any]], dict[str, object]]] | None = None,
        discovery_schema: dict[str, object] | None = None,
        identity_batch_tools: dict[str, Callable[..., dict[str, object]]] | None = None,
        state_review_tools: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] | None = None,
        lookup_investigations: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        lookup_goals: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        goal_lookup_batch_enabled: bool = False,
        stop_on_rejection: bool = False,
        references: AssimilationHandles | None = None,
    ) -> None:
        if identity_batch_tools is not None and any(
            x is not None
            for x in (apply_identity, lookup_identity, learning_search, learning_pass_tools)
        ):
            raise ValueError("shared batch owns its identity tool surface")
        if lookup_identity is not None and apply_identity is None:
            raise ValueError("identity lookup requires the identity session")
        if learning_pass_tools is not None:
            if any(
                item is not None
                for item in (execute_search, apply_identity, learning_search, submit_learning)
            ):
                raise ValueError("Learning pass owns its separate four-tool surface")
        elif learning_search is not None or submit_learning is not None:
            if (
                learning_search is None
                or submit_learning is None
                or execute_search is not None
                or apply_identity is not None
            ):
                raise ValueError("Learning requires its own Search and submission tools only")
        elif execute_search is None:
            raise ValueError("Search executor is required")
        self.token = secrets.token_urlsafe(32)
        self.token_environment_variable = f"FYRALIS_MCP_TOKEN_{secrets.token_hex(8).upper()}"
        self.session_id = f"mcp_{secrets.token_hex(12)}"
        self._navigation = evidence_navigation
        self._refresh_context = refresh_context
        self._execute_search = execute_search
        self._event_sink = event_sink
        self._tool_result_sink = tool_result_sink
        self._event_context = dict(event_context or {})
        self._execution_lock = Lock()
        self._host_defect: SemanticHostDefect | QualificationToolStop | None = None
        self._stop_on_rejection = stop_on_rejection
        self._closed = Event()
        self._call_ordinal = 0
        self._delivered_definitions: set[str] = set()
        self._socket: socket.socket | None = None
        self._server: Server | None = None
        self._thread: Thread | None = None
        strict_arguments = _StrictSearchArguments(
            self._reject, self._observe_tool_result, self._record_tool_request
        )
        strict_arguments.references = references
        self._mcp = MCPServer(
            "fyralis-private-search",
            instructions=(
                "Authorized State/source Search and trusted Learning submission."
                if learning_search is not None or learning_pass_tools is not None
                else "Authorized Fyralis investigation tools. Identity decisions are writes."
                if apply_identity is not None
                else "Read-only access to the current Fyralis semantic Search session."
            ),
            extensions=[strict_arguments],
            log_level="ERROR",
        )

        self._register_search(execute_search)

        self._register_identity_batch(identity_batch_tools, strict_arguments)

        if (
            state_review_tools is not None
            or lookup_investigations is not None
            or lookup_goals is not None
        ):
            if state_review_tools is not None and (
                learning_search is not None or learning_pass_tools is not None
            ):
                raise ValueError("State review belongs to Assimilation")
            if strict_arguments.pass_arguments is None:
                strict_arguments.pass_arguments = {"search_memory": {"questions"}}
                if apply_identity is not None:
                    strict_arguments.pass_arguments["apply_identity_decisions"] = {"decisions"}
                if lookup_identity is not None:
                    strict_arguments.pass_arguments["lookup_objects"] = {"names"}
            if learning_search is None and learning_pass_tools is None:
                strict_arguments.result_label = "Trusted review result is in structuredContent."
                strict_arguments.budget_label = "Assimilation conversation tool budget exhausted"

        if evidence_navigation is not None:
            if strict_arguments.pass_arguments is None:
                raise ValueError("Evidence navigation requires the shared review surface")
            strict_arguments.pass_arguments["read_evidence"] = {"reads"}

            @self._mcp.tool(
                name="read_evidence",
                structured_output=True,
                description="Read original character ranges from issued Evidence. "
                "An end beyond the record is capped; a start beyond it returns end_of_record. "
                "Batch independent reads; expand ranges as needed. Access is rechecked.",
            )
            def read_evidence(reads: list[dict[str, Any]]) -> dict[str, Any]:
                with self._execution_lock:
                    try:
                        result = evidence_navigation.read(reads)
                    except ValueError as error:
                        # Bounds are disclosed only by EvidenceReadError after fresh
                        # authorization. Other failures must not reveal cached source data.
                        result = {
                            "error": "evidence_read_rejected",
                            **(
                                error.feedback
                                if isinstance(error, EvidenceReadError)
                                else {
                                    "code": "evidence_read_unavailable",
                                    "path": "/reads",
                                    "message": str(error),
                                    "next_action": (
                                        "Use only currently issued authorized Evidence"
                                        " and the read_evidence schema. Refresh "
                                        "changed context before retrying."
                                    ),
                                }
                            ),
                        }
                        self._emit_tool_result(
                            {
                                "event": "evidence_read_rejected",
                                "result": result,
                                **self._event_context,
                            }
                        )
                        return result
                    self._emit_tool_result(
                        {"event": "evidence_read", "result": result, **self._event_context}
                    )
                    return result

        if read_document_sections is not None:
            assert strict_arguments.pass_arguments is not None
            strict_arguments.pass_arguments["read_document_sections"] = {"evidence"}

            @self._mcp.tool(
                name="read_document_sections",
                structured_output=True,
                description=(
                    "Read full authorized immediate previous/next document sections "
                    "for one to eight issued Evidence handles. Same frozen revision; "
                    "no Search round consumed. Merge context_delta. Empty neighbors do"
                    " not prove document completeness."
                ),
            )
            def document_sections(
                evidence: Annotated[list[str], Field(min_length=1, max_length=8)],
            ) -> dict[str, Any]:
                with self._execution_lock:
                    try:
                        return read_document_sections(tuple(evidence))
                    except SemanticHostDefect as error:
                        self._abort_host_defect(error)
                    except (FyralisError, ValueError) as error:
                        return {
                            "error": "document_read_rejected",
                            "code": getattr(error, "code", "document_read_unavailable"),
                            "path": "/evidence",
                            "message": (
                                "Document continuation requires currently issued, "
                                "authorized Evidence in the frozen revision."
                            ),
                            "next_action": (
                                "Use unique issued Evidence handles. If access or the "
                                "snapshot changed, refresh the run; do not guess "
                                "section handles."
                            ),
                        }

        self._register_state_review(state_review_tools, strict_arguments)

        self._register_investigations(lookup_investigations, strict_arguments)
        self._register_goals(lookup_goals, strict_arguments, goal_lookup_batch_enabled)

        self._register_identity_lookup(lookup_identity)

        self._register_identity_submission(apply_identity)

        self._register_learning_hypothesis(learning_search, submit_learning, strict_arguments)

        self._register_learning_pass(learning_pass_tools, discovery_schema, strict_arguments)

        if lookup_investigations is not None:
            assert strict_arguments.pass_arguments is not None
            strict_arguments.pass_arguments["lookup_investigations"] = {"query"}

    def _register_search(
        self,
        execute_search: InlineSearchExecutor | None,
    ) -> None:
        if execute_search is not None:

            @self._mcp.tool(
                name="search_memory",
                description=(
                    "Search the authorized frozen Fyralis memory using one to four "
                    "focused semantic "
                    "questions. Merge context_delta into prior context first when present: "
                    "it supplies existing State questions and Evidence for reconciliation. "
                    "Search metadata retains coverage and omissions. Authority, scope, limits, "
                    "and ranking are fixed by Fyralis. The default focused page is up to eight "
                    "results and 8,000 source characters. Set breadth to expanded only when the "
                    "focused page is insufficient; an expanded repeat of the same question is "
                    "allowed and returns only newly issued context. Respect "
                    "remaining_search_rounds; when it is zero, finish with issued context."
                ),
                structured_output=True,
            )
            def search_memory(
                questions: Annotated[
                    tuple[Annotated[str, Field(min_length=1, max_length=1_000)], ...],
                    Field(min_length=1, max_length=4),
                ],
                breadth: Literal["focused", "expanded"] = "focused",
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
                        value = InlineSearchQuestions(questions=questions, breadth=breadth)
                        assert self._execute_search is not None
                        result = self._execute_search(value)
                        payload = result.model_dump(mode="json")
                        if self._navigation is not None:
                            self._navigation.questions = questions
                        if self._refresh_context is not None:
                            payload["context_delta"] = self._refresh_context()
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
                        return (
                            _reconciliation_search_view(payload)
                            if self._refresh_context is not None
                            else payload
                        )
                    except SemanticHostDefect as error:
                        self._abort_host_defect(error)
                    except ToolRejection as error:
                        if error.code == "search_budget_exhausted":
                            # A spent allowance is a normal terminal state. A further Search
                            # cannot issue context, but the model can still finish this call.
                            exhausted = {
                                **error.feedback,
                                "status": "exhausted",
                                "remaining_search_rounds": 0,
                            }
                            self._emit("search_allowance_exhausted", tool_call_ordinal=ordinal)
                            self._finish_tool_request("completed", result=exhausted)
                            return exhausted
                        self._emit(
                            "tool_call_rejected",
                            tool_call_ordinal=ordinal,
                            error_code=error.code,
                            feedback=error.feedback,
                        )
                        self._finish_tool_request("rejected", result=error.feedback)
                        self._stop_for_rejection(error.code)
                        raise ToolError(json.dumps(error.feedback)) from None
                    except (FyralisError, ValueError, RuntimeError) as error:
                        code = getattr(error, "code", None)
                        safe_code = (
                            code if isinstance(code, str) and code else "search_memory_rejected"
                        )
                        self._emit(
                            "tool_call_rejected",
                            tool_call_ordinal=ordinal,
                            questions=normalized,
                            elapsed_milliseconds=max(
                                0, round((time.monotonic() - started) * 1_000)
                            ),
                            error_code=safe_code[:160],
                        )
                        known = {
                            "search_budget_exhausted": (
                                "No Search rounds remain. Finish using issued context; do "
                                "not retry Search."
                            ),
                            "search_question_budget_exhausted": (
                                "Too many questions. Submit at most four focused questions."
                            ),
                            "duplicate_search_question": (
                                "This question and breadth were already searched. Use its "
                                "previous result or expand a focused page."
                            ),
                            "search_not_allowed": (
                                "Search is unavailable in this turn. Use the issued context."
                            ),
                        }
                        self._finish_tool_request(
                            "rejected",
                            result={
                                "code": safe_code[:160],
                                "path": "/questions",
                                "message": known.get(
                                    safe_code,
                                    "Search could not complete because of a host failure.",
                                ),
                                "next_action": (
                                    "Do not repeat the failed call unchanged. Preserve"
                                    " the current proposal."
                                ),
                            },
                        )
                        self._stop_for_rejection(safe_code[:160])
                        raise ToolError(
                            json.dumps(
                                {
                                    "code": safe_code[:160],
                                    "path": "/questions",
                                    "message": known.get(
                                        safe_code,
                                        "Search could not complete because of a host failure.",
                                    ),
                                    "next_action": (
                                        "Do not repeat the failed call unchanged. Preserve the "
                                        "current proposal."
                                    ),
                                }
                            )
                        ) from None

    def _register_identity_batch(
        self,
        identity_batch_tools: dict[str, Callable[..., dict[str, object]]] | None,
        strict_arguments: _StrictSearchArguments,
    ) -> None:
        if identity_batch_tools is not None:
            strict_arguments.result_label = "Identity batch result is in structuredContent."
            strict_arguments.budget_label = "Shared conversation tool budget exhausted"
            strict_arguments.pass_arguments = {
                "search_memory": {"questions"},
                "lookup_objects": {"lookup"},
            }
            if "apply" in identity_batch_tools:
                strict_arguments.pass_arguments["apply_identity_decisions"] = {"batch"}
            if "resolve" in identity_batch_tools:
                strict_arguments.pass_arguments["resolve_and_read"] = {"batch"}

                @self._mcp.tool(
                    name="resolve_and_read",
                    structured_output=True,
                    description=(
                        "Check all tentative identity decisions together and read their relevant "
                        "State/Goals before finalizing. Nothing is published. Use finish:true; "
                        "each call replaces the whole tentative plan. Merge context_delta."
                    ),
                )
                def resolve_and_read_batch(
                    batch: Annotated[IdentityWireBatchDecisions, BeforeValidator(_batch_input)],
                ) -> dict[str, object]:
                    with self._execution_lock:
                        try:
                            result = identity_batch_tools["resolve"](batch)
                        except SemanticHostDefect as error:
                            self._abort_host_defect(error)
                        except (ValueError, TypeError) as error:
                            result = {"status": "rejected", "message": str(error)}
                        if result.get("status") == "rejected":
                            result = {
                                "code": "identity_resolution_invalid",
                                "path": "/batch",
                                "next_action": "Correct the indicated source decisions and submit "
                                "the complete tentative plan with finish:true; "
                                "no choices were published.",
                                **result,
                            }
                        self._emit_tool_result(
                            {
                                "event": "identity_batch_resolved",
                                "arguments": {"batch": batch.model_dump(mode="json")},
                                "result": result,
                                **self._event_context,
                            }
                        )
                        return result

            @self._mcp.tool(
                name="lookup_objects",
                structured_output=True,
                description="Look up names for multiple incoming sources. Repeat incomplete names "
                "to receive further candidates; previously returned candidates remain usable. "
                "Merge context_delta before deciding changes or no change: exact name matches "
                "can expose existing State and Goals.",
            )
            def lookup_objects_batch(
                lookup: Annotated[IdentityBatchLookup, BeforeValidator(_batch_lookup_input)],
            ) -> dict[str, object]:
                with self._execution_lock:
                    result = identity_batch_tools["lookup"](lookup)
                    if self._refresh_context is not None and "context_delta" not in result:
                        result = {**result, "context_delta": self._refresh_context()}
                    self._emit_tool_result(
                        {
                            "event": "identity_batch_lookup",
                            "arguments": {"lookup": lookup.model_dump(mode="json")},
                            "result": result,
                            **self._event_context,
                        }
                    )
                    return result

            if "apply" in identity_batch_tools:

                @self._mcp.tool(
                    name="apply_identity_decisions",
                    structured_output=True,
                    description=(
                        "Apply identities in source order. Finish records untouched omitted no-ops "
                        "and issues State context. Read and merge structuredContent.context_delta "
                        "before deciding changes or no change. Once state_ready is true, do not "
                        "finish again to read State; an empty delta retains earlier context."
                    ),
                )
                def apply_identity_batch(
                    batch: Annotated[IdentityWireBatchDecisions, BeforeValidator(_batch_input)],
                ) -> dict[str, object]:
                    with self._execution_lock:
                        try:
                            result = identity_batch_tools["apply"](batch)
                        except SemanticHostDefect as error:
                            self._abort_host_defect(error)
                        self._emit_tool_result(
                            {
                                "event": "identity_batch_result",
                                "result": result,
                                **self._event_context,
                            }
                        )
                        return result

    def _register_state_review(
        self,
        state_review_tools: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] | None,
        strict_arguments: _StrictSearchArguments,
    ) -> None:
        if state_review_tools is not None:
            assert strict_arguments.pass_arguments is not None
            strict_arguments.pass_arguments.update(
                {
                    "stage_state_changes": {"submission"},
                    "amend_state_changes": {"amendment"},
                    "read_state_draft": {"query"},
                }
            )

            def review_result(operation: str, value: dict[str, Any]) -> dict[str, object]:
                with self._execution_lock:
                    # Keep submitted decisions in the opt-in diagnostic receipt, not the
                    # model-visible response or content-free lifecycle event stream.
                    arguments = copy.deepcopy(value) if self._tool_result_sink is not None else None
                    try:
                        result = state_review_tools[operation](value)
                    except SemanticHostDefect as error:
                        self._abort_host_defect(error)
                    except (ValueError, TypeError, KeyError) as error:
                        result = {"status": "rejected", "reason": str(error)}
                    self._emit_tool_result(
                        {
                            "event": "state_review_" + operation,
                            "arguments": {
                                "submission" if operation == "stage" else "amendment": arguments
                            },
                            "result": result,
                            **self._event_context,
                        }
                    )
                    return result

            @self._mcp.tool(
                name="stage_state_changes",
                structured_output=True,
                description="Stage the complete proposed final submission without publishing. "
                "Mechanically validate issued references and operations; no semantic re-review. "
                "After rejection, amend the pending proposal instead of staging it again.",
            )
            def stage_state_changes(submission: dict[str, Any]) -> dict[str, object]:
                return review_result("stage", submission)

            @self._mcp.tool(
                name="read_state_draft",
                structured_output=True,
                description="Read pending unpublished proposal and feedback. Empty query returns "
                "the full proposal after recovery. Historical drafts permit source-row selection. "
                "Grants no authority.",
            )
            def read_state_draft(query: dict[str, Any]) -> dict[str, object]:
                return review_result("read", query)

            @self._mcp.tool(
                name="amend_state_changes",
                structured_output=True,
                description="Amend named proposal paths with digest (accepted) or repair_digest "
                "(rejected). Put edits in replacements with path as an array of segments, "
                "not a dotted string or top-level path/value. A settled result returns "
                "a draft_digest for finalization.",
            )
            def amend_state_changes(
                amendment: Annotated[dict[str, Any], WithJsonSchema(_AMENDMENT_INPUT_SCHEMA)],
            ) -> dict[str, object]:
                return review_result("amend", amendment)

    def _register_goals(
        self,
        lookup_goals: Callable[[dict[str, Any]], dict[str, Any]] | None,
        strict_arguments: _StrictSearchArguments,
        batch_enabled: bool,
    ) -> None:
        if lookup_goals is None:
            return
        assert strict_arguments.pass_arguments is not None
        strict_arguments.pass_arguments["lookup_goals"] = {"query"}

        register = self._mcp.tool(
            name="lookup_goals",
            structured_output=True,
            description="Read-only bounded Goal catalog or target-history lookup. Query has owner "
            "(issued Object handle or null), objects (issued Object handles), goal (issued Goal "
            "handle or null), limit (1..32). Continue a page with query={cursor:<returned token>} "
            "only; the host restores the original scope and page size. Redundant filters cannot "
            "change a continuation's scope. "
            "Supply owner, objects or goal for scope; omitted other fields use defaults. "
            "History uses goal only. Catalog uses either owner or objects, never both. "
            "For a focused Object read use objects alone; owner lists that owner's Goals."
            + (
                " Batch independent scopes as query={queries:[query,...]} (1..8). Results follow "
                "query order, with one context refresh. Eight is a per-call limit, not a "
                "session query limit. Batch independent queries together; dependent follow-ups "
                "are allowed. Each batch spends one shared tool call. Use only handles and "
                "cursors already "
                "issued before this call; obtain a page before requesting its next cursor. "
                "If any query rejects, no new lookup receipts are saved; fix it and retry "
                "the batch."
                if batch_enabled
                else ""
            ),
        )

        def lookup_goals_tool(query: dict[str, Any]) -> dict[str, object]:
            with self._execution_lock:
                try:
                    if "queries" in query and not batch_enabled:
                        raise ValueError("Goal lookup batching is unavailable in this session")
                    result = lookup_goals(query)
                    if self._refresh_context is not None and "context_delta" not in result:
                        # The page already contains its Goals and history. The
                        # cumulative lookup receipts in the refreshed packet
                        # repeat every previously delivered page on each call.
                        delta = self._refresh_context()
                        result = {
                            **result,
                            "context_delta": {
                                key: value
                                for key, value in delta.items()
                                if key != "goal_lookup_results"
                            },
                        }
                except (ValueError, TypeError, KeyError) as error:
                    reason = str(error)
                    instruction = (
                        "Use only currently issued handles and a cursor returned "
                        "for the exact scope."
                    )
                    if "goal_lookup_cursor_not_issued" in reason:
                        instruction = (
                            "This token was not returned as a next_cursor in this session. "
                            "Copy a returned next_cursor and send only {cursor: token}; "
                            "or start a fresh owner/objects query without a cursor."
                        )
                    elif reason == "goal_lookup_character_budget_exhausted":
                        instruction = (
                            "Goal text allowance is exhausted for this session. "
                            "Finish using already issued context."
                        )
                    elif reason == "goal_lookup_budget_exhausted":
                        instruction = (
                            "The staged Goal lookup allowance is exhausted. "
                            "Finish using already issued context."
                        )
                    elif reason in (
                        "goal_lookup_batch_requires_1_to_8_queries",
                        "Goal lookup batch requires 1..8 queries",
                    ):
                        instruction = (
                            "Send 1-8 queries in this call; put any remaining independent "
                            "queries in a later call."
                        )
                    result = {
                        "status": "rejected",
                        "code": reason,
                        "reason": reason,
                        "instruction": instruction,
                    }
                self._emit_tool_result(
                    {"event": "goal_lookup_result", "result": result, **self._event_context}
                )
                return result

        lookup_goals_tool.__annotations__["query"] = Annotated[
            dict[str, Any], WithJsonSchema(goal_wire.native_lookup_schema(batch_enabled))
        ]
        register(lookup_goals_tool)

    def _register_investigations(
        self,
        lookup_investigations: Callable[[dict[str, Any]], dict[str, Any]] | None,
        strict_arguments: _StrictSearchArguments,
    ) -> None:
        if lookup_investigations is not None:
            assert strict_arguments.pass_arguments is not None
            strict_arguments.pass_arguments["lookup_investigations"] = {"query"}

            @self._mcp.tool(
                name="lookup_investigations",
                structured_output=True,
                description="Read-only equivalent-inquiry lookup before opening a new one. "
                "Use question, resolution_need, focus_objects and optional offset/limit. "
                "Stable IDs authorize reuse, never mutable decisions.",
            )
            def lookup_investigations_tool(query: dict[str, Any]) -> dict[str, object]:
                with self._execution_lock:
                    try:
                        result = lookup_investigations(query)
                    except (ValueError, TypeError, KeyError) as error:
                        result = {
                            "status": "rejected",
                            "reason": str(error),
                            "instruction": "Correct the lookup query using the currently issued "
                            "Object handles; do not invent identifiers.",
                        }
                    self._emit_tool_result(
                        {
                            "event": "investigation_lookup_result",
                            "result": result,
                            **self._event_context,
                        }
                    )
                    return result

    def _register_identity_lookup(
        self,
        lookup_identity: Callable[[tuple[str, ...]], dict[str, object]] | None,
    ) -> None:
        if lookup_identity is not None:

            @self._mcp.tool(
                name="lookup_objects",
                description=(
                    "Look up one to eight Object names/alias tokens in the authorized snapshot. "
                    "Returns identity cards and scoped collision coverage, "
                    "never global absence proof. Repeat unchecked names for further candidates."
                ),
                structured_output=True,
            )
            def lookup_objects(
                names: Annotated[
                    tuple[Annotated[str, Field(min_length=1, max_length=200)], ...],
                    Field(min_length=1, max_length=8),
                ],
            ) -> dict[str, object]:
                with self._execution_lock:
                    try:
                        result = lookup_identity(names)
                    except IdentityValidationError as error:
                        return {"status": "rejected", "reason": str(error)}
                    self._emit_tool_result(
                        {"event": "identity_lookup_result", "result": result, **self._event_context}
                    )
                    return result

    def _register_identity_submission(
        self,
        apply_identity: Callable[[IdentityModelOutput], dict[str, object]] | None,
    ) -> None:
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
                        rejected = {"status": "rejected", "reason": str(error), "accepted": False}
                        self._emit_tool_result(
                            {
                                "event": "identity_rejected_result",
                                "result": rejected,
                                **self._event_context,
                            }
                        )
                        return rejected
                    self._emit("identity_call_completed", tool_result_digest=_digest(result))
                    self._emit_tool_result(
                        {"event": "identity_result", "result": result, **self._event_context}
                    )
                    return result

    def _register_learning_hypothesis(
        self,
        learning_search: Callable[[tuple[str, ...]], dict[str, object]] | None,
        submit_learning: Callable[[object], dict[str, object]] | None,
        strict_arguments: _StrictSearchArguments,
    ) -> None:
        if learning_search is not None and submit_learning is not None:

            def learning_call(
                name: str, action: Callable[[], dict[str, object]]
            ) -> dict[str, object]:
                with self._execution_lock:
                    self._call_ordinal += 1
                    ordinal = self._call_ordinal
                    self._emit("learning_tool_started", tool=name, tool_call_ordinal=ordinal)
                    started = time.monotonic()
                    try:
                        result = action()
                    except ValueError as error:
                        result = {"status": "rejected", "reason": str(error)}
                    self._emit(
                        "learning_tool_completed",
                        tool=name,
                        tool_call_ordinal=ordinal,
                        tool_result_digest=_digest(result),
                        elapsed_milliseconds=round((time.monotonic() - started) * 1000),
                    )
                    self._emit_tool_result(
                        {
                            "event": "learning_tool_result",
                            "tool": name,
                            "tool_call_ordinal": ordinal,
                            "result": result,
                            **self._event_context,
                        }
                    )
                    return result

            strict_arguments.invalid_learning_submit = lambda envelope: learning_call(
                "submit_learning_result", lambda: submit_learning(envelope)
            )

            @self._mcp.tool(
                name="search_state_history",
                structured_output=True,
                description=(
                    "Search authorized observed State histories for missing comparisons or "
                    "counterexamples. One round, up to three questions. A truncated result "
                    "does not establish that the requested history was fully inspected."
                ),
            )
            def search_state_history(
                questions: Annotated[
                    tuple[Annotated[str, Field(min_length=1, max_length=1000)], ...],
                    Field(min_length=1, max_length=3),
                ],
            ) -> dict[str, object]:
                return learning_call("search_state_history", lambda: learning_search(questions))

            @self._mcp.tool(
                name="submit_learning_result",
                structured_output=True,
                description=(
                    "Submit the final Learning assessment to trusted code. Returns acceptance "
                    "or a precise rejection. Submission may publish a learned belief or "
                    "Investigation when connected to a writer."
                ),
            )
            def submit_learning_result(
                result: Annotated[Any, Field(json_schema_extra=learning_hypothesis_schema())],
            ) -> dict[str, object]:
                return learning_call(
                    "submit_learning_result", lambda: submit_learning({"result": result})
                )

    def _register_learning_pass(
        self,
        learning_pass_tools: dict[str, Callable[[dict[str, Any]], dict[str, object]]] | None,
        discovery_schema: dict[str, object] | None,
        strict_arguments: _StrictSearchArguments,
    ) -> None:
        if learning_pass_tools is not None:
            strict_arguments.pass_tool_limit = _LEARNING_PASS_TOOL_LIMIT
            strict_arguments.pass_arguments = {
                "select_learning_questions": {"result"},
                "prepare_learning_question": {"seed_id"},
                "read_learning_material": {"seed_id", "entry_version_ids"},
                "search_state_history": {"seed_id", "questions"},
                "submit_learning_result": {"seed_id", "result"},
            }

            def pass_call(name: str, payload: dict[str, Any]) -> dict[str, object]:
                with self._execution_lock:
                    self._call_ordinal += 1
                    if self._call_ordinal > _LEARNING_PASS_TOOL_LIMIT:
                        raise ValueError("Learning pass tool budget exhausted")
                    self._emit(
                        "learning_tool_started", tool=name, tool_call_ordinal=self._call_ordinal
                    )
                    self._emit_tool_result(
                        {
                            **self._event_context,
                            "event": "learning_tool_arguments",
                            "observed_at": datetime.now(UTC).isoformat(),
                            "mcp_session_id": self.session_id,
                            "tool": name,
                            "tool_call_ordinal": self._call_ordinal,
                            "arguments": copy.deepcopy(payload),
                        }
                    )
                    try:
                        result = learning_pass_tools[name](payload)
                    except ValueError as error:
                        result = {"status": "rejected", "reason": str(error)}
                    self._emit(
                        "learning_tool_completed",
                        tool=name,
                        tool_call_ordinal=self._call_ordinal,
                        tool_result_digest=_digest(result),
                    )
                    self._emit_tool_result(
                        {
                            "event": "learning_tool_result",
                            "tool": name,
                            "tool_call_ordinal": self._call_ordinal,
                            "mcp_session_id": self.session_id,
                            "observed_at": datetime.now(UTC).isoformat(),
                            "result": result,
                            **self._event_context,
                        }
                    )
                    return result

            def select_learning_questions(result: Any) -> dict[str, object]:
                """Select questions and return seed_ids plus the first prepared_question context.

                Read/Search/submit the first question directly. A preparation_error leaves
                selection acknowledged; use prepare_learning_question to recover. Repeated
                selection returns seed_ids only, without preparing or repeating material.
                """
                return pass_call("select_learning_questions", {"result": result})

            # Resolve this request-specific annotation before SDK signature introspection.
            select_learning_questions.__annotations__["result"] = Annotated[
                Any, Field(json_schema_extra=cast(dict[str, Any], discovery_schema or {}))
            ]
            self._mcp.add_tool(select_learning_questions, structured_output=True)
            strict_arguments.invalid_learning_submit = lambda envelope: pass_call(
                "submit_learning_result",
                {
                    "seed_id": envelope.get("seed_id") if isinstance(envelope, dict) else None,
                    "invalid_envelope": envelope,
                },
            )

            def material_call(name: str, payload: dict[str, Any]) -> dict[str, object]:
                result = pass_call(name, payload)
                if result.get("status") == "rejected":
                    raise ToolError(str(result["reason"]))
                return result

            @self._mcp.tool(name="prepare_learning_question", structured_output=True)
            def prepare_learning_question(seed_id: str) -> MaterialContext:
                """Prepare a question: merge changed index rows into the conversation catalog.

                eligible_entry_version_ids replaces this question's complete eligible set.
                Unchanged rows already delivered for other questions are not repeated.
                Selection prepares the first question.
                """
                # Callbacks emit JSON-shaped material, including strict nested contracts.
                return MaterialContext.model_validate_json(
                    json.dumps(material_call("prepare_learning_question", {"seed_id": seed_id}))
                )

            @self._mcp.tool(name="read_learning_material", structured_output=True)
            def read_learning_material(
                seed_id: str,
                entry_version_ids: Annotated[list[str], Field(min_length=1, max_length=6)],
            ) -> MaterialRead:
                """Return exact structured observed or synthesized records already issued here."""
                return MaterialRead.model_validate(
                    material_call(
                        "read_learning_material",
                        {"seed_id": seed_id, "entry_version_ids": entry_version_ids},
                    )
                )

            @self._mcp.tool(name="search_state_history", structured_output=True)
            def pass_search_state_history(
                seed_id: str,
                questions: Annotated[
                    tuple[Annotated[str, Field(min_length=1, max_length=1000)], ...],
                    Field(min_length=1, max_length=3),
                ],
            ) -> MaterialContext:
                """Search authorized State histories for up to three focused questions."""
                return MaterialContext.model_validate_json(
                    json.dumps(
                        material_call(
                            "search_state_history",
                            {
                                "seed_id": seed_id,
                                "questions": questions,
                            },
                        )
                    )
                )

            @self._mcp.tool(name="submit_learning_result", structured_output=True)
            def pass_submit_learning_result(
                seed_id: str,
                result: Any,
            ) -> dict[str, object]:
                return pass_call("submit_learning_result", {"seed_id": seed_id, "result": result})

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
        app = _BearerAuthApp(
            self._mcp.streamable_http_app(host=_HOST),
            self.token,
            self._reject,
            lambda count: self._emit("mcp_response_body", bytes=count),
        )
        config = Config(
            app,
            host=_HOST,
            port=self.port,
            log_level="error",
            access_log=False,
            lifespan="on",
            timeout_graceful_shutdown=2,
        )
        try:
            # Import protocol/lifespan dependencies before timing server readiness.
            # Cold filesystem imports cannot respond to should_exit in the thread.
            config.load()
        except BaseException:
            listener.close()
            self._socket = None
            raise
        self._server = Server(config)
        self._thread = Thread(
            target=self._server.run,
            kwargs={"sockets": [listener]},
            name="fyralis-codex-search-mcp",
            daemon=True,
        )
        self._thread.start()
        readiness_started = time.monotonic()
        if not self._server.started:
            deadline = readiness_started + 30
            while (
                not self._server.started and self._thread.is_alive() and time.monotonic() < deadline
            ):
                self._thread.join(0.05)
        if not self._server.started:
            self._emit(
                "server_readiness_failed",
                thread_alive=self._thread.is_alive(),
                elapsed_milliseconds=round((time.monotonic() - readiness_started) * 1000),
            )
            error = RuntimeError("MCP server failed to become ready")
            try:
                self.close(reason="readiness_failure")
            except RuntimeError as cleanup_error:
                error.add_note(f"MCP cleanup also failed: {cleanup_error}")
            raise error
        self._emit("server_ready", server_port=self.port)
        return self

    def raise_if_host_defect(self) -> None:
        if self._host_defect is not None:
            raise self._host_defect

    def _abort_host_defect(self, error: SemanticHostDefect) -> NoReturn:
        self._finish_tool_request("host_defect", error_code="semantic_host_defect")
        self._host_defect = error
        self._emit(
            "host_defect",
            error_code="semantic_host_defect",
        )
        # Hold the response until transport has killed the process and closes this server.
        # Returning an MCP error first would allow another billable model continuation.
        self._closed.wait()
        raise ToolError("host_defect_session_terminated") from None

    def close(self, *, reason: str = "provider_completed") -> None:
        self._closed.set()
        self._emit("server_stopping", shutdown_reason=reason)
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(5)
        if self._socket is not None:
            self._socket.close()
            self._socket = None
        if self._thread is not None and self._thread.is_alive():
            # Keep the thread reference so a second start cannot hide a stuck server.
            raise RuntimeError("MCP server failed to stop")
        self._thread = None
        self._server = None
        self._socket = None
        self._emit("server_stopped", shutdown_reason=reason)

    def __enter__(self) -> CodexSearchMcpServer:
        return self.start()

    def __exit__(self, exc_type: object, exc_value: object, _: object) -> None:
        reason = "provider_completed" if exc_type is None else _shutdown_reason(exc_type)
        try:
            self.close(reason=reason)
        except RuntimeError as error:
            self._emit("server_stop_failed", shutdown_reason=reason)
            if not isinstance(exc_value, BaseException):
                raise
            # Preserve the provider failure's retry classification and traceback. Cleanup
            # failure is additional evidence, not a replacement for the original timeout.
            exc_value.add_note(f"MCP cleanup also failed: {error}")

    def _record_tool_request(self, params: CallToolRequestParams) -> None:
        self._emit_tool_result(
            {
                "event": "tool_request_started",
                "tool": params.name,
                "arguments": copy.deepcopy(params.arguments or {}),
            }
        )
        self._emit("tool_request_started", tool=params.name)

    def _finish_tool_request(self, status: str, **fields: Any) -> None:
        request = _TOOL_REQUEST.get()
        if request is not None and request["finished"]:
            return
        if request is not None:
            request["finished"] = True
        self._emit_tool_result({"event": "tool_request_finished", "status": status, **fields})

    def _stop_for_rejection(self, code: str) -> None:
        self._emit("tool_call_rejected", error_code=code[:160])
        self._finish_tool_request("rejected", error_code=code[:160])
        if not self._stop_on_rejection:
            return
        self._host_defect = QualificationToolStop(code)
        self._emit("qualification_stopped", error_code=code)
        # The transport polls this failure and kills the provider before this tool
        # returns. Stop rules must also cover in-session continuations.
        self._closed.wait()
        raise ToolError("qualification_stopped_before_continuation")

    def _observe_tool_result(self, name: str, response: HandlerResult, elapsed: float) -> None:
        if not isinstance(response, CallToolResult):
            return
        structured = response.structured_content or {}
        serialized = json.dumps(structured, ensure_ascii=False, separators=(",", ":"))
        counts = {
            "state_entries": 0,
            "goal_definitions": 0,
            "evidence_definitions": 0,
            "repeated_definitions": 0,
        }

        def definitions(value: Any, field: str = "") -> None:
            if isinstance(value, dict):
                # Count definitions, not page memberships, without recording source content.
                kind = (
                    "state_entries"
                    if "stable_question" in value and "current_answer" in value
                    else "goal_definitions"
                    if "desired_state" in value and "handle" in value
                    else "evidence_definitions"
                    if "handle" in value and "content" in value
                    else None
                )
                if kind:
                    counts[kind] += 1
                    fingerprint = hashlib.sha256(
                        json.dumps(value, sort_keys=True).encode()
                    ).hexdigest()
                    if fingerprint in self._delivered_definitions:
                        counts["repeated_definitions"] += 1
                    self._delivered_definitions.add(fingerprint)
                for key, item in value.items():
                    definitions(item, key)
            elif isinstance(value, list):
                for item in value:
                    definitions(item, field)

        definitions(structured)
        self._emit(
            "tool_operation",
            tool=name,
            wall_seconds=elapsed,
            structured_bytes=len(serialized.encode()),
            **counts,
        )
        if (
            response.is_error
            or structured.get("status") == "rejected"
            or structured.get("error")
            or structured.get("settled") is False
        ):
            self._finish_tool_request(
                "rejected",
                tool=name,
                result=structured
                or {"content": [item.model_dump(mode="json") for item in response.content]},
                wall_seconds=elapsed,
            )
            self._stop_for_rejection(
                str(structured.get("code") or structured.get("error") or name + "_rejected")
            )
        else:
            self._finish_tool_request(
                "completed", tool=name, result=structured, wall_seconds=elapsed
            )

    def _reject(self, code: str, feedback: dict[str, Any] | None = None) -> None:
        self._finish_tool_request("rejected", result=feedback or {"code": code})
        self._emit("tool_call_rejected", error_code=code[:160])
        if code.startswith("read_evidence_"):
            self._emit_tool_result(
                {
                    "event": "evidence_read_rejected",
                    "result": {"error": code[:160]},
                    **self._event_context,
                }
            )

        self._stop_for_rejection(code)

    def _emit(self, event: str, **fields: object) -> None:
        request = _TOOL_REQUEST.get()
        if request is not None and event == "tool_call_rejected":
            if request["rejected"]:
                return
            request["rejected"] = True
        if request is not None:
            fields = {"tool_request_id": request["id"], "tool": request["name"], **fields}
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
                request = _TOOL_REQUEST.get()
                self._tool_result_sink(
                    {
                        "observed_at": datetime.now(UTC).isoformat(),
                        "mcp_session_id": self.session_id,
                        **self._event_context,
                        **(
                            {"tool_request_id": request["id"], "tool": request["name"]}
                            if request
                            else {}
                        ),
                        **value,
                    }
                )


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
