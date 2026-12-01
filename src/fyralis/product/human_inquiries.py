"Authenticated questions and save-only replies. GET and POST never run a model."

import asyncio
import json
from collections.abc import Callable, Mapping
from typing import Any, Literal
from urllib.parse import parse_qs

from pydantic import ValidationError

from fyralis.app import (
    CapabilityAnswerReceipt,
    ContactPolicy,
    HumanAnswer,
    HumanInquiryService,
    HumanInteraction,
)
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp


class HumanSavedAnswer(CapabilityAnswerReceipt):
    status: Literal["saved_for_processing"] = "saved_for_processing"


class ProductHumanInquiryHttpApp:
    def __init__(
        self,
        service: HumanInquiryService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        report_owner_object_ids: frozenset[ObjectId] = frozenset(),
        contact_policy: ContactPolicy | None = None,
    ) -> None:
        self.service, self.authenticate = service, authenticate
        self.report_owners = report_owner_object_ids
        self.contact_policy = contact_policy
        from fyralis.product.media import ProductMediaHttpApp

        self.media = (
            ProductMediaHttpApp(
                service.media, authenticate=authenticate, report_owners=report_owner_object_ids
            )
            if getattr(service, "media", None) is not None
            else None
        )

    async def __call__(self, scope: Mapping[str, Any], receive: Any, send: Any) -> None:
        if scope.get("path", "").startswith("/media/") and self.media is not None:
            await self.media(scope, receive, send)
            return
        reply = ProductAskHttpApp._send
        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", ())
        }
        principal = await asyncio.to_thread(self.authenticate, headers)
        if principal is None:
            await reply(send, 401, {"error": "authentication_required"})
            return
        parts = scope.get("path", "").strip("/").split("/")
        method = scope.get("method")
        try:
            service = self.service
            result: dict[str, Any]
            if parts == ["human-questions", "attention"] and method == "GET":
                from datetime import UTC, datetime

                now = datetime.now(UTC)
                allowed = self.contact_policy is not None and self.contact_policy.allows_attention(
                    now
                )
                result = {
                    "count": len(await asyncio.to_thread(service.inbox, principal))
                    if allowed
                    else 0,
                    "refresh_at": self.contact_policy.next_transition(now).isoformat()
                    if self.contact_policy
                    else None,
                }
            elif parts == ["human-reports", "context"] and method == "GET":
                query = parse_qs(scope.get("query_string", b"").decode())
                result = (
                    await asyncio.to_thread(
                        service.context_options,
                        principal,
                        self.report_owners,
                        query.get("q", [""])[0],
                        query.get("selected", [None])[0],
                    )
                ).model_dump(mode="json")
            elif (
                len(parts) == 3
                and parts[0] == "human-reports"
                and parts[2] == "reconsider"
                and method == "POST"
            ):
                result = (
                    await asyncio.to_thread(
                        service.reconsider_report, principal, EvidenceId(parts[1])
                    )
                ).model_dump(mode="json")
            elif parts == ["human-reports"] and method == "GET":
                result = {"items": await asyncio.to_thread(service.reports, principal)}
            elif parts == ["human-questions"] and method == "GET":
                result = {"items": await asyncio.to_thread(service.inbox, principal)}
            elif len(parts) == 2 and parts[0] == "human-questions" and method == "GET":
                result = await asyncio.to_thread(service.card, principal, parts[1])
            elif (
                len(parts) == 3
                and parts[0] == "human-reports"
                and parts[2] == "status"
                and method == "GET"
            ):
                result = await asyncio.to_thread(
                    service.report_status, principal, EvidenceId(parts[1])
                )
            elif (
                len(parts) == 3
                and parts[0] == "human-questions"
                and method == "POST"
                and parts[2] in {"replies", "actions"}
            ):
                if headers.get("content-type", "").partition(";")[0] != "application/json":
                    await reply(send, 415, {"error": "json_required"})
                    return
                body = bytearray()
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    body.extend(message.get("body", b""))
                    if len(body) > 100_000:
                        await reply(send, 413, {"error": "request_too_large"})
                        return
                    if not message.get("more_body"):
                        break
                if parts[2] == "replies":
                    data = json.loads(body)
                    if "question_id" in data and data["question_id"] != parts[1]:
                        raise ValueError("Reply question does not match its route")
                    data["question_id"] = parts[1]
                    request = HumanAnswer.model_validate_json(json.dumps(data))
                    saved = await asyncio.to_thread(service.submit_answer, principal, request)
                    result = HumanSavedAnswer(**saved.model_dump()).model_dump(mode="json")
                else:
                    interaction = HumanInteraction.model_validate_json(body)
                    result = await asyncio.to_thread(
                        service.interact, principal, parts[1], interaction
                    )
            else:
                await reply(send, 405, {"error": "method_not_allowed"})
                return
            await reply(send, 200, result)
        except PermissionError:
            await reply(send, 403, {"error": "question_unavailable"})
        except (ValidationError, ValueError) as error:
            await reply(send, 409, {"error": "question_changed", "message": str(error)})


class ProductUnderstandingHttpApp:
    def __init__(self, reader: Any, options: Any, *, authenticate: Any):
        self.reader, self.options, self.authenticate = reader, options, authenticate

    async def __call__(self, scope: Mapping[str, Any], receive: Any, send: Any) -> None:
        from fyralis.app import UnderstandingContext

        reply = ProductAskHttpApp._send
        principal = await asyncio.to_thread(
            self.authenticate,
            {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", ())},
        )
        if principal is None:
            await reply(send, 401, {"error": "authentication_required"})
            return
        if scope.get("method") != "GET":
            await reply(send, 405, {"error": "read_only"})
            return
        try:
            query = {k: v[0] for k, v in parse_qs(scope.get("query_string", b"").decode()).items()}
            if scope.get("path") == "/understanding/context":
                result = await asyncio.to_thread(
                    self.options, principal, query.get("q", ""), query.get("selected")
                )
            else:
                if "offset" in query:
                    query["offset"] = int(query["offset"])
                context = UnderstandingContext.model_validate_json(json.dumps(query))
                result = await asyncio.to_thread(self.reader, principal, context)
            await reply(send, 200, result.model_dump(mode="json"))
        except PermissionError:
            await reply(send, 403, {"error": "understanding_unavailable"})
        except (ValueError, ValidationError):
            await reply(send, 400, {"error": "invalid_understanding_context"})
