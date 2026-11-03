"""Explicit trace import/read, through authenticated native human custody."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import Any
from urllib.parse import unquote

from pydantic import ValidationError

from fyralis.app import DemonstrationImport, DemonstrationService, TeachingCapture
from fyralis.evidence import EvidenceCommandConflict, EvidencePayloadConflict
from fyralis.foundation import EvidenceId, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp


class ProductDemonstrationHttpApp:
    def __init__(
        self,
        service: DemonstrationService | None,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
    ):
        self.service, self.authenticate = service, authenticate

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
        if self.service is None:
            await reply(send, 503, {"error": "demonstrations_unavailable"})
            return
        try:
            if scope.get("path") == "/demonstrations/capture" and scope.get("method") == "POST":
                body = await ProductAskHttpApp._body(receive)
                if body is None:
                    await reply(send, 413, {"error": "request_too_large"})
                    return
                capture = TeachingCapture.model_validate_json(body)
                evidence_id = await asyncio.to_thread(self.service.capture, principal, capture)
                await reply(
                    send, 201, {"evidence_id": str(evidence_id), "status": "saved_for_learning"}
                )
            elif scope.get("path") == "/demonstrations" and scope.get("method") == "POST":
                body = await ProductAskHttpApp._body(receive)
                if body is None:
                    await reply(send, 413, {"error": "request_too_large"})
                    return
                request = DemonstrationImport.model_validate_json(body)
                evidence_id = await asyncio.to_thread(self.service.submit, principal, request)
                await reply(
                    send, 201, {"evidence_id": str(evidence_id), "status": "saved_for_learning"}
                )
            elif (
                str(scope.get("path", "")).startswith("/demonstrations/")
                and scope.get("method") == "GET"
            ):
                path = str(scope["path"])
                if path.endswith("/basis"):
                    evidence_id = EvidenceId(unquote(path.removeprefix("/demonstrations/")[:-6]))
                    basis = await asyncio.to_thread(self.service.basis, principal, evidence_id)
                    await reply(send, 200, {"basis": basis.model_dump(mode="json")})
                    return
                evidence_id = EvidenceId(
                    unquote(str(scope["path"]).removeprefix("/demonstrations/"))
                )
                trace = await asyncio.to_thread(self.service.read, principal, evidence_id)
                await reply(
                    send,
                    200,
                    {
                        "evidence_id": str(evidence_id),
                        "demonstration": trace.model_dump(mode="json"),
                    },
                )
            else:
                await reply(send, 405, {"error": "method_not_allowed"})
        except PermissionError:
            await reply(send, 403, {"error": "demonstration_denied"})
        except (EvidenceCommandConflict, EvidencePayloadConflict):
            await reply(send, 409, {"error": "demonstration_command_conflict"})
        except (ValueError, ValidationError):
            await reply(send, 422, {"error": "invalid_demonstration"})
