import asyncio
import json
from types import SimpleNamespace

from pydantic import SecretStr

from fyralis.answering.product_requests import PostgresProductRequests
from fyralis.app import InvoiceAnswerReader, WorkArtifactService
from fyralis.connectors import jagadamba_invoice
from fyralis.foundation import AccessLabel
from fyralis.product import ProductAskHttpApp, ProductBrowserSessionApp
from fyralis.semantic_loop import SemanticExecutionConfig
from scripts.serve_company_preview import preview_host
from tests.tools.test_dispatch import P
from tests.tools.test_jagadamba_invoice import export


def test_signed_invoice_ask_keeps_original_rows_and_refreshes_only_for_a_fresh_query(
    connection_factory,
    tmp_path,
):
    resource = jagadamba_invoice.ERP_RESOURCE
    grants = {P}
    artifacts = WorkArtifactService(
        {resource: (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda p, key: p in grants and key == resource,
    )
    rows = [
        ("invoice", "L1", "", "17", "t", "2026-12-02T14:00:00+05:45"),
        ("receipt", "L1", "GR-1", "8", "t", ""),
        ("receipt", "L1", "GR-2", "7500", "kg", ""),
    ]
    prior = jagadamba_invoice.import_invoice_export(
        artifacts, P, resource, "erp-first", export("INV-DEMO", "r1", rows), "text/csv", "17"
    )
    requests = PostgresProductRequests(connection_factory)
    # No answering methods or model are installed on this object. This path is an ERP read.
    answering = SimpleNamespace(
        product_requests=requests,
        product_config=SemanticExecutionConfig(provider_id="none", model_version="none"),
    )
    origin = "http://127.0.0.1:5219"
    secret = "synthetic-invoice-ask-session"
    ask = ProductAskHttpApp(
        answering,
        authenticate=lambda headers: (
            P if headers.get("authorization") == f"Bearer {secret}" else None
        ),
        invoice_reader=InvoiceAnswerReader(artifacts),
    )
    sessions = ProductBrowserSessionApp(
        ask,
        bearer_secret=SecretStr(secret),
        origin=origin,
        secure_cookie=False,
        require_session_context=True,
    )
    app = preview_host(sessions, tmp_path)
    headers = [(b"origin", origin.encode())]

    def request(method, path, payload=None):
        events = []

        async def receive():
            return {"type": "http.request", "body": json.dumps(payload).encode()}

        async def send(message):
            events.append(message)

        asyncio.run(
            app(
                {
                    "type": "http",
                    "method": method,
                    "path": path,
                    "headers": headers,
                    "query_string": b"",
                },
                receive,
                send,
            )
        )
        return events[0]["status"], dict(events[0]["headers"]), json.loads(events[1]["body"])

    headers.append((b"authorization", f"Bearer {secret}".encode()))
    status, issued, session = request("POST", "/api/session")
    assert status == 201
    headers.pop()
    headers.extend(
        (
            (b"cookie", issued[b"set-cookie"].split(b";", 1)[0]),
            (b"x-fyralis-csrf", session["csrf_token"].encode()),
            (b"x-fyralis-session-context", session["session_context"].encode()),
        )
    )
    question = "Which receipts make up the posted quantity?"
    payload = {
        "request_id": "invoice-ask-first",
        "thread_id": "invoice-ask-original",
        "question": question,
        "message_text": question,
        "invoice_context": {"invoice": prior.artifact_id, "as_of": "2026-12-02T10:00:00Z"},
    }
    instruction = "Create a workflow that sends reminders"
    denied, _, feedback = request(
        "POST",
        "/api/ask",
        {
            **payload,
            "question": instruction,
            "message_text": instruction,
        },
    )
    assert denied == 422 and feedback["error"] == "invoice_question_not_supported"
    status, _, original = request("POST", "/api/ask", payload)
    assert status == 200, original
    assert original["semantic_calls"] == 0 and original["status"] == "completed"
    assert "17 t billed" in original["answer"] and "15.5 t net received" in original["answer"]
    assert "1.5 t billed above receipts" in original["answer"]
    assert "no independent receiving cutoff" in original["coverage_statement"]
    assert original["invoice_answer"]["context"]["revision"] == 1
    assert original["invoice_answer"]["rows"] == [
        {"line_id": "L1", "row": 2, "receipt_id": None},
        {"line_id": "L1", "row": 3, "receipt_id": "GR-1"},
        {"line_id": "L1", "row": 4, "receipt_id": "GR-2"},
    ]

    latest = jagadamba_invoice.import_invoice_export(
        artifacts,
        P,
        resource,
        "erp-second",
        export("INV-DEMO", "r2", [*rows, ("receipt", "L1", "GR-3", "1.5", "t", "")]),
        "text/csv",
        "17",
        expected_revision=1,
        expected_invoice=prior.artifact_id,
    )
    assert latest.logical_revision == 2
    status, _, replay = request("GET", f"/api/ask/{original['conversation_id']}")
    assert status == 200 and replay == original
    assert request("POST", "/api/ask", payload)[2] == original
    status, _, followup = request(
        "POST",
        "/api/ask",
        {
            **payload,
            "request_id": "invoice-ask-followup",
            "parent_request_id": original["conversation_id"],
        },
    )
    assert status == 200, followup
    assert followup["invoice_answer"] == original["invoice_answer"]
    status, _, fresh = request(
        "POST",
        "/api/ask",
        {**payload, "request_id": "invoice-ask-new", "thread_id": "invoice-ask-fresh"},
    )
    assert status == 200, fresh
    assert "17 t net received, no difference" in fresh["answer"] and "GR-3" in fresh["answer"]
    assert fresh["invoice_answer"]["context"]["revision"] == 2
    assert fresh["invoice_answer"]["source"] != original["invoice_answer"]["source"]
    grants.clear()
    assert request("GET", f"/api/ask/{original['conversation_id']}")[0] == 403
    grants.add(P)
    assert request("GET", f"/api/ask/{original['conversation_id']}")[2] == original
