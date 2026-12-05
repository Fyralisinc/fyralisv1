import json
from datetime import UTC, datetime

import pytest

from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.jagadamba_invoice import (
    ERP_RESOURCE,
    REPORT_INVOICE,
    REPORTS_RESOURCE,
    VERIFY_INVOICE,
    InvoiceReport,
    InvoiceVerification,
    import_invoice_export,
    invoice_bindings,
    invoice_findings,
    list_invoices,
    load_invoice,
)
from fyralis.connectors.operations.local_formats import CSV, XLSX, read_table, write_table
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import ArtifactOutput, ToolDispatcher, ToolInvocation
from tests.tools.test_dispatch import NOW, EphemeralEffects, P, setup

AS_OF = datetime(2026, 12, 2, 10, tzinfo=UTC)


def export(invoice, revision, rows):
    identities = {
        "supplier_id": "SUP-1",
        "invoice_id": invoice,
        "plant_id": "PLANT-1",
        "export_revision": revision,
    }
    return write_table(
        [
            {
                **identities,
                "record_type": kind,
                "line_id": line,
                "po_line_id": "PO-" + line,
                "receipt_id": receipt,
                "quantity": quantity,
                "unit": unit,
                "posted_at": "2026-12-02T15:30:00+05:45",
                "grace_deadline": deadline,
            }
            for kind, line, receipt, quantity, unit, deadline in rows
        ],
        CSV,
    )


