"""Explicit launch from a currently authorized, executable Goal Next proposal."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from pydantic import ValidationError

from fyralis.answering import GoalNextConflict
from fyralis.app import CapabilityExecutionService, GoalNextService
from fyralis.execution import WorkRequest
from fyralis.foundation import Contract, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp


class GoalWorkLaunch(Contract):
    proposal_digest: str
    request: WorkRequest


class ProductGoalWorkHttpApp:
    def __init__(
        self,
        goal_next: GoalNextService,
        execution: CapabilityExecutionService | None,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
    ):
        self.goal_next, self.execution, self.authenticate = goal_next, execution, authenticate

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        reply = ProductAskHttpApp._send
        principal = await asyncio.to_thread(
            self.authenticate,
            {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", ())},
        )
        if principal is None:
            await reply(send, 401, {"error": "authentication_required"})
            return
        if self.execution is None:
            await reply(send, 503, {"error": "execution_binding_unavailable"})
            return
        if scope.get("method") != "POST":
            await reply(send, 405, {"error": "method_not_allowed"})
            return
        try:
            body = await ProductAskHttpApp._body(receive)
            if body is None:
                await reply(send, 413, {"error": "request_too_large"})
                return
            command = GoalWorkLaunch.model_validate_json(body)
            parts = str(scope["path"]).strip("/").split("/")
            frame = await asyncio.to_thread(
                self.goal_next.launch_work,
                principal,
                parts[1],
                parts[3],
                command.request,
                proposal_digest=command.proposal_digest,
                execution=self.execution,
            )
            await reply(send, 202, {"work": frame.model_dump(mode="json")})
        except PermissionError:
            await reply(send, 403, {"error": "goal_work_denied"})
        except GoalNextConflict:
            await reply(send, 409, {"error": "goal_next_changed"})
        except (ValueError, ValidationError):
            await reply(send, 422, {"error": "invalid_goal_work"})
