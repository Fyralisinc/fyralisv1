import io
import json
from datetime import UTC, datetime

import pytest

from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.local_formats import (
    CSV,
    DOCX,
    JSON,
    PDF,
    XLSX,
    DocumentData,
    DocumentSection,
    ReconcileInput,
    ReconciliationVerification,
    TableRead,
    extract_document,
    local_format_bindings,
    read_table,
    render_document,
    write_table,
)
from fyralis.foundation import AccessLabel
from fyralis.tools import ToolContext, ToolRejected, canonical_json
from tests.tools.test_dispatch import P, setup


def store(tmp_path):
    return WorkArtifactService(
        {"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))}, authorize=lambda p, r: p == P
    )


def test_actual_csv_json_xlsx_roundtrip_formula_rejection_and_correction():
    rows = [{"id": "x", "quantity": "1.10", "note": "=never_execute()"}]
    for media in (CSV, JSON, XLSX):
        raw = write_table(rows, media)
        assert read_table(raw, media, "Results" if media == XLSX else None) == rows
    from openpyxl import Workbook

    book = Workbook()
    book.active.append(["id", "quantity"])
    book.active.append(["x", "=1+1"])
    stream = io.BytesIO()
    book.save(stream)
    with pytest.raises(ValueError, match="Formula"):
        read_table(stream.getvalue(), XLSX, "Sheet")
    assert read_table(write_table(rows, XLSX), XLSX, "Results")[0]["quantity"] == "1.10"
    with pytest.raises(ValueError, match="unique"):
        read_table(b"id,id\nx,x\n", CSV)


def test_real_docx_pdf_markdown_extract_literal_content_and_page_sources():
    data = DocumentData(
        title="Customer packet",
        sections=(
            DocumentSection(
                heading="Requirements",
                paragraphs=("Approved source <literal>; no commitments invented.",),
                table=(("Field", "Value"), ("Owner", "Unknown")),
            ),
        ),
    )
    for media in ("text/markdown", DOCX, PDF):
        raw = render_document(data, media)
        rows = extract_document(raw, media)
        assert "Customer packet" in "\n".join(r["text"] for r in rows)
        assert "Owner" in "\n".join(r["text"] for r in rows)
        assert ("page" in rows[0]) if media == PDF else True


def test_structured_table_and_document_previews_keep_json_and_exact_short_unicode(tmp_path):
    s = store(tmp_path)
    _, state, _ = setup()
    ctx = ToolContext(P, "preview", state["connection"])
    bindings = {b.ref.tool_id: b for b in local_format_bindings("local", s)}
    for index, character in enumerate(("x", "界", "🧭")):
        overhead = len(canonical_json([{"note": ""}]))
        row = {"note": character * (8000 - overhead)}
        ref = s.put(P, f"table-{index}", "local", f"table-{index}", write_table([row], JSON), JSON)
        summary = bindings["table.inspect"].invoke(ctx, TableRead(source=ref))
        assert summary.preview_json == canonical_json([row])
        assert len(summary.preview_json) == 8000 and summary.preview_complete
        assert summary.processing_complete
        oversized = [{"note": "first row"}, {"note": character * 8000}]
        ref = s.put(
            P, f"large-{index}", "local", f"large-{index}", write_table(oversized, JSON), JSON
        )
        summary = bindings["table.inspect"].invoke(ctx, TableRead(source=ref))
        assert json.loads(summary.preview_json) == oversized[:1]
        assert len(summary.preview_json) <= 8000 and not summary.preview_complete
        assert summary.processing_complete and summary.row_count == 2
        assert read_table(s.read(P, ref), JSON) == oversized
        overhead = len(canonical_json([{"page": 1, "text": ""}]))
        text = character * (8000 - overhead)
        ref = s.put(P, f"text-{index}", "local", f"text-{index}", text.encode(), "text/plain")
        result = bindings["document.extract"].invoke(ctx, TableRead(source=ref))
        assert result.pages_json == canonical_json([{"page": 1, "text": text}])
        assert len(result.pages_json) == 8000 and result.preview_complete
        long = s.put(
            P,
            f"long-text-{index}",
            "local",
            f"long-text-{index}",
            (text + character).encode(),
            "text/plain",
        )
        result = bindings["document.extract"].invoke(ctx, TableRead(source=long))
        assert json.loads(result.pages_json) == []
        assert len(result.pages_json) <= 8000 and not result.preview_complete
        assert result.processing_complete and s.read(P, long) == (text + character).encode()
    short = [{"note": 'quote " and newline\n and slash \\ 界'}]
    ref = s.put(P, "escaped", "local", "escaped", write_table(short, JSON), JSON)
    result = bindings["table.inspect"].invoke(ctx, TableRead(source=ref))
    assert json.loads(result.preview_json) == short and result.preview_complete
    with pytest.raises(ValueError, match="bounded scalar"):
        write_table([{"note": "x" * 10001}], JSON)


def test_supplier_real_files_reconcile_then_new_receipt_repairs_only_changed_report(tmp_path):
    s = store(tmp_path)
    orders = s.put(
        P,
        "orders",
        "local",
        "orders",
        b"order_id,line_id,ordered_quantity,unit,due_at\nPO100,1,100,kg,2026-10-30T17:00:00-07:00\nPO200,1,50,kg,2026-10-27T17:00:00-07:00\nPO400,1,20,kg,\n",
        CSV,
    )
    receipts = s.put(
        P,
        "receipts",
        "local",
        "receipts",
        b"receipt_id,order_id,line_id,received_quantity,unit\nr1,PO100,1,80,kg\nr2,PO200,1,40,kg\nr3,PO400,1,10,kg\n",
        CSV,
    )
    binding = next(
        b for b in local_format_bindings("local", s) if b.ref.tool_id == "table.reconcile"
    )
    _, state, _ = setup()
    ctx = ToolContext(P, "report1", state["connection"])
    args = ReconcileInput(
        orders=orders,
        receipts=receipts,
        as_of=datetime(2026, 10, 29, 19, tzinfo=UTC),
        output_id="report",
    )
    result = binding.invoke(ctx, args)
    rows = read_table(s.read(P, result.artifacts[0]), CSV)
    assert [(r["order_id"], r["outstanding"], r["status"]) for r in rows] == [
        ("PO100", "20", "pending"),
        ("PO200", "10", "overdue"),
        ("PO400", "10", "unknown"),
    ]
    assert json.loads(result.summary_json)["exceptions"] == 1
    verifier = next(
        b
        for b in local_format_bindings("local", s)
        if b.ref.tool_id == "table.verify_reconciliation"
    )
    verified = verifier.invoke(
        ctx, ReconciliationVerification(request=args, report=result.artifacts[0])
    )
    assert verified.valid and all(verified.checks.values())
    wrong_rows = [dict(row) for row in rows]
    wrong_rows[0]["outstanding"] = "999"
    forged = s.put(
        P,
        "forged",
        "local",
        "report-check",
        write_table(wrong_rows, CSV),
        CSV,
        sources=(orders, receipts),
    )
    policy = args.model_copy(update={"output_id": "report-check"})
    failed = verifier.invoke(ctx, ReconciliationVerification(request=policy, report=forged))
    assert not failed.valid and not failed.checks["quantity_arithmetic"]
    fixed = binding.invoke(
        ToolContext(P, "fixed-report-check", state["connection"]),
        policy.model_copy(update={"expected_revision": 1}),
    )
    assert verifier.invoke(
        ctx, ReconciliationVerification(request=policy, report=fixed.artifacts[0])
    ).valid
    with pytest.raises(ToolRejected, match="Duplicate receipt"):
        bad = s.put(P, "bad", "local", "bad", s.read(P, receipts) + b"r2,PO200,1,10,kg\n", CSV)
        binding.invoke(ctx, args.model_copy(update={"receipts": bad}))
    corrected = s.put(
        P,
        "corrected",
        "local",
        "receipts",
        s.read(P, receipts) + b"r4,PO200,1,10,kg\n",
        CSV,
        expected_revision=receipts.logical_revision,
    )
    repaired = binding.invoke(
        ToolContext(P, "report2", state["connection"]),
        args.model_copy(update={"receipts": corrected, "expected_revision": 1}),
    )
    assert json.loads(repaired.summary_json)["exceptions"] == 0
    assert not s.is_current(P, result.artifacts[0]) and s.is_current(P, repaired.artifacts[0])
    assert s.read(P, result.artifacts[0])
    assert not verifier.invoke(
        ctx, ReconciliationVerification(request=args, report=result.artifacts[0])
    ).valid
