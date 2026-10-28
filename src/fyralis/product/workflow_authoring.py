"""Ordinary authenticated workflow review; GET never advances an operation."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import Any
from urllib.parse import unquote

from pydantic import ValidationError

from fyralis.app.workflow_authoring import WorkflowAuthoringService, WorkflowCommand
from fyralis.app.workflow_authoring_store import AuthoringConflict, AuthoringNotFound
from fyralis.foundation import PrincipalContext
from fyralis.product.ask import ProductAskHttpApp


class ProductWorkflowAuthoringHttpApp:
    def __init__(
        self,
        service: WorkflowAuthoringService | None,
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
        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", ())
        }
        principal = await asyncio.to_thread(self.authenticate, headers)
        if principal is None:
            await reply(send, 401, {"error": "authentication_required"})
            return
        if self.service is None:
            await reply(send, 503, {"error": "workflow_authoring_unavailable"})
            return
        try:
            suffix = str(scope.get("path", "")).removeprefix("/workflows/authoring/")
            command_path = suffix.endswith("/commands")
            authoring_id = unquote(suffix.removesuffix("/commands"))
            if scope.get("method") == "GET" and not command_path:
                result = await asyncio.to_thread(self.service.read, principal, authoring_id)
            elif scope.get("method") == "POST" and command_path:
                body = await ProductAskHttpApp._body(receive)
                if body is None:
                    await reply(send, 413, {"error": "request_too_large"})
                    return
                command = WorkflowCommand.model_validate_json(body)
                result = await asyncio.to_thread(
                    self.service.command, principal, authoring_id, command
                )
            else:
                await reply(send, 405, {"error": "method_not_allowed"})
                return
            await reply(send, 200, {"workflow": result})
        except AuthoringNotFound:
            await reply(send, 404, {"error": "workflow_unavailable"})
        except PermissionError:
            await reply(send, 403, {"error": "workflow_denied"})
        except AuthoringConflict as error:
            await reply(send, 409, {"error": "workflow_review_changed", "detail": str(error)})
        except (ValueError, ValidationError) as error:
            await reply(
                send, 422, {"error": "workflow_needs_correction", "detail": str(error)[:2000]}
            )
