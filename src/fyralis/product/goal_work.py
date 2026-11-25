"""Explicit launch from a currently authorized, executable Goal Next proposal."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Literal

from pydantic import Field, JsonValue, ValidationError

from fyralis.answering import GoalNextConflict
from fyralis.app import CapabilityExecutionService, GoalNextService
from fyralis.execution import PreparationFeedback, WorkConflict
from fyralis.foundation import Contract, EvidenceId, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp


class GoalWorkLaunch(Contract):
    format_version: Literal[1] = 1
    command_id: str = Field(min_length=1, max_length=200)
    proposal_digest: str = Field(min_length=1, max_length=200)
    values: dict[str, JsonValue] = Field(default_factory=dict, max_length=64)


class GoalPursuitControl(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    expected_version: int = Field(ge=1)
    kind: Literal[
        "pause",
        "resume",
        "resume_verification",
        "cancel",
        "sources",
        "correct_preparation",
        "correct",
        "replan",
        "restart",
    ]
    evidence_ids: tuple[EvidenceId, ...] = Field(default=(), max_length=8)
    values: dict[str, JsonValue] = Field(default_factory=dict, max_length=64)
    clarification: str = Field(default="", max_length=2000)
    authorization_id: str | None = Field(default=None, max_length=200)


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
        parts = str(scope["path"]).strip("/").split("/")
        if len(parts) >= 3 and parts[2] == "pursuits":
            try:
                service = getattr(self.execution.work, "goal_pursuit_service", None)
                if service is None:
                    await reply(send, 503, {"error": "goal_pursuit_unavailable"})
                    return
                if len(parts) not in {4, 5}:
                    raise ValueError("Invalid pursuit route")
                state = await asyncio.to_thread(service.read_pursuit, principal, parts[3])
                if state.goal_id != parts[1]:
                    raise PermissionError("Pursuit belongs to another Goal")
                if scope.get("method") == "GET" and len(parts) == 4:
                    await reply(send, 200, {"goal_pursuit": state.model_dump(mode="json")})
                    return
                if scope.get("method") != "POST" or len(parts) != 5 or parts[4] != "commands":
                    await reply(send, 405, {"error": "method_not_allowed"})
                    return
                body = await ProductAskHttpApp._body(receive)
                if body is None:
                    await reply(send, 413, {"error": "request_too_large"})
                    return
                command = GoalPursuitControl.model_validate_json(body)
                if command.kind == "restart":
                    if (
                        not command.authorization_id
                        or command.evidence_ids
                        or command.values
                        or command.clarification
                    ):
                        raise ValueError(
                            "Restart requires one separately issued authorization reference"
                        )
                    state = await asyncio.to_thread(
                        service.restart_pursuit,
                        principal,
                        state.pursuit_id,
                        command_id=command.command_id,
                        expected_version=command.expected_version,
                        authorization_id=command.authorization_id,
                    )
                elif command.authorization_id:
                    raise ValueError("Authorization reference requires restart")
                elif command.kind == "resume_verification":
                    if command.evidence_ids or command.values or command.clarification:
                        raise ValueError("Resume verification uses only the saved Work basis")
                    state = await asyncio.to_thread(
                        service.resume_verification,
                        principal,
                        state.pursuit_id,
                        command_id=command.command_id,
                        expected_version=command.expected_version,
                    )
                elif command.kind in {"correct", "replan"}:
                    if (
                        command.evidence_ids
                        or command.values
                        or (command.kind == "replan" and command.clarification)
                    ):
                        raise ValueError("Use the separate native source/input handoff")
                    method = (
                        service.correct_pursuit
                        if command.kind == "correct"
                        else service.replan_pursuit
                    )
                    kwargs = (
                        {"clarification": command.clarification}
                        if command.kind == "correct"
                        else {}
                    )
                    state = await asyncio.to_thread(
                        method,
                        principal,
                        state.pursuit_id,
                        command_id=command.command_id,
                        expected_version=command.expected_version,
                        **kwargs,
                    )
                elif command.clarification:
                    raise ValueError("Clarification requires a correction command")
                elif command.kind == "correct_preparation":
                    if command.evidence_ids:
                        raise ValueError("Preparation correction accepts named inputs only")
                    state = await asyncio.to_thread(
                        service.correct_pursuit_preparation,
                        principal,
                        state.pursuit_id,
                        command_id=command.command_id,
                        expected_version=command.expected_version,
                        values=command.values,
                    )
                elif command.kind == "sources":
                    state = await asyncio.to_thread(
                        service.supply_pursuit_sources,
                        principal,
                        state.pursuit_id,
                        command_id=command.command_id,
                        evidence_ids=command.evidence_ids,
                        expected_version=command.expected_version,
                    )
                else:
                    if command.evidence_ids or command.values:
                        raise ValueError("Control does not accept observation sources")
                    state = await asyncio.to_thread(
                        service.control_pursuit,
                        principal,
                        state.pursuit_id,
                        command_id=command.command_id,
                        expected_version=command.expected_version,
                        kind=command.kind,
                    )
                await reply(send, 200, {"goal_pursuit": state.model_dump(mode="json")})
            except PermissionError:
                await reply(send, 403, {"error": "goal_pursuit_denied"})
            except WorkConflict:
                await reply(send, 409, {"error": "goal_pursuit_changed"})
            except (ValueError, ValidationError):
                await reply(send, 422, {"error": "invalid_goal_pursuit"})
            return
        if scope.get("method") != "POST":
            await reply(send, 405, {"error": "method_not_allowed"})
            return
        try:
            body = await ProductAskHttpApp._body(receive)
            if body is None:
                await reply(send, 413, {"error": "request_too_large"})
                return
            launch = GoalWorkLaunch.model_validate_json(body)
            parts = str(scope["path"]).strip("/").split("/")
            frame = await asyncio.to_thread(
                self.goal_next.launch_prepared_work,
                principal,
                parts[1],
                parts[3],
                command_id=launch.command_id,
                proposal_digest=launch.proposal_digest,
                values=launch.values,
                execution=self.execution,
            )
            if isinstance(frame, PreparationFeedback):
                await reply(send, 200, {"preparation": frame.model_dump(mode="json")})
            else:
                await reply(send, 202, {"work": frame.model_dump(mode="json")})
        except PermissionError:
            await reply(send, 403, {"error": "goal_work_denied"})
        except GoalNextConflict:
            await reply(send, 409, {"error": "goal_next_changed"})
        except (ValueError, ValidationError):
            await reply(send, 422, {"error": "invalid_goal_work"})
