"""Authenticated HTTP command for explicit Goal-scoped authority."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import ValidationError

from fyralis.app.authority_bindings import AuthorityBindingDenied, AuthorityBindingWriteRequest
from fyralis.foundation import PrincipalContext
from fyralis.semantic_loop import AuthorityBindingConflict

_MAX_BODY_BYTES = 65_536


class _AuthorityBindingService(Protocol):
    def write(
        self, principal: PrincipalContext, request: AuthorityBindingWriteRequest
    ) -> Any: ...


@dataclass(frozen=True)
class _Response:
    status: int
    body: bytes


class AuthorityBindingHttpApp:
    """Mount a binding declaration under one of the Goals it explicitly names."""

    def __init__(
        self,
        service: _AuthorityBindingService,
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
            raise ValueError("Authority binding adapter accepts HTTP only")
        route = self._route(str(scope.get("path", "")))
        if route is None:
            await self._send(send, self._error(404, "not_found"))
            return
        if scope.get("method") != "PUT":
            await self._send(send, self._error(405, "method_not_allowed"))
            return
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", ())
        }
        if headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
            await self._send(send, self._error(415, "json_required"))
            return
        try:
            principal = await asyncio.to_thread(self._authenticate, headers)
        except Exception:
            await self._send(send, self._error(500, "authentication_unavailable"))
            return
        if principal is None:
            await self._send(send, self._error(401, "authentication_required"))
            return
        body = await self._body(receive)
        if body is None:
            await self._send(send, self._error(413, "request_too_large"))
            return
        await self._send(send, await asyncio.to_thread(self._write, principal, route, body))

    @staticmethod
    def _route(path: str) -> tuple[str, str] | None:
        parts = path.split("/")
        if len(parts) != 5 or parts[1] != "goals" or parts[3] != "authority":
            return None
        if not parts[2] or not parts[4]:
            return None
        return parts[2], parts[4]

    async def _body(
        self, receive: Callable[[], Awaitable[dict[str, Any]]]
    ) -> bytes | None:
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] != "http.request":
                return b""
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > _MAX_BODY_BYTES:
                return None
            body.extend(chunk)
            if not message.get("more_body", False):
                return bytes(body)

    def _write(
        self, principal: PrincipalContext, route: tuple[str, str], body: bytes
    ) -> _Response:
        goal_id, binding_id = route
        try:
            request = AuthorityBindingWriteRequest.model_validate_json(body)
            if (
                request.binding.binding_id != binding_id
                or goal_id not in request.binding.target_goal_ids
            ):
                return self._error(400, "authority_binding_path_mismatch")
            result = self._service.write(principal, request)
        except ValidationError:
            return self._error(400, "invalid_authority_binding")
        except AuthorityBindingDenied:
            return self._error(403, "authority_binding_denied")
        except AuthorityBindingConflict:
            return self._error(409, "authority_binding_conflict")
        except Exception:
            return self._error(500, "authority_binding_unavailable")
        return _Response(200, result.model_dump_json().encode())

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
            headers.append((b"allow", b"PUT"))
        await send({"type": "http.response.start", "status": response.status, "headers": headers})
        await send({"type": "http.response.body", "body": response.body})


__all__ = ["AuthorityBindingHttpApp"]
