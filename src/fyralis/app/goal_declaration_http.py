"""Small authenticated ASGI boundary for provenance-bearing Goal declarations."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import ValidationError

from fyralis.app.goal_declarations import (
    CreateGoalRequest,
    GoalDeclarationConflict,
    GoalDeclarationDenied,
    GoalDeclarationReceipt,
)
from fyralis.foundation import PrincipalContext

_MAX_BODY_BYTES = 65_536


class _DeclarationService(Protocol):
    def create(
        self, principal: PrincipalContext, request: CreateGoalRequest
    ) -> GoalDeclarationReceipt: ...


@dataclass(frozen=True)
class _Response:
    status: int
    body: bytes


class GoalDeclarationHttpApp:
    """Mount at /goals; authentication and owner authorization remain server-owned.

    The injected authenticator receives lowercase HTTP header names. It must establish
    the principal independently of the request JSON. Cookie-based deployments must
    include their existing request-origin/CSRF policy in this trusted boundary.
    """

    def __init__(
        self,
        service: _DeclarationService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
    ) -> None:
        self._service = service
        self._authenticate = authenticate

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope["type"] != "http":
            raise ValueError("Goal declaration adapter accepts HTTP only")
        if scope.get("path") != "/goals":
            await self._send(send, self._error(404, "not_found"))
            return
        if scope.get("method") != "POST":
            await self._send(send, self._error(405, "method_not_allowed"))
            return
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", ())
        }
        try:
            principal = await asyncio.to_thread(self._authenticate, headers)
        except Exception:
            await self._send(send, self._error(500, "authentication_unavailable"))
            return
        if principal is None:
            await self._send(send, self._error(401, "authentication_required"))
            return
        if headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
            await self._send(send, self._error(415, "json_required"))
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                await self._send(send, self._error(400, "invalid_request"))
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > _MAX_BODY_BYTES:
                await self._send(send, self._error(413, "request_too_large"))
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break
        response = await asyncio.to_thread(self._create, principal, bytes(body))
        await self._send(send, response)

    def _create(self, principal: PrincipalContext, body: bytes) -> _Response:
        try:
            request = CreateGoalRequest.model_validate_json(body)
        except ValidationError:
            return self._error(400, "invalid_goal_declaration")
        try:
            receipt = self._service.create(principal, request)
        except GoalDeclarationDenied:
            return self._error(403, "goal_declaration_denied")
        except GoalDeclarationConflict:
            return self._error(409, "goal_declaration_conflict")
        except Exception:
            return self._error(500, "goal_declaration_unavailable")
        return _Response(200 if receipt.replayed else 201, receipt.model_dump_json().encode())

    @staticmethod
    def _error(status: int, code: str) -> _Response:
        return _Response(status, json.dumps({"error": code}, separators=(",", ":")).encode())

    @staticmethod
    async def _send(send: Callable[[dict[str, Any]], Awaitable[None]], response: _Response) -> None:
        headers = [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"content-length", str(len(response.body)).encode()),
            (b"cache-control", b"no-store"),
            (b"x-content-type-options", b"nosniff"),
        ]
        if response.status == 405:
            headers.append((b"allow", b"POST"))
        await send({"type": "http.response.start", "status": response.status, "headers": headers})
        await send({"type": "http.response.body", "body": response.body})


__all__ = ["GoalDeclarationHttpApp"]
