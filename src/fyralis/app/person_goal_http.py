"""Saved personal Goals for the host's fixed actor; read requests never run inference."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from fyralis.app.person_goals import PersonGoalService
from fyralis.foundation import ObjectId, PrincipalContext


class PersonGoalHttpApp:
    def __init__(
        self,
        service: PersonGoalService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        actor_object_id: ObjectId | None,
        company_name: str = "Company",
        core_reader: Callable[[PrincipalContext, ObjectId], dict[str, Any]] | None = None,
    ) -> None:
        self._service, self._authenticate, self._actor = service, authenticate, actor_object_id
        self._company_name = company_name
        self._core_reader = core_reader

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        principal = self._authenticate(headers)
        value: dict[str, Any]
        if principal is None:
            status, value = 401, {"error": "unauthorized"}
        elif scope.get("method") != "GET":
            status, value = 405, {"error": "method_not_allowed"}
        elif self._actor is None:
            status, value = 200, {"configured": False, "view": None}
        else:
            try:
                core = (
                    await asyncio.to_thread(self._core_reader, principal, self._actor)
                    if self._core_reader is not None
                    else None
                )
                try:
                    view = await asyncio.to_thread(self._service.read, principal, self._actor)
                except PermissionError:
                    # A revoked input in an older optional ranking cannot hide independently
                    # authorized current core records. Never release that ranking's contents.
                    if core is None:
                        raise
                    view = None
                status, value = (
                    200,
                    {
                        "configured": True,
                        "person_id": str(self._actor),
                        "company_name": self._company_name,
                        "view": view,
                        "core": core,
                    },
                )
            except PermissionError:
                status, value = 403, {"error": "personal_goal_access_denied"}
            except Exception:
                status, value = 500, {"error": "personal_goal_read_unavailable"}
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": json.dumps(value).encode()})
