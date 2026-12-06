"""The shared Ask composer records human feedback through native Evidence custody."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from pydantic import ValidationError

from fyralis.app import GoalClarificationConflict, GoalClarificationService, HumanFeedbackRequest
from fyralis.app import HumanFeedbackOrigin
from fyralis.foundation import ObjectId, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp


class ProductFeedbackHttpApp:
    def __init__(
        self,
        service: GoalClarificationService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        owner_object_ids: frozenset[ObjectId],
    ) -> None:
        self._service, self._authenticate, self._owners = service, authenticate, owner_object_ids

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        send_json = ProductAskHttpApp._send
        if scope.get("method") != "POST":
            await send_json(send, 405, {"error": "method_not_allowed"})
            return
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", ())
        }
        principal = await asyncio.to_thread(self._authenticate, headers)
        if principal is None:
            await send_json(send, 401, {"error": "authentication_required"})
            return
        try:
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                body.extend(message.get("body", b""))
                if len(body) > 100_000:
                    await send_json(send, 413, {"error": "request_too_large"})
                    return
                if not message.get("more_body"):
                    break
            request = HumanFeedbackRequest.model_validate_json(bytes(body))
            result = await asyncio.to_thread(
                self._service.submit_feedback,
                principal,
                request,
                owner_object_ids=self._owners,
                origin=HumanFeedbackOrigin(channel="ask"),
            )
            await send_json(send, 200 if result["replayed"] else 201, result)
        except ValidationError:
            await send_json(send, 400, {"error": "invalid_feedback_request"})
        except GoalClarificationConflict as error:
            await send_json(send, 409, {"error": "feedback_conflict", "message": str(error)})
        except PermissionError:
            await send_json(send, 403, {"error": "feedback_denied"})
        except Exception:
            logging.getLogger(__name__).exception("Human feedback could not be saved")
            await send_json(send, 500, {"error": "feedback_unavailable"})
