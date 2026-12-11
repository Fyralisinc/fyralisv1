"""Signed staff inbox and simulator. Work issues the questions."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from fyralis.app import ReplyCommand, StaffQuestionClosed
from fyralis.foundation import PrincipalContext
from fyralis.product.ask import ProductAskHttpApp

if TYPE_CHECKING:
    from fyralis.app import StaffQuestions
    from fyralis.product.gateway_application import ASGIReceive, ASGISend


async def staff_question_response(
    service: StaffQuestions | None,
    principal: PrincipalContext | None,
    scope: Mapping[str, Any],
    receive: ASGIReceive,
    send: ASGISend,
) -> None:
    respond = ProductAskHttpApp._send
    if principal is None:
        await respond(send, 401, {"error": "authentication_required"})
        return
    if service is None:
        status = 404 if scope["path"].startswith("/work/web-staff-questions") else 403
        error = (
            "web_staff_questions_unavailable" if status == 404 else "staff_simulation_unavailable"
        )
        await respond(send, status, {"error": error})
        return
    path, method = scope["path"].strip("/").split("/"), scope["method"]
    route = "web-staff-questions" if service.channel == "web" else "staff-questions"
    if path[:2] != ["work", route]:
        await respond(send, 404, {"error": "unknown_staff_question_route"})
        return
    payload: dict[str, Any]
    try:
        if len(path) == 2 and method == "GET":
            items = await asyncio.to_thread(service.inbox, principal)
            payload = {"questions": [item.model_dump(mode="json") for item in items]}
        elif len(path) == 3 and re.fullmatch("[a-f0-9]{64}", path[2]):
            if method == "GET":
                question = await asyncio.to_thread(service.view, principal, path[2])
                if service.channel == "web" and question.recipient != str(principal.principal_id):
                    raise PermissionError("Only the addressed employee can open this inbox item.")
                payload = {"question": question.model_dump(mode="json")}
            elif method == "POST":
                body = await ProductAskHttpApp._body(receive)
                if body is None:
                    await respond(send, 413, {"error": "request_too_large"})
                    return
                reply = ReplyCommand.model_validate_json(body)
                recorded = await asyncio.to_thread(
                    service.reply,
                    principal,
                    path[2],
                    reply.message_id,
                    reply.text,
                )
                payload = {"reply": recorded.model_dump(mode="json")}
            else:
                await respond(send, 405, {"error": "method_not_allowed"})
                return
        else:
            error = (
                "unknown_staff_question_route"
                if service.channel == "web"
                else "unknown_staff_simulation_route"
            )
            await respond(send, 404, {"error": error})
            return
    except PermissionError:
        await respond(send, 403, {"error": "staff_question_unavailable"})
        return
    except StaffQuestionClosed as error:
        await respond(send, 409, {"error": "staff_question_closed", "detail": str(error)})
        return
    except ValueError as error:
        await respond(send, 422, {"error": "invalid_staff_reply", "detail": str(error)[:500]})
        return
    await respond(send, 200, payload)
