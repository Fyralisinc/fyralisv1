"""Authenticated request API; reads never invoke a model or physical operation."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Any
from urllib.parse import parse_qs

from pydantic import ValidationError

from fyralis.app.capability_inquiries import CapabilityReviewIncomplete
from fyralis.app.capability_request_work import (
    CapabilityRequestWorkService,
    RequestWorkCommand,
    RequestWorkEvidenceCommand,
)
from fyralis.app.capability_requests import (
    CapabilityReplyCommand,
    CapabilityRequestService,
    CapabilityReviewCommand,
)
from fyralis.app.decision_http import DecisionHttpApp
from fyralis.execution import PreparationFeedback, WorkConflict, WorkNotFound
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext
from fyralis.semantic_loop.capability_operations import (
    CapabilityOperationCommand,
    CapabilityRequestConflict,
    CreateCapabilityRequest,
)


class CapabilityRequestHttpApp:
    """The mounting host supplies authentication, CSRF and a configured native intake runner."""

    def __init__(
        self,
        service: CapabilityRequestService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        runner_factory: Callable[[], Any] | None = None,
        work: CapabilityRequestWorkService | None = None,
    ) -> None:
        self._service, self._authenticate, self._runner_factory = (
            service,
            authenticate,
            runner_factory,
        )
        self._work = work

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope.get("type") != "http":
            await DecisionHttpApp._send(send, 404, {"error": "not_found"})
            return
        parts = str(scope.get("path", "")).strip("/").split("/")
        method = scope.get("method", "GET")
        catalog = parts == ["capabilities"] and method == "GET"
        if not catalog and (not parts or parts[0] != "capability-requests" or len(parts) > 3):
            await DecisionHttpApp._send(send, 404, {"error": "not_found"})
            return
        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", ())
        }
        try:
            principal = await asyncio.to_thread(self._authenticate, headers)
            if principal is None:
                await DecisionHttpApp._send(send, 401, {"error": "authentication_required"})
                return
            result: Any
            values: Any
            query = parse_qs(scope.get("query_string", b"").decode("utf-8"))
            if method == "GET":
                if len(parts) == 1:
                    provider = query.get("provider_object_id", [""])[0]
                    if not provider:
                        raise ValueError("Select a provider_object_id")
                    if catalog:
                        values = await asyncio.to_thread(
                            self._service.catalog, principal, ObjectId(provider)
                        )
                    else:
                        values = await asyncio.to_thread(
                            self._service.list, principal, ObjectId(provider)
                        )
                    result = {
                        "items": [v.model_dump(mode="json") for v in values],
                        **await asyncio.to_thread(
                            self._service.operator_context, principal, ObjectId(provider)
                        ),
                    }
                elif len(parts) == 2:
                    record = await asyncio.to_thread(self._service.get, principal, parts[1])
                    result = {
                        "request": record.model_dump(mode="json"),
                        **await asyncio.to_thread(self._service.presentation, principal, record),
                        "work_available": self._work is not None
                        and (
                            self._work.work.prepare is not None
                            or self._work.work.prepare_command_request is not None
                        ),
                        "work": [
                            v.model_dump(mode="json")
                            for v in await asyncio.to_thread(self._work.list, principal, parts[1])
                        ]
                        if self._work is not None
                        else [],
                    }
                elif parts[2] == "evidence":
                    eid = query.get("evidence_id", [""])[0]
                    if not eid:
                        raise ValueError("Select an evidence_id")
                    result = await asyncio.to_thread(
                        self._service.original_source, principal, parts[1], EvidenceId(eid)
                    )
                elif parts[2] == "work-evidence" and self._work is not None:
                    result = await asyncio.to_thread(
                        self._work.original_source,
                        principal,
                        parts[1],
                        query.get("work_id", [""])[0],
                        EvidenceId(query.get("evidence_id", [""])[0]),
                    )
                elif parts[2] == "history":
                    values = await asyncio.to_thread(self._service.history, principal, parts[1])
                    result = {"items": [v.model_dump(mode="json") for v in values]}
                else:
                    await DecisionHttpApp._send(send, 404, {"error": "not_found"})
                    return
            elif method == "POST" and parts[0] == "capability-requests":
                if headers.get("content-type", "").partition(";")[0].strip() != "application/json":
                    await DecisionHttpApp._send(send, 415, {"error": "json_required"})
                    return
                body = await DecisionHttpApp._body(receive)
                if body is None:
                    await DecisionHttpApp._send(send, 413, {"error": "request_too_large"})
                    return
                if len(parts) == 1:
                    result = await asyncio.to_thread(
                        self._service.create,
                        principal,
                        CreateCapabilityRequest.model_validate_json(body),
                    )
                elif len(parts) == 3 and parts[2] == "commands":
                    result = await asyncio.to_thread(
                        self._service.operate,
                        principal,
                        parts[1],
                        CapabilityOperationCommand.model_validate_json(body),
                    )
                elif len(parts) == 3 and parts[2] == "assess":
                    result = await asyncio.to_thread(
                        self._service.assess,
                        principal,
                        parts[1],
                        CapabilityReviewCommand.model_validate_json(body),
                    )
                elif len(parts) == 3 and parts[2] == "work":
                    if self._work is None:
                        await DecisionHttpApp._send(send, 503, {"error": "work_unavailable"})
                        return
                    frame = await asyncio.to_thread(
                        self._work.launch,
                        principal,
                        parts[1],
                        RequestWorkCommand.model_validate_json(body),
                    )
                    record = await asyncio.to_thread(self._service.get, principal, parts[1])
                    result = {
                        "request": record.model_dump(mode="json"),
                        (
                            "preparation" if isinstance(frame, PreparationFeedback) else "work"
                        ): frame.model_dump(mode="json"),
                    }
                elif len(parts) == 3 and parts[2] in {"answer", "learn", "work-learn"}:
                    if self._runner_factory is None:
                        await DecisionHttpApp._send(
                            send, 503, {"error": "native_intake_unavailable"}
                        )
                        return
                    runner = self._runner_factory()
                    if parts[2] == "work-learn":
                        if self._work is None:
                            await DecisionHttpApp._send(send, 503, {"error": "work_unavailable"})
                            return
                        result = await asyncio.to_thread(
                            self._work.learn,
                            principal,
                            parts[1],
                            RequestWorkEvidenceCommand.model_validate_json(body),
                            runner=runner,
                        )
                    elif parts[2] == "answer":
                        result = await asyncio.to_thread(
                            self._service.answer,
                            principal,
                            parts[1],
                            CapabilityReplyCommand.model_validate_json(body),
                            runner=runner,
                        )
                    else:
                        result = await asyncio.to_thread(
                            self._service.learn,
                            principal,
                            parts[1],
                            CapabilityReviewCommand.model_validate_json(body),
                            runner=runner,
                        )
                else:
                    await DecisionHttpApp._send(send, 404, {"error": "not_found"})
                    return
                if not isinstance(result, dict):
                    result = result.model_dump(mode="json")
            else:
                await DecisionHttpApp._send(send, 405, {"error": "method_not_allowed"})
                return
            await DecisionHttpApp._send(send, 200, result)
        except ValidationError as error:
            await DecisionHttpApp._send(
                send,
                400,
                {
                    "error": "invalid_capability_request",
                    "issues": [
                        {"path": list(e["loc"]), "message": e["msg"]} for e in error.errors()
                    ],
                },
            )
        except CapabilityReviewIncomplete as error:
            await DecisionHttpApp._send(
                send,
                409,
                {
                    "error": "capability_review_incomplete",
                    "message": str(error),
                    "learning_run_id": str(error.learning_run_id),
                },
            )
        except PermissionError:
            await DecisionHttpApp._send(send, 403, {"error": "capability_request_denied"})
        except (CapabilityRequestConflict, WorkConflict) as error:
            await DecisionHttpApp._send(
                send, 409, {"error": "capability_request_conflict", "message": str(error)}
            )
        except ValueError as error:
            await DecisionHttpApp._send(
                send, 400, {"error": "invalid_capability_request", "message": str(error)}
            )
        except WorkNotFound:
            await DecisionHttpApp._send(send, 404, {"error": "request_work_not_found"})
        except Exception:
            logging.getLogger(__name__).exception("Capability request operation failed")
            await DecisionHttpApp._send(send, 500, {"error": "capability_request_unavailable"})
