"""Signed access to accepted invoice exports in the Jagadamba profile."""

from __future__ import annotations

import asyncio
import base64
import binascii
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import parse_qs

from pydantic import AwareDatetime, Field, TypeAdapter, ValidationError, model_validator

from fyralis.app import DailyReceiving, InvoiceExports, ReconciliationQuery
from fyralis.foundation import Contract, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp
from fyralis.tools import ArtifactStore, ToolRejected
from fyralis.tools import InvoiceIdentifier as Identifier

if TYPE_CHECKING:
    from fyralis.app import InvoiceReconciliation
    from fyralis.product.gateway_application import ASGIReceive, ASGISend

InvoiceAccess = Literal["read", "import"]
MAX_EXPORT_REQUEST = 24 * 1024 * 1024
_PLANT = TypeAdapter(Identifier)
_CUTOFF = TypeAdapter(AwareDatetime)


class InvoiceUpload(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    content_base64: str = Field(max_length=22_369_624)
    media_type: Literal[
        "text/csv", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    ]
    expected_total: str = Field(min_length=1, max_length=64)
    sheet: str | None = Field(default=None, max_length=31)
    expected_revision: int | None = Field(default=None, ge=1)
    expected_invoice: str | None = Field(default=None, pattern=r"^invoice-[0-9a-f]{64}$")

    @model_validator(mode="after")
    def revision_target(self) -> InvoiceUpload:
        if (self.expected_revision is None) != (self.expected_invoice is None):
            raise ValueError("Choose the exact invoice and accepted revision to correct")
        return self


class DailyReceivingUpload(Contract):
    plant: Identifier
    as_of: AwareDatetime
    expected_revision: int | None = Field(default=None, ge=1)
    invoices: str | None = Field(default=None, max_length=22_369_624)
    movements: str | None = Field(default=None, max_length=22_369_624)
    controls: str | None = Field(default=None, max_length=22_369_624)

    def files(self) -> tuple[bytes, bytes, bytes]:
        if not self.invoices or not self.movements or not self.controls:
            missing = [
                name for name in ("invoices", "movements", "controls") if not getattr(self, name)
            ]
            raise ValueError("Daily batch is missing: " + ", ".join(missing))
        return (
            base64.b64decode(self.invoices, validate=True),
            base64.b64decode(self.movements, validate=True),
            base64.b64decode(self.controls, validate=True),
        )


class DailyExceptionSelection(Contract):
    plant: Identifier
    revision: int = Field(ge=1)
    finding_id: str = Field(pattern=r"^daily-gap-[0-9a-f]{64}$")


class ProductInvoiceHttpApp:
    def __init__(
        self,
        store: ArtifactStore,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        access: InvoiceAccess,
        reconciliation: InvoiceReconciliation | None = None,
    ) -> None:
        self.exports = InvoiceExports(store)
        self.daily_receiving = DailyReceiving(store)
        self.authenticate = authenticate
        self.access = access
        self.reconciliation = reconciliation

    async def __call__(
        self, scope: Mapping[str, Any], receive: ASGIReceive, send: ASGISend
    ) -> None:
        reply = ProductAskHttpApp._send
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", ())
        }
        principal = await asyncio.to_thread(self.authenticate, headers)
        if principal is None:
            await reply(send, 401, {"error": "authentication_required"})
            return
        path, method = scope["path"], scope["method"]
        try:
            if (
                method == "POST"
                and path.startswith("/invoices/invoice-")
                and path.endswith("/reconcile")
            ):
                if self.reconciliation is None:
                    raise PermissionError("Reconciliation requires a Finance session")
                request_body = await ProductAskHttpApp._body(receive)
                if request_body is None:
                    await reply(send, 413, {"error": "request_too_large"})
                    return
                reconcile = ReconciliationQuery.model_validate_json(request_body)
                if path != f"/invoices/{reconcile.invoice}/reconcile":
                    raise ValueError("Use the invoice selected for reconciliation")
                work = await asyncio.to_thread(self.reconciliation.start, principal, reconcile)
                await reply(send, 202, {"work": work.model_dump(mode="json")})
            elif path == "/invoices/daily/exception" and method == "POST":
                if self.reconciliation is None or not self.reconciliation.can_request(principal):
                    raise PermissionError("Opening a receiving exception requires Finance access")
                payload = await ProductAskHttpApp._body(receive)
                if payload is None:
                    await reply(send, 413, {"error": "request_too_large"})
                    return
                selection = DailyExceptionSelection.model_validate_json(payload)
                opened = await asyncio.to_thread(
                    self.daily_receiving.open_exception,
                    principal,
                    selection.plant,
                    selection.revision,
                    selection.finding_id,
                )
                await reply(send, 200, opened.model_dump(mode="json"))
            elif path in {"/invoices/import", "/invoices/daily"} and method == "POST":
                if self.access != "import":
                    raise PermissionError("Invoice import requires an importer session")
                body = bytearray()
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    body.extend(message.get("body", b""))
                    if len(body) > MAX_EXPORT_REQUEST:
                        await reply(send, 413, {"error": "invoice_export_too_large"})
                        return
                    if not message.get("more_body", False):
                        break
                if path == "/invoices/daily":
                    daily = DailyReceivingUpload.model_validate_json(body)
                    ref = await asyncio.to_thread(
                        self.daily_receiving.publish,
                        principal,
                        daily.plant,
                        daily.as_of,
                        daily.expected_revision,
                        daily.files(),
                    )
                    result = ref.model_dump(mode="json")
                else:
                    upload = InvoiceUpload.model_validate_json(body)
                    result = await asyncio.to_thread(self._import, principal, upload)
                await reply(send, 201, result)
            elif path == "/invoices/daily" and method == "GET":
                query = parse_qs(scope.get("query_string", b"").decode(), keep_blank_values=True)
                if set(query) != {"plant", "as_of"} or any(len(v) != 1 for v in query.values()):
                    raise ValueError("Choose one plant and expected posting cutoff")
                plant = _PLANT.validate_python(query["plant"][0])
                cutoff = _CUTOFF.validate_python(datetime.fromisoformat(query["as_of"][0]))
                view = await asyncio.to_thread(self.daily_receiving.view, principal, plant, cutoff)
                await reply(send, 200, view.model_dump(mode="json"))
            elif path == "/invoices" and method == "GET":
                query = parse_qs(scope.get("query_string", b"").decode())
                offset = int(query.get("offset", ["0"])[0])
                limit = int(query.get("limit", ["100"])[0])
                if offset < 0 or not 1 <= limit <= 100:
                    raise ValueError("Use a nonnegative offset and page size between 1 and 100")
                result = await asyncio.to_thread(self._list, principal, offset, limit)
                await reply(send, 200, result)
            elif path.startswith("/invoices/invoice-") and method == "GET":
                query = parse_qs(scope.get("query_string", b"").decode())
                invoice_id = path.removeprefix("/invoices/")
                if len(invoice_id) != 72 or "as_of" not in query:
                    raise ValueError("Choose an invoice and a cutoff with timezone")
                cutoff = datetime.fromisoformat(query["as_of"][0])
                revision = int(query["revision"][0]) if "revision" in query else None
                result = await asyncio.to_thread(
                    self._detail, principal, invoice_id, cutoff, revision
                )
                await reply(send, 200, result)
            else:
                await reply(send, 405, {"error": "method_not_allowed"})
        except PermissionError:
            await reply(send, 403, {"error": "invoice_access_denied"})
        except ValidationError:
            await reply(send, 422, {"error": "invoice_request_invalid"})
        except (ValueError, binascii.Error, ToolRejected) as error:
            await reply(
                send, 422, {"error": "invoice_needs_correction", "detail": str(error)[:1000]}
            )

    def _import(self, principal: PrincipalContext, upload: InvoiceUpload) -> dict[str, Any]:
        return self.exports.accept(
            principal,
            upload.command_id,
            base64.b64decode(upload.content_base64, validate=True),
            upload.media_type,
            upload.expected_total,
            sheet=upload.sheet,
            expected_revision=upload.expected_revision,
            expected_invoice=upload.expected_invoice,
        ).model_dump(mode="json")

    def _list(self, principal: PrincipalContext, offset: int, limit: int) -> dict[str, Any]:
        return self.exports.page(principal, offset, limit).model_dump(mode="json")

    def _detail(
        self, principal: PrincipalContext, invoice_id: str, cutoff: datetime, revision: int | None
    ) -> dict[str, Any]:
        facts, findings = self.exports.detail(principal, invoice_id, cutoff, revision)
        return {
            **facts.model_dump(mode="json"),
            "findings": [finding.model_dump(mode="json") for finding in findings],
        }
