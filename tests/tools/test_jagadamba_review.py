import asyncio
import hashlib
import json
from base64 import b64encode
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr

from fyralis.app import InvoiceAnswerReader
from fyralis.app.jagadamba_reconciliation import InvoiceReconciliation, ReconciliationQuery
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.jagadamba_invoice import (
    ERP_RESOURCE,
    REPORT_INVOICE,
    REPORTS_RESOURCE,
    InvoiceQuery,
    import_invoice_export,
    invoice_bindings,
)
from fyralis.connectors.operations.jagadamba_review import reviewed_media_bindings
from fyralis.execution import PostgresWorkStore, WorkRunner, WorkService
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.product.artifacts import ProductArtifactHttpApp
from fyralis.product.ask import ProductAskHttpApp
from fyralis.product.invoices import ProductInvoiceHttpApp
from fyralis.product.session import ProductBrowserSessionApp
from fyralis.product.work import ProductWorkHttpApp
from fyralis.tools import (
    ArtifactRef,
    PostgresActionExecutor,
    ToolConnection,
    ToolContext,
    ToolDispatcher,
    ToolGrant,
)
from scripts.serve_company_preview import preview_host
from tests.tools.test_dispatch import NOW, P, setup
from tests.tools.test_jagadamba_invoice import export


def test_reconciliation_read_waits_for_correction_and_checks_exact_originals(tmp_path):
    label = AccessLabel(tenant_id=P.tenant_id)
    store = WorkArtifactService({ERP_RESOURCE: (tmp_path, label)}, authorize=lambda p, r: p == P)
    original = export(
        "INV-A",
        "1",
        [
            ("invoice", "line-1", "", "17", "t", "2026-12-02T14:00:00+05:45"),
            ("receipt", "line-1", "shipment-1", "15.5", "t", ""),
        ],
    )
    invoice = import_invoice_export(store, P, ERP_RESOURCE, "import-a", original, "text/csv", "17")
    query = InvoiceQuery(
        invoice=invoice.artifact_id,
        invoice_revision=invoice.logical_revision,
        as_of=datetime(2026, 12, 2, 10, tzinfo=UTC),
    )
    originals = {"pdf-intake": b"invoice fixture", "voice-intake": b"voice fixture"}
    reviewed = []
    readable = True

    class Review:
        def reviewed_for_invoice(self, _principal, key):
            assert key == invoice.artifact_id.removeprefix("invoice-")
            if not readable:
                raise PermissionError("Media access withdrawn")
            return reviewed

        def read_original(self, _principal, event):
            return originals[event]

    (tool,) = reviewed_media_bindings("local", store, Review())
    _, state, _ = setup()
    context = ToolContext(P, "check-reviewed-media", state["connection"])
    pending = tool.invoke(context, query)
    assert not pending.ready
    assert set(pending.missing) == {"invoice original", "voice note"}

    for key, kind, value in (
        ("pdf-intake", "pdf", "17.0 t"),
        ("voice-intake", "audio", "Partial delivery confirmed"),
    ):
        reviewed.append(
            {
                "event_id": key,
                "revision": 2,
                "invoice_key": invoice.artifact_id.removeprefix("invoice-"),
                "media_kind": kind,
                "sender_jid": "example",
                "evidence_id": "evidence-" + key,
                "source_locator": "media:" + key,
                "object_digest": hashlib.sha256(originals[key]).hexdigest(),
                "value": value,
            }
        )
    result = tool.invoke(context, query)
    assert result.ready and result.invoice_revision == invoice
    assert {item.confirmed_reading for item in result.sources} == {
        "17.0 t",
        "Partial delivery confirmed",
    }
    assert tool.authorize_output(context, query, result)
    readable = False
    assert not tool.authorize_output(context, query, result)
    readable = True
    assert tool.authorize_output(context, query, result)
    originals["pdf-intake"] = b"changed original"
    with pytest.raises(PermissionError, match="digest"):
        tool.invoke(context, query)


def make_reconciliation_fixture(tmp_path, principal, *, signed_import=False, readers=()):
    label = AccessLabel(tenant_id=principal.tenant_id)
    scope = frozenset({ERP_RESOURCE, REPORTS_RESOURCE})
    workspaces = {resource: tmp_path / resource for resource in scope}
    for path in workspaces.values():
        path.mkdir()
    store = WorkArtifactService(
        {resource: (path, label) for resource, path in workspaces.items()},
        authorize=lambda p, resource: p in (principal, *readers) and resource in scope,
    )
    raw = export(
        "G1-A",
        "1",
        [
            ("invoice", "line-1", "", "17", "t", "2026-12-02T14:00:00+05:45"),
            ("receipt", "line-1", "shipment-1", "15.5", "t", ""),
        ],
    )
    if signed_import:
        request = signed_reconciliation_requests(
            store, principal, None, None, None, tmp_path, importer=True
        )
        status, _, body = request(
            "POST",
            "/api/invoices/import",
            {
                "command_id": "import-g1",
                "content_base64": b64encode(raw).decode(),
                "media_type": "text/csv",
                "expected_total": "17",
            },
        )
        assert status == 201, body
        invoice = ArtifactRef.model_validate_json(body)
    else:
        invoice = import_invoice_export(
            store, principal, ERP_RESOURCE, "import-g1", raw, "text/csv", "17"
        )
    query = ReconciliationQuery(
        invoice=invoice.artifact_id,
        invoice_revision=invoice.logical_revision,
        as_of=datetime(2026, 12, 2, 10, tzinfo=UTC),
    )
    return store, query


