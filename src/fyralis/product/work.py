"""Authenticated native work commands. The browser never owns grants or worker activation."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Literal
from urllib.parse import unquote

from pydantic import Field, ValidationError

from fyralis.execution import WorkConflict, WorkNotFound, WorkRequest, WorkService
from fyralis.foundation import Contract, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp


class WorkControl(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    expected_version: int = Field(ge=1)
    kind: Literal["cancel", "resume", "reply", "steer", "reconcile"]
    message: str = Field(default="", max_length=4000)
    wait_key: str | None = Field(default=None, max_length=200)


class ProductWorkHttpApp:
    def __init__(
        self,
        service: WorkService | None,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
    ):
        self.service, self.authenticate = service, authenticate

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
        except (ValidationError, ValueError):
            await reply(send, 422, {"error": "invalid_work_request"})
