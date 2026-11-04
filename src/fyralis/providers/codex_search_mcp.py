from __future__ import annotations

import copy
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
from threading import Event, Lock, Thread
from typing import Annotated, Any, Literal, NoReturn, cast

from mcp.server import MCPServer
from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.extension import Extension
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolRequestParams, CallToolResult, TextContent
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, WithJsonSchema
from uvicorn import Config, Server

from fyralis.foundation import FyralisError
from fyralis.objects import IdentityModelOutput, IdentityValidationError
from fyralis.providers.evidence_navigation import EvidenceNavigation
from fyralis.providers.identity_batch import IdentityBatchLookup, IdentityWireBatchDecisions
from fyralis.providers.learning_material import MaterialContext, MaterialHistoryRead, MaterialRead
from fyralis.providers.learning_wire import learning_effect_schema, learning_hypothesis_schema
from fyralis.retrieval import RetrievalNotFound, SourceReadPage
from fyralis.semantic_loop import (
    GOAL_REVIEW_TOOL_LIMIT,
    IDENTITY_REVIEW_TOOL_LIMIT,
    GoalReviewSession,
    IdentityReviewSession,
    InlineCodeSearchExecutorV2,
    InlineCodeSearchToolRequestV2,
    InlineSearchExecutor,
    InlineSearchQuestions,
    LearningBudgetPaused,
    SemanticHostDefect,
)
from fyralis.semantic_loop.person_goals import (
    PersonGoalCoverageReview,
    PersonGoalSession,
    PersonGoalUnderstanding,
    person_goal_schema,
)

_HOST = "127.0.0.1"
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_COMMIT_SHA = re.compile(r"^[a-f0-9]{40}$")
_GENERATION_ID = re.compile(r"^gix_v1_[a-f0-9]{64}$")
_LEARNING_PASS_TOOL_LIMIT = 128  # One shared resource allowance, independent of Search depth.
McpEventSink = Callable[[dict[str, object]], None]


