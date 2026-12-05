from __future__ import annotations

import asyncio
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
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from threading import Event, Lock, Thread
from typing import Annotated, Any, Literal, NoReturn, cast

from jsonschema import Draft202012Validator  # type: ignore[import-untyped]
from jsonschema.exceptions import best_match  # type: ignore[import-untyped]
from mcp.server import MCPServer
from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.extension import Extension
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolRequestParams, CallToolResult, TextContent
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    RootModel,
    ValidationError,
    WithJsonSchema,
)
from uvicorn import Config, Server

from fyralis.foundation import FyralisError
from fyralis.objects import IdentityModelOutput, IdentityValidationError
from fyralis.providers.assimilation_handles import AssimilationHandles, AssimilationReferenceError
from fyralis.providers.capability_wire import inline_schema
from fyralis.providers.evidence_navigation import EvidenceNavigation
from fyralis.providers.identity_batch import (
    IdentityBatchLookup,
    IdentityWireBatchDecisions,
    identity_wire_model_schema,
)
from fyralis.providers.learning_material import (
    LEARNING_DELIVERY_TOOLS,
    LearningHistoryReadTarget,
    LearningPhaseControl,
    LearningSourceReadTarget,
    MaterialContext,
    MaterialHistoryRead,
    MaterialPage,
    MaterialRead,
    MaterialSourceRead,
    PublicationReviewView,
    material_page_units,
    material_remaining_fields,
)
from fyralis.providers.learning_wire import (
    learning_effect_schema,
    learning_hypothesis_schema,
    learning_publication_review_schema,
)
from fyralis.providers.material_pages import fit_material_page
from fyralis.providers.state_review_session import draft_edit_schema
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
    LearningSourceReadError,
    LearningSourceReference,
    PersonGoalCoverageReview,
    PersonGoalSession,
    PersonGoalUnderstanding,
    SemanticHostDefect,
    ToolAllowanceExhausted,
    person_goal_schema,
)
from fyralis.semantic_loop import LearningSourcePage as SourceReadPage

_HOST = "127.0.0.1"
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_COMMIT_SHA = re.compile(r"^[a-f0-9]{40}$")
_GENERATION_ID = re.compile(r"^gix_v1_[a-f0-9]{64}$")
_LEARNING_PASS_TOOL_LIMIT = 128  # One shared resource allowance, independent of Search depth.
McpEventSink = Callable[[dict[str, object]], None]


class _ReadContinuations:
    """Bind model choices to exact pages; never cache an authorized read result."""

    def __init__(self) -> None:
        self._nonce = secrets.token_hex(16)
        self._choices: dict[str, tuple[str, tuple[str, ...], int]] = {}
        self._entries: dict[str, str] = {}
        self._goal_scopes: dict[str, str] = {}
        self._goal_context_scope: tuple[str, str] | None = None

    def issue(
        self, kind: str, resource: tuple[str, ...], cursor: int | None, *, commit: bool = True
    ) -> str | None:
        if cursor is None:
            return None
        identity = (kind, resource, cursor)
        token = "read:" + hashlib.sha256((self._nonce + repr(identity)).encode()).hexdigest()[:24]
        if commit:
            self._choices[token] = identity
        return token

    def resolve(self, kind: str, resource: tuple[str, ...], choice: str | None) -> int:
        if choice is None:
            return 0
        selected = self._choices.get(choice)
        if selected is None or selected[:2] != (kind, resource):
            raise ToolError(
                "Choose the continuation issued for this exact read scope. "
                "Omit continuation to start, or copy its choice from the current read/preparation. "
                "A fresh preparation restores saved read progress."
            )
        return selected[2]

    def query(
        self, kind: str, scope: str, query: dict[str, Any]
    ) -> tuple[dict[str, Any], tuple[str, ...]]:
        supplied = {key: value for key, value in query.items() if key != "continuation"}
        choice = query.get("continuation")
        if choice is None:
            resource: tuple[str, ...] = (scope, json.dumps(supplied, sort_keys=True))
            return {**supplied, "offset": 0}, resource
        selected = self._choices.get(choice)
        if selected is None or selected[0] != kind or selected[1][0] != scope:
            raise ToolError(
                "Choose the continuation issued for this exact read scope. "
                "Omit continuation to start, or copy its choice from the current read/preparation. "
                "A fresh preparation restores saved read progress."
            )
        resource, cursor = selected[1:]
        original = json.loads(resource[1])
        if supplied and supplied != original:
            raise ToolError(
                "Continue with query={continuation:<issued choice>} alone; "
                "the host restores the original query. Omit continuation to start a new query."
            )
        return {**original, "offset": cursor}, resource

    def page(
        self, kind: str, resource: tuple[str, ...], view: dict[str, Any], next_field: str
    ) -> dict[str, Any]:
        return {**view, "continuation": self.issue(kind, resource, view.get(next_field))}

    def material(self, view: dict[str, Any], *, seed_scope: str | None = None) -> dict[str, Any]:
        """Reissue saved read progress after preparation, including a cold session."""
        result = copy.deepcopy(view)
        if isinstance(result.get("prepared_question"), dict):
            result["prepared_question"] = self.material(result["prepared_question"])
        seed = result.get("seed_id", "") if seed_scope is None else seed_scope
        rows = [*result.get("index", ()), *result.get("selected_entries", ())]
        if isinstance(result.get("target"), dict):
            rows.append(result["target"])
        for row in rows:
            if isinstance(row, dict) and row.get("entry_version_id") and row.get("object_id"):
                self._entries[row["entry_version_id"]] = row["object_id"]
        eligible = result.get("eligible_entry_version_ids") or tuple(
            row["entry_version_id"]
            for row in rows
            if isinstance(row, dict) and "entry_version_id" in row
        )
        for progress in result.get("history_read_receipts", ()):
            entry = next(
                (
                    entry
                    for entry in eligible
                    if self._entries.get(entry) == progress.get("object_id")
                ),
                None,
            )
            if entry is not None:
                progress["entry_version_id"] = entry
                resource = (seed, entry)
                progress["continuation"] = self.issue(
                    "history", resource, progress.get("next_after_sequence")
                )
                progress["page"] = self.issue("history", resource, progress["after_sequence"])
        for progress in result.get("source_read_progress", ()):
            resource = (seed, progress["source_locator"])
            progress["continuation"] = self.issue("source", resource, progress.get("next_offset"))
            progress["pages"] = [
                self.issue("source", resource, offset)
                for offset in progress.get("available_page_offsets", ())
            ]
        return result

    def pending(self, view: dict[str, Any], seed: str = "") -> dict[str, Any]:
        result = copy.deepcopy(view)
        for pending in result.get("pending_reads", ()):
            if pending.get("kind") == "history" and "entry_version_id" in pending:
                pending["continuation"] = self.issue(
                    "history", (seed, pending["entry_version_id"]), pending.get("after_sequence", 0)
                )
            elif pending.get("kind") == "source" and "source_locator" in pending:
                pending["continuation"] = self.issue(
                    "source", (seed, pending["source_locator"]), pending.get("offset", 0)
                )
        return result

    def goal_resource(self, source: str) -> tuple[str, ...]:
        return (source, self._goal_scopes.get(source, ""))

    def goal_sources(self, view: dict[str, Any]) -> dict[str, Any]:
        result = copy.deepcopy(view)

        page = result.get("context_page")
        if isinstance(page, dict):
            self._goal_context_scope = (page["scope"], page["view"])
            result["continuation"] = self.issue(
                "goal-context", self._goal_context_scope, page["next_offset"]
            )
        if isinstance(result.get("context_update"), dict):
            result["context_update"] = self.goal_sources(result["context_update"])

        cards = [
            result,
            *result.get("sources", ()),
            *result.get("original_sources", ()),
            *result.get("mandatory_original_sources", ()),
        ]
        for card in cards:
            if not isinstance(card, dict):
                continue
            source = card.get("source", card.get("handle"))
            if not isinstance(source, str) or "next_offset" not in card:
                continue
            if isinstance(card.get("read_scope"), str):
                self._goal_scopes[source] = card["read_scope"]
            card["continuation"] = self.issue(
                "goal-source", self.goal_resource(source), card["next_offset"]
            )
        return result


class _CodeSearchNeedArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    question: Annotated[str, Field(min_length=1, max_length=512)]
    evidence_handles: Annotated[list[str], Field(min_length=1, max_length=8)]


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


def _argument_rejection(
    name: str, schema: dict[str, Any], issues: list[dict[str, Any]]
) -> CallToolResult:
    """Use the registered contract; never echo rejected values or infer a submission."""
    feedback = {
        "status": "rejected",
        "acknowledged": False,
        "error": f"{name}_invalid_arguments",
        "issues": issues,
        "input_schema": schema,
        "instruction": "Correct the named fields against this tool's input_schema and retry. "
        "No operation was executed; retain previously delivered context and valid draft work.",
    }
    return CallToolResult(
        content=[TextContent(type="text", text=f"{name}_invalid_arguments: see structuredContent")],
        structured_content=feedback,
        is_error=True,
    )


class _LearningSourceReadFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["rejected"] = "rejected"
    acknowledged: Literal[False] = False
    code: Literal[
        "invalid_source_reference", "ambiguous_source_reference", "source_unavailable_in_snapshot"
    ]
    field: Literal["source_reads", "source_locator", "questions"]
    reason: str
    instruction: str


def _learning_source_read_feedback(error: LearningSourceReadError, name: str) -> dict[str, Any]:
    """One safe source-port contract; never expose exception text or rejected locators."""
    reasons = {
        "invalid_source_reference": "invalid_source_reference: use a supported exact source "
        "address.",
        "ambiguous_source_reference": "ambiguous_source_reference: this reference does not "
        "select one authorized source. Use an exact locator from delivered source metadata.",
        "source_unavailable_in_snapshot": "source_unavailable_in_snapshot: the requested source "
        "is unavailable in this authorized snapshot. Use an exact locator "
        "from delivered source metadata, search for another available source, "
        "or retain the evidence gap in your qualified result.",
    }
    return _LearningSourceReadFeedback(
        code=error.code,
        field=error.field
        or ("source_reads" if name == "search_state_history" else "source_locator"),
        reason=reasons[error.code],
        instruction="For discovery, put business labels in questions and omit source_reads. "
        "Use a returned exact source_locator for a corrected read; do not invent an address "
        "or repeat the unchanged reference. If no available source settles it, retain the "
        "evidence gap; a failed read does not establish absence.",
    ).model_dump(mode="json")


