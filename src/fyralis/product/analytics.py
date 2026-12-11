"""Signed ERP analytics queries, imports and personal preferences."""

from __future__ import annotations

import asyncio
import base64
import binascii
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any, Literal, cast
from urllib.parse import parse_qs

from pydantic import AwareDatetime, Field, ValidationError

from fyralis.app import PromisePreview
from fyralis.foundation import Contract, ModelProviderError, PrincipalContext
from fyralis.product.analytics_context import AnalyticsAccess, AnalyticsAskContext, AnalyticsDomain
from fyralis.product.ask import ProductAskHttpApp
from fyralis.tools import ToolRejected

if TYPE_CHECKING:
    from fyralis.app import AnalyticsPreferences, AnalyticsService, ReceivablesCaseEvidence
    from fyralis.product.gateway_application import ASGIReceive, ASGISend

_MAX_UPLOAD_BODY = 24 * 1024 * 1024


class _AnalyticsUpload(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    content_base64: str = Field(max_length=22_369_624)
    media_type: Literal[
        "text/csv", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    ]
    expected_rows: int = Field(ge=1, le=5_000)
    as_of: AwareDatetime
    sheet: str | None = Field(default=None, max_length=31)
    expected_revision: int | None = Field(default=None, ge=1)
    expected_total: str | dict[str, str] | None = None


class ProductAnalyticsHttpApp:
    def __init__(
        self,
        service: AnalyticsService,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        access: Mapping[AnalyticsDomain, AnalyticsAccess],
        preferences: AnalyticsPreferences | None = None,
        case_evidence: ReceivablesCaseEvidence | None = None,
    ) -> None:
        self.service = service
        self.authenticate = authenticate
        self.access = dict(access)
        self.preferences = preferences
        self.case_evidence = case_evidence

    async def __call__(
        self, scope: Mapping[str, Any], receive: ASGIReceive, send: ASGISend
    ) -> None:
        from fyralis.app import AnalyticsNotFound, AnalyticsPreferenceConflict

        reply = ProductAskHttpApp._send
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", ())
        }
        principal = await asyncio.to_thread(self.authenticate, headers)
        if principal is None:
            await reply(send, 401, {"error": "authentication_required"})
            return
        path = scope["path"].split("/")
        if len(path) not in {3, 4}:
            await reply(send, 404, {"error": "analytics_route_unavailable"})
            return
        domain = cast(AnalyticsDomain, path[2])
        route = path[3] if len(path) == 4 else "query"
        method = scope["method"]
        body: bytes | bytearray | None
        try:
            if domain not in self.access:
                raise PermissionError("The selected analytics workspace is unavailable")
            if route == "import" and method == "POST":
                if self.access[domain] != "import":
                    raise PermissionError("This analytics workspace requires an importer")
                body = await self._upload_body(receive)
                if body is None:
                    await reply(send, 413, {"error": "export_too_large"})
                    return
                upload = _AnalyticsUpload.model_validate_json(body)
                content = base64.b64decode(upload.content_base64, validate=True)
                receipt = await asyncio.to_thread(
                    self.service.accept,
                    principal,
                    domain,
                    upload.command_id,
                    content,
                    upload.media_type,
                    upload.expected_rows,
                    upload.as_of,
                    sheet=upload.sheet,
                    expected_revision=upload.expected_revision,
                    expected_total=upload.expected_total,
                )
                if domain == "receivables" and self.case_evidence is not None:

                    def publish_accepted() -> None:
                        source = self.service.collection_source(
                            principal, receipt.snapshot.logical_revision
                        )
                        if source is not None:
                            cast("ReceivablesCaseEvidence", self.case_evidence).accepted_export(
                                principal, source
                            )

                    await asyncio.to_thread(publish_accepted)
                await reply(send, 201, receipt.model_dump(mode="json"))
            elif route == "query" and method == "GET":
                query = self._query(scope, domain)
                result = await asyncio.to_thread(
                    self.service.query,
                    principal,
                    domain,
                    as_of=query.as_of,
                    revision=query.revision,
                    filters=query.filters,
                )
                await reply(send, 200, result.model_dump(mode="json"))
            elif route == "original" and method == "GET":
                query = self._query(scope, domain)
                finding_id = query.filters.get("finding_id")
                ref, original = await asyncio.to_thread(
                    self.service.read_original,
                    principal,
                    domain,
                    revision=query.revision,
                    finding_id=finding_id,
                )
                media_type = ref.media_type
                extension = "csv" if media_type == "text/csv" else "xlsx"
                filename = f"{domain}-export-r{query.revision or 'current'}.{extension}"
                await send(
                    {
                        "type": "http.response.start",
                        "status": 200,
                        "headers": [
                            (b"content-type", media_type.encode("ascii")),
                            (b"content-disposition", f'attachment; filename="{filename}"'.encode()),
                            (b"cache-control", b"no-store"),
                            (b"x-content-type-options", b"nosniff"),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": original})
            elif (
                route == "promise-preview"
                and domain == "receivables"
                and self.preferences is not None
                and method == "POST"
            ):
                body = await ProductAskHttpApp._body(receive)
                if body is None:
                    await reply(send, 413, {"error": "request_too_large"})
                    return
                reading = await asyncio.to_thread(
                    self.preferences.preview_promise,
                    principal,
                    PromisePreview.model_validate_json(body),
                )
                await reply(send, 200, reading.model_dump(mode="json"))
            elif (
                route == "preferences"
                and self.preferences is not None
                and method in {"GET", "POST"}
            ):
                if method == "GET":
                    projection = await asyncio.to_thread(self.preferences.read, principal, domain)
                else:
                    body = await ProductAskHttpApp._body(receive)
                    if body is None:
                        await reply(send, 413, {"error": "request_too_large"})
                        return
                    command = self.preferences.parse_command(body)
                    projection = await asyncio.to_thread(
                        self.preferences.change, principal, domain, command
                    )
                await reply(send, 200, projection.model_dump(mode="json"))
            else:
                await reply(send, 405, {"error": "method_not_allowed"})
        except ModelProviderError:
            await reply(
                send,
                503,
                {
                    "error": "promise_preview_unavailable",
                    "detail": "Enter the promised amount and date manually.",
                },
            )
        except PermissionError:
            await reply(send, 403, {"error": "analytics_access_denied"})
        except AnalyticsNotFound:
            await reply(send, 404, {"error": "analytics_export_unavailable"})
        except AnalyticsPreferenceConflict as error:
            await reply(send, 409, {"error": "analytics_preference_changed", "detail": str(error)})
        except ValidationError as error:
            await reply(
                send,
                422,
                {"error": "analytics_needs_correction", "detail": error.errors()[0]["msg"]},
            )
        except (ValueError, binascii.Error, ToolRejected) as error:
            await reply(
                send, 422, {"error": "analytics_needs_correction", "detail": str(error)[:1000]}
            )

    @staticmethod
    def _query(scope: Mapping[str, Any], domain: AnalyticsDomain) -> AnalyticsAskContext:
        query = parse_qs(scope.get("query_string", b"").decode(), max_num_fields=18)
        if any(len(values) != 1 for values in query.values()):
            raise ValueError("Use one value for each analytics filter")
        values = {key: entries[0] for key, entries in query.items()}
        revision = values.pop("revision", None)
        as_of = values.pop("as_of", None)
        return AnalyticsAskContext.model_validate_strings(
            {
                "domain": domain,
                **({"revision": revision} if revision is not None else {}),
                **({"as_of": as_of} if as_of is not None else {}),
                "filters": values,
            }
        )

    @staticmethod
    async def _upload_body(receive: ASGIReceive) -> bytearray | None:
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return None
            body.extend(message.get("body", b""))
            if len(body) > _MAX_UPLOAD_BODY:
                return None
            if not message.get("more_body", False):
                return body
