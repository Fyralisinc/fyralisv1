"""Authenticated Ask Fyralis product boundary."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from typing import Any
from uuid import uuid4

from pydantic import Field, ValidationError

from fyralis.answering import QuestionAnsweringError, QuestionAnsweringService, QuestionRequest
from fyralis.foundation import Contract, PrincipalContext, RunId

_MAX_BODY_BYTES = 16_384


class ProductAskRequest(Contract):
    question: str = Field(min_length=1, max_length=4000)
    goal_id: str | None = Field(default=None, min_length=1, max_length=200)


class ProductAskHttpApp:
    def __init__(
        self,
        answering: QuestionAnsweringService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
    ) -> None:
        self._answering, self._authenticate = answering, authenticate

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope.get("type") != "http" or scope.get("path") != "/ask":
            await self._send(send, 404, {"error": "not_found"})
            return
        if scope.get("method") != "POST":
            await self._send(send, 405, {"error": "method_not_allowed"})
            return
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", ())
        }
        principal = await asyncio.to_thread(self._authenticate, headers)
        if principal is None:
            await self._send(send, 401, {"error": "authentication_required"})
            return
        try:
            body = await self._body(receive)
            if body is None:
                await self._send(send, 413, {"error": "request_too_large"})
                return
            ask = ProductAskRequest.model_validate_json(body)
            released = await asyncio.to_thread(
                self._answering.ask_with_receipt,
                QuestionRequest(
                    tenant_id=principal.tenant_id,
                    principal=principal,
                    question_run_id=RunId("product-ask:" + uuid4().hex),
                    question=ask.question,
                    goal_id=ask.goal_id,
                ),
            )
            await self._send(
                send,
                200,
                {
                    "answer": released.answer.rendered_text,
                    "segments": [
                        segment.model_dump(mode="json") for segment in released.answer.segments
                    ],
                    "goal_id": released.answer.goal_id,
                    "replayed": released.answer.replayed,
                },
            )
        except ValidationError:
            await self._send(send, 400, {"error": "invalid_ask_request"})
        except QuestionAnsweringError:
            await self._send(send, 422, {"error": "answer_unavailable"})
        except Exception:
            await self._send(send, 500, {"error": "ask_unavailable"})

    @staticmethod
    async def _body(receive: Callable[[], Awaitable[dict[str, Any]]]) -> bytes | None:
        body = bytearray()
        while True:
            message = await receive()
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


__all__ = ["ProductAskHttpApp", "ProductAskRequest"]