def _learning_argument_issues(
    errors: list[Any], outer: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Keep schema coordinates through Learning's bounded correction owner.

    Select a compatible union branch, rather than reporting every other operation's
    requirements. Values are never echoed; the accompanying schema is authoritative.
    """

    def issue(path: list[Any], code: str, **details: Any) -> dict[str, Any]:
        pointer = "/" + "/".join(str(p).replace("~", "~0").replace("/", "~1") for p in path)
        return {"path": pointer, "code": code, **details}

    def collect(error: Any) -> list[dict[str, Any]]:
        path = list(error.absolute_path)
        if error.context:
            options = error.schema.get(error.validator, [])
            groups: dict[int, list[Any]] = {}
            for child in error.context:
                groups.setdefault(child.schema_path[0], []).append(child)
            if isinstance(error.instance, dict):
                operations = [o.get("properties", {}).get("operation", {}) for o in options]
                allowed = sorted(
                    {
                        v
                        for o in operations
                        for v in o.get("enum", [o.get("const")])
                        if isinstance(v, str)
                    }
                )
                if allowed and "operation" not in error.instance:
                    return [issue([*path, "operation"], "required", allowed=allowed)]
                if allowed:
                    matching = {
                        i
                        for i, o in enumerate(operations)
                        if error.instance.get("operation") in o.get("enum", [o.get("const")])
                    }
                    groups = {i: g for i, g in groups.items() if i in matching} or groups
                object_groups = {
                    i: g for i, g in groups.items() if options[i].get("type") != "null"
                }
                groups = object_groups or groups
            candidates = [
                [item for child in group for item in collect(child)] for group in groups.values()
            ]
            return min(candidates, key=len) if candidates else []
        if error.validator == "required":
            return [
                issue([*path, key], "required")
                for key in error.validator_value
                if key not in error.instance
            ]
        if error.validator == "additionalProperties":
            return [
                issue([*path, key], "extra_forbidden")
                for key in sorted(error.instance)
                if key not in error.schema.get("properties", {})
            ]
        details = {}
        if error.validator in {"type", "enum", "const"}:
            details["expected"] = error.validator_value
        return [issue(path, str(error.validator), **details)]

    found = [issue(list(x["path"]), x["code"]) for x in outer]
    found.extend(item for error in errors for item in collect(error))
    return list({json.dumps(x, sort_keys=True): x for x in found}.values())[:16]


class _ContractMcpServer(MCPServer):
    """Preserve SDK validation paths without exposing its rejected input values."""

    references: AssimilationHandles | None = None
    learning_material_pages: bool = False

    async def list_tools(self) -> Any:
        tools = await super().list_tools()
        if self.learning_material_pages:
            tools = [
                tool.model_copy(
                    update={
                        "output_schema": {
                            "type": "object",
                            "$defs": (tool.output_schema or {}).get("$defs", {}),
                            "anyOf": [
                                {
                                    key: value
                                    for key, value in (
                                        tool.output_schema or {"type": "object"}
                                    ).items()
                                    if key != "$defs"
                                },
                                MaterialPage.model_json_schema(),
                            ],
                        }
                    }
                )
                if tool.name in LEARNING_DELIVERY_TOOLS
                else tool
                for tool in tools
            ]
        if self.references is None:
            return tools
        return [
            tool.model_copy(update={"input_schema": self.references.schema(tool.input_schema)})
            for tool in tools
        ]

    async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None) -> Any:
        try:
            return await super().call_tool(name, arguments, context)
        except ToolError as error:
            # The SDK wraps a deliberately raised ToolError once. Unwrap only that
            # expected wrapper; UnexpectedToolError and arbitrary faults stay hard failures.
            cause = error.__cause__
            if type(error) is ToolError and type(cause) is ToolError:
                cause = cause.__cause__
            if type(error) is ToolError and isinstance(cause, LearningSourceReadError):
                feedback = _learning_source_read_feedback(cause, name)
                return CallToolResult(
                    content=[TextContent(type="text", text=feedback["reason"])],
                    structured_content=feedback,
                    is_error=True,
                )
            if type(error) is not ToolError or not isinstance(error.__cause__, ValidationError):
                raise
            schema = next(
                tool.input_schema for tool in await self.list_tools() if tool.name == name
            )
            return _argument_rejection(
                name,
                schema,
                [
                    {"path": list(issue["loc"]), "code": issue["type"]}
                    for issue in error.__cause__.errors(include_input=False, include_url=False)
                ],
            )


@dataclass
class NativeToolUsage:
    calls: int = 0


class _StrictSearchArguments(Extension):
    """Reject fields the SDK's generated function schema would otherwise ignore."""

    identifier = "dev.fyralis/private-search-strict-input"

    def __init__(
        self,
        rejected: Callable[[str], None],
        tool_usage: NativeToolUsage | None = None,
    ) -> None:
        self._rejected = rejected
        self.references: AssimilationHandles | None = None
        self.invalid_learning_submit: (
            Callable[[object, list[dict[str, Any]], dict[str, Any]], dict[str, object]] | None
        ) = None
        self.invalid_learning_capability_publish: (
            Callable[[object, list[dict[str, Any]], dict[str, Any]], dict[str, object]] | None
        ) = None
        self.pass_budget_enabled = False
        self.tool_contracts: Callable[[], Awaitable[list[Any]]] | None = None
        self.expose_shared_budget = False
        self.tool_usage = tool_usage if tool_usage is not None else NativeToolUsage()
        self.pass_tool_limit = 32
        self.pass_control_tools: frozenset[str] = frozenset()
        self.pass_control_reserve = 0
        self.result_label = "Learning result is in structuredContent."
        self.budget_label = "Learning pass tool budget exhausted"
        self.checkpoint_budget: Callable[[str, dict[str, Any]], dict[str, object]] | None = None
        self.contract_override: (
            Callable[[str, dict[str, Any], dict[str, Any]], dict[str, Any]] | None
        ) = None
        self.refresh_state_draft: Callable[[], dict[str, Any]] | None = None
        self.learning_delivery_boundary: Callable[[dict[str, Any]], dict[str, Any]] | None = None
        self.learning_response: Callable[[CallToolResult, str], CallToolResult] | None = None
        self.learning_admission: Callable[[CallToolRequestParams], CallToolResult | None] | None = (
            None
        )
        self._delivery_lock = asyncio.Lock()

    async def intercept_tool_call(
        self,
        params: CallToolRequestParams,
        ctx: ServerRequestContext[Any, Any],
        call_next: CallNext,
    ) -> HandlerResult:
        if self.learning_response is None or params.name not in LEARNING_DELIVERY_TOOLS:
            return await self._intercept_tool_call(params, ctx, call_next)
        async with self._delivery_lock:
            boundary = self.learning_delivery_boundary
            if boundary is not None:
                boundary({"phase": "begin"})
            try:
                result = await self._intercept_tool_call(params, ctx, call_next)
                assert isinstance(result, CallToolResult)
                if isinstance(result, CallToolResult):
                    result = await asyncio.to_thread(self.learning_response, result, params.name)
                if boundary is not None:
                    failed = result.is_error or bool(
                        (result.structured_content or {}).get("source_is_error")
                    )
                    boundary(
                        {
                            "phase": "rollback" if failed else "commit",
                            "response": result.structured_content,
                            "tool": params.name,
                        }
                    )
                return result
            except BaseException:
                if boundary is not None:
                    boundary({"phase": "rollback"})
                raise

    async def _intercept_tool_call(
        self,
        params: CallToolRequestParams,
        ctx: ServerRequestContext[Any, Any],
        call_next: CallNext,
    ) -> HandlerResult:
        assert self.tool_contracts is not None
        contract = next(
            (tool.input_schema for tool in await self.tool_contracts() if tool.name == params.name),
            None,
        )
        if contract is not None and self.contract_override is not None:
            contract = self.contract_override(params.name, dict(params.arguments or {}), contract)
        if self.pass_budget_enabled:
            if (
                self.pass_control_reserve
                and params.name not in self.pass_control_tools
                and (self.tool_usage.calls >= self.pass_tool_limit - self.pass_control_reserve)
            ):
                self._rejected("source_allowance_reserved_for_submission")
                return CallToolResult(
                    content=[
                        TextContent(
                            type="text",
                            text="Source allowance exhausted; submit "
                            "delivered support or preserve uncertainty.",
                        )
                    ],
                    structured_content={
                        "acknowledged": False,
                        "error": "Source allowance exhausted; submission/correction reserved.",
                        "budget": {
                            "total_calls_remaining": max(
                                0, self.pass_tool_limit - self.tool_usage.calls
                            ),
                            "source_calls_remaining": 0,
                            "total_call_limit": self.pass_tool_limit,
                        },
                    },
                )
            self.tool_usage.calls += 1
            if self.tool_usage.calls > self.pass_tool_limit and (
                self.pass_control_reserve or params.name not in self.pass_control_tools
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
        supplied = set(params.arguments or {})
        required = set(contract.get("required", ())) if contract is not None else set()
        declared = set(contract.get("properties", ())) if contract is not None else set()
        issues = (
            [
                *({"path": [key], "code": "missing"} for key in sorted(required - supplied)),
                *(
                    {"path": [key], "code": "extra_forbidden"}
                    for key in sorted(supplied - declared)
                ),
            ]
            if contract is not None
            else []
        )
        validation_errors: list[Any] = []
        outer_issues = list(issues)
        if contract is not None and not issues:
            # WithJsonSchema advertises nested dict fields which the SDK does not
            # itself validate. Keep their feedback under the same operation owner
            # as outer envelope mistakes: Learning saves a valid account before
            # rejecting its effect and owns its bounded correction allowance.
            validation_errors = list(
                Draft202012Validator(contract).iter_errors(params.arguments or {})
            )
            error = best_match(validation_errors)
            if error is not None:
                issues = [{"path": list(error.absolute_path), "code": str(error.validator)}]
        if issues:
            self._rejected(f"{params.name}_invalid_arguments")
            invalid_learning_call = (
                self.invalid_learning_submit
                if params.name == "submit_learning_result"
                else self.invalid_learning_capability_publish
                if params.name == "publish_learning_capabilities"
                else None
            )
            if invalid_learning_call is not None:
                result = invalid_learning_call(
                    params.arguments,
                    _learning_argument_issues(validation_errors, outer_issues),
                    contract or {},
                )
                return CallToolResult(
                    content=[
                        TextContent(
                            type="text",
                            text=self.result_label
                            if self.pass_budget_enabled
                            else json.dumps(result),
                        )
                    ],
                    structured_content=result,
                )
            return _argument_rejection(
                params.name,
                contract or {},
                issues,
            )
        if self.learning_admission is not None:
            feedback = self.learning_admission(params)
            if feedback is not None:
                return feedback
        original = params.arguments
        try:
            if self.references is not None:
                params.arguments = self.references.decode(original or {})
            response = await call_next(ctx)
        except AssimilationReferenceError as error:
            self._rejected(error.feedback["code"])
            return CallToolResult(
                content=[TextContent(type="text", text="Unknown reference; see structuredContent")],
                structured_content=error.feedback,
                is_error=True,
            )
        finally:
            params.arguments = original
        # A lookup/read can add required State after an earlier successful stage.
        # Return its rejection while the same author can still explicitly amend it.
        if (
            self.refresh_state_draft is not None
            and isinstance(response, CallToolResult)
            and isinstance(response.structured_content, dict)
            and response.structured_content.get("context_delta")
        ):
            draft_status = await asyncio.to_thread(self.refresh_state_draft)
            if draft_status.get("settled") is False:
                response = response.model_copy(
                    update={
                        "structured_content": {
                            **response.structured_content,
                            "draft_status": draft_status,
                        },
                    }
                )
        if self.references is not None and isinstance(response, CallToolResult):
            payload = response.structured_content
            if payload is not None:
                shown = self.references.tool_result(
                    payload,
                    feedback_only=bool(response.is_error or params.name == "read_state_draft"),
                )
                response = response.model_copy(
                    update={
                        "structured_content": shown,
                        "content": [
                            TextContent(type="text", text="Result is in structuredContent.")
                        ],
                    }
                )
        if (
            isinstance(response, CallToolResult)
            and response.is_error
            and (response.structured_content or {}).get("error")
            == f"{params.name}_invalid_arguments"
        ):
            self._rejected(f"{params.name}_invalid_arguments")
        if (
            params.name == "read_evidence"
            and isinstance(response, CallToolResult)
            and response.is_error
        ):
            if not (response.structured_content or {}).get("issues"):
                self._rejected("read_evidence_invalid_arguments")
            response = response.model_copy(
                update={
                    "content": [
                        TextContent(
                            type="text",
                            text=(
                                "read_evidence requires an issued Evidence/passage choice, or "
                                "offered State beliefs with start/full and their continuations. "
                                "Check navigation before retrying."
                            ),
                        )
                    ],
                }
            )
        if (
            (self.pass_budget_enabled or params.name == "search_memory")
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
                update={
                    "content": [TextContent(type="text", text=label)],
                    "structured_content": {
                        **response.structured_content,
                        **(
                            {
                                "tool_budget": {
                                    "limit": self.pass_tool_limit,
                                    "remaining": max(
                                        0, self.pass_tool_limit - self.tool_usage.calls
                                    ),
                                }
                            }
                            if self.expose_shared_budget
                            else {}
                        ),
                    },
                }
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
        learning_read_history: Callable[..., dict[str, object]] | None = None,
        learning_read_source: Callable[..., dict[str, object]] | None = None,
        learning_submission_schema: dict[str, object] | None = None,
        learning_pass_tools: dict[str, Callable[[dict[str, Any]], dict[str, object]]] | None = None,
        learning_pass_publication_review: bool = False,
        learning_host_resume_batch: Callable[[], bool] | None = None,
        goal_reasoning_tools: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] | None = None,
        learning_budget_checkpoint: Callable[[str, dict[str, Any]], dict[str, object]]
        | None = None,
        discovery_schema: dict[str, object] | None = None,
        identity_batch_tools: dict[str, Callable[..., dict[str, object]]] | None = None,
        state_review_tools: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] | None = None,
        state_review_schema: dict[str, Any] | None = None,
        lookup_investigations: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        lookup_goals: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        goal_lookup_batch_enabled: bool = False,
        read_document_sections: Callable[[tuple[str, ...]], dict[str, Any]] | None = None,
        identity_review: IdentityReviewSession | None = None,
        goal_review: GoalReviewSession | None = None,
        person_goals: PersonGoalSession | None = None,
        person_goals_review: bool = False,
        references: AssimilationHandles | None = None,
        tool_call_limit: int = _LEARNING_PASS_TOOL_LIMIT,
        tool_usage: NativeToolUsage | None = None,
        code_receipt_sink: McpEventSink | None = None,
        maximum_code_searches: int = 2,
    ) -> None:
        if type(tool_call_limit) is not int or tool_call_limit < 1:
            raise ValueError("Native tool limit must be a positive integer")
        self._tool_call_limit = tool_call_limit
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
        self._read_continuations = _ReadContinuations()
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
        self._host_defect_reported = False
        self._learning_budget_checkpoint = learning_budget_checkpoint
        self._learning_budget_receipt: dict[str, object] | None = None
        self._closed = Event()
        self._call_ordinal = 0
        self._material_views: dict[str, dict[str, Any]] = {}
        self._material_tools = learning_pass_tools or {}
        config = self._material_tools.get("_material_delivery_config")
        self._material_limit = int(cast(int, config({})["characters"])) if config else 100_000
        self._code_call_count = 0
        self._completed_code_call_count = 0
        self._maximum_code_searches = maximum_code_searches
        self._socket: socket.socket | None = None
        self._server: Server | None = None
        self._thread: Thread | None = None
        strict_arguments = _StrictSearchArguments(self._reject, tool_usage)
        strict_arguments.references = references
        self._mcp = _ContractMcpServer(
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

        self._mcp.references = references
        if learning_pass_tools is not None:
            self._mcp.learning_material_pages = True
            strict_arguments.learning_response = self._finalize_learning_response
            strict_arguments.learning_admission = self._learning_admission
            strict_arguments.learning_delivery_boundary = learning_pass_tools.get(
                "_delivery_boundary"
            )
        strict_arguments.tool_contracts = self._mcp.list_tools
        if state_review_tools is not None and "refresh" in state_review_tools:

            def refresh_state_draft() -> dict[str, Any]:
                with self._execution_lock:
                    try:
                        return state_review_tools["refresh"]({})
                    except SemanticHostDefect as error:
                        self._abort_host_defect(error)

            strict_arguments.refresh_state_draft = refresh_state_draft
        self._register_search(execute_search)
        self._register_code_search_v2()

        if goal_review is not None:
            strict_arguments.pass_budget_enabled = True
            strict_arguments.pass_tool_limit = GOAL_REVIEW_TOOL_LIMIT
            # Session admission owns the finite total and reserves two controls.
            # Source refusals in either layer cannot consume that reserve.
            strict_arguments.pass_control_tools = frozenset({"submit_goal_review"})
            strict_arguments.pass_control_reserve = 2
            strict_arguments.budget_label = "Goal review tool budget exhausted"
            strict_arguments.result_label = "Goal review result is in structuredContent."

            @self._mcp.tool(name="search_goal_context", structured_output=True)
            def search_goal_context(goal: str, query: str) -> dict[str, object]:
                with self._execution_lock:
                    result = goal_review.search_context(goal, query)
                    self._emit_tool_result({"event": "goal_review_search", "result": result})
                    return result

            @self._mcp.tool(name="read_goal_source", structured_output=True)
            def read_goal_source(source: str, continuation: str | None = None) -> dict[str, object]:
                with self._execution_lock:
                    offset = self._read_continuations.resolve(
                        "goal-source", self._read_continuations.goal_resource(source), continuation
                    )
                    result = self._read_continuations.page(
                        "goal-source",
                        self._read_continuations.goal_resource(source),
                        goal_review.read_source(source, offset),
                        "next_offset",
                    )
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
            strict_arguments.pass_budget_enabled = True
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
            def read_person_source(source: str, continuation: str | None = None) -> dict[str, Any]:
                with self._execution_lock:
                    offset = self._read_continuations.resolve(
                        "person-source", (source,), continuation
                    )
                    result = self._read_continuations.page(
                        "person-source",
                        (source,),
                        person_goals.source(source, offset),
                        "next_offset",
                    )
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
            strict_arguments.pass_budget_enabled = True
            strict_arguments.pass_tool_limit = IDENTITY_REVIEW_TOOL_LIMIT
            strict_arguments.pass_control_tools = frozenset({"submit_identity_review"})
            strict_arguments.pass_control_reserve = 2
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
            def read_identity_source(
                source: str, continuation: str | None = None
            ) -> dict[str, object]:
                with self._execution_lock:
                    offset = self._read_continuations.resolve(
                        "identity-source", (source,), continuation
                    )
                    result = self._read_continuations.page(
                        "identity-source",
                        (source,),
                        identity_review.read_source(source, offset),
                        "next_offset",
                    )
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

        self._register_identity_batch(
            identity_batch_tools,
            strict_arguments,
            state_read_enabled=(
                state_review_tools is not None
                and identity_batch_tools is not None
                and "apply" not in identity_batch_tools
            ),
        )

        if (
            state_review_tools is not None
            or lookup_investigations is not None
            or lookup_goals is not None
        ):
            if state_review_tools is not None and (
                learning_search is not None or learning_pass_tools is not None
            ):
                raise ValueError("State review belongs to Assimilation")
            if not strict_arguments.pass_budget_enabled:
                strict_arguments.pass_budget_enabled = True
            if learning_search is None and learning_pass_tools is None:
                strict_arguments.result_label = "Trusted review result is in structuredContent."
                strict_arguments.budget_label = "Assimilation conversation tool budget exhausted"

        if evidence_navigation is not None:
            if not strict_arguments.pass_budget_enabled:
                raise ValueError("Evidence navigation requires the shared review surface")

            def read_evidence(
                reads: list[dict[str, Any]],
            ) -> dict[str, Any]:
                with self._execution_lock:
                    try:
                        result = evidence_navigation.read_selected(reads)
                    except ValueError as error:
                        # The existing read checks use fixed safe messages. Keep failed
                        # arguments out of feedback; a handle may no longer be authorized.
                        result = {
                            "error": "evidence_read_rejected",
                            "message": str(error),
                            **getattr(error, "feedback", {}),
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

            # Listing and strict call validation share this host's concrete contract.
            read_evidence.__annotations__["reads"] = Annotated[
                list[dict[str, Any]], WithJsonSchema(evidence_navigation.selection_schema())
            ]
            self._mcp.tool(
                name="read_evidence",
                structured_output=True,
                description="Read issued Evidence with start/full or a passage choice. "
                "Batch offered State beliefs, each with up to eight originals and its own "
                "opaque continuation. Original source access is rechecked.",
            )(read_evidence)

        if read_document_sections is not None:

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

        self._register_state_review(state_review_tools, strict_arguments, state_review_schema)

        self._register_investigations(
            lookup_investigations,
            strict_arguments,
            host_owned_page_size=state_review_schema is not None
            or bool(learning_pass_tools and "learning_submission_schema" in learning_pass_tools),
            batch_pages=learning_host_resume_batch,
        )
        self._register_goals(lookup_goals, strict_arguments, goal_lookup_batch_enabled)

        self._register_identity_lookup(lookup_identity)

        self._register_identity_submission(apply_identity)

        self._register_learning_hypothesis(
            learning_search,
            submit_learning,
            strict_arguments,
            learning_submission_schema,
            learning_read_history,
            learning_read_source,
        )

        self._register_learning_pass(
            learning_pass_tools,
            discovery_schema,
            strict_arguments,
            learning_pass_publication_review,
            batch_reads=goal_reasoning_tools is None,
            host_batching=learning_host_resume_batch,
        )
        self._register_goal_reasoning(goal_reasoning_tools)
        if goal_reasoning_tools is not None and not strict_arguments.pass_budget_enabled:
            strict_arguments.pass_budget_enabled = True
            strict_arguments.pass_tool_limit = self._tool_call_limit

    @staticmethod
    def _material_size(response: CallToolResult) -> int:
        # Both actual MCP aliases and the SDK's decoded view include metadata and the notice.
        return max(
            len(json.dumps(response.model_dump(mode="json", by_alias=aliases), ensure_ascii=False))
            for aliases in (False, True)
        )

    def _learning_admission(self, params: CallToolRequestParams) -> CallToolResult | None:
        if params.name not in {"publish_learning_capabilities", "submit_learning_result"}:
            return None
        arguments = params.arguments or {}
        seed = arguments.get("seed_id")
        unread = any(
            v["seed"] == seed
            and v["tool"]
            in {
                "read_learning_material",
                "read_learning_history",
                "read_learning_source",
                "read_learning_evidence",
            }
            and any(
                set(unit) & {"entries", "content", "records", "text", "reads"}
                for unit in v["units"][v["position"] :]
            )
            for v in self._material_views.values()
        )
        if not unread:
            return None
        proposed = arguments.get("publication", arguments.get("result", {}))
        coverage = proposed.get("read_coverage") if isinstance(proposed, dict) else None
        authorize = self._material_tools.get("_material_authorize")
        if coverage is None and authorize is not None:
            coverage = authorize({"seed_id": seed}).get("read_coverage")
        if (
            isinstance(coverage, dict)
            and coverage.get("mode") == "bounded"
            and coverage.get("limits")
        ):
            return None
        return CallToolResult(
            content=[
                TextContent(
                    type="text", text="Finish the started material read; see structuredContent"
                )
            ],
            structured_content={
                "status": "rejected",
                "code": "pending_material_read",
                "acknowledged": False,
                "pending_material": self._pending_material(),
                "instruction": "Complete the issued pages of the started read, or explicitly "
                "declare read_coverage mode=bounded with its actual limits. "
                "No publication occurred.",
            },
        )

    def _pending_material(self, *, excluding: str = "") -> list[dict[str, Any]]:
        return [
            {
                "seed_id": v["seed"],
                "source_tool": v["tool"],
                "continuation": self._read_continuations.issue(
                    "material",
                    (v["seed"], scope, str(self._material_limit)),
                    v["position"],
                    commit=False,
                ),
                "remaining_fields": material_remaining_fields(v["units"], v["position"]),
            }
            for scope, v in self._material_views.items()
            if scope != excluding and v["position"] < len(v["units"])
        ]

    def _material_page(
        self,
        scope: str,
        offset: int,
        limit: int,
        budget: dict[str, float] | None = None,
        *,
        replay: bool = True,
    ) -> dict[str, Any]:
        view = self._material_views[scope]
        resource = (view["seed"], scope, str(limit))
        response = view["response"]

        def frame(fields: dict[str, Any], end: int) -> dict[str, Any]:
            return MaterialPage(
                seed_id=view["seed"],
                source_tool=view["tool"],
                source_is_error=response.is_error,
                fields=fields,
                page=cast(
                    str,
                    self._read_continuations.issue(
                        "material",
                        resource,
                        offset,
                        commit=False,
                    ),
                ),
                continuation=self._read_continuations.issue(
                    "material",
                    (view["seed"], scope, str(self._material_limit)),
                    end if end < len(view["units"]) else None,
                    commit=False,
                ),
                complete=end == len(view["units"]),
                remaining_fields=material_remaining_fields(view["units"], end),
                pending_material=tuple(self._pending_material(excluding=scope)),
                session_time_budget=budget,
            ).model_dump(mode="json", exclude_none=False)

        if not replay and offset < view["position"] and not response.is_error:
            page = frame({}, view["position"])
            page["instruction"] = (
                "This exact page was already delivered. Reuse its earlier fields; "
                "continuation points to the first unfinished material. If the response was "
                "lost, call prepare_learning_question with this same page choice and "
                "view='restore' to reread it losslessly with fresh authorization."
            )
            return page

        page, end = fit_material_page(
            view["units"],
            offset,
            frame,
            lambda fields: self._material_size(
                response.model_copy(
                    update={
                        "structured_content": fields,
                        "is_error": False,
                        "content": [
                            TextContent(
                                type="text", text="Learning material page; see structuredContent"
                            )
                        ],
                    }
                )
            ),
            limit,
            owner="Learning",
        )
        # Commit only the two choices actually sent, not trial positions considered by fitting.
        self._read_continuations.issue("material", resource, offset)
        self._read_continuations.issue(
            "material",
            (view["seed"], scope, str(self._material_limit)),
            end if end < len(view["units"]) else None,
        )
        for pending_scope, pending in self._material_views.items():
            if pending_scope != scope and pending["position"] < len(pending["units"]):
                self._read_continuations.issue(
                    "material",
                    (pending["seed"], pending_scope, str(self._material_limit)),
                    pending["position"],
                )
        view["position"] = max(view["position"], end)
        return page

    def _read_material_page(
        self,
        seed_id: str,
        choice: str,
        *,
        restore: bool = False,
        limit: int | None = None,
    ) -> dict[str, Any]:
        selected = self._read_continuations._choices.get(choice)
        if selected is None or selected[0] != "material" or selected[1][0] != seed_id:
            raise ToolError("Choose the material continuation issued for this exact seed")
        _, resource, offset = selected
        view = self._material_views.get(resource[1])
        if view is None:
            raise ToolError("Material view is unavailable; prepare the current question")
        authorize = self._material_tools.get("_material_authorize")
        if authorize is None:
            raise SemanticHostDefect("Learning page has no native authorization owner")
        try:
            checked = authorize({"seed_id": seed_id, "binding": view["binding"]})
        except ValueError as error:
            raise ToolError(str(error)) from error
        if checked.get("status") == "budget_paused":
            return checked
        if checked.get("binding") != view["binding"]:
            raise ToolError("Material snapshot changed; prepare the current question")
        return self._material_page(
            resource[1],
            offset,
            min(int(resource[2]), limit) if limit is not None else int(resource[2]),
            cast(dict[str, float] | None, checked.get("session_time_budget")),
            replay=restore,
        )

    def _finalize_learning_response(
        self,
        response: CallToolResult,
        tool: str,
        *,
        seed_id: str | None = None,
        limit: int | None = None,
    ) -> CallToolResult:
        limit = self._material_limit if limit is None else limit
        packet = response.structured_content
        if not isinstance(packet, dict):
            if self._material_size(response) > limit:
                self._abort_host_defect(
                    SemanticHostDefect("Unstructured Learning response exceeds its budget")
                )
            return response
        if packet.get("status") in {
            "material_page",
            "budget_paused",
            "research_time_reserved_for_goals",
        }:
            if self._material_size(response) > limit:
                self._abort_host_defect(
                    SemanticHostDefect("Learning control/page exceeds its budget")
                )
            return response
        if self._material_size(response) <= limit:
            # A small acknowledgement/correction must not acquire ownership of
            # unrelated unread material. Its pending choices were issued with
            # the original pages; admission still owns read completion.
            return response
        # Native producers own delivery scope. Model arguments and selection
        # ordering cannot establish it. Initial discovery supplies its host scope.
        prepared_question = packet.get("prepared_question")
        seed = (
            prepared_question.get("seed_id")
            if isinstance(prepared_question, dict)
            else packet.get("seed_id") or seed_id
        )
        authorize = self._material_tools.get("_material_authorize")
        if not seed or authorize is None:
            self._abort_host_defect(
                SemanticHostDefect("Oversized Learning delivery has no native read owner")
            )
        try:
            binding = authorize({"seed_id": seed})["binding"]
            semantic = {k: v for k, v in packet.items() if k != "session_time_budget"}
            scope = hashlib.sha256(
                json.dumps(
                    [seed, tool, binding, semantic, response.is_error],
                    sort_keys=True,
                    ensure_ascii=False,
                ).encode()
            ).hexdigest()
            created = scope not in self._material_views
            self._material_views.setdefault(
                scope,
                {
                    "seed": seed,
                    "tool": tool,
                    "binding": binding,
                    "response": response.model_copy(
                        update={
                            "content": [
                                TextContent(
                                    type="text",
                                    text="Learning material page; see structuredContent",
                                )
                            ],
                        }
                    ),
                    "units": material_page_units(packet, limit),
                    "position": 0,
                },
            )
            # Reissuing a complete producer view (including explicit full restore)
            # starts its delivery again. An ordinary page retry never reissues it.
            previous_position = self._material_views[scope]["position"]
            self._material_views[scope]["position"] = 0
            try:
                page = self._material_page(scope, 0, limit, packet.get("session_time_budget"))
            except BaseException:
                if created:
                    self._material_views.pop(scope)
                else:
                    self._material_views[scope]["position"] = previous_position
                raise
            return response.model_copy(
                update={
                    "structured_content": page,
                    "content": [
                        TextContent(
                            type="text", text="Learning material page; see structuredContent"
                        )
                    ],
                }
            )
        except SemanticHostDefect as error:
            self._abort_host_defect(error)

    def learning_initial_view(
        self,
        packet: dict[str, Any],
        seed_id: str,
        limit: int,
        *,
        tool: Literal["learning_discovery", "read_learning_evidence"] = "learning_discovery",
    ) -> dict[str, Any]:
        """Fit the first model input through the same lossless delivery boundary."""
        if tool == "read_learning_evidence":
            packet = self._read_continuations.material(packet)
        response = CallToolResult(content=[], structured_content=packet)
        result = self._finalize_learning_response(
            response,
            tool,
            seed_id=seed_id,
            limit=limit,
        )
        return result.structured_content or {}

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
                    "questions. Use read <source URL> about <topic> for selected document "
                    "sections; sources citing <URL> finds backlinks, and issues citing <URL> "
                    "limits those to Jira. Notion page URL variants identify the same page. "
                    "Truncated reference results are incomplete; use the existing expanded "
                    "breadth when needed. Merge context_delta into prior context first "
                    "when present: "
                    "it supplies existing State questions and Evidence for reconciliation. "
                    "Search metadata retains coverage and omissions. Authority, scope, limits, "
                    "and ranking are fixed by Fyralis. The default focused page is up to sixteen "
                    "results and 16,000 source characters. Set breadth to expanded only when the "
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
                    except ToolAllowanceExhausted as error:
                        return error.feedback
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
        *,
        state_read_enabled: bool,
    ) -> None:
        if identity_batch_tools is not None:
            strict_arguments.result_label = "Identity batch result is in structuredContent."
            strict_arguments.budget_label = "Shared conversation tool budget exhausted"
            strict_arguments.pass_budget_enabled = True
            strict_arguments.expose_shared_budget = True

            @self._mcp.tool(
                name="lookup_objects",
                structured_output=True,
                description=(
                    "Read an already-known subject's bounded State or find Object identities. "
                    "Use lookup:{sources:[{source:<current S#>,names:[<canonical_name or exact "
                    "alias>]}]}; the subject may be established by other issued originals. "
                    "Returns context_delta and state_reads; compare the selected State and "
                    "coverage before staging. A lookup binds no identity and grants no write "
                    "authority. Repeat incomplete names for further identity candidates."
                    if state_read_enabled
                    else "Look up names for multiple incoming sources. Repeat incomplete names "
                    "to receive further candidates; previously returned candidates remain usable."
                ),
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
                        "Apply identities in source order. Omit finish for the complete-batch "
                        "default; finish=false retains the supplied prefix without finalizing "
                        "omitted sources. Read complete current changed rows in "
                        "structuredContent.context_delta; each replaces its prior same-key row. "
                        "Omitted unchanged rows are retained; explicit withdrawals mark rows "
                        "unavailable. "
                        "before deciding changes or no change. Once state_ready is true, do not "
                        "repeat identity decisions to read State; an empty delta retains context."
                    ),
                )
                def apply_identity_batch(
                    batch: Annotated[
                        IdentityWireBatchDecisions,
                        BeforeValidator(_batch_input),
                        WithJsonSchema(inline_schema(identity_wire_model_schema())),
                    ],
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
        submission_schema: dict[str, Any] | None = None,
    ) -> None:
        if state_review_tools is not None:
            assert strict_arguments.pass_budget_enabled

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

            def stage_state_changes(submission: dict[str, Any]) -> dict[str, object]:
                return review_result("stage", submission)

            if submission_schema is not None:
                stage_state_changes.__annotations__["submission"] = Annotated[
                    dict[str, Any], WithJsonSchema(inline_schema(submission_schema))
                ]
            self._mcp.tool(
                name="stage_state_changes",
                structured_output=True,
                description="Stage the complete proposed final submission without publishing. "
                "Mechanically validate issued references and operations. Complete any issued "
                "source support assessments through amend_state_changes before settlement. "
                "Correct rejected fields through an amendment or corrected submission.",
            )(stage_state_changes)

            @self._mcp.tool(
                name="read_state_draft",
                structured_output=True,
                description="Read pending unpublished proposal and feedback. Empty query returns "
                "the full proposal after recovery. Historical drafts permit source-row selection. "
                "Grants no authority.",
            )
            def read_state_draft(
                query: Annotated[
                    dict[str, Any],
                    WithJsonSchema(
                        {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "candidate": {
                                    "type": "string",
                                    "enum": ["pending", "last_settled"],
                                },
                                "evidence": {"type": "array", "items": {"type": "string"}},
                            },
                        }
                    ),
                ],
            ) -> dict[str, object]:
                return review_result("read", query)

            amendment_schema = draft_edit_schema(submission_schema)

            def amend_state_changes(
                amendment: dict[str, Any],
            ) -> dict[str, object]:
                return review_result("amend", amendment)

            amend_state_changes.__annotations__["amendment"] = Annotated[
                dict[str, Any], WithJsonSchema(inline_schema(amendment_schema))
            ]
            self._mcp.tool(
                name="amend_state_changes",
                structured_output=True,
                description="Amend edit_targets using updates, additions, or explicit removals. "
                "Update only changed semantic fields; the host retains unchanged sibling rows. "
                "Read the draft for current choices after a stale-choice rejection. "
                "After settled:true finish with result:{done:true}.",
            )(amend_state_changes)

    def _register_goals(
        self,
        lookup_goals: Callable[[dict[str, Any]], dict[str, Any]] | None,
        strict_arguments: _StrictSearchArguments,
        batch_enabled: bool = False,
    ) -> None:
        if lookup_goals is None:
            return
        assert strict_arguments.pass_budget_enabled
        strict_arguments.expose_shared_budget = True

        @self._mcp.tool(
            name="lookup_goals",
            structured_output=True,
            description="Read-only bounded Goal catalog or target-history lookup. Query has owner "
            "(issued Object handle or null), objects (issued Object handles), goal (issued Goal "
            "handle or null), cursor (returned opaque cursor or null), limit (1..32), "
            "query (desired-state text, up to 512 characters), status (active, closed or null). "
            "For current comparisons use status:active and a short relevant query. "
            "Completeness covers only the requested scope and filters. "
            "Supply owner, objects or goal for scope; omitted other fields use defaults. "
            "History uses goal only. Continue with query={cursor:<returned token>}; the host "
            "restores scope, filters and limit. "
            + (
                "Batch independent queries as query={queries:[...]}. If one fails no new "
                "receipts are saved. Dependent cursors require an earlier call."
                if batch_enabled
                else "Batching is unavailable in this session."
            ),
        )
        def lookup_goals_tool(query: dict[str, Any]) -> dict[str, object]:
            with self._execution_lock:
                try:
                    if "queries" in query and not batch_enabled:
                        raise ValueError("Goal lookup batching is unavailable in this session")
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
        *,
        host_owned_page_size: bool = False,
        batch_pages: Callable[[], bool] | None = None,
    ) -> None:
        if lookup_investigations is not None:
            assert strict_arguments.pass_budget_enabled

            def lookup_investigations_tool(
                query: Annotated[
                    dict[str, Any],
                    WithJsonSchema(
                        {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "seed_id": {"type": "string"},
                                "question": {"type": "string"},
                                "resolution_need": {"type": "string"},
                                "focus_objects": {"type": "array", "items": {"type": "string"}},
                                "limit": {"type": "integer", "minimum": 1},
                                "continuation": {"type": ["string", "null"]},
                                "select_investigation_id": {"type": "string"},
                                "evidence_handles": {"type": "array", "items": {"type": "string"}},
                                "reason": {"type": "string"},
                            },
                        }
                    ),
                ],
            ) -> dict[str, object]:
                with self._execution_lock:
                    read_seed_id = query.get("seed_id")
                    try:
                        canonical = query
                        resource: tuple[str, ...] | None = None
                        if "select_investigation_id" in query:
                            if query.get("continuation") is not None:
                                raise ValueError("Inquiry selection does not accept a continuation")
                        else:
                            canonical, resource = self._read_continuations.query(
                                "inquiries", "", query
                            )
                        read_seed_id = canonical.get("seed_id")
                        if self._mcp.learning_material_pages and not read_seed_id:
                            raise ToolError("Prepare the selected question before inquiry lookup")
                        result = lookup_investigations(canonical)
                        if (
                            batch_pages
                            and batch_pages()
                            and resource is not None
                            and isinstance(result.get("items"), list)
                        ):
                            items = list(result["items"])
                            for _ in range(2):
                                offset = result.get("next_offset")
                                if (
                                    not isinstance(offset, int)
                                    or offset <= canonical["offset"]
                                    or strict_arguments.tool_usage.calls
                                    >= strict_arguments.pass_tool_limit
                                    - strict_arguments.pass_control_reserve
                                ):
                                    break
                                strict_arguments.tool_usage.calls += 1
                                canonical = {**canonical, "offset": offset}
                                page = lookup_investigations(canonical)
                                if page.get("status") == "budget_paused":
                                    result = page
                                    break
                                if not isinstance(page.get("items"), list):
                                    break
                                items.extend(page["items"])
                                result = {**page, "items": items}
                        if resource is not None and "next_offset" in result:
                            result = self._read_continuations.page(
                                "inquiries", resource, result, "next_offset"
                            )
                    except SemanticHostDefect as error:
                        self._abort_host_defect(error)
                    except (ValueError, TypeError, KeyError) as error:
                        result = {
                            "status": "rejected",
                            "reason": str(error),
                            "instruction": "Correct the query using actual inquiry IDs and "
                            "currently issued Object/Evidence handles; do not invent identifiers "
                            "or derive an update handle from an inquiry ID.",
                        }
                    if self._mcp.learning_material_pages and read_seed_id:
                        # A continuation already binds this owner; final delivery must retain it.
                        result = {**result, "seed_id": read_seed_id}
                    self._emit_tool_result(
                        {
                            "event": "investigation_lookup_result",
                            "arguments": copy.deepcopy(query),
                            "result": result,
                            **self._event_context,
                        }
                    )
                    return result

            if host_owned_page_size:
                schema = {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "seed_id": {"type": "string"},
                        "question": {"type": "string"},
                        "resolution_need": {"type": "string"},
                        "focus_objects": {"type": "array", "items": {"type": "string"}},
                        "continuation": {"type": ["string", "null"]},
                        "select_investigation_id": {"type": "string"},
                        "evidence_handles": {"type": "array", "items": {"type": "string"}},
                        "reason": {"type": "string"},
                    },
                }
                lookup_investigations_tool.__annotations__["query"] = Annotated[
                    dict[str, Any], WithJsonSchema(schema)
                ]
            self._mcp.tool(
                name="lookup_investigations",
                structured_output=True,
                description="Equivalent-inquiry lookup before opening a new one. "
                "Use question and resolution_need, with optional focus_objects. "
                + (
                    "The host supplies the configured page size. "
                    if host_owned_page_size
                    else "LEGACY_QUALIFICATION_ONLY callers may supply limit. "
                )
                + "Continue or retry with query={continuation:<issued choice>}; scope is restored. "
                "Stable IDs authorize reuse only. During batch assimilation, select an existing "
                "inquiry for updating with select_investigation_id, evidence_handles (issued "
                "trigger Evidence) and reason. Read the returned context and use its exact "
                "update handle; selection itself does not publish a decision. Other contexts "
                "remain reuse-only.",
            )(lookup_investigations_tool)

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
        submission_schema: dict[str, object] | None = None,
        read_history: Callable[..., dict[str, object]] | None = None,
        read_source: Callable[..., dict[str, object]] | None = None,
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
                    source_error: LearningSourceReadError | None = None
                    try:
                        result = self._read_continuations.pending(action())
                    except SemanticHostDefect as error:
                        self._abort_host_defect(error)
                    except LearningSourceReadError as error:
                        if name not in {"search_state_history", "read_learning_source"}:
                            raise
                        source_error = error
                        result = _learning_source_read_feedback(error, name)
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
                    if source_error is not None:
                        raise ToolError(str(result["reason"])) from source_error
                    return result

            def invalid_standalone_submission(
                envelope: object, issues: list[dict[str, Any]], schema: dict[str, Any]
            ) -> dict[str, object]:
                def action() -> dict[str, object]:
                    result = submit_learning(envelope)
                    if result.get("code") == "submission_format_invalid":
                        result = {**result, "issues": issues, "input_schema": schema}
                    return result

                return learning_call("submit_learning_result", action)

            strict_arguments.invalid_learning_submit = invalid_standalone_submission

            if read_history is not None:

                @self._mcp.tool(name="read_learning_history", structured_output=True)
                def read_learning_history(
                    entry_version_id: str,
                    continuation: str | None = None,
                ) -> dict[str, object]:
                    """Read issued Object history; use continuation to read or retry a page."""

                    def action() -> dict[str, object]:
                        after_sequence = self._read_continuations.resolve(
                            "history", ("", entry_version_id), continuation
                        )
                        value = read_history(entry_version_id, after_sequence=after_sequence)
                        try:
                            return self._read_continuations.page(
                                "history",
                                ("", entry_version_id),
                                MaterialHistoryRead.model_validate_json(
                                    json.dumps(value)
                                ).model_dump(mode="json"),
                                "next_after_sequence",
                            )
                        except (TypeError, ValueError) as error:
                            raise SemanticHostDefect(
                                "Learning history read emitted an invalid host view"
                            ) from error

                    return learning_call("read_learning_history", action)

            if read_source is not None:

                @self._mcp.tool(name="read_learning_source", structured_output=True)
                def read_learning_source(
                    source_locator: LearningSourceReference,
                    continuation: str | None = None,
                    scope: Literal["item", "conversation"] = "item",
                ) -> dict[str, object]:
                    """Read a source or a complete selected Slack conversation."""

                    def action() -> dict[str, object]:
                        offset = self._read_continuations.resolve(
                            "source",
                            ("", source_locator, scope)
                            if scope != "item"
                            else ("", source_locator),
                            continuation,
                        )
                        value = read_source(
                            source_locator,
                            offset=offset,
                            **({"scope": scope} if scope != "item" else {}),
                        )
                        try:
                            return self._read_continuations.page(
                                "source",
                                ("", source_locator, scope)
                                if scope != "item"
                                else ("", source_locator),
                                SourceReadPage.model_validate_json(json.dumps(value)).model_dump(
                                    mode="json"
                                ),
                                "next_offset",
                            )
                        except (TypeError, ValueError) as error:
                            raise SemanticHostDefect(
                                "Learning source read emitted an invalid host view"
                            ) from error

                    return learning_call("read_learning_source", action)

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
                    tuple[LearningSourceReference, ...],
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

            def submit_learning_result(result: Any) -> dict[str, object]:
                return learning_call(
                    "submit_learning_result", lambda: submit_learning({"result": result})
                )

            submit_learning_result.__annotations__["result"] = Annotated[
                Any, WithJsonSchema(submission_schema or learning_hypothesis_schema())
            ]
            self._mcp.tool(
                name="submit_learning_result",
                structured_output=True,
                description=(
                    "Submit the final Learning assessment to trusted code. Returns acceptance "
                    "or a precise rejection. Submission may publish a learned belief or "
                    "Investigation when connected to a writer."
                ),
            )(submit_learning_result)

    def _register_goal_reasoning(self, callbacks: Any) -> None:
        if callbacks is None:
            return
        from fyralis.semantic_loop import InvestigationStoreConflict

        def invoke(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            with self._execution_lock:
                cost = len(arguments["sources"]) if name == "read_goal_sources" else 1
                self._call_ordinal += cost
                if self._call_ordinal > self._tool_call_limit:
                    raise ToolError("Native conversation tool budget exhausted")
                ordinal = self._call_ordinal
                self._emit("learning_tool_started", tool=name, tool_call_ordinal=ordinal)
                self._emit_tool_result(
                    {
                        **self._event_context,
                        "event": "learning_tool_arguments",
                        "observed_at": datetime.now(UTC).isoformat(),
                        "mcp_session_id": self.session_id,
                        "tool": name,
                        "tool_call_ordinal": ordinal,
                        "arguments": copy.deepcopy(arguments),
                    }
                )
                started = time.monotonic()
                try:
                    if name in {"submit_goal_reasoning", "correct_goal_reasoning"} and (
                        "_goal_submission_work" in callbacks
                    ):
                        work = callbacks["_goal_submission_work"](
                            {"tool": name, "arguments": arguments}
                        )
                        self._call_ordinal += work["additional_calls"]
                        if self._call_ordinal > self._tool_call_limit:
                            raise ToolError("Native conversation tool budget exhausted")
                    result = callbacks[name](arguments)
                except SemanticHostDefect as error:
                    self._abort_host_defect(error)
                except (ValueError, TypeError, InvestigationStoreConflict) as error:
                    result = {"status": "rejected", "reason": str(error)}
                except Exception as error:
                    self._emit(
                        "learning_tool_failed",
                        tool=name,
                        tool_call_ordinal=ordinal,
                        error_type=type(error).__name__,
                    )
                    raise
                self._emit_tool_result(
                    {
                        **self._event_context,
                        "event": "learning_tool_result",
                        "tool": name,
                        "tool_call_ordinal": ordinal,
                        "native_tool_call_ordinal": self._call_ordinal,
                        "arguments": arguments,
                        "elapsed_ms": round((time.monotonic() - started) * 1000, 3),
                        "result": result,
                    }
                )
                if name not in {"read_goal_source", "read_goal_sources"} and (
                    "context_page" not in result and "operation" not in arguments
                ):
                    self._read_continuations._goal_context_scope = None
                return self._read_continuations.goal_sources(cast(dict[str, Any], result))

        @self._mcp.tool(structured_output=True)
        def read_goal_reasoning(
            view: Literal["changes", "restore", "full"] = "changes",
            continuation: str | None = None,
            operation: str | None = None,
            version: int | None = None,
        ) -> dict[str, Any]:
            """Read changes to the retained Goal view; unchanged fields are not repeated.

            Use view="restore" only if earlier context/catalogs were lost. If the initial
            prompt supplies an execution Next brief, use view="full" only when a missing whole
            section blocks the decision. The complete view uses bounded pages.
            Follow a returned continuation on this same tool;
            it preserves the original view. Only the first restore page clears earlier data.
            Ordinary reads, Search and submissions deliver changes;
            checking status, time or newly acquired facts does not require a full restore.
            Pass an issued operation ID and version for its exact input and output schemas.
            """
            if operation is not None or version is not None:
                if (
                    operation is None
                    or version is None
                    or continuation is not None
                    or view != "changes"
                ):
                    raise ToolError(
                        "Choose one issued operation and version without a continuation"
                    )
                return invoke("read_goal_reasoning", {"operation": operation, "version": version})
            if continuation is not None:
                resource = self._read_continuations._goal_context_scope
                if resource is None:
                    raise ToolError("Restart read_goal_reasoning; this context page is stale")
                offset = self._read_continuations.resolve("goal-context", resource, continuation)
                return invoke(
                    "read_goal_reasoning",
                    {
                        "view": resource[1],
                        "page_scope": resource[0],
                        "page_offset": offset,
                    },
                )
            return invoke("read_goal_reasoning", {"view": view})

        @self._mcp.tool(structured_output=True)
        def read_goal_source(source: str, continuation: str | None = None) -> dict[str, Any]:
            """Read an issued original; follow its continuation to read or retry an exact page."""
            offset = self._read_continuations.resolve(
                "goal-source", self._read_continuations.goal_resource(source), continuation
            )
            result = invoke("read_goal_source", {"source": source, "offset": offset})
            return self._read_continuations.page(
                "goal-source", self._read_continuations.goal_resource(source), result, "next_offset"
            )

        if "read_goal_sources" in callbacks:

            @self._mcp.tool(structured_output=True)
            def read_goal_sources(
                sources: Annotated[list[str], Field(min_length=1, max_length=4)],
            ) -> dict[str, Any]:
                """Read first pages of up to four independent already-issued originals.

                Prefer this batch when several originals need reading. Each member uses
                the existing native tool allowance and fresh permission checks. Results
                remain in input order, including rejected members. Continue a long source
                with read_goal_source and that member's returned continuation. Retain
                completed reads; no ritual reread or full context restore is required.
                """
                return invoke("read_goal_sources", {"sources": sources})

        @self._mcp.tool(structured_output=True)
        def search_goal_reasoning(
            questions: Annotated[list[str], Field(min_length=1, max_length=4)],
        ) -> dict[str, Any]:
            """Search original evidence through this Goal question's native authorized executor."""
            return invoke("search_goal_reasoning", {"questions": questions})

        # This is the transport shell only. The issued response_schema and native
        # decoder own the exact current/qualification phase and reference contract.
        submission_schema = {
            "type": "object",
            "additionalProperties": False,
            "required": ["calls"],
            "properties": {
                "calls": {
                    "type": "array",
                    "items": {"type": "object"},
                }
            },
        }

        def submit_goal_reasoning(result: dict[str, Any]) -> dict[str, Any]:
            """Submit calls using the currently issued response_schema.

            The native boundary checks that exact contract and reference eligibility,
            returning bounded correction feedback or the next Goal question.
            """
            return invoke("submit_goal_reasoning", {"result": result})

        submit_goal_reasoning.__annotations__["result"] = Annotated[
            dict[str, Any], Field(json_schema_extra=cast(dict[str, Any], submission_schema))
        ]
        self._mcp.tool(structured_output=True)(submit_goal_reasoning)

        if "correct_goal_reasoning" in callbacks:

            @self._mcp.tool(structured_output=True)
            def correct_goal_reasoning(choice: str) -> dict[str, Any]:
                """Correct one issued reference in the retained rejected Goal draft.

                Select one choice from the current reference_correction. The host binds its
                exact saved draft. Every other field is preserved; the full native draft,
                permissions and limits are rechecked.
                """
                return invoke("correct_goal_reasoning", {"choice": choice})

    def _register_learning_pass(
        self,
        learning_pass_tools: dict[str, Callable[[dict[str, Any]], dict[str, object]]] | None,
        discovery_schema: dict[str, object] | None,
        strict_arguments: _StrictSearchArguments,
        publication_review: bool = False,
        *,
        batch_reads: bool = False,
        host_batching: Callable[[], bool] | None = None,
    ) -> None:
        if learning_pass_tools is not None:
            strict_arguments.pass_tool_limit = self._tool_call_limit
            if self._learning_budget_checkpoint is not None:
                strict_arguments.checkpoint_budget = self._checkpoint_learning_budget
            strict_arguments.pass_budget_enabled = True

            def current_learning_contract(
                name: str, arguments: dict[str, Any], contract: dict[str, Any]
            ) -> dict[str, Any]:
                selected = {
                    "submit_learning_result": ("learning_submission_schema", "result"),
                    "publish_learning_capabilities": (
                        "capability_publication_schema",
                        "publication",
                    ),
                }.get(name)
                if selected is None or not isinstance(arguments.get("seed_id"), str):
                    return contract
                callback = learning_pass_tools.get(selected[0])
                if callback is None:
                    # Explicit qualification/legacy callers retain their registered
                    # schema. Current CLI composition supplies the question owner.
                    return contract
                try:
                    schema = callback({"seed_id": arguments["seed_id"]})
                except ValueError as error:
                    raise ToolError(str(error)) from error
                if not schema:
                    return contract
                effective = copy.deepcopy(contract)
                effective["properties"][selected[1]] = inline_schema(schema)
                return effective

            strict_arguments.contract_override = current_learning_contract

            def pass_call(name: str, payload: dict[str, Any]) -> dict[str, object]:
                with self._execution_lock:
                    self._call_ordinal += 1
                    if self._call_ordinal > self._tool_call_limit:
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
                    source_error: LearningSourceReadError | None = None
                    try:
                        result = learning_pass_tools[name](payload)
                        if name in {"select_learning_questions", "submit_learning_result"} and (
                            isinstance(result.get("prepared_question"), dict)
                        ):
                            result = self._read_continuations.material(result)
                            prepared_question = result.get("prepared_question")
                            owner = (
                                prepared_question.get("seed_id")
                                if isinstance(prepared_question, dict)
                                else None
                            )
                        else:
                            # The native callback has resolved/authorized this question.
                            owner = payload.get("seed_id")
                        if owner and result.get("status") not in {
                            "accepted",
                            "budget_paused",
                            "research_time_reserved_for_goals",
                        }:
                            result = {"seed_id": owner, **result}
                        result = self._read_continuations.pending(
                            result, payload.get("seed_id", "")
                        )
                    except SemanticHostDefect as error:
                        self._abort_host_defect(error)
                    except LearningSourceReadError as error:
                        if name not in {"read_learning_source", "search_state_history"}:
                            raise
                        source_error = error
                        result = _learning_source_read_feedback(error, name)
                    except ValueError as error:
                        result = {"status": "rejected", "reason": str(error)}
                    try:
                        result_digest = _digest(result)
                    except (TypeError, ValueError):
                        self._abort_host_defect(
                            SemanticHostDefect("Learning callback emitted a non-JSON host result")
                        )
                    self._emit(
                        "learning_tool_completed",
                        tool=name,
                        tool_call_ordinal=self._call_ordinal,
                        tool_result_digest=result_digest,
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
                    if source_error is not None:
                        raise ToolError(str(result["reason"])) from source_error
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

            def invalid_pass_submission(
                envelope: object, issues: list[dict[str, Any]], schema: dict[str, Any]
            ) -> dict[str, object]:
                payload = {
                    "seed_id": envelope.get("seed_id") if isinstance(envelope, dict) else None,
                    "invalid_envelope": envelope,
                    "argument_issues": issues,
                    "input_schema": schema,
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

            def phase_control(view: dict[str, object]) -> LearningPhaseControl | None:
                if view.get("status") not in {"research_time_reserved_for_goals", "budget_paused"}:
                    return None
                # A full MaterialContext may already carry the existing reserve
                # orientation. It remains an ordinary strictly validated context.
                if view.get("status") == "research_time_reserved_for_goals" and "seed_id" in view:
                    return None
                try:
                    return LearningPhaseControl.model_validate_json(json.dumps(view))
                except ValidationError:
                    self._abort_host_defect(
                        SemanticHostDefect("Learning phase emitted an invalid control receipt")
                    )

            def prepare_learning_question(
                seed_id: str,
                view: Literal["changes", "restore"] = "changes",
                continuation: str | None = None,
            ) -> MaterialContext | PublicationReviewView | MaterialPage | LearningPhaseControl:
                """Prepare a question: merge changed index rows into the conversation catalog.

                eligible_entry_version_ids replaces this question's complete eligible set.
                Unchanged rows already delivered for other questions are not repeated.
                Selection prepares the first question. If earlier context/contracts were lost,
                view='restore' returns the full current view with stable references and fresh
                authority. Restore does not reset acquired reads, correction or publication.
                """
                if continuation is not None:
                    page = self._read_material_page(
                        seed_id,
                        continuation,
                        restore=view == "restore",
                    )
                    return phase_control(page) or MaterialPage.model_validate(page)
                # Callbacks emit JSON-shaped material, including strict nested contracts.
                payload: dict[str, Any] = {"seed_id": seed_id}
                if view == "restore":
                    payload["view"] = view
                material = material_call("prepare_learning_question", payload)
                control = phase_control(material)
                if control is not None:
                    return control
                model = PublicationReviewView if publication_review else MaterialContext
                try:
                    validated = model.model_validate_json(json.dumps(material))
                    if isinstance(validated, MaterialContext):
                        projected = self._read_continuations.material(
                            validated.model_dump(mode="json")
                        )
                        return validated.model_copy(
                            update={
                                field: tuple(projected[field])
                                for field in ("history_read_receipts", "source_read_progress")
                            }
                        )
                    return validated
                except ValidationError:
                    self._abort_host_defect(
                        SemanticHostDefect("Learning preparation emitted an invalid host view")
                    )

            # RootModel preserves the raw object on the wire. The SDK drops schema
            # metadata on a bare dict return annotation, and wraps a union in result.
            prepare_learning_question.__annotations__["return"] = (
                RootModel[PublicationReviewView | MaterialPage | LearningPhaseControl]
                if publication_review
                else RootModel[MaterialContext | MaterialPage | LearningPhaseControl]
            )
            self._mcp.tool(name="prepare_learning_question", structured_output=True)(
                prepare_learning_question
            )

            def material_read(
                seed_id: str,
                entry_version_ids: list[str],
                bind_support: bool = False,
            ) -> MaterialRead | LearningPhaseControl:
                payload: dict[str, Any] = {
                    "seed_id": seed_id,
                    "entry_version_ids": entry_version_ids,
                }
                if bind_support:
                    payload["bind_support"] = True
                view = material_call(
                    "read_learning_material",
                    payload,
                )
                control = phase_control(view)
                if control is not None:
                    return control
                try:
                    return MaterialRead.model_validate(view)
                except ValidationError:
                    self._abort_host_defect(
                        SemanticHostDefect("Learning material read emitted an invalid host view")
                    )

            material_reader: Callable[..., MaterialRead | LearningPhaseControl]
            if "learning_submission_schema" in learning_pass_tools:

                def read_learning_material(
                    seed_id: str,
                    entry_version_ids: Annotated[list[str], Field(min_length=1, max_length=6)],
                ) -> MaterialRead | LearningPhaseControl:
                    """Read complete records; select support in the result or publication.

                    The host binds explicitly selected, completely read observed support with fresh
                    authorization. Reads do not spend a Search round.
                    """
                    return material_read(seed_id, entry_version_ids)

                material_reader = read_learning_material
            else:

                def legacy_read_learning_material(
                    seed_id: str,
                    entry_version_ids: Annotated[list[str], Field(min_length=1, max_length=6)],
                    bind_support: bool = False,
                ) -> MaterialRead | LearningPhaseControl:
                    """LEGACY_QUALIFICATION_ONLY: optionally bind returned observed records.

                    Current native authors select support in the result or publication. This
                    compatibility interface remains for explicit qualification callers only.
                    """
                    return material_read(seed_id, entry_version_ids, bind_support)

                material_reader = legacy_read_learning_material

            material_reader.__annotations__["return"] = RootModel[
                MaterialRead | LearningPhaseControl
            ]
            self._mcp.tool(name="read_learning_material", structured_output=True)(material_reader)

            @self._mcp.tool(name="read_learning_history", structured_output=True)
            def read_learning_history(
                seed_id: str,
                entry_version_id: str,
                continuation: str | None = None,
            ) -> dict[str, Any]:
                """Read complete observed records for an issued Object, in chronological pages.

                Omit continuation to start; follow its returned choice until null. Records are full
                answers eligible to this question. Exact page retries recheck current access.
                """
                view = material_call(
                    "read_learning_history",
                    {
                        "seed_id": seed_id,
                        "entry_version_id": entry_version_id,
                        "after_sequence": self._read_continuations.resolve(
                            "history", (seed_id, entry_version_id), continuation
                        ),
                    },
                )
                control = phase_control(view)
                if control is not None:
                    return control.model_dump(mode="json")
                try:
                    return self._read_continuations.page(
                        "history",
                        (seed_id, entry_version_id),
                        MaterialHistoryRead.model_validate_json(json.dumps(view)).model_dump(
                            mode="json"
                        ),
                        "next_after_sequence",
                    )
                except ValidationError:
                    self._abort_host_defect(
                        SemanticHostDefect("Learning history read emitted an invalid host view")
                    )

            @self._mcp.tool(name="read_learning_source", structured_output=True)
            def read_learning_source(
                seed_id: str,
                source_locator: LearningSourceReference,
                continuation: str | None = None,
                scope: Literal["item", "conversation"] = "item",
            ) -> dict[str, Any]:
                """Read a complete exact source scope without ranked Search/section cuts.

                A document means its active frozen revision; an issue root includes visible
                comments; a comment means that comment and its supported descendants. Start
                with no continuation, then follow its returned choice until null. Each page
                preserves complete records.
                scope='conversation' reads the selected Slack root and its authorized replies,
                including later answers at the frozen cutoff. Use it when replies can change
                the account; retain scope on continuation. Default item reads stay narrow.
                """
                view = material_call(
                    "read_learning_source",
                    {
                        "seed_id": seed_id,
                        "source_locator": source_locator,
                        **({"scope": scope} if scope != "item" else {}),
                        "offset": self._read_continuations.resolve(
                            "source",
                            (seed_id, source_locator, scope)
                            if scope != "item"
                            else (seed_id, source_locator),
                            continuation,
                        ),
                    },
                )
                control = phase_control(view)
                if control is not None:
                    return control.model_dump(mode="json")
                try:
                    return self._read_continuations.page(
                        "source",
                        (seed_id, source_locator, scope)
                        if scope != "item"
                        else (seed_id, source_locator),
                        MaterialSourceRead.model_validate_json(json.dumps(view)).model_dump(
                            mode="json"
                        ),
                        "next_offset",
                    )
                except ValidationError:
                    self._abort_host_defect(
                        SemanticHostDefect("Learning source read emitted an invalid host view")
                    )

            if batch_reads and "learning_submission_schema" in learning_pass_tools:

                @self._mcp.tool(structured_output=True)
                def read_learning_evidence(
                    seed_id: str,
                    entry_version_ids: Annotated[tuple[str, ...], Field(max_length=6)] = (),
                    histories: Annotated[
                        tuple[LearningHistoryReadTarget, ...], Field(max_length=2)
                    ] = (),
                    sources: Annotated[
                        tuple[LearningSourceReadTarget, ...], Field(max_length=3)
                    ] = (),
                    material_page: str | None = None,
                ) -> dict[str, Any]:
                    """Group selected State, history and exact originals in one read.

                    At most six native reads, counting each history/source page as one.
                    The host batches selected pages on metered resumes. Other contacts can
                    use max_pages. Continue any remaining open scope with its returned choice.
                    Use material_page for an issued delivery page.
                    Reads keep their existing permissions and support requirements.
                    """
                    reads: list[dict[str, Any]] = []
                    response = {"seed_id": seed_id, "reads": reads}
                    operations = [
                        (
                            "history",
                            partial(read_learning_history, seed_id, target.entry_version_id),
                            target.continuation,
                            target.max_pages,
                        )
                        for target in histories
                    ] + [
                        (
                            "source",
                            partial(
                                read_learning_source,
                                seed_id,
                                target.source_locator,
                                scope=target.scope,
                            ),
                            target.continuation,
                            target.max_pages,
                        )
                        for target in sources
                    ]
                    fixed_reads = bool(entry_version_ids) + (material_page is not None)
                    host_owned = host_batching is not None and host_batching()
                    native_reads = fixed_reads + (
                        len(operations)
                        if host_owned
                        else sum(max_pages for _, _, _, max_pages in operations)
                    )
                    if not 1 <= native_reads <= 6:
                        raise ToolError("Choose between one and six Learning reads, counting pages")

                    if material_page is not None:
                        if native_reads == 1:
                            return self._read_material_page(seed_id, material_page)
                        margin = min(1024, self._material_limit // 10)
                        page = self._read_material_page(
                            seed_id,
                            material_page,
                            limit=self._material_limit - margin,
                        )
                        reads.append({"kind": "material_page", "page": page})
                        if page.get("status") == "budget_paused":
                            return response
                    if entry_version_ids:
                        material = material_read(seed_id, list(entry_version_ids))
                        page = material.model_dump(mode="json")
                        reads.append({"kind": "material", "page": page})
                        if page.get("status") in {
                            "budget_paused",
                            "research_time_reserved_for_goals",
                        }:
                            return response
                    remaining = 6 - fixed_reads
                    for index, (kind, read, continuation, max_pages) in enumerate(operations):
                        if host_owned:
                            # Reserve the first page of each later selected scope.
                            max_pages = min(3, remaining - (len(operations) - index - 1))
                        for _ in range(max_pages):
                            remaining -= 1
                            try:
                                page = read(continuation=continuation)
                            except ToolError as error:
                                reads.append(
                                    {
                                        "kind": kind,
                                        "page": {
                                            "status": "rejected",
                                            "reason": str(error),
                                        },
                                    }
                                )
                                break
                            reads.append({"kind": kind, "page": page})
                            if page.get("status") in {
                                "budget_paused",
                                "research_time_reserved_for_goals",
                            }:
                                return response
                            next_choice = page.get("continuation")
                            if next_choice is None or next_choice == continuation:
                                break
                            continuation = next_choice
                    return response

            def pass_search_state_history(
                seed_id: str,
                questions: Annotated[
                    tuple[Annotated[str, Field(min_length=1, max_length=1000)], ...],
                    Field(min_length=1, max_length=3),
                ],
                rationale: str | None = None,
                source_reads: Annotated[
                    tuple[LearningSourceReference, ...],
                    Field(max_length=3),
                ] = (),
                expand: bool = False,
            ) -> MaterialContext | LearningPhaseControl:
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
                view = material_call(
                    "search_state_history",
                    {
                        "seed_id": seed_id,
                        "questions": questions,
                        "rationale": rationale,
                        "source_reads": source_reads,
                        "expand": expand,
                    },
                )
                control = phase_control(view)
                if control is not None:
                    return control
                try:
                    validated = MaterialContext.model_validate_json(json.dumps(view))
                    projected = self._read_continuations.material(validated.model_dump(mode="json"))
                    return validated.model_copy(
                        update={
                            field: tuple(projected[field])
                            for field in ("history_read_receipts", "source_read_progress")
                        }
                    )
                except ValidationError:
                    self._abort_host_defect(
                        SemanticHostDefect("Learning Search emitted an invalid host view")
                    )

            pass_search_state_history.__annotations__["return"] = RootModel[
                MaterialContext | LearningPhaseControl
            ]
            self._mcp.tool(name="search_state_history", structured_output=True)(
                pass_search_state_history
            )

            @self._mcp.tool(name="finish_learning_explanation", structured_output=True)
            def finish_learning_explanation(
                seed_id: str,
                explanation: Annotated[str, Field(min_length=1)],
            ) -> dict[str, object]:
                """Save the full source-grounded account and receive a small acknowledgement.

                This optional research checkpoint does not unlock publication. The selected
                question already supplies its applicable submission contract.
                """
                return pass_call(
                    "finish_learning_explanation",
                    {
                        "seed_id": seed_id,
                        "explanation": explanation,
                    },
                )

            def pass_submit_learning_result(
                seed_id: str,
                result: Any,
                explanation: Annotated[str | None, Field(min_length=1)] = None,
            ) -> dict[str, object]:
                """Save a fresh account, then validate/acknowledge/apply one compact effect.

                Prefer this operation for a new/refreshed account using the prepared question's
                applicable submission_schema. Omit explanation to correct an effect while reusing
                its saved account. Invalid effects never discard saved understanding.
                """
                payload: dict[str, Any] = {"seed_id": seed_id, "result": result}
                if explanation is not None:
                    payload["explanation"] = explanation
                return pass_call("submit_learning_result", payload)

            pass_submit_learning_result.__annotations__["result"] = Annotated[
                Any,
                WithJsonSchema(
                    {
                        "type": "object",
                        "description": "Use this selected question's current submission_schema. "
                        "The host chooses its effective research/publication phase.",
                    }
                    if "learning_submission_schema" in learning_pass_tools
                    else learning_publication_review_schema()
                    if publication_review
                    else learning_effect_schema()
                ),
            ]
            self._mcp.tool(name="submit_learning_result", structured_output=True)(
                pass_submit_learning_result
            )

            if "read_learning_capabilities" in learning_pass_tools:

                def read_learning_capabilities(
                    seed_id: str,
                    query: dict[str, Any],
                ) -> dict[str, object]:
                    if "references" in query:
                        canonical = {
                            key: value for key, value in query.items() if key != "continuation"
                        }
                        if query.get("continuation") is not None:
                            raise ToolError(
                                "Reference reads do not accept a catalog continuation; "
                                "omit continuation"
                            )
                        return pass_call(
                            "read_learning_capabilities", {"seed_id": seed_id, "query": canonical}
                        )
                    canonical, resource = self._read_continuations.query(
                        "capabilities", seed_id, query
                    )
                    view = pass_call(
                        "read_learning_capabilities", {"seed_id": seed_id, "query": canonical}
                    )
                    return self._read_continuations.page(
                        "capabilities", resource, view, "next_offset"
                    )

                read_learning_capabilities.__annotations__["query"] = Annotated[
                    dict[str, Any],
                    WithJsonSchema(
                        {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "references": {
                                    "type": "array",
                                    "minItems": 1,
                                    "maxItems": 8,
                                    "description": "Select issued C choices; the host binds "
                                    "their exact capability versions.",
                                    "items": {
                                        "type": "string",
                                        "pattern": "^C[1-9][0-9]*$",
                                    }
                                    if "learning_submission_schema" in learning_pass_tools
                                    else {
                                        "type": "object",
                                        "required": ["capability_id", "version"],
                                        "additionalProperties": False,
                                        "properties": {
                                            "capability_id": {"type": "string"},
                                            "version": {"type": "integer", "minimum": 1},
                                        },
                                    },
                                },
                                "query": {"type": "string"},
                                **(
                                    {
                                        "limit": {
                                            "type": "integer",
                                            "minimum": 1,
                                            "maximum": 8,
                                        }
                                    }
                                    if "learning_submission_schema" not in learning_pass_tools
                                    else {}
                                ),
                                "continuation": {"type": ["string", "null"]},
                            },
                        }
                    ),
                ]
                read_learning_capabilities.__doc__ = (
                    "Read exact records with references:[issued C choices], or a catalog page. "
                    "The host supplies the configured page size. Catalog accepts query and "
                    "continuation; reuse its choice to retry."
                    if "learning_submission_schema" in learning_pass_tools
                    else "LEGACY_QUALIFICATION_ONLY: read canonical capability/version tuples or a "
                    "catalog page. Current native authors select issued C choices."
                )
                self._mcp.tool(name="read_learning_capabilities", structured_output=True)(
                    read_learning_capabilities
                )

            if "publish_learning_capabilities" in learning_pass_tools:
                from fyralis.providers.capability_wire import (
                    capability_publication_schema,
                )

                def invalid_capability_publication(
                    envelope: object, issues: list[dict[str, Any]], schema: dict[str, Any]
                ) -> dict[str, object]:
                    payload = {
                        "seed_id": envelope.get("seed_id") if isinstance(envelope, dict) else None,
                        "publication": envelope.get("publication")
                        if isinstance(envelope, dict)
                        else None,
                        "invalid_envelope": envelope,
                        "argument_issues": issues,
                        "input_schema": schema,
                    }
                    explanation = (
                        envelope.get("explanation") if isinstance(envelope, dict) else None
                    )
                    if isinstance(explanation, str) and explanation.strip():
                        payload["explanation"] = explanation
                    return pass_call("publish_learning_capabilities", payload)

                strict_arguments.invalid_learning_capability_publish = (
                    invalid_capability_publication
                )

                def publish_learning_capabilities(
                    seed_id: str,
                    publication: Any,
                    explanation: Annotated[str | None, Field(min_length=1)] = None,
                ) -> dict[str, object]:
                    """Publish an atomic graph using this question's correction budget.

                    The host orders supported dependencies and owns replay identity. A component
                    selects new:<child change key> in this batch, or issued C references
                    for existing children; the host binds its version. Keep trivial actions inline;
                    expose independently useful supported sub-work. An initial episode may be
                    included in the create change. Include explanation to save the full account
                    before validating publication; invalid changes retain that account. Omit it
                    when the saved account is current. Reconcile outcome and unknown claims with
                    relevant already-read partial progress in that account. Definitions describe
                    the operating work; episodes retain dated, attributed progress and grounding
                    retains its evidence status. This tool does not settle the question;
                    submit the ordinary Learning effect afterwards.
                    """
                    return pass_call(
                        "publish_learning_capabilities",
                        {"seed_id": seed_id, "publication": publication}
                        | ({"explanation": explanation} if explanation is not None else {}),
                    )

                publication_schema = (
                    {
                        "type": "object",
                        "description": "Publish supported operating work and partial progress "
                        "using this question's current capability_publication_schema.",
                    }
                    if "capability_publication_schema" in learning_pass_tools
                    else capability_publication_schema()
                )
                publish_learning_capabilities.__annotations__["publication"] = Annotated[
                    Any, WithJsonSchema(publication_schema)
                ]
                self._mcp.tool(name="publish_learning_capabilities", structured_output=True)(
                    publish_learning_capabilities
                )

    def learning_material_view(
        self, view: dict[str, Any], *, standalone: bool = False
    ) -> dict[str, Any]:
        """Project authorized preparation progress into this native session's read choices."""
        return self._read_continuations.material(view, seed_scope="" if standalone else None)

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
            self._host_defect_reported = True
            raise self._host_defect
        if self._learning_budget_receipt is not None:
            raise LearningBudgetPaused(
                "Native conversation resource budget exhausted; research checkpoint saved"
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
        if self._host_defect is not None and not self._host_defect_reported:
            if isinstance(exc_value, BaseException):
                exc_value.add_note("Native callback also failed: " + str(self._host_defect))
            else:
                self.raise_if_host_defect()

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