def test_distinct_invoice_import_report_and_native_readback(tmp_path):
    label = AccessLabel(tenant_id=P.tenant_id)
    grants = {ERP_RESOURCE, REPORTS_RESOURCE}
    dirs = {workspace: tmp_path / workspace for workspace in grants}
    for path in dirs.values():
        path.mkdir()
    store = WorkArtifactService(
        {workspace: (path, label) for workspace, path in dirs.items()},
        authorize=lambda principal, workspace: principal == P and workspace in grants,
    )
    a = export(
        "A",
        "1",
        [
            ("invoice", "overdue", "", "17", "t", "2026-12-02T15:00:00+05:45"),
            ("receipt", "overdue", "A-R1", "10000", "kg", ""),
            ("receipt", "overdue", "A-R2", "6", "t", ""),
            ("return", "overdue", "A-RET1", "500", "kg", ""),
            ("invoice", "pending", "", "1", "t", "2026-12-02T16:00:00+05:45"),
        ],
    )
    b = export(
        "B",
        "2",
        [
            ("invoice", "overdue", "", "3", "t", "2026-12-02T15:00:00+05:45"),
            ("receipt", "overdue", "B-R1", "1", "t", ""),
            ("invoice", "boundary", "", "1", "t", "2026-12-02T15:45:00+05:45"),
        ],
    )
    a_ref = import_invoice_export(store, P, ERP_RESOURCE, "a", a, CSV, "18")
    assert import_invoice_export(store, P, ERP_RESOURCE, "a", a, CSV, "18") == a_ref
    assert import_invoice_export(store, P, ERP_RESOURCE, "a-resend", a, CSV, "18") == a_ref
    b_xlsx = write_table(read_table(b, CSV), XLSX)
    with pytest.raises(ValueError, match="control total"):
        import_invoice_export(store, P, ERP_RESOURCE, "bad-b", b_xlsx, XLSX, "3", sheet="Results")
    b_ref = import_invoice_export(store, P, ERP_RESOURCE, "b", b_xlsx, XLSX, "4", sheet="Results")
    assert store.is_current(P, a_ref)
    assert load_invoice(store, P, a_ref).source.sheet is None
    assert load_invoice(store, P, b_ref).source.sheet == "Results"
    assert {row.invoice_id for row in list_invoices(store, P, ERP_RESOURCE).invoices} == {"A", "B"}
    _, state, _ = setup()
    connection = state["connection"].model_copy(update={"connection_id": "local"})
    bindings = {binding.ref: binding for binding in invoice_bindings("local", store)}
    dispatcher = ToolDispatcher(
        connections=lambda _: connection,
        grants=lambda p, ref: state["grant"].model_copy(
            update={
                "tool": ref,
                "connection_id": connection.connection_id,
                "effect": bindings[ref].effect,
                "resource_ids": frozenset(grants),
            }
        ),
        effects=EphemeralEffects(),
        clock=FrozenClock(NOW),
    )
    for binding in bindings.values():
        dispatcher.register(binding)

    def invoke(command, tool, args):
        return dispatcher.invoke(
            P, ToolInvocation(command_id=command, tool=tool, arguments_json=args.model_dump_json())
        )

    def write(command, args):
        result = invoke(command, REPORT_INVOICE, args)
        assert result.status == "completed", result.feedback
        return ArtifactOutput.model_validate_json(result.data_json).artifacts[0]

    def verify(command, args, ref):
        result = invoke(command, VERIFY_INVOICE, InvoiceVerification(request=args, report=ref))
        assert result.status == "completed", result.feedback
        return json.loads(result.data_json)["valid"]

    a_args = InvoiceReport(
        invoice=a_ref.artifact_id,
        invoice_revision=a_ref.logical_revision,
        as_of=AS_OF,
        grace_rule="after",
        output_id="late-a",
    )
    a_report = write("report-a", a_args)
    assert json.loads(store.read(P, a_report)) == [
        {"line_id": "overdue", "gap": "1.5", "unit": "t", "receipt_ids": ["A-R1", "A-R2", "A-RET1"]}
    ]
    assert verify("verify-a", a_args, a_report)
    b_args = a_args.model_copy(
        update={
            "invoice": b_ref.artifact_id,
            "grace_rule": "at_or_after",
            "output_id": "inclusive-b",
        }
    )
    inclusive = write("report-b1", b_args)
    assert [r["line_id"] for r in json.loads(store.read(P, inclusive))] == ["boundary", "overdue"]
    after = b_args.model_copy(update={"grace_rule": "after"})
    assert not verify("verify-b1", after, inclusive)
    corrected = after.model_copy(update={"output_id": "exclusive-b"})
    corrected_report = write("report-b2", corrected)
    assert verify("verify-b2", corrected, corrected_report)
    (finding,) = invoice_findings(store, P, a_ref, AS_OF)
    assert (finding.status, finding.gap) == ("open", "1.5")
    closed = a.replace(b"PLANT-1,1,", b"PLANT-1,3,").replace(b"A-R2,6,t", b"A-R2,7.5,t")
    closed_ref = import_invoice_export(
        store, P, ERP_RESOURCE, "a-late", closed, CSV, "18", expected_revision=1
    )
    (resolved,) = invoice_findings(store, P, closed_ref, AS_OF)
    assert (resolved.status, resolved.gap) == ("resolved", "0")
    assert resolved.finding_id == finding.finding_id and resolved.last_open_revision == a_ref
    assert store.read(P, a_report)
    repeated = a.replace(b"PLANT-1,1,", b"PLANT-1,4,")
    repeated_ref = import_invoice_export(
        store, P, ERP_RESOURCE, "a-reversal", repeated, CSV, "18", expected_revision=2
    )
    (reopened,) = invoice_findings(store, P, repeated_ref, AS_OF)
    assert (reopened.status, reopened.gap, reopened.finding_id) == (
        "open",
        "1.5",
        finding.finding_id,
    )
    controlled_rows = read_table(
        export(
            "C",
            "one",
            [
                ("invoice", "line-c", "", "10", "t", "2026-12-02T14:00:00+05:45"),
                ("receipt_control", "line-c", "", "0", "t", ""),
            ],
        ),
        CSV,
    )
    for entry in controlled_rows:
        entry["movement_count"] = "0" if entry["record_type"] == "receipt_control" else ""
    c_ref = import_invoice_export(
        store, P, ERP_RESOURCE, "c", write_table(controlled_rows, CSV), CSV, "10"
    )
    c_request = a_args.model_copy(update={"invoice": c_ref.artifact_id, "output_id": "covered-c"})
    denied = invoke("too-late-c", REPORT_INVOICE, c_request)
    assert denied.status != "completed" and "covered posting cutoff" in str(denied.feedback)
    assert store.head(P, REPORTS_RESOURCE, "covered-c") is None
    through = datetime.fromisoformat(controlled_rows[0]["posted_at"])
    c_request = c_request.model_copy(update={"as_of": through})
    assert verify("verify-c", c_request, write("report-c", c_request))
    grants.remove(ERP_RESOURCE)
    with pytest.raises(PermissionError):
        store.read(P, a_report)