class _CodeSearchNeedArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    question: Annotated[str, Field(min_length=1, max_length=512)]
    evidence_handles: Annotated[list[str], Field(min_length=1, max_length=8)]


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

    def __init__(self, rejected: Callable[[str], None]) -> None:
        self._rejected = rejected
        self.invalid_learning_submit: Callable[[object], dict[str, object]] | None = None
        self.pass_arguments: dict[str, set[str]] | None = None
        self.pass_calls = 0
        self.pass_tool_limit = 32
        self.pass_control_tools: frozenset[str] = frozenset()
        self.result_label = "Learning result is in structuredContent."
        self.budget_label = "Learning pass tool budget exhausted"
        self.checkpoint_budget: Callable[[str, dict[str, Any]], dict[str, object]] | None = None

    async def intercept_tool_call(
        self,
        params: CallToolRequestParams,
        ctx: ServerRequestContext[Any, Any],
        call_next: CallNext,
    ) -> HandlerResult:
        expected = {
            "search_memory": {"questions"},
            "search_code_v2": {"needs"},
            "apply_identity_decisions": {"decisions"},
            "lookup_objects": {"names"},
            "search_state_history": {"questions"},
            "submit_learning_result": {"result"},
            "read_goal_reasoning": set(),
            "read_goal_source": {"source", "offset"},
            "search_goal_reasoning": {"questions"},
            "submit_goal_reasoning": {"result"},
        }
        if self.pass_arguments is not None:
            self.pass_calls += 1
            if (
                self.pass_calls > self.pass_tool_limit
                and params.name not in self.pass_control_tools
            ):
                checkpoint = (
                    self.checkpoint_budget(params.name, dict(params.arguments or {}))
                    if self.checkpoint_budget is not None
                    else None
                )
                return CallToolResult(
                    content=[TextContent(type="text", text=self.budget_label)],
                    structured_content=checkpoint,
                    is_error=True,
                )
            expected = self.pass_arguments
        supplied = set(params.arguments or {})
        required = expected.get(params.name, set())
        optional = {
            "read_learning_history": {"after_sequence"},
            "read_learning_source": {"offset"},
            "search_memory": {"breadth"},
            "search_state_history": {"rationale", "source_reads", "expand"},
        }.get(params.name, set())
        if self.pass_arguments is not None and params.name == "submit_learning_result":
            optional = {"explanation"}
        invalid = params.name in expected and not (required <= supplied <= required | optional)
        if invalid:
            self._rejected(f"{params.name}_invalid_arguments")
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
                content=[TextContent(type="text", text=f"{params.name}_invalid_arguments")],
                is_error=True,
            )
        response = await call_next(ctx)
        if (
            params.name == "read_evidence"
            and isinstance(response, CallToolResult)
            and response.is_error
        ):
            self._rejected("read_evidence_invalid_arguments")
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
        execute_code_search_v2: InlineCodeSearchExecutorV2 | None = None,
        refresh_context: Callable[[], dict[str, Any]] | None = None,
        evidence_navigation: EvidenceNavigation | None = None,
        event_sink: McpEventSink | None = None,
        tool_result_sink: McpEventSink | None = None,
        event_context: dict[str, object] | None = None,
        apply_identity: Callable[[IdentityModelOutput], dict[str, object]] | None = None,
        lookup_identity: Callable[[tuple[str, ...]], dict[str, object]] | None = None,
        learning_search: Callable[..., dict[str, object]] | None = None,
        submit_learning: Callable[[object], dict[str, object]] | None = None,
        learning_pass_tools: dict[str, Callable[[dict[str, Any]], dict[str, object]]] | None = None,
        goal_reasoning_tools: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] | None = None,
        learning_budget_checkpoint: Callable[[str, dict[str, Any]], dict[str, object]]
        | None = None,
        discovery_schema: dict[str, object] | None = None,
        identity_batch_tools: dict[str, Callable[..., dict[str, object]]] | None = None,
        state_review_tools: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] | None = None,
        lookup_investigations: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        lookup_goals: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        identity_review: IdentityReviewSession | None = None,
        goal_review: GoalReviewSession | None = None,
        person_goals: PersonGoalSession | None = None,
        person_goals_review: bool = False,
        code_receipt_sink: McpEventSink | None = None,
        maximum_code_searches: int = 2,
    ) -> None:
        if not 1 <= maximum_code_searches <= 4:
            raise ValueError("code Search call limit must be bounded")
        if any(x is not None for x in (identity_review, goal_review, person_goals)) and any(
            x is not None
            for x in (
                execute_search,
                execute_code_search_v2,
                refresh_context,
                evidence_navigation,
                apply_identity,
                lookup_identity,
                learning_search,
                submit_learning,
                learning_pass_tools,
                learning_budget_checkpoint,
                discovery_schema,
                identity_batch_tools,
                state_review_tools,
                lookup_investigations,
                lookup_goals,
            )
        ):
            raise ValueError("Maintenance review owns its read-only tool surface")
        if sum(x is not None for x in (identity_review, goal_review, person_goals)) > 1:
            raise ValueError("Choose one maintenance review surface")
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
                for item in (
                    execute_search,
                    execute_code_search_v2,
                    apply_identity,
                    learning_search,
                    submit_learning,
                )
            ):
                raise ValueError("Learning pass owns its separate four-tool surface")
        elif learning_search is not None or submit_learning is not None:
            if (
                learning_search is None
                or submit_learning is None
                or execute_search is not None
                or execute_code_search_v2 is not None
                or apply_identity is not None
            ):
                raise ValueError("Learning requires its own Search and submission tools only")
        elif all(
            x is None
            for x in (
                execute_search,
                identity_review,
                goal_review,
                person_goals,
                goal_reasoning_tools,
            )
        ):
            raise ValueError("Search executor is required")
        self.token = secrets.token_urlsafe(32)
        self.token_environment_variable = f"FYRALIS_MCP_TOKEN_{secrets.token_hex(8).upper()}"
        self.session_id = f"mcp_{secrets.token_hex(12)}"
        self._navigation = evidence_navigation
        self._refresh_context = refresh_context
        self._execute_search = execute_search
        self._execute_code_search_v2 = execute_code_search_v2
        self._event_sink = event_sink
        self._tool_result_sink = tool_result_sink
        self._code_receipt_sink = code_receipt_sink
        self._event_context = dict(event_context or {})
        self._execution_lock = Lock()
        self._host_defect: SemanticHostDefect | None = None
        self._learning_budget_checkpoint = learning_budget_checkpoint
        self._learning_budget_receipt: dict[str, object] | None = None
        self._closed = Event()
        self._call_ordinal = 0
        self._code_call_count = 0
        self._completed_code_call_count = 0
        self._maximum_code_searches = maximum_code_searches
        self._socket: socket.socket | None = None
        self._server: Server | None = None
        self._thread: Thread | None = None
        strict_arguments = _StrictSearchArguments(self._reject)
        self._mcp = MCPServer(
            "fyralis-private-search",
            instructions=(
                "Goal review: search original sources and State, then submit supported nominations."
                if goal_review is not None
                else "Read-only Learning identity review. No identity or semantic writes available."
                if identity_review is not None
                else "Authorized State/source Search and trusted Learning submission."
                if learning_search is not None or learning_pass_tools is not None
                else "Authorized Fyralis investigation tools. Identity decisions are writes."
                if apply_identity is not None
                else "Read-only access to the current Fyralis semantic Search session."
            ),
            extensions=[strict_arguments],
            log_level="ERROR",
        )

        self._register_search(execute_search)
        self._register_code_search_v2()

        if goal_review is not None:
            strict_arguments.pass_arguments = {
                "search_goal_context": {"goal", "query"},
                "read_goal_source": {"source", "offset"},
                "submit_goal_review": {"result"},
            }
            strict_arguments.pass_tool_limit = GOAL_REVIEW_TOOL_LIMIT
            strict_arguments.budget_label = "Goal review tool budget exhausted"
            strict_arguments.result_label = "Goal review result is in structuredContent."

            @self._mcp.tool(name="search_goal_context", structured_output=True)
            def search_goal_context(goal: str, query: str) -> dict[str, object]:
                with self._execution_lock:
                    result = goal_review.search_context(goal, query)
                    self._emit_tool_result({"event": "goal_review_search", "result": result})
                    return result

            @self._mcp.tool(name="read_goal_source", structured_output=True)
            def read_goal_source(source: str, offset: int) -> dict[str, object]:
                with self._execution_lock:
                    result = goal_review.read_source(source, offset)
                    self._emit_tool_result({"event": "goal_review_read", "result": result})
                    return result

            @self._mcp.tool(name="submit_goal_review", structured_output=True)
            def submit_goal_review(
                result: Annotated[
                    dict[str, Any], WithJsonSchema(GoalReviewSession.submission_schema())
                ],
            ) -> dict[str, object]:
                with self._execution_lock:
                    receipt = goal_review.submit(result)
                    self._emit_tool_result(
                        {"event": "goal_review_submission", "arguments": result, "result": receipt}
                    )
                    return receipt

        if person_goals is not None:
            submit_name = (
                "review_person_goal_coverage" if person_goals_review else "submit_person_goals"
            )
            strict_arguments.pass_arguments = {
                "read_person_goal": {"goal"},
                "read_person_source": {"source", "offset"},
                "search_person_sources": {"query"},
                submit_name: {"result"},
            }
            strict_arguments.pass_tool_limit = 96
            strict_arguments.budget_label = "Personal Goal source-tool budget exhausted"
            strict_arguments.pass_control_tools = frozenset({submit_name})
            strict_arguments.result_label = "Personal Goal result is in structuredContent."

            @self._mcp.tool(name="read_person_goal", structured_output=True)
            def read_person_goal(goal: str) -> dict[str, Any]:
                with self._execution_lock:
                    result = person_goals.goal(goal)
                    self._emit_tool_result({"event": "person_goal_read", "result": result})
                    return result

            @self._mcp.tool(name="read_person_source", structured_output=True)
            def read_person_source(source: str, offset: int) -> dict[str, Any]:
                with self._execution_lock:
                    result = person_goals.source(source, offset)
                    self._emit_tool_result({"event": "person_source_read", "result": result})
                    return result

            @self._mcp.tool(name="search_person_sources", structured_output=True)
            def search_person_sources(query: str) -> dict[str, Any]:
                with self._execution_lock:
                    result = person_goals.search(query)
                    self._emit_tool_result({"event": "person_source_search", "result": result})
                    return result

            if person_goals_review:

                @self._mcp.tool(name="review_person_goal_coverage", structured_output=True)
                def review_person_goal_coverage(
                    result: Annotated[
                        dict[str, Any], WithJsonSchema(person_goal_schema(PersonGoalCoverageReview))
                    ],
                ) -> dict[str, Any]:
                    with self._execution_lock:
                        receipt = person_goals.check_coverage(result)
                        self._emit_tool_result(
                            {
                                "event": "person_goal_coverage",
                                "arguments": result,
                                "result": receipt,
                            }
                        )
                        return receipt

            else:

                @self._mcp.tool(name="submit_person_goals", structured_output=True)
                def submit_person_goals(
                    result: Annotated[
                        dict[str, Any], WithJsonSchema(person_goal_schema(PersonGoalUnderstanding))
                    ],
                ) -> dict[str, Any]:
                    with self._execution_lock:
                        receipt = person_goals.submit(result)
                        self._emit_tool_result(
                            {
                                "event": "person_goal_submission",
                                "arguments": result,
                                "result": receipt,
                            }
                        )
                        return receipt

        if identity_review is not None:
            strict_arguments.pass_arguments = {
                "search_identity_evidence": {"pair", "query"},
                "read_identity_source": {"source", "offset"},
                "submit_identity_review": {"result"},
            }
            strict_arguments.pass_tool_limit = IDENTITY_REVIEW_TOOL_LIMIT
            strict_arguments.budget_label = "Identity review tool budget exhausted"
            strict_arguments.result_label = (
                "Read-only identity review result is in structuredContent."
            )

            @self._mcp.tool(name="search_identity_evidence", structured_output=True)
            def search_identity_evidence(pair: str, query: str) -> dict[str, object]:
                with self._execution_lock:
                    result = identity_review.search_evidence(pair, query)
                    self._emit_tool_result({"event": "identity_review_search", "result": result})
                    return result

            @self._mcp.tool(name="read_identity_source", structured_output=True)
            def read_identity_source(source: str, offset: int) -> dict[str, object]:
                with self._execution_lock:
                    result = identity_review.read_source(source, offset)
                    self._emit_tool_result({"event": "identity_review_read", "result": result})
                    return result

            @self._mcp.tool(name="submit_identity_review", structured_output=True)
            def submit_identity_review(
                result: Annotated[
                    dict[str, Any], WithJsonSchema(IdentityReviewSession.submission_schema())
                ],
            ) -> dict[str, object]:
                with self._execution_lock:
                    receipt = identity_review.submit(result)
                    self._emit_tool_result(
                        {
                            "event": "identity_review_submission",
                            "arguments": result,
                            "result": receipt,
                        }
                    )
                    return receipt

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
                "An end beyond the record is capped at its length; start must be inside. "
                "Batch independent reads; expand ranges as needed. Access is rechecked.",
            )
            def read_evidence(reads: list[dict[str, Any]]) -> dict[str, Any]:
                with self._execution_lock:
                    try:
                        result = evidence_navigation.read(reads)
                    except ValueError as error:
                        # The existing read checks use fixed safe messages. Keep failed
                        # arguments out of feedback; a handle may no longer be authorized.
                        result = {"error": "evidence_read_rejected", "message": str(error)}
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

        self._register_state_review(state_review_tools, strict_arguments)

        self._register_investigations(lookup_investigations, strict_arguments)
        self._register_goals(lookup_goals, strict_arguments)

        self._register_identity_lookup(lookup_identity)

        self._register_identity_submission(apply_identity)

        self._register_learning_hypothesis(learning_search, submit_learning, strict_arguments)

        self._register_learning_pass(learning_pass_tools, discovery_schema, strict_arguments)
        self._register_goal_reasoning(goal_reasoning_tools)
        if goal_reasoning_tools is not None and strict_arguments.pass_arguments is not None:
            strict_arguments.pass_arguments.update(
                {
                    "read_goal_reasoning": set(),
                    "read_goal_source": {"source", "offset"},
                    "search_goal_reasoning": {"questions"},
                    "submit_goal_reasoning": {"result"},
                }
            )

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
                    "allowed and returns only newly issued context."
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
                        raise ToolError(safe_code[:160]) from None

    def _register_code_search_v2(self) -> None:
        if self._execute_code_search_v2 is None:
            return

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
                self._emit_tool_result(
                    {
                        "event": "code_tool_result",
                        "mcp_session_id": self.session_id,
                        "tool_call_ordinal": ordinal,
                        "questions": normalized_questions,
                        "result": payload,
                        **self._event_context,
                    }
                )
                return payload
            except SemanticHostDefect as error:
                self._abort_host_defect(error)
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
    def code_call_count(self) -> int:
        return self._completed_code_call_count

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

            @self._mcp.tool(
                name="lookup_objects",
                structured_output=True,
                description="Look up names for multiple incoming sources. Repeat incomplete names "
                "to receive further candidates; previously returned candidates remain usable.",
            )
            def lookup_objects_batch(
                lookup: Annotated[IdentityBatchLookup, BeforeValidator(_batch_lookup_input)],
            ) -> dict[str, object]:
                with self._execution_lock:
                    result = identity_batch_tools["lookup"](lookup)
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
    ) -> None:
        if lookup_goals is None:
            return
        assert strict_arguments.pass_arguments is not None
        strict_arguments.pass_arguments["lookup_goals"] = {"query"}

        @self._mcp.tool(
            name="lookup_goals",
            structured_output=True,
            description="Read-only bounded Goal catalog or target-history lookup. Query has owner "
            "(issued Object handle or null), objects (issued Object handles), goal (issued Goal "
            "handle or null), cursor (returned opaque cursor or null), limit (1..32). "
            "Supply owner, objects or goal for scope; omitted other fields use defaults. "
            "History uses goal only. Catalog uses owner or objects. Preserve scope while paging.",
        )
        def lookup_goals_tool(query: dict[str, Any]) -> dict[str, object]:
            with self._execution_lock:
                try:
                    result = lookup_goals(query)
                    if self._refresh_context is not None:
                        result = {**result, "context_delta": self._refresh_context()}
                except (ValueError, TypeError, KeyError) as error:
                    result = {
                        "status": "rejected",
                        "reason": str(error),
                        "instruction": "Use only currently issued handles and a cursor returned "
                        "for the exact scope.",
                    }
                self._emit_tool_result(
                    {"event": "goal_lookup_result", "result": result, **self._event_context}
                )
                return result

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
                description="Equivalent-inquiry lookup before opening a new one. "
                "Use question and resolution_need, with optional focus_objects and offset/limit. "
                "Stable IDs authorize reuse only. During batch assimilation, select an existing "
                "inquiry for updating with select_investigation_id, evidence_handles (issued "
                "trigger Evidence) and reason. Read the returned context and use its exact "
                "update handle; selection itself does not publish a decision. Other contexts "
                "remain reuse-only.",
            )
            def lookup_investigations_tool(query: dict[str, Any]) -> dict[str, object]:
                with self._execution_lock:
                    try:
                        result = lookup_investigations(query)
                    except (ValueError, TypeError, KeyError) as error:
                        result = {
                            "status": "rejected",
                            "reason": str(error),
                            "instruction": "Correct the query using actual inquiry IDs and "
                            "currently issued Object/Evidence handles; do not invent identifiers "
                            "or derive an update handle from an inquiry ID.",
                        }
                    self._emit_tool_result(
                        {
                            "event": "investigation_lookup_result",
                            "arguments": copy.deepcopy(query),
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
        learning_search: Callable[..., dict[str, object]] | None,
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
                    "counterexamples, plus original Evidence when source_search_enabled. "
                    "One round, up to three questions. source_reads specifies exact retrieval "
                    "scope "
                    "for the first question. An individual comment locator reads that comment "
                    "and its supported descendants, not its parent issue or sibling comments. "
                    "To read an issue history, use its issue-root locator or exact issue key. "
                    "Natural-language requests do not expand supplied locators. A truncated "
                    "result does not establish that the requested history was fully inspected."
                ),
            )
            def search_state_history(
                questions: Annotated[
                    tuple[Annotated[str, Field(min_length=1, max_length=1000)], ...],
                    Field(min_length=1, max_length=3),
                ],
                rationale: str | None = None,
                source_reads: Annotated[
                    tuple[Annotated[str, Field(min_length=1, max_length=1000)], ...],
                    Field(max_length=3),
                ] = (),
                expand: bool = False,
            ) -> dict[str, object]:
                kwargs: dict[str, Any] = {}
                if source_reads:
                    kwargs.update(rationale=rationale, source_reads=source_reads)
                elif rationale:
                    kwargs["rationale"] = rationale
                if expand:
                    kwargs["expand"] = True
                return learning_call(
                    "search_state_history",
                    lambda: learning_search(questions, **kwargs),
                )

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

    def _register_goal_reasoning(self, callbacks: Any) -> None:
        if callbacks is None:
            return

        def invoke(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            with self._execution_lock:
                self._call_ordinal += 1
                if self._call_ordinal > 128:
                    raise ToolError("Native conversation tool budget exhausted")
                self._emit("learning_tool_started", tool=name, tool_call_ordinal=self._call_ordinal)
                self._emit_tool_result(
                    {
                        **self._event_context,
                        "event": "learning_tool_arguments",
                        "observed_at": datetime.now(UTC).isoformat(),
                        "mcp_session_id": self.session_id,
                        "tool": name,
                        "tool_call_ordinal": self._call_ordinal,
                        "arguments": copy.deepcopy(arguments),
                    }
                )
                started = time.monotonic()
                try:
                    result = callbacks[name](arguments)
                except (ValueError, TypeError) as error:
                    result = {"status": "rejected", "reason": str(error)}
                except Exception as error:
                    self._emit(
                        "learning_tool_failed",
                        tool=name,
                        tool_call_ordinal=self._call_ordinal,
                        error_type=type(error).__name__,
                    )
                    raise
                self._emit_tool_result(
                    {
                        **self._event_context,
                        "event": "learning_tool_result",
                        "tool": name,
                        "tool_call_ordinal": self._call_ordinal,
                        "arguments": arguments,
                        "elapsed_ms": round((time.monotonic() - started) * 1000, 3),
                        "result": result,
                    }
                )
                return cast(dict[str, Any], result)

        @self._mcp.tool(structured_output=True)
        def read_goal_reasoning() -> dict[str, Any]:
            """Read the native Goal question, issued references and exact response schema."""
            return invoke("read_goal_reasoning", {})

        @self._mcp.tool(structured_output=True)
        def read_goal_source(source: str, offset: int) -> dict[str, Any]:
            """Read an issued original from offset 0 in exact-text pages; follow next_offset."""
            return invoke("read_goal_source", {"source": source, "offset": offset})

        @self._mcp.tool(structured_output=True)
        def search_goal_reasoning(
            questions: Annotated[list[str], Field(min_length=1, max_length=4)],
        ) -> dict[str, Any]:
            """Search original evidence through this Goal question's native authorized executor."""
            return invoke("search_goal_reasoning", {"questions": questions})

        # Advertise the actual wire primitives at the callable boundary. The exact
        # current Gap/Next schema and reference eligibility remain native and dynamic.
        submission_schema = {
            "type": "object",
            "additionalProperties": False,
            "required": ["calls"],
            "properties": {
                "calls": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["tool"],
                        "properties": {
                            "tool": {
                                "type": "string",
                                "enum": ["answer", "search_memory", "abstain"],
                            },
                            "segments": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "additionalProperties": False,
                                    "required": [
                                        "text",
                                        "factual",
                                        "citation_handles",
                                        "state_entry_version_ids",
                                    ],
                                    "properties": {
                                        "text": {"type": "string"},
                                        "factual": {"type": "boolean"},
                                        "citation_handles": {
                                            "type": "array",
                                            "items": {"type": "string"},
                                        },
                                        "state_entry_version_ids": {
                                            "type": "array",
                                            "items": {"type": "string"},
                                        },
                                    },
                                },
                            },
                            "coverage_statement": {"type": "string"},
                            "goal_gap": {},
                            "goal_next": {},
                            "reason": {"type": "string"},
                            "questions": {"type": "array", "items": {"type": "string"}},
                        },
                    },
                }
            },
        }

        def submit_goal_reasoning(result: dict[str, Any]) -> dict[str, Any]:
            """Submit native calls; receive correction feedback or the next Goal question."""
            return invoke("submit_goal_reasoning", {"result": result})

        submit_goal_reasoning.__annotations__["result"] = Annotated[
            dict[str, Any], Field(json_schema_extra=cast(dict[str, Any], submission_schema))
        ]
        self._mcp.tool(structured_output=True)(submit_goal_reasoning)

    def _register_learning_pass(
        self,
        learning_pass_tools: dict[str, Callable[[dict[str, Any]], dict[str, object]]] | None,
        discovery_schema: dict[str, object] | None,
        strict_arguments: _StrictSearchArguments,
    ) -> None:
        if learning_pass_tools is not None:
            strict_arguments.pass_tool_limit = _LEARNING_PASS_TOOL_LIMIT
            if self._learning_budget_checkpoint is not None:
                strict_arguments.checkpoint_budget = self._checkpoint_learning_budget
            strict_arguments.pass_arguments = {
                "select_learning_questions": {"result"},
                "prepare_learning_question": {"seed_id"},
                "read_learning_material": {"seed_id", "entry_version_ids"},
                "read_learning_history": {"seed_id", "entry_version_id"},
                "read_learning_source": {"seed_id", "source_locator"},
                "finish_learning_explanation": {"seed_id", "explanation"},
                "search_state_history": {"seed_id", "questions"},
                "submit_learning_result": {"seed_id", "result"},
                "read_learning_capabilities": {"seed_id", "query"},
                "publish_learning_capabilities": {"seed_id", "publication"},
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
                    except RetrievalNotFound:
                        if name not in {"read_learning_source", "search_state_history"}:
                            raise
                        result = {
                            "status": "rejected",
                            "code": "source_unavailable_in_snapshot",
                            "reason": "source_unavailable_in_snapshot: the requested source "
                            "is unavailable in this authorized snapshot. Use an exact locator "
                            "from delivered source metadata, search for another available source, "
                            "or retain the evidence gap in your qualified result.",
                        }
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

            def invalid_pass_submission(envelope: object) -> dict[str, object]:
                payload = {
                    "seed_id": envelope.get("seed_id") if isinstance(envelope, dict) else None,
                    "invalid_envelope": envelope,
                }
                explanation = envelope.get("explanation") if isinstance(envelope, dict) else None
                if isinstance(explanation, str) and explanation.strip():
                    payload["explanation"] = explanation
                return pass_call("submit_learning_result", payload)

            strict_arguments.invalid_learning_submit = invalid_pass_submission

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

            @self._mcp.tool(name="read_learning_history", structured_output=True)
            def read_learning_history(
                seed_id: str,
                entry_version_id: str,
                after_sequence: Annotated[int, Field(ge=0)] = 0,
            ) -> MaterialHistoryRead:
                """Read complete observed records for an issued Object, in chronological pages.

                Start at zero; follow next_after_sequence until null. Returned records are full
                answers eligible to this question. Exact page retries recheck current access.
                """
                return MaterialHistoryRead.model_validate_json(
                    json.dumps(
                        material_call(
                            "read_learning_history",
                            {
                                "seed_id": seed_id,
                                "entry_version_id": entry_version_id,
                                "after_sequence": after_sequence,
                            },
                        )
                    )
                )

            @self._mcp.tool(name="read_learning_source", structured_output=True)
            def read_learning_source(
                seed_id: str,
                source_locator: Annotated[str, Field(min_length=1, max_length=1000)],
                offset: Annotated[int, Field(ge=0)] = 0,
            ) -> SourceReadPage:
                """Read a complete exact source scope without ranked Search/section cuts.

                A document means its active frozen revision; an issue root includes visible
                comments; a comment means that comment and its supported descendants. Start at
                zero and follow next_offset until null. Each page preserves complete records.
                """
                return SourceReadPage.model_validate_json(
                    json.dumps(
                        material_call(
                            "read_learning_source",
                            {
                                "seed_id": seed_id,
                                "source_locator": source_locator,
                                "offset": offset,
                            },
                        )
                    )
                )

            @self._mcp.tool(name="search_state_history", structured_output=True)
            def pass_search_state_history(
                seed_id: str,
                questions: Annotated[
                    tuple[Annotated[str, Field(min_length=1, max_length=1000)], ...],
                    Field(min_length=1, max_length=3),
                ],
                rationale: str | None = None,
                source_reads: Annotated[
                    tuple[Annotated[str, Field(min_length=1, max_length=1000)], ...],
                    Field(max_length=3),
                ] = (),
                expand: bool = False,
            ) -> MaterialContext:
                """Search authorized State histories and available original Evidence.

                source_reads specifies exact retrieval scope for the first question. An individual
                comment locator reads that comment and its supported descendants, not its parent
                issue or sibling comments. To read an issue history, use its issue-root locator or
                exact issue key. Natural-language requests do not expand supplied locators. A
                truncated result does not establish that the requested history was fully inspected.
                Retrieval stays at the same base breadth on later questions. Set expand=true
                deliberately to broaden acquisition. Use read_learning_source for an exact
                source-only read; cursor tools continue already-selected scopes.
                """
                return MaterialContext.model_validate_json(
                    json.dumps(
                        material_call(
                            "search_state_history",
                            {
                                "seed_id": seed_id,
                                "questions": questions,
                                "rationale": rationale,
                                "source_reads": source_reads,
                                "expand": expand,
                            },
                        )
                    )
                )

            @self._mcp.tool(name="finish_learning_explanation", structured_output=True)
            def finish_learning_explanation(
                seed_id: str,
                explanation: Annotated[str, Field(min_length=1)],
            ) -> dict[str, object]:
                """Save the full source-grounded account and receive a small acknowledgement.

                Publication rules/schema arrive once, on the first explanation in this
                conversation. Reuse them for later questions and refreshed explanations.
                """
                return pass_call(
                    "finish_learning_explanation",
                    {
                        "seed_id": seed_id,
                        "explanation": explanation,
                    },
                )

            @self._mcp.tool(name="submit_learning_result", structured_output=True)
            def pass_submit_learning_result(
                seed_id: str,
                result: Annotated[Any, WithJsonSchema(learning_effect_schema())],
                explanation: Annotated[str | None, Field(min_length=1)] = None,
            ) -> dict[str, object]:
                """Save a fresh account, then validate/acknowledge/apply one compact effect.

                After publication rules have been delivered, prefer this operation for a
                new/refreshed account. Omit explanation to correct an effect while reusing
                its saved account. Invalid effects never discard saved understanding.
                """
                payload: dict[str, Any] = {"seed_id": seed_id, "result": result}
                if explanation is not None:
                    payload["explanation"] = explanation
                return pass_call("submit_learning_result", payload)

            if "read_learning_capabilities" in learning_pass_tools:

                @self._mcp.tool(name="read_learning_capabilities", structured_output=True)
                def read_learning_capabilities(
                    seed_id: str, query: dict[str, Any]
                ) -> dict[str, object]:
                    """Read {references:[{capability_id,version}]} or a catalog page.

                    Catalog query accepts {query, offset, limit<=8}.
                    """
                    return pass_call(
                        "read_learning_capabilities", {"seed_id": seed_id, "query": query}
                    )

            if "publish_learning_capabilities" in learning_pass_tools:
                from fyralis.providers.capability_wire import capability_schema
                from fyralis.semantic_loop import CapabilityPublication

                def publish_learning_capabilities(
                    seed_id: str,
                    publication: Any,
                ) -> dict[str, object]:
                    """Publish an ordered atomic batch using this question's correction budget.

                    Create supported children before a parent; in the same batch its component
                    uses capability_id="new:<child change key>", version=1. Previously issued
                    children use exact permanent IDs/versions. Keep trivial actions inline;
                    expose independently useful supported sub-work. An initial episode may be
                    included in the create change. This tool does not settle the question;
                    submit the ordinary Learning effect afterwards.
                    """
                    return pass_call(
                        "publish_learning_capabilities",
                        {"seed_id": seed_id, "publication": publication},
                    )

                publish_learning_capabilities.__annotations__["publication"] = Annotated[
                    Any, WithJsonSchema(capability_schema(CapabilityPublication))
                ]
                self._mcp.tool(name="publish_learning_capabilities", structured_output=True)(
                    publish_learning_capabilities
                )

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
            self.close(reason="readiness_failure")
            raise RuntimeError("MCP server failed to become ready")
        self._emit("server_ready", server_port=self.port)
        return self

    def raise_if_host_defect(self) -> None:
        if self._host_defect is not None:
            raise self._host_defect
        if self._learning_budget_receipt is not None:
            raise LearningBudgetPaused(
                "Learning pass tool budget exhausted; research checkpoint saved"
            )

    def checkpoint_learning_timeout(self, timeout_seconds: float) -> None:
        """After transport terminated the provider, settle callbacks before checkpointing."""
        self.raise_if_host_defect()
        self._checkpoint_learning_budget("provider_deadline", {"timeout_seconds": timeout_seconds})
        self.raise_if_host_defect()

    def _checkpoint_learning_budget(self, name: str, payload: dict[str, Any]) -> dict[str, object]:
        with self._execution_lock:
            if self._learning_budget_receipt is None:
                assert self._learning_budget_checkpoint is not None
                self._learning_budget_receipt = self._learning_budget_checkpoint(name, payload)
                self._emit_tool_result(
                    {
                        **self._event_context,
                        "event": "learning_budget_checkpoint",
                        "mcp_session_id": self.session_id,
                        "result": self._learning_budget_receipt,
                    }
                )
            return self._learning_budget_receipt

    def _abort_host_defect(self, error: SemanticHostDefect) -> NoReturn:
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
        # The provider may time out while a synchronous tool is still committing
        # its receipt or refreshing context. Settle that callback before handing
        # the session back to recovery; cancelling HTTP cannot stop its thread.
        with self._execution_lock:
            pass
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

    def _reject(self, code: str) -> None:
        self._emit("tool_call_rejected", error_code=code[:160])
        if code.startswith("read_evidence_"):
            self._emit_tool_result(
                {
                    "event": "evidence_read_rejected",
                    "result": {"error": code[:160]},
                    **self._event_context,
                }
            )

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
