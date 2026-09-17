"""Authenticated HTTP commands for declared Goal structure."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import ValidationError

from fyralis.app.goal_graph import (
    GoalGraphDenied,
    GoalRelationWriteRequest,
    GoalRouteWriteRequest,
)
from fyralis.foundation import PrincipalContext
from fyralis.semantic_loop import GoalGraphConflict, GoalGraphError

_MAX_BODY_BYTES = 65_536


class _GoalGraphService(Protocol):
    def write_relation(
        self, principal: PrincipalContext, request: GoalRelationWriteRequest
    ) -> Any: ...

    def write_route(self, principal: PrincipalContext, request: GoalRouteWriteRequest) -> Any: ...


@dataclass(frozen=True)
class _Response:
    status: int
    body: bytes


class GoalGraphHttpApp:
    """Mount PUT relationship and Route declarations under their parent Goal."""

    def __init__(
        self,
        service: _GoalGraphService,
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
            raise ValueError("Goal graph adapter accepts HTTP only")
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
        response = await asyncio.to_thread(self._write, principal, route, body)
        await self._send(send, response)

    @staticmethod
    def _route(path: str) -> tuple[str, str, str] | None:
        parts = path.split("/")
        if len(parts) != 5 or parts[1] != "goals" or not parts[2] or not parts[4]:
            return None
        if parts[3] not in {"relations", "routes"}:
            return None
        return parts[2], parts[3], parts[4]

    async def _body(
        self, receive: Callable[[], Awaitable[dict[str, Any]]]
    ) -> bytes | None:
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return b""
            if message["type"] != "http.request":
                return b""
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > _MAX_BODY_BYTES:
                return None
            body.extend(chunk)
            if not message.get("more_body", False):
                return bytes(body)

    def _write(
        self, principal: PrincipalContext, route: tuple[str, str, str], body: bytes
    ) -> _Response:
        goal_id, kind, entity_id = route
        try:
            if kind == "relations":
                relation_request = GoalRelationWriteRequest.model_validate_json(body)
                if (
                    relation_request.relation.parent_goal_id != goal_id
                    or relation_request.relation.relation_id != entity_id
                ):
                    return self._error(400, "goal_graph_path_mismatch")
                result = self._service.write_relation(principal, relation_request)
            else:
                route_request = GoalRouteWriteRequest.model_validate_json(body)
                if (
                    route_request.route.parent_goal_id != goal_id
                    or route_request.route.route_id != entity_id
                ):
                    return self._error(400, "goal_graph_path_mismatch")
                result = self._service.write_route(principal, route_request)
        except ValidationError:
            return self._error(400, "invalid_goal_graph_command")
        except GoalGraphDenied:
            return self._error(403, "goal_graph_denied")
        except (GoalGraphConflict, GoalGraphError):
            return self._error(409, "goal_graph_conflict")
        except Exception:
            return self._error(500, "goal_graph_unavailable")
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


__all__ = ["GoalGraphHttpApp"]
