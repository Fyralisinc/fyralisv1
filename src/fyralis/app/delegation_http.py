"""Authenticated HTTP surface for bounded authority Delegations."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, cast

from pydantic import ValidationError

from fyralis.app.delegations import (
    DelegationDenied,
    DelegationProposalRequest,
    DelegationService,
    DelegationTransitionRequest,
)
from fyralis.foundation import ObjectId, PrincipalContext
from fyralis.semantic_loop import DelegationConflict

_MAX_BODY_BYTES = 65_536


class DelegationHttpApp:
    def __init__(
        self,
        service: DelegationService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        actor_object_id: ObjectId | None,
    ) -> None:
        self._service, self._authenticate, self._actor = service, authenticate, actor_object_id

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        route = self._route(str(scope.get("path", "")), str(scope.get("method", "")))
        if scope["type"] != "http" or route is None:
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
        if self._actor is None:
            await self._send(send, 403, {"error": "delegation_denied"})
            return
        action, delegation_id = route
        try:
            result: Any
            if action == "list":
                result = await asyncio.to_thread(
                    self._service.list, principal, actor_object_id=self._actor
                )
            else:
                if (
                    headers.get("content-type", "").partition(";")[0].strip().lower()
                    != "application/json"
                ):
                    await self._send(send, 415, {"error": "json_required"})
                    return
                body = await self._body(receive)
                if body is None:
                    await self._send(send, 413, {"error": "request_too_large"})
                    return
                if action == "propose":
                    proposal_request = DelegationProposalRequest.model_validate_json(body)
                    result = await asyncio.to_thread(
                        self._service.propose,
                        principal,
                        proposal_request,
                        actor_object_id=self._actor,
                    )
                else:
                    assert delegation_id is not None
                    transition_request = DelegationTransitionRequest.model_validate_json(body)
                    method = self._service.accept if action == "accept" else self._service.revoke
                    result = await asyncio.to_thread(
                        method,
                        principal,
                        delegation_id,
                        transition_request,
                        actor_object_id=self._actor,
                    )
            payload = await asyncio.to_thread(self._payload, principal, result, action)
            await self._send(send, 200, payload)
        except ValidationError:
            await self._send(send, 400, {"error": "invalid_delegation_command"})
        except DelegationDenied:
            await self._send(send, 403, {"error": "delegation_denied"})
        except DelegationConflict:
            await self._send(send, 409, {"error": "delegation_conflict"})
        except Exception:
            await self._send(send, 500, {"error": "delegation_unavailable"})

    def _view(self, principal: PrincipalContext, delegation: Any) -> dict[str, Any]:
        assert self._actor is not None
        return cast(
            dict[str, Any],
            delegation.model_dump(mode="json")
            | {
                "allowed_actions": self._service.allowed_actions(
                    principal, delegation, actor_object_id=self._actor
                )
            }
            | self._service.display_metadata(principal, delegation),
        )

    def _payload(self, principal: PrincipalContext, result: Any, action: str) -> dict[str, Any]:
        if action == "list":
            return cast(
                dict[str, Any],
                result.model_dump(mode="json")
                | {"items": [self._view(principal, item) for item in result.items]},
            )
        return self._view(principal, result)

    @staticmethod
    def _route(path: str, method: str) -> tuple[str, str | None] | None:
        if path == "/delegations":
            if method == "GET":
                return "list", None
            if method == "POST":
                return "propose", None
            return None
        parts = path.split("/")
        if (
            len(parts) == 4
            and parts[1] == "delegations"
            and parts[2]
            and parts[3] in {"accept", "revoke"}
            and method == "POST"
        ):
            return parts[3], parts[2]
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
        send: Callable[[dict[str, Any]], Awaitable[None]], status: int, payload: Any
    ) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode()
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(body)).encode()),
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


__all__ = ["DelegationHttpApp"]
