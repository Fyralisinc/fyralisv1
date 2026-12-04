"""Signed staff-side device simulator. Outgoing questions are issued by Work."""

import asyncio
import re

from fyralis.app.staff_questions import ReplyCommand
from fyralis.product.ask import ProductAskHttpApp


async def staff_question_response(service, principal, scope, receive, send):
    respond = ProductAskHttpApp._send
    if principal is None:
        await respond(send, 401, {"error": "authentication_required"})
        return
    if service is None:
        await respond(send, 403, {"error": "staff_simulation_unavailable"})
        return
    path, method = scope["path"].strip("/").split("/"), scope["method"]
    try:
        if len(path) == 2 and method == "GET":
            items = await asyncio.to_thread(service.inbox, principal)
            payload = {"questions": [item.model_dump(mode="json") for item in items]}
        elif len(path) == 3 and re.fullmatch("[a-f0-9]{64}", path[2]):
            if method == "GET":
                question = await asyncio.to_thread(service.read, principal, path[2])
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
            await respond(send, 404, {"error": "unknown_staff_simulation_route"})
            return
    except PermissionError:
        await respond(send, 403, {"error": "staff_question_unavailable"})
        return
    except ValueError as error:
        await respond(send, 422, {"error": "invalid_staff_reply", "detail": str(error)[:500]})
        return
    await respond(send, 200, payload)
