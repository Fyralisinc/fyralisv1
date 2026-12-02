"""Signed access to accepted invoice exports in the Jagadamba profile."""

import asyncio
import base64
import binascii
from collections.abc import Mapping
from datetime import datetime
from typing import Any, Literal
from urllib.parse import parse_qs

from pydantic import Field, ValidationError, model_validator

from fyralis.app import InvoiceExports, ReconciliationQuery
from fyralis.foundation import Contract
from fyralis.product.ask import ProductAskHttpApp
from fyralis.tools import ToolRejected

InvoiceAccess = Literal["read", "import"]
MAX_EXPORT_REQUEST = 24 * 1024 * 1024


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
    def revision_target(self):
        if (self.expected_revision is None) != (self.expected_invoice is None):
            raise ValueError("Choose the exact invoice and accepted revision to correct")
        return self


class ProductInvoiceHttpApp:
    def __init__(self, store, authenticate, access: InvoiceAccess, reconciliation=None):
        self.exports = InvoiceExports(store)
        self.authenticate = authenticate
        self.access = access
        self.reconciliation = reconciliation

    async def __call__(self, scope: Mapping[str, Any], receive, send) -> None:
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
            if method == "POST" and path.startswith("/invoices/invoice-") and path.endswith(
                "/reconcile"
            ):
                if self.reconciliation is None:
                    raise PermissionError("Reconciliation requires a Finance session")
                request_body = await ProductAskHttpApp._body(receive)
                if request_body is None:
                    await reply(send, 413, {"error": "request_too_large"})
                    return
                query = ReconciliationQuery.model_validate_json(request_body)
                if path != f"/invoices/{query.invoice}/reconcile":
                    raise ValueError("Use the invoice selected for reconciliation")
                result = await asyncio.to_thread(self.reconciliation.start, principal, query)
                await reply(send, 202, {"work": result.model_dump(mode="json")})
            elif path == "/invoices/import" and method == "POST":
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
                upload = InvoiceUpload.model_validate_json(body)
                result = await asyncio.to_thread(self._import, principal, upload)
                await reply(send, 201, result)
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

    def _import(self, principal, upload: InvoiceUpload) -> dict[str, Any]:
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

    def _list(self, principal, offset: int, limit: int) -> dict[str, Any]:
        return self.exports.page(principal, offset, limit).model_dump(mode="json")

    def _detail(self, principal, invoice_id: str, cutoff: datetime, revision: int | None):
        facts, findings = self.exports.detail(principal, invoice_id, cutoff, revision)
        return {
            **facts.model_dump(mode="json"),
            "findings": [finding.model_dump(mode="json") for finding in findings],
        }
