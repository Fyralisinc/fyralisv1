"""Synthetic ERP source rows and independent checks for Jagadamba G2."""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
from datetime import datetime

CASE_TIME = "2026-12-02T12:00:00+05:45"
FIXTURE_CLOCK = datetime.fromisoformat(CASE_TIME)
EARLY = "2026-12-01T12:00:00+05:45"
LATE = "2026-12-03T12:00:00+05:45"
POSTED = "2026-12-01T08:00:00+05:45"
METHOD_NAME = "Jagadamba receiving exception slip"
METHOD_OUTCOME = "Prepare the Jagadamba receiving exception slip for one selected ERP invoice."
METHOD_SCOPE = (
    "One accepted simulated ERP invoice with a reviewed cutoff and permitted local report."
)
CREATE = (
    f"Create a new workflow named {METHOD_NAME}. "
    "Prepare an exception slip for all lines with a positive billed versus received gap. "
    "Use the exact accepted invoice, preserve the receipt references, save a local report, "
    "and verify it. Read from ERP invoices and save in Invoice reports."
)
INTERMEDIATE = (
    "Change the reusable workflow for future invoices. "
    "Include positive-gap lines at or after the grace deadline."
)
CORRECT = (
    "Change the reusable workflow for future invoices. "
    "Include positive-gap lines strictly after the grace deadline. "
    "Exclude lines exactly at their deadline."
)

CSV_FIELDS = (
    "record_type",
    "supplier_id",
    "invoice_id",
    "plant_id",
    "export_revision",
    "line_id",
    "po_line_id",
    "receipt_id",
    "quantity",
    "unit",
    "posted_at",
    "grace_deadline",
)

# Invoice and receipt quantities are fixtures. Expected reports below are separately labeled.
INVOICES = {
    "A": (
        ("A-overdue", "17.0", "15.5", "RECEIPT-A-101", EARLY),
        ("A-future", "3", "2", "RECEIPT-A-102", LATE),
    ),
    "B": (
        ("B-overdue", "9", "7", "RECEIPT-B-103", EARLY),
        ("B-boundary", "5", "4", "RECEIPT-B-104", CASE_TIME),
    ),
    "C": (
        ("C-overdue", "1.50", "1.25", "RECEIPT-C-105", EARLY),
        ("C-boundary", "1.00", "0.60", "RECEIPT-C-106", CASE_TIME),
    ),
}
EXPECTED_TOTALS = {"A": "20", "B": "14", "C": "2.5"}


def line(line_id, gap, receipt_id):
    return {"line_id": line_id, "gap": gap, "unit": "t", "receipt_ids": [receipt_id]}


EXPECTED = {
    "a-initial": [
        line("A-future", "1", "RECEIPT-A-102"),
        line("A-overdue", "1.5", "RECEIPT-A-101"),
    ],
    "a-reviewed": [line("A-overdue", "1.5", "RECEIPT-A-101")],
    "b-failed": [
        line("B-boundary", "1", "RECEIPT-B-104"),
        line("B-overdue", "2", "RECEIPT-B-103"),
    ],
    "b-reviewed": [line("B-overdue", "2", "RECEIPT-B-103")],
    "c-reused": [line("C-overdue", "0.25", "RECEIPT-C-105")],
}


def invoice_id(case):
    return "ERP-INVOICE-" + case


def invoice_csv(case):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(CSV_FIELDS)
    revision = str("ABC".index(case) + 1)
    for line_id, billed, received, receipt, deadline in INVOICES[case]:
        owner = ("QA-STEEL-SUPPLY", invoice_id(case), "QA-MAIN-PLANT", revision)
        order = "PO-" + line_id
        writer.writerow(("invoice", *owner, line_id, order, "", billed, "t", POSTED, deadline))
        writer.writerow(("receipt", *owner, line_id, order, receipt, received, "t", POSTED, ""))
    return stream.getvalue().encode()


def import_request(case):
    return {
        "command_id": "jagadamba-qa-import-" + case,
        "content_base64": base64.b64encode(invoice_csv(case)).decode(),
        "media_type": "text/csv",
        "expected_total": EXPECTED_TOTALS[case],
    }


def fixture_sha256():
    material = {
        "initial": CREATE,
        "intermediate": INTERMEDIATE,
        "correction": CORRECT,
        "cutoff": CASE_TIME,
        "source": {case: import_request(case) for case in INVOICES},
        "expected": EXPECTED,
    }
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()
