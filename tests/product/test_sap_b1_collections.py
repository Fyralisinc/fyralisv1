"""The direct SAP Collections projection preserves the independently controlled cutoff."""

from dataclasses import replace
from datetime import datetime
from decimal import Decimal

from fyralis.app.sap_b1_collections import (
    SapB1CollectionsControl,
    SapB1CollectionsSnapshot,
    project_sap_b1_collections,
)

CUTOFF = datetime.fromisoformat("2026-04-09T17:00:00+05:45")
CONTROL = SapB1CollectionsControl("PLANT", CUTOFF, "DEALER", 940, Decimal("1200000"))


def _invoice(paid: int) -> SapB1CollectionsSnapshot:
    return SapB1CollectionsSnapshot(
        "PLANT",
        CUTOFF,
        True,
        (
            {
                "DocEntry": 940,
                "CardCode": "DEALER",
                "DocCur": "NPR",
                "CANCELED": "N",
                "DocDate": "2026-02-01",
                "DocDueDate": "2026-02-09",
                "DocTotal": Decimal("1760000.000000"),
                "PaidToDate": paid,
            },
        ),
    )


def _payment(entry: int, amount: int, *, cancelled: str = "tNO") -> dict[str, object]:
    return {
        "DocEntry": entry,
        "CardCode": "DEALER",
        "DocCurrency": "NPR",
        "DocDate": "2026-04-08",
        "Cancelled": cancelled,
        "PaymentInvoices": [
            {"DocEntry": 940, "LineNum": 0, "InvoiceType": "it_Invoice", "SumApplied": amount}
        ],
    }


def test_projects_partial_and_settled_cutoffs_without_double_applying_replayed_payments():
    opening = _payment(10, 210000)
    partial = _payment(11, 350000)
    cancelled = _payment(12, 1200000, cancelled="tYES")
    rows = SapB1CollectionsSnapshot("PLANT", CUTOFF, True, (partial, opening, cancelled, opening))

    projected = project_sap_b1_collections(_invoice(560000), rows, CONTROL)
    assert projected.status == "verified"
    assert projected.open_npr == Decimal("1200000")
    assert projected.aged_bills_csv is not None
    assert b"DEALER,940,1760000,59,2026-04-09T17:00:00+05:45" in projected.aged_bills_csv
    assert projected.bank_allocations_csv is not None
    assert projected.bank_allocations_csv.count(b"incoming-payment:10:0") == 1
    assert b"incoming-payment:11:0" in projected.bank_allocations_csv
    assert b"incoming-payment:12:0" not in projected.bank_allocations_csv

    settled_rows = replace(rows, records=(opening, _payment(13, 1550000)))
    settled = project_sap_b1_collections(
        _invoice(1760000), settled_rows, replace(CONTROL, expected_open_npr=Decimal(0))
    )
    assert settled.status == "verified"
    assert settled.open_npr == 0


def test_complete_no_further_match_preserves_balance_while_missing_cutoff_withholds_it():
    control = replace(CONTROL, expected_open_npr=Decimal("1550000"))
    prior_payment = _payment(10, 210000)
    same_invoice_number_in_another_company = SapB1CollectionsSnapshot(
        "OTHER", CUTOFF, True, (prior_payment,)
    )
    exact_payment = replace(same_invoice_number_in_another_company, company_db="PLANT")

    projected = project_sap_b1_collections(_invoice(210000), exact_payment, control)
    assert projected.status == "verified"
    assert projected.open_npr == Decimal("1550000")

    for unavailable in (
        None,
        replace(exact_payment, complete=False),
        replace(exact_payment, cutoff=datetime.fromisoformat("2026-04-08T17:00:00+05:45")),
        same_invoice_number_in_another_company,
    ):
        missing = project_sap_b1_collections(_invoice(210000), unavailable, control)
        assert missing.status == "unverified"
        assert missing.open_npr is None
        assert missing.bank_allocations_csv is None


def test_conflicting_payment_revisions_and_unexplained_paid_totals_withhold_projection():
    opening = _payment(10, 210000)
    changed = _payment(10, 350000)
    snapshot = SapB1CollectionsSnapshot("PLANT", CUTOFF, True, (opening, changed))
    conflict = project_sap_b1_collections(_invoice(560000), snapshot, CONTROL)
    assert conflict.reason == "The snapshot contains conflicting revisions of a SAP record."
    assert conflict.aged_bills_csv is None

    unmatched = project_sap_b1_collections(
        _invoice(560000),
        replace(snapshot, records=(opening,)),
        replace(CONTROL, expected_open_npr=Decimal("1550000")),
    )
    assert unmatched.status == "unverified"
    assert unmatched.aged_bills_csv is None