def install_reconciliation_fixture(connect, store, principal, review, *, document_only=False):
    scope = frozenset({ERP_RESOURCE, REPORTS_RESOURCE})

    class NoProvider:
        def next(self, context):
            raise AssertionError("Fixed reconciliation must be provider-free")

    connection = ToolConnection(
        connection_id="invoice-work-fixture",
        tenant_id=principal.tenant_id,
        provider="native-local",
        actor_id="jagadamba-fixture",
        generation=1,
    )
    bindings = (
        *invoice_bindings(connection.connection_id, store),
        *reviewed_media_bindings(connection.connection_id, store, review),
    )
    grants = {
        binding.ref: ToolGrant(
            grant_id="grant-" + binding.ref.tool_id,
            issuer_id="fixture-finance",
            tenant_id=principal.tenant_id,
            principal_id=principal.principal_id,
            tool=binding.ref,
            effect=binding.effect,
            resource_ids=scope,
            connection_id=connection.connection_id,
            connection_generation=1,
            valid_until=NOW + timedelta(hours=1),
        )
        for binding in bindings
    }
    dispatcher = ToolDispatcher(
        connections=lambda _: connection,
        grants=lambda p, ref: grants.get(ref) if p == principal else None,
        effects=PostgresActionExecutor(connect),
        clock=FrozenClock(NOW),
    )
    for binding in bindings:
        dispatcher.register(binding)

    work = WorkService(
        PostgresWorkStore(connect),
        WorkRunner(dispatcher, NoProvider(), clock=FrozenClock(NOW)),
        authorize=lambda p, request: False,
    )
    return work, InvoiceReconciliation(
        work,
        store,
        can_request=lambda p: p == principal,
        deadline=NOW + timedelta(minutes=20),
        document_only=document_only,
        max_decisions=12,
        max_tool_calls=8,
    )


def drive_reconciliation(work, principal, work_id, status):
    for _ in range(25):
        frame = work.tick(principal, work_id)
        if frame.status == status:
            return frame
        assert frame.status in {"queued", "running"}, (
            frame.status,
            frame.messages,
            frame.results,
        )
    pytest.fail(f"Work never reached {status}")


def signed_reconciliation_requests(
    store,
    principal,
    work,
    controller,
    review,
    static_path,
    *,
    importer=False,
    answering=None,
):
    origin = "http://127.0.0.1:5219"
    bearer = "synthetic-jagadamba-invoice-fixture-session"

    def authenticate(headers):
        return principal if headers.get("authorization") == "Bearer " + bearer else None

    invoices = ProductInvoiceHttpApp(
        store, authenticate, "import" if importer else "read", reconciliation=controller
    )
    assignments = ProductWorkHttpApp(work, authenticate=authenticate)
    artifacts = ProductArtifactHttpApp(store, authenticate=authenticate)
    ask = (
        ProductAskHttpApp(
            answering, authenticate=authenticate, invoice_reader=InvoiceAnswerReader(store)
        )
        if answering is not None
        else None
    )

    async def route(scope, receive, send):
        if review is not None and scope["path"].startswith("/jagadamba/whatsapp/intake"):
            headers = {key.decode(): value.decode() for key, value in scope["headers"]}
            actor = authenticate(headers)
            assert actor is not None
            assert await review.handle(scope, receive, send, actor)
        elif scope["path"].startswith("/invoices"):
            await invoices(scope, receive, send)
        elif scope["path"].startswith("/artifacts/"):
            await artifacts(scope, receive, send)
        elif ask is not None and scope["path"].startswith("/ask"):
            await ask(scope, receive, send)
        else:
            await assignments(scope, receive, send)

    app = preview_host(
        ProductBrowserSessionApp(
            route,
            bearer_secret=SecretStr(bearer),
            origin=origin,
            secure_cookie=False,
            require_session_context=True,
        ),
        static_path,
        work_writes=True,
        invoice_writes=True,
    )
    headers = [(b"origin", origin.encode())]

    def request(method, path, data=None):
        events = []
        path, _, query = path.partition("?")

        async def receive():
            return {"type": "http.request", "body": json.dumps(data).encode()}

        async def send(message):
            events.append(message)

        asyncio.run(
            app(
                {
                    "type": "http",
                    "method": method,
                    "path": path,
                    "headers": headers,
                    "query_string": query.encode(),
                },
                receive,
                send,
            )
        )
        response = events[0]
        response_headers = dict(response["headers"])
        response_body = b"".join(message.get("body", b"") for message in events[1:])
        return response["status"], response_headers, response_body

    headers.append((b"authorization", ("Bearer " + bearer).encode()))
    status, response_headers, response_body = request("POST", "/api/session")
    assert status == 201
    session = json.loads(response_body)
    headers.pop()
    headers.extend(
        (
            (b"cookie", response_headers[b"set-cookie"].split(b";", 1)[0]),
            (b"x-fyralis-csrf", session["csrf_token"].encode()),
            (b"x-fyralis-session-context", session["session_context"].encode()),
        )
    )
    return request


