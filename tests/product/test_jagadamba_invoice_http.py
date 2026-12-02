import asyncio
import json
from base64 import b64encode
from urllib.parse import urlencode

from pydantic import SecretStr

from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.jagadamba_invoice import ERP_RESOURCE
from fyralis.foundation import AccessLabel
from fyralis.product.invoices import ProductInvoiceHttpApp
from fyralis.product.session import ProductBrowserSessionApp
from scripts.serve_company_preview import preview_host
from tests.tools.test_dispatch import P
from tests.tools.test_jagadamba_invoice import export


def test_signed_importer_corrects_control_total_and_reader_opens_native_export(tmp_path):
    workspace = tmp_path / "erp"
    workspace.mkdir()
    grants = {P}
    store = WorkArtifactService(
        {ERP_RESOURCE: (workspace, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource: principal in grants and resource == ERP_RESOURCE,
    )
    content = export(
        "DEMO-A", "1", [
            ("invoice", "L1", "", "17", "t", "2026-12-02T14:00:00+05:45"),
            ("receipt", "L1", "R1", "15.5", "t", ""),
        ],
    )
    origin = "http://127.0.0.1:5176"
    secret = SecretStr("synthetic-jagadamba-operator")

    def make_requester(access):
        def authenticate(headers):
            bearer = f"Bearer {secret.get_secret_value()}"
            return P if headers.get("authorization") == bearer else None

        sessions = ProductBrowserSessionApp(
            ProductInvoiceHttpApp(store, authenticate, access),
            bearer_secret=secret, origin=origin, secure_cookie=False, require_session_context=True,
        )
        app = preview_host(sessions, tmp_path, invoice_writes=True)
        headers = [(b"origin", origin.encode())]

        def request(method, path, data=None, params=None):
            events = []

            async def receive():
                return {"type": "http.request", "body": json.dumps(data).encode()}

            async def send(event):
                events.append(event)

            asyncio.run(app({
                "type": "http", "method": method, "path": path, "headers": headers,
                "query_string": urlencode(params or {}).encode(),
            }, receive, send))
            return events[0]["status"], dict(events[0]["headers"]), json.loads(events[1]["body"])

        def sign_in():
            headers.append((b"authorization", f"Bearer {secret.get_secret_value()}".encode()))
            status, response_headers, session = request("POST", "/api/session")
            assert status == 201
            headers.pop()
            headers.extend((
                (b"cookie", response_headers[b"set-cookie"].split(b";", 1)[0]),
                (b"x-fyralis-csrf", session["csrf_token"].encode()),
                (b"x-fyralis-session-context", session["session_context"].encode()),
            ))

        return request, sign_in

    upload = {
        "command_id": "jagadamba:test-import",
        "expected_total": "16",
        "content_base64": b64encode(content).decode(),
        "media_type": "text/csv",
    }
    importer, sign_in_importer = make_requester("import")
    reader, sign_in_reader = make_requester("read")
    assert importer("GET", "/api/invoices")[0] == 401
    sign_in_importer()
    sign_in_reader()
    assert reader("POST", "/api/invoices/import", upload)[0] == 403
    assert importer("POST", "/api/invoices/import", upload)[0] == 422
    assert reader("GET", "/api/invoices")[2]["invoices"] == []
    upload["expected_total"] = "17"
    status, _, ref = importer("POST", "/api/invoices/import", upload)
    assert status == 201, ref
    assert reader("GET", "/api/invoices")[2]["invoices"][0]["revision"] == ref
    status, _, detail = reader(
        "GET", f"/api/invoices/{ref['artifact_id']}",
        params={"as_of": "2026-12-02T10:00:00Z", "revision": ref["logical_revision"]},
    )
    assert status == 200, detail
    assert detail["lines"][0]["gap"] == "1.5"
    assert detail["lines"][0]["receipt_rows"] == {"R1": 3}
    grants.clear()
    assert reader("GET", "/api/invoices")[0] == 403
