"Authenticated questions and save-only replies. GET and POST never run a model."

import asyncio
import json
from collections.abc import Callable, Mapping
from typing import Any, Literal

from pydantic import ValidationError

from fyralis.app import CapabilityAnswerReceipt, HumanAnswer, HumanInquiryService, HumanInteraction
from fyralis.foundation import EvidenceId, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp


class HumanSavedAnswer(CapabilityAnswerReceipt):
    status: Literal["saved_for_processing"] = "saved_for_processing"


class ProductHumanInquiryHttpApp:
    def __init__(
        self,
        service: HumanInquiryService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
    ) -> None:
        self.service, self.authenticate = service, authenticate

    async def __call__(self, scope: Mapping[str, Any], receive: Any, send: Any) -> None:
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
            if parts == ["human-reports"] and method == "GET":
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
