"""Authenticated ASGI reads and explicit refresh requests for Goal gap views."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from typing import Any
from urllib.parse import parse_qs

from pydantic import ValidationError

from fyralis.answering import (
    GoalGapConflict,
    GoalGapLeaseLost,
    GoalNextAcceptRequest,
    GoalNextConflict,
    GoalNextDenied,
    GoalNextNotReady,
    GoalNextResolveRequest,
    GoalOutcomeConflict,
    GoalOutcomeDenied,
    GoalOutcomeEvaluateRequest,
    GoalOutcomeObservationRequest,
)
from fyralis.app.goal_briefs import GoalBriefRefreshRequest, refresh_goal_brief
from fyralis.app.goal_clarifications import (
    GoalClarificationConflict,
    GoalClarificationDenied,
    GoalClarificationService,
    HumanGoalClarificationRequest,
)
from fyralis.app.goal_declarations import (
    GoalDeclarationConflict,
    GoalDeclarationDenied,
    GoalDeclarationService,
    ReviseGoalRequest,
)
from fyralis.app.goal_gaps import (
    GoalGapDenied,
    GoalGapRefreshRequest,
    GoalGapService,
    GoalGapUnavailable,
)
from fyralis.app.goal_next import GoalNextService
from fyralis.app.goal_outcomes import GoalOutcomeService
from fyralis.foundation import PrincipalContext
from fyralis.providers import CodexCliTimeout, ConversationAllowanceExceeded


class GoalGapHttpApp:
    """Mount /goals/{id}; the host supplies authentication and cookie origin policy.

    GET never starts inference. POST gap/refresh queues work for the existing worker;
    POST brief/refresh explicitly runs the durable assessment and then the existing Next
    resolver. Neither JSON nor URL parameters can choose a principal/access scope or budget.
    """

    def __init__(
        self,
        service: GoalGapService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        clarifications: GoalClarificationService | None = None,
        declarations: GoalDeclarationService | None = None,
        next_service: GoalNextService | None = None,
        outcomes: GoalOutcomeService | None = None,
    ) -> None:
        self._service = service
        self._next = next_service
        self._outcomes = outcomes
        self._authenticate = authenticate
        self._clarifications, self._declarations = clarifications, declarations

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope["type"] != "http":
            raise ValueError("Goal gap adapter accepts HTTP only")
        parts = str(scope.get("path", "")).strip("/").split("/")
        if len(parts) < 2 or parts[0] != "goals" or not parts[1]:
            await self._send(send, 404, {"error": "not_found"})
            return
        tail = parts[2:]
        route = (
            "brief_refresh"
            if tail == ["brief", "refresh"]
            else "next_resolve"
            if tail == ["next", "resolve"]
            else "next_read"
            if len(tail) == 3 and tail[:2] == ["next", "runs"]
            else "next_accept"
            if len(tail) == 4 and tail[:2] == ["next", "runs"] and tail[3] == "accept"
            else "revise"
            if tail == ["revise"]
            else "goal"
            if not tail
            else "gap"
            if tail == ["gap"]
            else "history"
            if tail == ["gap", "history"]
            else "refresh"
            if tail == ["gap", "refresh"]
            else "status"
            if len(tail) == 3 and tail[:2] == ["gap", "refreshes"]
            else "resume"
            if len(tail) == 4 and tail[:2] == ["gap", "refreshes"] and tail[3] == "resume"
            else "clarification"
            if tail == ["gap", "clarifications"]
            else None
        )
        if tail and tail[0] == "expectations":
            route = (
                "outcome_list"
                if len(tail) == 1
                else "outcome_read"
                if len(tail) == 2
                else "outcome_evaluate"
                if len(tail) == 3 and tail[2] == "evaluate"
                else "outcome_history"
                if len(tail) == 3 and tail[2] == "assessments"
                else ("outcome_observations" if scope.get("method") == "GET" else "outcome_observe")
                if len(tail) == 3 and tail[2] == "observations"
                else "outcome_run"
                if len(tail) == 4 and tail[2] == "evaluations"
                else None
            )
        if route is None:
            await self._send(send, 404, {"error": "not_found"})
            return
        expected = (
            "POST"
            if route
            in {
                "refresh",
                "brief_refresh",
                "resume",
                "clarification",
                "revise",
                "next_resolve",
                "next_accept",
                "outcome_evaluate",
                "outcome_observe",
            }
            else "GET"
        )
        if scope.get("method") != expected:
            await self._send(send, 405, {"error": "method_not_allowed"}, allow=expected)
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
        body = bytearray()
        if expected == "POST":
            if (
                headers.get("content-type", "").partition(";")[0].strip().lower()
                != "application/json"
            ):
                await self._send(send, 415, {"error": "json_required"})
                return
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                if message["type"] != "http.request":
                    await self._send(send, 400, {"error": "invalid_request"})
                    return
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > 65_536:
                    await self._send(send, 413, {"error": "request_too_large"})
                    return
                body.extend(chunk)
                if not message.get("more_body", False):
                    break
        try:
            query = parse_qs(scope.get("query_string", b"").decode("utf-8"), strict_parsing=True)
            if set(query) - {"cursor", "limit"} or any(len(v) != 1 for v in query.values()):
                raise ValueError("Unsupported query parameters")
            if query and route not in {
                "history",
                "outcome_list",
                "outcome_history",
                "outcome_observations",
            }:
                raise ValueError("This route accepts no query parameters")
            code, result = await asyncio.to_thread(
                self._dispatch, route, principal, parts[1], tail, bytes(body), query
            )
        except (
            GoalGapDenied,
            GoalClarificationDenied,
            GoalDeclarationDenied,
            GoalNextDenied,
            GoalOutcomeDenied,
        ):
            code, result = 403, {"error": "goal_gap_denied"}
        except GoalClarificationConflict as error:
            code, result = (
                409,
                {
                    "error": "goal_clarification_conflict",
                    "message": str(error),
                },
            )
        except (
            GoalNextConflict,
            GoalNextNotReady,
            GoalGapConflict,
            GoalGapLeaseLost,
            GoalDeclarationConflict,
            GoalOutcomeConflict,
        ):
            code, result = 409, {"error": "goal_gap_conflict"}
        except CodexCliTimeout:
            code, result = (
                504,
                {
                    "error": "model_timed_out",
                    "message": (
                        "The model timed out. Saved results remain available; "
                        "unfinished work was not completed."
                    ),
                },
            )
        except ConversationAllowanceExceeded:
            code, result = (
                429,
                {
                    "error": "model_allowance_exhausted",
                    "message": (
                        "The model allowance is exhausted. Already saved results remain available."
                    ),
                },
            )
        except (ValidationError, ValueError, UnicodeError):
            code, result = 400, {"error": "invalid_gap_request"}
        except Exception:
            code, result = 500, {"error": "goal_gap_unavailable"}
        await self._send(send, code, result)

    def _dispatch(
        self,
        route: str,
        principal: PrincipalContext,
        goal_id: str,
        tail: list[str],
        body: bytes,
        query: dict[str, list[str]],
    ) -> tuple[int, dict[str, Any]]:
        if route == "brief_refresh":
            brief_value = refresh_goal_brief(
                self._service,
                self._next,
                principal,
                goal_id,
                GoalBriefRefreshRequest.model_validate_json(body),
            )
            return (
                202 if brief_value.refresh.status in {"pending", "running"} else 200,
                brief_value.model_dump(mode="json"),
            )
        if route.startswith("outcome_"):
            if self._outcomes is None:
                return 503, {"error": "goal_outcome_unavailable"}
            if route == "outcome_list":
                return 200, self._outcomes.list(
                    principal,
                    goal_id,
                    cursor=query.get("cursor", [""])[0],
                    limit=int(query.get("limit", ["20"])[0]),
                )
            eid = tail[1]
            if route == "outcome_read":
                return 200, self._outcomes.read(principal, goal_id, eid).model_dump(mode="json")
            if route == "outcome_observations":
                return 200, self._outcomes.observations(
                    principal,
                    goal_id,
                    eid,
                    cursor=query.get("cursor", [""])[0],
                    limit=int(query.get("limit", ["20"])[0]),
                )
            if route == "outcome_history":
                return 200, self._outcomes.history(
                    principal,
                    goal_id,
                    eid,
                    cursor=query.get("cursor", [""])[0],
                    limit=int(query.get("limit", ["20"])[0]),
                )
            if route == "outcome_observe":
                observed = self._outcomes.observe(
                    principal, goal_id, eid, GoalOutcomeObservationRequest.model_validate_json(body)
                )
                return (200 if observed["replayed"] else 201), observed
            outcome_value = (
                self._outcomes.evaluate(
                    principal, goal_id, eid, GoalOutcomeEvaluateRequest.model_validate_json(body)
                )
                if route == "outcome_evaluate"
                else self._outcomes.read_evaluation(principal, goal_id, eid, tail[3])
            )
            code = (
                202
                if outcome_value.status in {"pending", "running"}
                else 500
                if outcome_value.status in {"failed", "indeterminate"}
                else 200
            )
            return code, outcome_value.model_dump(mode="json")
        if route.startswith("next_"):
            if self._next is None:
                return 503, {"error": "goal_next_unavailable"}
            if route == "next_resolve":
                next_value = self._next.resolve(
                    principal, goal_id, GoalNextResolveRequest.model_validate_json(body)
                )
            elif route == "next_accept":
                next_value = self._next.accept(
                    principal, goal_id, tail[2], GoalNextAcceptRequest.model_validate_json(body)
                )
            else:
                next_value = self._next.read(principal, goal_id, tail[2])
            return (
                202
                if next_value.status in {"pending", "running"}
                else 500
                if next_value.status in {"failed", "indeterminate"}
                else 200
            ), next_value.model_dump(mode="json")
        if route in {"goal", "gap"}:
            value = self._service.get(principal, goal_id)
            return 200, (value if route == "goal" else value.current_gap).model_dump(mode="json")
        if route == "history":
            limit = int(query.get("limit", ["32"])[0])
            if not 1 <= limit <= 32:
                raise ValueError("History limit is out of range")
            history = self._service.history(
                principal, goal_id, cursor=query.get("cursor", [None])[0], limit=limit
            )
            return 200, history.model_dump(mode="json")
        if route == "refresh":
            request = GoalGapRefreshRequest.model_validate_json(body)
            refresh = self._service.request_refresh(principal, goal_id, request.command_id)
            return (
                200 if refresh.status in {"completed", "obsolete"} else 202
            ), refresh.model_dump(mode="json")
        if route == "status":
            status = self._service.inspect_refresh(principal, goal_id, tail[2])
            return 200, status.model_dump(mode="json")
        if route == "resume":
            if json.loads(body) != {}:
                raise ValueError("Resume accepts an empty object")
            self._service.inspect_refresh(principal, goal_id, tail[2])
            resumed = self._service.run_refresh(principal, tail[2])
            return 200, resumed.model_dump(mode="json")
        if route == "clarification":
            if self._clarifications is None:
                raise GoalGapDenied("Clarification submission is not configured")
            reply = HumanGoalClarificationRequest.model_validate_json(body)
            submitted = self._clarifications.submit(principal, reply, expected_goal_id=goal_id)
            return (200 if submitted.replayed else 201), submitted.model_dump(mode="json")
        if route == "revise":
            if self._declarations is None:
                raise GoalGapDenied("Goal revision is not configured")
            revision = ReviseGoalRequest.model_validate_json(body)
            if revision.goal_id != goal_id:
                raise ValueError("Goal revision target differs from route")
            revised = self._declarations.revise(principal, revision)
            return (200 if revised.replayed else 201), revised.model_dump(mode="json")
        raise GoalGapUnavailable("Unsupported Goal gap operation")

    @staticmethod
    async def _send(
        send: Callable[[dict[str, Any]], Awaitable[None]],
        status: int,
        payload: dict[str, Any],
        *,
        allow: str | None = None,
    ) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode()
        headers = [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"content-length", str(len(body)).encode()),
            (b"cache-control", b"no-store"),
            (b"x-content-type-options", b"nosniff"),
        ]
        if allow is not None:
            headers.append((b"allow", allow.encode()))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})