def test_correction_rejects_a_different_invoice_before_staging(tmp_path):
    label = AccessLabel(tenant_id=P.tenant_id)
    store = WorkArtifactService({ERP_RESOURCE: (tmp_path, label)}, authorize=lambda p, r: p == P)
    row = ("invoice", "overdue", "", "17", "t", "2026-12-02T15:00:00+05:45")
    a = import_invoice_export(store, P, ERP_RESOURCE, "a", export("A", "1", [row]), CSV, "17")
    b = import_invoice_export(store, P, ERP_RESOURCE, "b", export("B", "1", [row]), CSV, "17")
    before = store.index(P, ERP_RESOURCE).artifacts
    with pytest.raises(ValueError, match="does not match the selected invoice"):
        import_invoice_export(
            store,
            P,
            ERP_RESOURCE,
            "correct",
            export("B", "2", [row]),
            CSV,
            "17",
            expected_invoice=a.artifact_id,
            expected_revision=a.logical_revision,
        )
    assert store.index(P, ERP_RESOURCE).artifacts == before
    assert store.head(P, ERP_RESOURCE, a.artifact_id) == a
    assert store.head(P, ERP_RESOURCE, b.artifact_id) == b
    accepted = import_invoice_export(
        store,
        P,
        ERP_RESOURCE,
        "correct",
        export("A", "2", [row]),
        CSV,
        "17",
        expected_invoice=a.artifact_id,
        expected_revision=a.logical_revision,
    )
    assert accepted.artifact_id == a.artifact_id
    assert accepted.logical_revision == a.logical_revision + 1
    assert store.head(P, ERP_RESOURCE, b.artifact_id) == b


def test_interrupted_erp_head_publish_recovers_the_same_staged_revision(tmp_path, monkeypatch):
    label = AccessLabel(tenant_id=P.tenant_id)
    store = WorkArtifactService({ERP_RESOURCE: (tmp_path, label)}, authorize=lambda p, r: p == P)
    raw = export("A", "1", [("invoice", "overdue", "", "17", "t", "2026-12-02T15:00:00+05:45")])
    old = import_invoice_export(store, P, ERP_RESOURCE, "a", raw, CSV, "17")
    next_raw = raw.replace(b"PLANT-1,1,", b"PLANT-1,2,")
    write = store._write

    def interrupt_publish(path, body, *, immutable=False):
        if path.parent.name == "heads" and json.loads(body)["artifact_id"] == old.artifact_id:
            raise OSError("Simulated interruption before the accepted head publish")
        write(path, body, immutable=immutable)

    with monkeypatch.context() as fault:
        fault.setattr(store, "_write", interrupt_publish)
        with pytest.raises(OSError, match="interruption"):
            import_invoice_export(
                store, P, ERP_RESOURCE, "a-revision-2", next_raw, CSV, "17", expected_revision=1
            )

    assert store.head(P, ERP_RESOURCE, old.artifact_id) == old
    assert store.receipt(P, ERP_RESOURCE, "a-revision-2") is None
    with pytest.raises(ValueError, match="control total"):
        import_invoice_export(
            store, P, ERP_RESOURCE, "a-revision-2", next_raw, CSV, "1", expected_revision=1
        )

    result = import_invoice_export(
        store, P, ERP_RESOURCE, "a-revision-2", next_raw, CSV, "17", expected_revision=1
    )
    assert result.logical_revision == 2
    assert store.head(P, ERP_RESOURCE, old.artifact_id) == result
    assert store.receipt(P, ERP_RESOURCE, "a-revision-2") == result
    assert (
        import_invoice_export(
            store, P, ERP_RESOURCE, "a-revision-2", next_raw, CSV, "17", expected_revision=1
        )
        == result
    )


def test_partial_cement_delivery_uses_accepted_mass_and_an_explicit_allocation(tmp_path):
    """CivilPilot's 400 dispatched, 398 received and 6 rejected; rehearsal weights are synthetic."""
    store = WorkArtifactService(
        {ERP_RESOURCE: (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda p, r: p == P,
    )
    rows = [
        ("invoice", "cement", "", "400", "bags", "2026-12-02T15:00:00+05:45"),
        ("receipt", "cement", "weigh-1", "398", "bags", ""),
        ("return", "cement", "reject-1", "6", "bags", ""),
        ("receipt_control", "cement", "", "392", "bags", ""),
    ]
    records = read_table(export("CEMENT", "r1", rows), CSV)
    for entry in records:
        entry["movement_count"] = "2" if entry["record_type"] == "receipt_control" else ""

    def accept():
        return import_invoice_export(
            store, P, ERP_RESOURCE, "delivery", write_table(records, CSV), CSV, "20"
        )

    with pytest.raises(ValueError, match="approved item-specific weight"):
        accept()
    # These are supplied mass measurements for the rehearsal, independent of the bag label.
    for record, mass in zip(records, ("20000", "19900", "300", "19600"), strict=True):
        record.update(unit="KGM", quantity=mass)
    records[1]["po_line_id"] = "unallocated"
    with pytest.raises(ValueError, match="explicit matching"):
        accept()
    assert not list_invoices(store, P, ERP_RESOURCE).invoices
    records[1]["po_line_id"] = records[0]["po_line_id"]
    ref = accept()
    (finding,) = invoice_findings(store, P, ref, AS_OF)
    assert (finding.gap, finding.status) == ("0.4", "open")
    assert accept() == ref
