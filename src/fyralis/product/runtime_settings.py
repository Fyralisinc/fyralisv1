"""Authenticated, CSRF-wrapped configuration edits; no worker dispatch here."""

import asyncio
from collections.abc import Callable, Mapping
from typing import Any

from pydantic import ValidationError

from fyralis.app import RuntimeSettingsService, SettingsConflict, SettingsUpdate
from fyralis.foundation import PrincipalContext
from fyralis.product.ask import ProductAskHttpApp


class ProductRuntimeSettingsHttpApp:
    def __init__(
        self,
        service: RuntimeSettingsService | None,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
    ) -> None:
        self.service, self.authenticate = service, authenticate

    async def __call__(self, scope: Mapping[str, Any], receive: Any, send: Any) -> None:
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", ())
        }
        principal = self.authenticate(headers)
        reply = ProductAskHttpApp._send
        if principal is None:
            await reply(send, 401, {"error": "authentication_required"})
            return
        if self.service is None:
            await reply(send, 503, {"error": "settings_not_configured"})
            return
        try:
            if scope["method"] == "GET":
                result = await asyncio.to_thread(self.service.read, principal)
            elif scope["method"] == "PATCH":
                body = await ProductAskHttpApp._body(receive)
                if body is None:
                    await reply(send, 413, {"error": "request_too_large"})
                    return
                request = SettingsUpdate.model_validate_json(body)
                result = await asyncio.to_thread(self.service.update, principal, request)
            else:
                await reply(send, 405, {"error": "method_not_allowed"})
                return
        except PermissionError as error:
            await reply(send, 403, {"error": "settings_denied", "message": str(error)})
            return
        except SettingsConflict as error:
            await reply(send, 409, {"error": "settings_changed", "message": str(error)})
            return
        except (ValidationError, ValueError) as error:
            await reply(send, 422, {"error": "invalid_settings", "message": str(error)})
            return
        await reply(send, 200, result)
