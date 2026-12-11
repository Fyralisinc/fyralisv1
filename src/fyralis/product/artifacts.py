"""Authenticated local artifact upload/preview/download; never accepts filesystem paths."""

import asyncio
import base64
import binascii
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Literal
from urllib.parse import parse_qs, unquote

from pydantic import Field, ValidationError

from fyralis.app import WorkArtifactService
from fyralis.foundation import Contract, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp
from fyralis.tools import ArtifactRef, ToolRejected


class ArtifactUpload(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    resource_id: str = Field(min_length=1, max_length=200)
    artifact_id: str = Field(min_length=1, max_length=200)
    media_type: str = Field(
        pattern=r"^[a-zA-Z0-9!#$&^_.+-]+/[a-zA-Z0-9!#$&^_.+-]+$", max_length=150
    )
    data_base64: str = Field(max_length=22369624)
    expected_revision: int | None = Field(default=None, ge=1)


class ProductArtifactHttpApp:
    def __init__(
        self,
        service: WorkArtifactService | None,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        capture: Callable[[PrincipalContext, ArtifactRef], ArtifactRef] | None = None,
        import_targets: frozenset[tuple[str, str]] | None = None,
        upload: Callable[[PrincipalContext, ArtifactUpload, bytes], ArtifactRef] | None = None,
        authorize_read: Callable[[PrincipalContext, str, Literal["index", "preview"]], bool]
        | None = None,
    ):
        self.service, self.authenticate, self.capture, self.upload = (
            service,
            authenticate,
            capture,
            upload,
        )
        self.authorize_read = authorize_read
        self.import_targets = import_targets

    async def _authorize_read(
        self, principal: PrincipalContext, resource: str, operation: Literal["index", "preview"]
    ) -> None:
        if self.authorize_read is not None and not await asyncio.to_thread(
            self.authorize_read, principal, resource, operation
        ):
            raise PermissionError("The exact artifact read operation is not currently permitted")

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
            await reply(send, 503, {"error": "artifacts_unavailable"})
            return
        try:
            path, method = scope.get("path", ""), scope.get("method")
            if path == "/artifacts" and method == "POST":
                body = bytearray()
                while True:
                    message = await receive()
                    body.extend(message.get("body", b""))
                    if len(body) > 24 * 1024 * 1024:
                        await reply(send, 413, {"error": "artifact_too_large"})
                        return
                    if not message.get("more_body", False):
                        break
                args = ArtifactUpload.model_validate_json(body)
                raw = base64.b64decode(args.data_base64, validate=True)
                if self.upload is None:
                    raise PermissionError("Artifact upload requires the native write dispatcher")
                ref = await asyncio.to_thread(self.upload, principal, args, raw)
                await asyncio.to_thread(self.service.read, principal, ref)
                if self.capture is not None:
                    ref = await asyncio.to_thread(self.capture, principal, ref)
                await reply(send, 201, {"artifact": ref.model_dump(mode="json")})
            elif path == "/artifacts" and method == "GET":
                if self.import_targets is not None:
                    raise PermissionError("Use the approved original in workflow setup")
                query = parse_qs(scope.get("query_string", b"").decode())
                resource = query.get("resource_id", [""])[0]
                await self._authorize_read(principal, resource, "index")
                page = await asyncio.to_thread(
                    self.service.index,
                    principal,
                    resource,
                    int(query.get("offset", ["0"])[0]),
                    int(query.get("limit", ["100"])[0]),
                )
                await self._authorize_read(principal, resource, "index")
                await reply(send, 200, {"index": page.model_dump(mode="json")})
            elif path.startswith("/artifacts/") and method == "GET":
                parts = path.removeprefix("/artifacts/").split("/")
                if len(parts) != 2:
                    raise ValueError("Use opaque resource and artifact identifiers")
                resource, identifier = map(unquote, parts)
                if (
                    self.import_targets is not None
                    and (resource, identifier) not in self.import_targets
                ):
                    raise PermissionError("This file is outside the approved import destinations")
                await self._authorize_read(principal, resource, "preview")
                query = parse_qs(scope.get("query_string", b"").decode())
                revision = int(query["revision"][0]) if "revision" in query else None
                ref = await asyncio.to_thread(
                    self.service.reference, principal, resource, identifier, revision
                )
                if query.get("download") == ["1"]:
                    raw = await asyncio.to_thread(self.service.read, principal, ref)
                    await self._authorize_read(principal, resource, "preview")
                    await send(
                        {
                            "type": "http.response.start",
                            "status": 200,
                            "headers": [
                                (b"content-type", ref.media_type.encode("ascii")),
                                (b"content-length", str(len(raw)).encode()),
                                (b"content-disposition", b'attachment; filename="artifact"'),
                                (b"cache-control", b"no-store"),
                                (b"x-content-type-options", b"nosniff"),
                            ],
                        }
                    )
                    await send({"type": "http.response.body", "body": raw})
                else:
                    view = await asyncio.to_thread(
                        self.service.preview,
                        principal,
                        ref,
                        int(query.get("offset", ["0"])[0]),
                        int(query.get("limit", ["8000"])[0]),
                    )
                    await self._authorize_read(principal, resource, "preview")
                    await reply(send, 200, {"preview": view.model_dump(mode="json")})
            else:
                await reply(send, 405, {"error": "method_not_allowed"})
        except PermissionError:
            await reply(send, 403, {"error": "artifact_denied"})
        except KeyError:
            await reply(send, 404, {"error": "artifact_unavailable"})
        except ToolRejected as error:
            await reply(
                send, 409, {"error": error.feedback.code, "message": error.feedback.message}
            )
        except (ValueError, ValidationError, binascii.Error):
            await reply(send, 422, {"error": "invalid_artifact_request"})
