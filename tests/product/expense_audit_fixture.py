"""Controlled normalized AP exports for the signed expense-audit rehearsal."""

from collections import Counter, defaultdict
from decimal import Decimal

CUTOFF = "2026-12-02T19:00:00+05:45"
_COLUMNS = (
    "kind",
    "date",
    "supplier_id",
    "currency",
    "amount",
    "record_id",
    "invoice_id",
    "reference",
    "related_id",
    "approved_amount",
    "due_date",
    "control_kind",
    "posting_count",
)


def expense_rows(stage="open"):
    def row(kind, amount, *, supplier="SUP-A", date="2026-11-20", **values):
        return (
            dict.fromkeys(_COLUMNS, "")
            | {
                "kind": kind,
                "amount": str(amount),
                "date": date,
                "supplier_id": supplier,
                "currency": "NPR",
            }
            | values
        )

    if stage not in {"open", "omitted", "resolved", "reopened"}:
        raise ValueError("Choose an expense audit fixture stage")
    entries = [
        row(
            "invoice",
            70,
            supplier="SUP-B",
            record_id="B1",
            reference="INV-17",
            approved_amount="70",
        )
    ]
    if stage != "omitted":
        entries.extend(
            [
                row("invoice", 100, record_id="A1", reference="INV-17", approved_amount="100"),
                row("invoice", 100, record_id="A2", reference="inv-17", approved_amount="100"),
                row(
                    "invoice",
                    120 if stage in {"open", "reopened"} else 100,
                    record_id="A3",
                    reference="INV-18",
                    approved_amount="100",
                ),
                row("payment", 130, date="2026-11-21", record_id="P1", invoice_id="A1"),
                row("credit", 30, record_id="C1", due_date="2026-11-25"),
            ]
        )
    if stage in {"resolved", "reopened"}:
        entries.extend(
            [
                row("invoice_void", 0, date="2026-12-01", record_id="V1", invoice_id="A2"),
                row(
                    "payment_reversal",
                    60 if stage == "resolved" else 40,
                    date="2026-12-01",
                    record_id="R1",
                    related_id="P1",
                ),
                row(
                    "credit_application",
                    30,
                    date="2026-12-01",
                    record_id="CA1",
                    invoice_id="A1",
                    related_id="C1",
                ),
            ]
        )
    totals = defaultdict(Decimal)
    counts = Counter()
    for entry in entries:
        key = (entry["supplier_id"], entry["kind"])
        totals[key] += Decimal(entry["amount"])
        counts[key] += 1
    return entries + [
        row(
            "control",
            total,
            supplier=supplier,
            date="2026-12-02",
            control_kind=kind,
            posting_count=str(counts[(supplier, kind)]),
        )
        for (supplier, kind), total in sorted(totals.items())
    ]


def expense_controls(rows):
    totals = defaultdict(Decimal)
    for row in rows:
        if row["kind"] == "control":
            totals[f"{row['currency']}:{row['control_kind']}"] += Decimal(row["amount"])
    return {key: format(total, "f") for key, total in sorted(totals.items())}
