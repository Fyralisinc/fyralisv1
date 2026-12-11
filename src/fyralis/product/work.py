"""Authenticated native work commands. The browser never owns grants or worker activation."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Literal
from urllib.parse import parse_qs, unquote

from pydantic import BaseModel, Field, ValidationError, model_validator

from fyralis.answering import PostgresProductRequests
from fyralis.app import DecisionService, WorkflowAuthoringService
from fyralis.execution import (
    DecisionReply,
    PreparationCommand,
    PreparationFeedback,
    WorkConflict,
    WorkNotFound,
    WorkRequest,
    WorkService,
)
from fyralis.foundation import Contract, ObjectId, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp
from fyralis.product.management_delegation import read_management_delegations
from fyralis.product.work_assignments import list_assignments, read_assignment
from fyralis.product.work_replies import latest_reply, read_detail
from fyralis.tools import ToolInvocation, ToolRejected


class WorkControl(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    expected_version: int = Field(ge=1)
    kind: Literal["cancel", "resume", "reply", "steer", "reconcile"]
    message: str = Field(default="", max_length=4000)
    wait_key: str | None = Field(default=None, max_length=200)
    decision: DecisionReply | None = None


MAX_WORK_TOOL_COMMAND_BYTES = 1_048_576


class WorkToolCommand(Contract):
    """Complete canonical UTF-8 envelope and raw HTTP body each have the same byte budget."""

    command_id: str = Field(min_length=1, max_length=200)
    tool: dict[str, Any]
    arguments_json: str = Field(max_length=1_048_576)
    reconcile: bool = False

    @model_validator(mode="after")
    def bounded_envelope(self) -> "WorkToolCommand":
        if len(self.model_dump_json().encode("utf-8")) > MAX_WORK_TOOL_COMMAND_BYTES:
            raise ValueError("Complete UTF-8 tool command must fit within 1048576 bytes")
        return self


class ProductWorkHttpApp:
    def __init__(
        self,
        service: WorkService | None,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        management_requests: PostgresProductRequests | None = None,
        management_actor: ObjectId | None = None,
        management_workflow: WorkflowAuthoringService | None = None,
        management_decisions: DecisionService | None = None,
    ):
        self.service, self.authenticate = service, authenticate
        self.management_requests = management_requests
        self.management_actor = management_actor
        self.management_workflow = management_workflow
        self.management_decisions = management_decisions
        self.context: Callable[[PrincipalContext], dict[str, Any]] | None = None
        self.improvement: Callable[[PrincipalContext, str], Any] | None = None

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        reply = ProductAskHttpApp._send
        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", ())
        }
        principal = await asyncio.to_thread(self.authenticate, headers)
        if principal is None:
            await reply(send, 401, {"error": "authentication_required"})
            return
        path = str(scope.get("path", ""))
        method = scope.get("method")
        if path == "/work/management-delegations" and self.management_requests is None:
            await reply(send, 404, {"error": "work_unavailable"})
            return
        if self.service is None:
            await reply(send, 503, {"error": "work_unavailable"})
            return
        page: BaseModel
        result: BaseModel
        try:
            if method == "GET" and path == "/work/management-delegations":
                assert self.management_requests is not None
                query = parse_qs(bytes(scope.get("query_string", b"")).decode())
                page = await asyncio.to_thread(
                    read_management_delegations,
                    principal,
                    self.service,
                    self.management_requests,
                    workflow=self.management_workflow,
                    decisions=self.management_decisions,
                    actor=self.management_actor,
                    work_cursor=query.get("work_cursor", [None])[0],
                    goal_cursor=query.get("goal_cursor", [None])[0],
                )
                await reply(send, 200, page.model_dump(mode="json"))
                return
            if method == "GET" and path == "/work/replies/latest":
                result = await asyncio.to_thread(latest_reply, self.service, principal)
                await reply(send, 200, result.model_dump(mode="json"))
                return
            if method == "GET" and path == "/work/assignments":
                query = parse_qs(bytes(scope.get("query_string", b"")).decode())
                page = await asyncio.to_thread(
                    list_assignments,
                    self.service.goal_pursuit_service,
                    principal,
                    query.get("goal_id", [None])[0],
                    query.get("cursor", [None])[0],
                )
                await reply(send, 200, page.model_dump(mode="json"))
                return
            if method == "GET" and path.startswith("/work/assignments/"):
                tool_result = await asyncio.to_thread(
                    read_assignment,
                    self.service.goal_pursuit_service,
                    principal,
                    unquote(path.removeprefix("/work/assignments/")),
                )
                await reply(send, 200, tool_result.model_dump(mode="json"))
                return
            if path == "/work/context" and method == "GET":
                if self.context is None:
                    raise PermissionError("Company work context is unavailable")
                await reply(send, 200, await asyncio.to_thread(self.context, principal))
                return
            if path.startswith("/work/improvements/") and method == "GET":
                if self.improvement is None:
                    await reply(
                        send,
                        503,
                        {
                            "error": "improvement_unavailable",
                            "message": "Saved comparisons are not configured for this workspace.",
                        },
                    )
                    return
                try:
                    result = await asyncio.to_thread(
                        self.improvement,
                        principal,
                        unquote(path.removeprefix("/work/improvements/")),
                    )
                except ValueError:
                    await reply(
                        send,
                        422,
                        {
                            "error": "comparison_unavailable",
                            "message": "This saved comparison is unavailable. Choose an installed comparison, or ask your workspace administrator to configure one.",
                        },
                    )
                    return
                await reply(send, 200, {"improvement": result.model_dump(mode="json")})
                return
            if path == "/work/tools/invoke" and method == "POST":
                body = await self._tool_body(receive)
                if body is None:
                    await reply(
                        send,
                        413,
                        {
                            "error": "request_too_large",
                            "message": "Shorten tool arguments so the complete UTF-8 JSON command "
                            "fits within 1048576 bytes, then submit the corrected command.",
                            "max_body_bytes": MAX_WORK_TOOL_COMMAND_BYTES,
                        },
                    )
                    return
                tool_command = WorkToolCommand.model_validate_json(body)
                invocation = ToolInvocation.model_validate(
                    tool_command.model_dump(exclude={"reconcile"})
                )
                if invocation.command_id.startswith("work:"):
                    raise ValueError(
                        "Work-owned operations must use their guarded native lifecycle"
                    )
                result = await asyncio.to_thread(
                    self.service.runner.dispatcher.invoke,
                    principal,
                    invocation,
                    reconcile=tool_command.reconcile,
                )
                await reply(send, 200, {"result": tool_result.model_dump(mode="json")})
                return
            if path == "/work" and method == "GET":
                query = parse_qs(bytes(scope.get("query_string", b"")).decode())
                work_page = await asyncio.to_thread(
                    self.service.list,
                    principal,
                    status=query.get("status", [None])[0],
                    cursor=query.get("cursor", [None])[0],
                    goal_id=query.get("goal_id", [None])[0],
                )
                await reply(send, 200, work_page)
                return
            if path == "/work/tools" and method == "GET":
                tools = await asyncio.to_thread(self.service.runner.dispatcher.discover, principal)
                await reply(send, 200, {"tools": [t.model_dump(mode="json") for t in tools]})
                return
            if path == "/work/prepare" and method == "POST":
                body = await ProductAskHttpApp._body(receive)
                if body is None:
                    await reply(send, 413, {"error": "request_too_large"})
                    return
                preparation: PreparationCommand | PreparationFeedback = (
                    PreparationCommand.model_validate_json(body)
                )
                if (
                    isinstance(preparation, PreparationCommand)
                    and preparation.context.kind == "goal_completion"
                ):
                    try:
                        await asyncio.to_thread(
                            self.service.read, principal, preparation.command_id
                        )
                    except WorkNotFound:
                        await reply(send, 409, {"error": "legacy_goal_recovery_only"})
                        return
                if self.service.prepare_intent_command is not None and isinstance(
                    preparation, PreparationCommand
                ):
                    preparation = await asyncio.to_thread(
                        self.service.prepare_intent_command, principal, preparation
                    )
                preparation_result = (
                    preparation
                    if isinstance(preparation, PreparationFeedback)
                    else await asyncio.to_thread(
                        self.service.prepare_command, principal, preparation
                    )
                )
                if isinstance(preparation_result, PreparationFeedback):
                    await reply(
                        send,
                        422 if preparation_result.status == "needs_clarification" else 403,
                        preparation_result.model_dump(mode="json"),
                    )
                else:
                    await reply(send, 202, {"work": preparation_result.model_dump(mode="json")})
                return
            if path == "/work" and method == "POST":
                body = await ProductAskHttpApp._body(receive)
                if body is None:
                    await reply(send, 413, {"error": "request_too_large"})
                    return
                request = WorkRequest.model_validate_json(body)
                frame = await asyncio.to_thread(self.service.submit, principal, request)
                await reply(send, 202, {"work": frame.model_dump(mode="json")})
            elif path.startswith("/work/"):
                suffix = path.removeprefix("/work/")
                work_id = unquote(suffix.removesuffix("/control"))
                if method == "GET" and not suffix.endswith("/control"):
                    result = await asyncio.to_thread(read_detail, self.service, principal, work_id)
                    await reply(send, 200, result.model_dump(mode="json"))
                elif method == "POST" and suffix.endswith("/control"):
                    body = await ProductAskHttpApp._body(receive)
                    if body is None:
                        await reply(send, 413, {"error": "request_too_large"})
                        return
                    command = WorkControl.model_validate_json(body)
                    control_result = await asyncio.to_thread(
                        self.service.control_response, principal, work_id, **command.model_dump()
                    )
                    await reply(send, 200, control_result.model_dump(mode="json"))
                    return
                else:
                    await reply(send, 405, {"error": "method_not_allowed"})
                    return
            else:
                await reply(send, 405, {"error": "method_not_allowed"})
        except PermissionError:
            await reply(send, 403, {"error": "work_denied"})
        except WorkNotFound:
            await reply(send, 404, {"error": "work_unavailable"})
        except WorkConflict:
            await reply(send, 409, {"error": "work_version_conflict"})
        except ToolRejected as error:
            await reply(
                send, 409, {"error": error.feedback.code, "message": error.feedback.message}
            )
        except (ValidationError, ValueError):
            await reply(send, 422, {"error": "invalid_work_request"})

    @staticmethod
    async def _tool_body(receive: Callable[[], Awaitable[dict[str, Any]]]) -> bytes | None:
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] != "http.request":
                return b""
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > MAX_WORK_TOOL_COMMAND_BYTES:
                return None
            body.extend(chunk)
            if not message.get("more_body", False):
                return bytes(body)
