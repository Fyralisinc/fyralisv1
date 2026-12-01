"""Authenticated HTTP surface for Route scenarios."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, cast

from pydantic import ValidationError

from fyralis.app.scenarios import (
    ScenarioDenied,
    ScenarioService,
    ScenarioTransitionRequest,
    ScenarioWriteRequest,
)
from fyralis.foundation import ObjectId, PrincipalContext
from fyralis.semantic_loop import GoalGraphError, ScenarioConflict

_MAX_BODY_BYTES = 131_072


class ScenarioHttpApp:
    def __init__(
        self,
        service: ScenarioService,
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
        action, scenario_id = route
        try:
            result: Any
            if action == "list":
                result = await asyncio.to_thread(self._service.list, principal)
            elif action == "get":
                assert scenario_id is not None
                result = await asyncio.to_thread(self._service.get, principal, scenario_id)
            elif action == "compare":
                assert scenario_id is not None
                result = await asyncio.to_thread(self._service.compare, principal, scenario_id)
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
                if self._actor is None:
                    raise ScenarioDenied("Scenario actor is not configured")
                if action == "write":
                    write_request = ScenarioWriteRequest.model_validate_json(body)
                    result = await asyncio.to_thread(
                        self._service.write,
                        principal,
                        write_request,
                        actor_object_id=self._actor,
                    )
                else:
                    assert scenario_id is not None
                    transition_request = ScenarioTransitionRequest.model_validate_json(body)
                    method = self._service.accept if action == "accept" else self._service.reject
                    result = await asyncio.to_thread(
                        method,
                        principal,
                        scenario_id,
                        transition_request,
                        actor_object_id=self._actor,
                    )
            payload = await asyncio.to_thread(self._payload, principal, result, action)
            await self._send(send, 200, payload)
        except ValidationError:
            await self._send(send, 400, {"error": "invalid_scenario_command"})
        except ScenarioDenied:
            await self._send(send, 403, {"error": "scenario_denied"})
        except (ScenarioConflict, GoalGraphError):
            await self._send(send, 409, {"error": "scenario_conflict"})
        except Exception:
            await self._send(send, 500, {"error": "scenario_unavailable"})

    def _view(self, principal: PrincipalContext, scenario: Any) -> dict[str, Any]:
        return cast(
            dict[str, Any],
            scenario.model_dump(mode="json")
            | {
                "allowed_actions": self._service.allowed_actions(
                    principal, scenario, actor_object_id=self._actor
                )
            }
            | self._service.display_metadata(principal, scenario),
        )

    def _payload(self, principal: PrincipalContext, result: Any, action: str) -> Any:
        if isinstance(result, tuple):
            return [self._view(principal, item) for item in result]
        if action == "compare":
            payload = result.model_dump(mode="json")
            payload["comparison"]["scenario"] = self._view(principal, result.comparison.scenario)
            goals = self._service.display_metadata(
                principal,
                result.comparison.scenario,
                additional_goal_ids=result.comparison.affected_goal_ids,
            )["target_goals"]
            payload["target_goals"] = goals
            titles = {goal["goal_id"]: goal["title"] for goal in goals}
            for impact in payload["impacts"]:
                impact["goal_title"] = titles.get(impact["goal_id"])
            return payload
        return self._view(principal, result)

    @staticmethod
    def _route(path: str, method: str) -> tuple[str, str | None] | None:
        parts = path.split("/")
        if path == "/scenarios":
            return (
                ("list", None)
                if method == "GET"
                else (("write", None) if method == "POST" else None)
            )
        if len(parts) == 3 and parts[1] == "scenarios" and parts[2]:
            return ("get", parts[2]) if method == "GET" else None
        if len(parts) == 4 and parts[1] == "scenarios" and parts[2]:
            if parts[3] == "comparison" and method == "GET":
                return "compare", parts[2]
            if parts[3] in {"accept", "reject"} and method == "POST":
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


__all__ = ["ScenarioHttpApp"]
