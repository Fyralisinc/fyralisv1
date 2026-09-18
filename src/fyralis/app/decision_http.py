"""Authenticated product transport for Decisions and Waiting-on-You."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from pydantic import ValidationError

from fyralis.app.decisions import (
    DecisionCommitRequest,
    DecisionDenied,
    DecisionService,
    DecisionWriteRequest,
    WaitingOnUserQueue,
)
from fyralis.foundation import ObjectId, PrincipalContext
from fyralis.semantic_loop import DecisionConflict, DecisionVersion

_MAX_BODY_BYTES = 65_536


class DecisionHttpApp:
    def __init__(
        self,
        service: DecisionService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        actor_object_id: ObjectId | None,
    ) -> None:
        self._service, self._authenticate = service, authenticate
        self._actor_object_id = actor_object_id

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        route = self._route(str(scope.get("path", "")), str(scope.get("method", "")))
        if scope.get("type") != "http" or route is None:
            await self._send(send, 404, {"error": "not_found"})
            return
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", ())
        }
        try:
            principal = await asyncio.to_thread(self._authenticate, headers)
        except Exception:
            await self._send(send, 500, {"error": "authentication_unavailable"})
            return
        if principal is None:
            await self._send(send, 401, {"error": "authentication_required"})
            return
        if self._actor_object_id is None:
            await self._send(send, 403, {"error": "decision_denied"})
            return
        try:
            result: DecisionVersion | WaitingOnUserQueue
            if route[0] == "waiting":
                result = await asyncio.to_thread(
                    self._service.waiting_on_you,
                    principal,
                    actor_object_id=self._actor_object_id,
                )
            elif route[0] == "get":
                result = await asyncio.to_thread(self._service.get, principal, route[1])
            else:
                if headers.get("content-type", "").partition(";")[0].strip() != "application/json":
                    await self._send(send, 415, {"error": "json_required"})
                    return
                body = await self._body(receive)
                if body is None:
                    await self._send(send, 413, {"error": "request_too_large"})
                    return
                if route[0] == "create":
                    write_request = DecisionWriteRequest.model_validate_json(body)
                    goal_id, decision_id = route[1], route[2]
                    if (
                        write_request.decision.decision_id != decision_id
                        or goal_id not in write_request.decision.related_goal_ids
                    ):
                        await self._send(send, 400, {"error": "decision_path_mismatch"})
                        return
                    result = await asyncio.to_thread(self._service.create, principal, write_request)
                else:
                    commit_request = DecisionCommitRequest.model_validate_json(body)
                    result = await asyncio.to_thread(
                        self._service.commit,
                        principal,
                        route[1],
                        commit_request,
                        actor_object_id=self._actor_object_id,
                    )
            await self._send(send, 200, result.model_dump(mode="json"))
        except ValidationError:
            await self._send(send, 400, {"error": "invalid_decision_command"})
        except DecisionDenied:
            await self._send(send, 403, {"error": "decision_denied"})
        except DecisionConflict:
            await self._send(send, 409, {"error": "decision_conflict"})
        except Exception:
            await self._send(send, 500, {"error": "decision_unavailable"})

    @staticmethod
    def _route(path: str, method: str) -> tuple[str, ...] | None:
        parts = path.split("/")
        if path == "/waiting-on-you" and method == "GET":
            return ("waiting",)
        if len(parts) == 3 and parts[1] == "decisions" and parts[2] and method == "GET":
            return ("get", parts[2])
        if len(parts) == 5 and parts[1] == "goals" and parts[3] == "decisions" and method == "PUT":
            return ("create", parts[2], parts[4]) if parts[2] and parts[4] else None
        if (
            len(parts) == 4
            and parts[1] == "decisions"
            and parts[3] == "commit"
            and method == "POST"
        ):
            return ("commit", parts[2]) if parts[2] else None
        return None

    @staticmethod
    async def _body(receive: Callable[[], Awaitable[dict[str, Any]]]) -> bytes | None:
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

    @staticmethod
    async def _send(
        send: Callable[[dict[str, Any]], Awaitable[None]], status: int, payload: dict[str, Any]
    ) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode()
        headers = [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"content-length", str(len(body)).encode()),
            (b"cache-control", b"no-store"),
            (b"x-content-type-options", b"nosniff"),
        ]
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})


__all__ = ["DecisionHttpApp"]
