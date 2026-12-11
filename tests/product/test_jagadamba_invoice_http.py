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
        "DEMO-A",
        "1",
        [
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
            bearer_secret=secret,
            origin=origin,
            secure_cookie=False,
            require_session_context=True,
        )
        app = preview_host(sessions, tmp_path, invoice_writes=True)
        headers = [(b"origin", origin.encode())]

        def request(method, path, data=None, params=None):
            events = []

            async def receive():
                return {"type": "http.request", "body": json.dumps(data).encode()}

            async def send(event):
                events.append(event)

            asyncio.run(
                app(
                    {
                        "type": "http",
                        "method": method,
                        "path": path,
                        "headers": headers,
                        "query_string": urlencode(params or {}).encode(),
                    },
                    receive,
                    send,
                )
            )
            return events[0]["status"], dict(events[0]["headers"]), json.loads(events[1]["body"])

        def sign_in():
            headers.append((b"authorization", f"Bearer {secret.get_secret_value()}".encode()))
            status, response_headers, session = request("POST", "/api/session")
            assert status == 201
            headers.pop()
            headers.extend(
                (
                    (b"cookie", response_headers[b"set-cookie"].split(b";", 1)[0]),
                    (b"x-fyralis-csrf", session["csrf_token"].encode()),
                    (b"x-fyralis-session-context", session["session_context"].encode()),
                )
            )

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
        "GET",
        f"/api/invoices/{ref['artifact_id']}",
        params={"as_of": "2026-12-02T10:00:00Z", "revision": ref["logical_revision"]},
    )
    assert status == 200, detail
    assert detail["lines"][0]["gap"] == "1.5"
    assert detail["lines"][0]["receipt_rows"] == {"R1": 3}
    correction = {
        **upload,
        "command_id": "jagadamba:correct",
        "expected_invoice": ref["artifact_id"],
        "expected_revision": 1,
    }
    billed = ("invoice", "L1", "", "17", "t", "2026-12-02T14:00:00+05:45")
    correction["content_base64"] = b64encode(export("DEMO-A", "2", [billed])).decode()
    status, _, denied = importer("POST", "/api/invoices/import", correction)
    assert status == 422 and "Previously posted receipts" in denied["detail"]
    movements = [("receipt", "L1", "R1", "15.5", "t", ""), ("receipt", "L1", "R2", "1.5", "t", "")]
    correction["content_base64"] = b64encode(export("DEMO-A", "2", [billed, *movements])).decode()
    assert importer("POST", "/api/invoices/import", correction)[0] == 201
    status, _, latest = reader(
        "GET", f"/api/invoices/{ref['artifact_id']}", params={"as_of": "2026-12-02T10:00:00Z"}
    )
    assert status == 200 and latest["lines"][0]["gap"] == "0"
    grants.clear()
    assert reader("GET", "/api/invoices")[0] == 403


def test_controlled_receipts_survive_late_partial_and_replayed_exports(tmp_path):
    """UBL's published 100 kg invoice and 90 kg receipt, with synthetic later corrections."""
    from tests.tools.test_jagadamba_review import signed_reconciliation_requests

    store = WorkArtifactService(
        {ERP_RESOURCE: (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource: principal == P and resource == ERP_RESOURCE,
    )

    def session(importer=False):
        return signed_reconciliation_requests(
            store, P, None, None, None, tmp_path, importer=importer
        )

    invoice = ("invoice", "A", "", "100", "kg", "2026-12-02T15:00:00+05:45")
    received = ("receipt", "A", "658398-1", "90", "KG", "")
    late = ("receipt", "A", "GR-2", "10", "kg", "")
    control = ("receipt_control", "A", "", "90", "kg", "")
    target = {}

    def upload(cmd, revision, movements, controls, count=None):
        from fyralis.connectors.operations.local_formats import CSV, read_table, write_table

        rows = read_table(export("A00095678", revision, [invoice, *movements, *controls]), CSV)
        if controls:
            for row in rows:
                row["movement_count"] = (
                    str(len(movements) if count is None else count)
                    if row["record_type"] == "receipt_control"
                    else ""
                )
        content = write_table(rows, CSV)
        return session(True)(
            "POST",
            "/api/invoices/import",
            {
                **target,
                "command_id": cmd,
                "expected_total": "0.1",
                "media_type": "text/csv",
                "content_base64": b64encode(content).decode(),
            },
        )

    status, _, raw = upload("first", "r1", [received], [control])
    assert status == 201, raw
    first = json.loads(raw)
    target.update(expected_invoice=first["artifact_id"], expected_revision=1)
    path = f"/api/invoices/{first['artifact_id']}?as_of=2026-12-04T00:00:00Z"

    def detail():
        status, _, raw = session()("GET", path)
        assert status == 200, raw
        return json.loads(raw)

    before = detail()
    assert before["lines"][0]["gap"] == "0.01"
    assert before["lines"][0]["receipt_rows"] == {"658398-1": 3}
    assert before["receipt_covered_through"] == before["as_of"]
    assert before["as_of"].startswith("2026-12-02")
    finding = before["findings"][0]["finding_id"]
    for movements, controls in (([], [control]), ([received], [])):
        status, _, raw = upload("correct", "r2", movements, controls)
        assert status == 422 and b"receiving control" in raw.lower(), raw
        assert detail() == before
    assert upload("wrong-count", "r2", [received], [control], count=3)[0] == 422
    assert detail() == before
    full_control = ("receipt_control", "A", "", "100", "kg", "")
    status, _, raw = upload("correct", "r2", [received, late], [full_control])
    assert status == 201, raw
    assert upload("correct", "r2", [received, late], [full_control])[2] == raw
    target["expected_revision"] = 2
    assert upload("stale-copy", "r1", [received], [control])[0] == 422
    latest = detail()
    assert latest["lines"][0]["gap"] == "0"
    assert latest["findings"][0]["status"] == "resolved"
    assert latest["findings"][0]["finding_id"] == finding
    assert json.loads(session()("GET", path + "&revision=1")[2]) == before
