"""Authenticated bounded byte capture, save-only submissions and authorized original reads."""

import asyncio
from typing import Any
from urllib.parse import unquote

from psycopg.errors import UniqueViolation
from pydantic import ValidationError

from fyralis.app import MediaSubmission
from fyralis.product.ask import ProductAskHttpApp


class ProductMediaHttpApp:
    def __init__(
        self, service: Any, *, authenticate: Any, report_owners: Any = frozenset()
    ) -> None:
        self.service, self.authenticate, self.report_owners = service, authenticate, report_owners

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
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
            if (
                len(parts) == 4
                and parts[:2] == ["media", "uploads"]
                and parts[3] == "original"
                and method == "GET"
            ):
                occurrence, content = await asyncio.to_thread(
                    self.service.original, principal, parts[2]
                )
                await send(
                    {
                        "type": "http.response.start",
                        "status": 200,
                        "headers": [
                            (b"content-type", occurrence.inspection.mime_type.encode()),
                            (b"content-length", str(len(content)).encode()),
                            (b"cache-control", b"private, no-store"),
                            (b"x-content-type-options", b"nosniff"),
                            (
                                b"content-disposition",
                                b"inline; filename=original."
                                + occurrence.inspection.extension.encode(),
                            ),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": content})
                return
            if parts == ["media", "contributions"] and method == "GET":
                items = await asyncio.to_thread(self.service.list, principal)
                await reply(send, 200, {"items": [i.model_dump(mode="json") for i in items]})
                return
            if len(parts) == 3 and parts[:2] == ["media", "contributions"] and method == "GET":
                result = await asyncio.to_thread(self.service.status, principal, parts[2])
            elif (len(parts) == 3 and parts[:2] == ["media", "uploads"] and method == "PUT") or (
                parts == ["media", "contributions"] and method == "POST"
            ):
                upload = method == "PUT"
                if (
                    not upload
                    and headers.get("content-type", "").partition(";")[0] != "application/json"
                ):
                    await reply(send, 415, {"error": "json_required"})
                    return
                body = bytearray()
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    body.extend(message.get("body", b""))
                    if len(body) > (12_000_000 if upload else 100_000):
                        await reply(send, 413, {"error": "request_too_large"})
                        return
                    if not message.get("more_body"):
                        break
                if upload:
                    result = await asyncio.to_thread(
                        self.service.capture,
                        principal,
                        parts[2],
                        bytes(body),
                        title=unquote(headers.get("x-file-name", "Attachment")),
                    )
                else:
                    request = MediaSubmission.model_validate_json(bytes(body))
                    result = await asyncio.to_thread(
                        self.service.submit, principal, request, owners=self.report_owners
                    )
            else:
                await reply(send, 405, {"error": "method_not_allowed"})
                return
            await reply(send, 200, result.model_dump(mode="json"))
        except PermissionError:
            await reply(send, 403, {"error": "media_unavailable"})
        except (ValueError, ValidationError, UniqueViolation) as error:
            await reply(
                send,
                409,
                {
                    "error": "media_conflict",
                    "message": str(error)
                    if not isinstance(error, UniqueViolation)
                    else "Submission ID already used; retain your files and use a new ID.",
                },
            )
