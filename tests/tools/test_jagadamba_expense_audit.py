from datetime import datetime

import pytest

from fyralis.connectors.operations import jagadamba_expense_audit as audit
from tests.product.expense_audit_fixture import CUTOFF, expense_controls, expense_rows


def located(rows):
    return [{**row, "source_row": number} for number, row in enumerate(rows, 2)]


def project(stage):
    raw = expense_rows(stage)
    rows = audit.normalize(located(raw))
    assert audit.control_total(rows) == expense_controls(raw)
    audit.validate_cutoff(rows, datetime.fromisoformat(CUTOFF))
    return audit.evaluate(rows, datetime.fromisoformat(CUTOFF), {}), rows


def test_exact_expense_evidence_opens_holds_resolves_and_reopens_cases():
    opened, rows = project("open")
    findings = {item["category"]: item for item in opened["findings"]}
    assert {key: value["amount"] for key, value in findings.items()} == {
        "duplicate_invoice": "100",
        "payment_overrun": "30",
        "invoice_approval_variance": "20",
        "unapplied_supplier_credit": "30",
    }
    assert all(
        set(item["source_rows"]) <= {row["source_row"] for row in rows}
        for item in findings.values()
    )
    omitted, _ = project("omitted")
    assert omitted["findings"] == []
    assert not set(omitted["resolved_finding_rows"]) & {item["key"] for item in findings.values()}
    resolved, rows = project("resolved")
    assert resolved["findings"] == []
    evidence = {row["source_row"]: row.get("record_id") for row in rows}
    for category, record_id in {
        "duplicate_invoice": "V1",
        "payment_overrun": "R1",
        "invoice_approval_variance": "A3",
        "unapplied_supplier_credit": "CA1",
    }.items():
        locators = resolved["resolved_finding_rows"][findings[category]["key"]]
        assert record_id in {evidence[number] for number in locators}
    corrected, _ = project("reopened")
    reopened = {item["category"]: item for item in corrected["findings"]}
    assert reopened["payment_overrun"]["key"] == findings["payment_overrun"]["key"]
    assert reopened["payment_overrun"]["amount"] == "20"
    assert (
        reopened["invoice_approval_variance"]["key"] == findings["invoice_approval_variance"]["key"]
    )


def test_controls_and_posting_links_cannot_be_reconstructed_from_missing_evidence():
    rows = expense_rows("open")
    payment_control = next(row for row in rows if row["control_kind"] == "payment")
    payment_control["amount"] = "0"
    with pytest.raises(ValueError, match="control"):
        audit.normalize(located(rows))
    rows = expense_rows("resolved")
    reversal = next(row for row in rows if row["kind"] == "payment_reversal")
    reversal["related_id"] = "OTHER-PAYMENT"
    with pytest.raises(ValueError, match="payment"):
        audit.normalize(located(rows))
    _, normalized = project("open")
    earlier = datetime.fromisoformat("2026-11-30T19:00:00+05:45")
    result = audit.evaluate(normalized, earlier, {})
    assert result["findings"] == [] and not result["resolved_finding_rows"]
    assert result["coverage"]["status"] == "partial"