@pytest.mark.parametrize("one_photo", [False, True], ids=["invoice-and-voice", "one-photo"])
def test_finance_work_waits_then_reopens_independently_verified_report(
    connection_factory, tmp_path, one_photo
):
    store, query = make_reconciliation_fixture(tmp_path, P, signed_import=True)
    reviewed: list[dict[str, str | int]] = []
    allowed = True

    class Review:
        def reviewed_for_invoice(self, p, key):
            if not allowed:
                raise PermissionError("Current reviewer grant withdrawn")
            assert p == P and key == query.invoice.removeprefix("invoice-")
            return reviewed

        def read_original(self, p, event_id):
            assert p == P
            return event_id.encode()

    def install():
        return install_reconciliation_fixture(
            connection_factory, store, P, Review(), document_only=one_photo
        )

    work, controller = install()
    request = signed_reconciliation_requests(store, P, work, controller, None, tmp_path)
    start_path = f"/api/invoices/{query.invoice}/reconcile"
    payload = query.model_dump(mode="json")
    status, _, body = request("POST", start_path, payload)
    assert status == 202, body
    work_id = json.loads(body)["work"]["request"]["command_id"]
    status, _, body = request("POST", start_path, payload)
    assert status == 202 and json.loads(body)["work"]["request"]["command_id"] == work_id
    waiting = drive_reconciliation(work, P, work_id, "waiting")
    assert waiting.wait and "Finance" in waiting.wait.question
    assert all(result.tool != REPORT_INVOICE for result in waiting.results)
    work, controller = install()
    request = signed_reconciliation_requests(store, P, work, controller, None, tmp_path)
    status, _, body = request("GET", f"/api/work/{work_id}")
    assert status == 200 and json.loads(body)["work"]["wait"]["key"] == waiting.wait.key

    documents = [("doc-a", "image", "Delivery note for 15.5 t")]
    if not one_photo:
        documents.append(("audio-a", "audio", "Partial delivery"))
    for key, kind, reading in documents:
        reviewed.append(
            {
                "event_id": key,
                "revision": 2,
                "media_kind": kind,
                "value": reading,
                "sender_jid": "review-fixture",
                "evidence_id": "evidence-" + key,
                "source_locator": "original:" + key,
                "object_digest": hashlib.sha256(key.encode()).hexdigest(),
            }
        )
    status, _, body = request(
        "POST",
        f"/api/work/{work_id}/control",
        {
            "command_id": "finance-confirm",
            "expected_version": waiting.version,
            "kind": "reply",
            "message": "The requested evidence is reviewed",
            "wait_key": waiting.wait.key,
        },
    )
    assert status == 200, body
    for _ in range(20):
        after_write = work.tick(P, work_id)
        if any(result.tool == REPORT_INVOICE for result in after_write.results):
            break
    else:
        pytest.fail("Reconciliation never saved its report")
    assert after_write.status == "running" and not after_write.completion_commands
    work, _ = install()
    completed = drive_reconciliation(work, P, work_id, "completed")
    assert len(completed.completion_commands) == 2
    writes = [result for result in completed.results if result.tool == REPORT_INVOICE]
    assert len(writes) == 1 and writes[0].status == "completed"
    report = ArtifactRef.model_validate(json.loads(writes[0].data_json)["artifacts"][0])
    assert json.loads(store.read(P, report)) == [
        {
            "gap": "1.5",
            "line_id": "line-1",
            "receipt_ids": ["shipment-1"],
            "unit": "t",
        }
    ]
    work, _ = install()
    assert work.read(P, work_id).status == "completed"
    allowed = False
    with pytest.raises(PermissionError):
        work.read(P, work_id)
    allowed = True
    assert work.read(P, work_id).status == "completed"
