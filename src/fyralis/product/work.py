"""Authenticated native work commands. The browser never owns grants or worker activation."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Literal
from urllib.parse import unquote

from pydantic import Field, ValidationError

from fyralis.execution import (
    PreparationCommand,
    PreparationFeedback,
    WorkConflict,
    WorkNotFound,
    WorkRequest,
    WorkService,
)
from fyralis.foundation import Contract, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp
from fyralis.tools import ToolInvocation, ToolRejected


class WorkControl(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    expected_version: int = Field(ge=1)
    kind: Literal["cancel", "resume", "reply", "steer", "reconcile"]
    message: str = Field(default="", max_length=4000)
    wait_key: str | None = Field(default=None, max_length=200)


class WorkToolCommand(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    tool: dict[str, Any]
    arguments_json: str = Field(max_length=1_048_576)
    reconcile: bool = False


class ProductWorkHttpApp:
    def __init__(
        self,
        service: WorkService | None,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
    ):
        self.service, self.authenticate = service, authenticate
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
        if self.service is None:
            await reply(send, 503, {"error": "work_unavailable"})
            return
        try:
            path = str(scope.get("path", ""))
            method = scope.get("method")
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
                body = await ProductAskHttpApp._body(receive)
                if body is None:
                    await reply(send, 413, {"error": "request_too_large"})
                    return
                tool_command = WorkToolCommand.model_validate_json(body)
                invocation = ToolInvocation.model_validate(
                    tool_command.model_dump(exclude={"reconcile"})
                )
                result = await asyncio.to_thread(
                    self.service.runner.dispatcher.invoke,
                    principal,
                    invocation,
                    reconcile=tool_command.reconcile,
                )
                await reply(send, 200, {"result": result.model_dump(mode="json")})
                return
            if path == "/work" and method == "GET":
                from urllib.parse import parse_qs

                query = parse_qs(bytes(scope.get("query_string", b"")).decode())
                page = await asyncio.to_thread(
                    self.service.list,
                    principal,
                    status=query.get("status", [None])[0],
                    cursor=query.get("cursor", [None])[0],
                    goal_id=query.get("goal_id", [None])[0],
                )
                await reply(send, 200, page)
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
                if self.service.prepare_intent_command is not None and isinstance(
                    preparation, PreparationCommand
                ):
                    preparation = await asyncio.to_thread(
                        self.service.prepare_intent_command, principal, preparation
                    )
                result = (
                    preparation
                    if isinstance(preparation, PreparationFeedback)
                    else await asyncio.to_thread(
                        self.service.prepare_command, principal, preparation
                    )
                )
                if isinstance(result, PreparationFeedback):
                    await reply(
                        send,
                        422 if result.status == "needs_clarification" else 403,
                        result.model_dump(mode="json"),
                    )
                else:
                    await reply(send, 202, {"work": result.model_dump(mode="json")})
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
                    frame = await asyncio.to_thread(self.service.read, principal, work_id)
                elif method == "POST" and suffix.endswith("/control"):
                    body = await ProductAskHttpApp._body(receive)
                    if body is None:
                        await reply(send, 413, {"error": "request_too_large"})
                        return
                    command = WorkControl.model_validate_json(body)
                    frame = await asyncio.to_thread(
                        self.service.control, principal, work_id, **command.model_dump()
                    )
                else:
                    await reply(send, 405, {"error": "method_not_allowed"})
                    return
                await reply(send, 200, {"work": frame.model_dump(mode="json")})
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
