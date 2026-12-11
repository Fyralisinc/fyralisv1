"""Signed Ask draft and Work confirmation/verification for meeting commitments."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from fyralis.app import (
    CommitmentConflict,
    CommitmentDraftCommand,
    CommitmentInterpretationUnavailable,
    ConfirmCommitments,
    VerifyCommitment,
)
from fyralis.foundation import PrincipalContext
from fyralis.product.ask import ProductAskHttpApp

_ID = re.compile(r"[0-9a-f]{64}")


if TYPE_CHECKING:
    from fyralis.app import CommitmentTracking
    from fyralis.product.gateway_application import ASGIReceive, ASGISend


async def commitment_response(
    service: CommitmentTracking,
    principal: PrincipalContext,
    scope: Mapping[str, Any],
    receive: ASGIReceive,
    send: ASGISend,
) -> None:
    path, method = scope["path"], scope["method"]
    parts = path.strip("/").split("/")
    reply = ProductAskHttpApp._send
    command: CommitmentDraftCommand | ConfirmCommitments | VerifyCommitment
    try:
        if path == "/ask/commitments" and method == "GET":
            result = await asyncio.to_thread(service.sources, principal)
        elif path == "/ask/commitments" and method == "POST":
            service.member(principal, lead=True)
            body = await ProductAskHttpApp._body(receive)
            command = CommitmentDraftCommand.model_validate_json(body or b"")
            draft = await asyncio.to_thread(service.draft, principal, command)
            result = draft.model_dump(mode="json")
        elif path == "/work/commitments" and method == "GET":
            result = await asyncio.to_thread(service.tasks, principal)
        elif (
            len(parts) == 3
            and parts[:2] == ["ask", "commitments"]
            and _ID.fullmatch(parts[2])
            and method == "GET"
        ):
            service.member(principal, lead=True)
            sources = await asyncio.to_thread(service.intake.meeting_sources, principal, parts[2])
            if not sources:
                raise LookupError("No readable meeting note matched")
            source = sources[0]
            result = source.model_dump(
                mode="json", include={"event_id", "kind", "received_at", "text"}
            )
        elif (
            len(parts) == 4
            and parts[:2] == ["work", "commitments"]
            and _ID.fullmatch(parts[2])
            and method == "POST"
        ):
            identifier, operation = parts[2:]
            if operation == "confirm":
                service.member(principal, lead=True)
                body = await ProductAskHttpApp._body(receive)
                command = ConfirmCommitments.model_validate_json(body or b"")
                result = await asyncio.to_thread(service.confirm, principal, identifier, command)
            elif operation == "verify":
                service.member(principal, lead=True)
                body = await ProductAskHttpApp._body(receive)
                command = VerifyCommitment.model_validate_json(body or b"")
                result = await asyncio.to_thread(service.settle, principal, identifier, command)
            elif operation == "report":
                result = await asyncio.to_thread(service.settle, principal, identifier, None)
            else:
                raise LookupError("Unknown commitment operation")
        else:
            raise LookupError("Unknown commitment operation")
    except PermissionError:
        await reply(send, 403, {"error": "commitment_access_denied"})
    except CommitmentConflict as error:
        await reply(send, 409, {"error": "commitment_changed", "detail": str(error)})
    except CommitmentInterpretationUnavailable:
        await reply(send, 503, {"error": "commitment_draft_unavailable"})
    except LookupError:
        await reply(send, 404, {"error": "commitment_not_found"})
    except (ValidationError, ValueError):
        await reply(send, 400, {"error": "invalid_commitment_request"})
    else:
        await reply(send, 200, result)
