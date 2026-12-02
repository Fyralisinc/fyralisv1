import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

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
from fyralis.tools import ArtifactRef, PostgresActionExecutor, ToolContext, ToolDispatcher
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


def test_finance_work_waits_then_reopens_independently_verified_report(
    connection_factory, tmp_path
):
    label = AccessLabel(tenant_id=P.tenant_id)
    scope = frozenset({ERP_RESOURCE, REPORTS_RESOURCE})
    workspaces = {resource: tmp_path / resource for resource in scope}
    for path in workspaces.values():
        path.mkdir()
    store = WorkArtifactService(
        {resource: (path, label) for resource, path in workspaces.items()},
        authorize=lambda p, resource: p == P and resource in scope,
    )
    raw = export(
        "G1-A",
        "1",
        [
            ("invoice", "line-1", "", "17", "t", "2026-12-02T14:00:00+05:45"),
            ("receipt", "line-1", "shipment-1", "15.5", "t", ""),
        ],
    )
    invoice = import_invoice_export(store, P, ERP_RESOURCE, "import-g1", raw, "text/csv", "17")
    query = ReconciliationQuery(
        invoice=invoice.artifact_id,
        invoice_revision=invoice.logical_revision,
        as_of=datetime(2026, 12, 2, 10, tzinfo=UTC),
    )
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

    class NoProvider:
        def next(self, context):
            raise AssertionError("Fixed reconciliation must be provider-free")

    _, state, _ = setup()
    bindings = (
        *invoice_bindings("jira", store),
        *reviewed_media_bindings("jira", store, Review()),
    )
    grants = {
        binding.ref: state["grant"].model_copy(
            update={
                "grant_id": "grant-" + binding.ref.tool_id,
                "tool": binding.ref,
                "effect": binding.effect,
                "resource_ids": scope,
            }
        )
        for binding in bindings
    }
    dispatcher = ToolDispatcher(
        connections=lambda _: state["connection"],
        grants=lambda p, ref: grants.get(ref) if p == P else None,
        effects=PostgresActionExecutor(connection_factory),
        clock=FrozenClock(NOW),
    )
    for binding in bindings:
        dispatcher.register(binding)

    def install():
        work = WorkService(
            PostgresWorkStore(connection_factory),
            WorkRunner(dispatcher, NoProvider(), clock=FrozenClock(NOW)),
            authorize=lambda p, request: False,
        )
        return work, InvoiceReconciliation(
            work,
            store,
            can_request=lambda p: p == P,
            deadline=NOW + timedelta(minutes=20),
            max_decisions=12,
            max_tool_calls=8,
        )

    def drive(work, work_id, status):
        for _ in range(25):
            frame = work.tick(P, work_id)
            if frame.status == status:
                return frame
            assert frame.status in {"queued", "running"}, (
                frame.status,
                frame.messages,
                frame.results,
            )
        pytest.fail(f"Work never reached {status}")

    work, controller = install()
    frame = controller.start(P, query)
    work_id = frame.request.command_id
    assert controller.start(P, query).request.command_id == work_id
    waiting = drive(work, work_id, "waiting")
    assert waiting.wait and "Finance" in waiting.wait.question
    assert all(result.tool != REPORT_INVOICE for result in waiting.results)
    work, controller = install()
    assert work.read(P, work_id).wait == waiting.wait

    for key, kind, reading in (
        ("doc-a", "pdf", "17.0 t"),
        ("audio-a", "audio", "Partial delivery"),
    ):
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
    work.control(
        P,
        work_id,
        command_id="finance-confirm",
        expected_version=waiting.version,
        kind="reply",
        message="Both originals are now reviewed",
        wait_key=waiting.wait.key,
    )
    completed = drive(work, work_id, "completed")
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
