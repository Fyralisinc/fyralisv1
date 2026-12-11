"""Project a controlled SAP B1 invoice into the existing Shaurya Collections inputs."""

from __future__ import annotations

import csv
import io
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, localcontext
from typing import Literal
from urllib.parse import quote

from fyralis.app.staff_collection_cutoff import KATHMANDU


@dataclass(frozen=True)
class SapB1CollectionsSnapshot:
    """Complete snapshot declared by the approved source owner for one cutoff."""

    company_db: str
    cutoff: datetime
    complete: bool
    records: Sequence[Mapping[str, object]]


@dataclass(frozen=True)
class SapB1CollectionsControl:
    """Independent Finance balance for an exact company, customer and invoice."""

    company_db: str
    cutoff: datetime
    account: str
    invoice_entry: int
    expected_open_npr: Decimal


@dataclass(frozen=True)
class SapB1CollectionsProjection:
    status: Literal["verified", "unverified"]
    reason: str | None = None
    open_npr: Decimal | None = None
    aged_bills_csv: bytes | None = None
    bank_allocations_csv: bytes | None = None


def _field(record: Mapping[str, object], *names: str) -> object:
    for name in names:
        if name in record:
            return record[name]
    raise ValueError("A required SAP field is missing.")


def _key(value: object, minimum: int = 1) -> int:
    if type(value) is not int or not minimum <= value <= 2_147_483_647:
        raise ValueError("A required SAP record key is invalid.")
    return value


def _amount(value: object) -> Decimal:
    if not isinstance(value, (Decimal, int, str)) or isinstance(value, bool):
        raise ValueError("Use an exact SAP decimal amount.")
    number = Decimal(value)
    exponent = number.as_tuple().exponent
    if (
        not number.is_finite()
        or number < 0
        or number.adjusted() > 12
        or not isinstance(exponent, int)
        or exponent < -6
    ):
        raise ValueError("Use a nonnegative SAP decimal amount within NUM(19,6).")
    return number


def _business_date(value: object) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return datetime.fromisoformat(value).date()
    raise ValueError("A SAP business date is missing or invalid.")


def _cancelled(record: Mapping[str, object]) -> bool:
    state = _field(record, "CANCELED", "Canceled", "CancelStatus", "Cancelled")
    if state in ("N", "csNo", "tNO"):
        return False
    if state in ("Y", "C", "csYes", "csCancellation", "tYES"):
        return True
    raise ValueError("A SAP cancellation status is unknown.")


def _by_entry(
    records: Sequence[Mapping[str, object]],
) -> dict[int, Mapping[str, object]]:
    by_entry: dict[int, Mapping[str, object]] = {}
    for record in records:
        entry = _key(_field(record, "DocEntry"))
        if entry in by_entry and by_entry[entry] != record:
            raise ValueError("The snapshot contains conflicting revisions of a SAP record.")
        by_entry[entry] = record
    return by_entry


def _allocations(
    snapshot: SapB1CollectionsSnapshot, control: SapB1CollectionsControl, cutoff_date: date
) -> dict[tuple[int, int], tuple[Decimal, date]]:
    applications: dict[tuple[int, int], tuple[Decimal, date]] = {}
    for entry, payment in _by_entry(snapshot.records).items():
        if _field(payment, "CardCode") != control.account:
            continue
        posted = _business_date(_field(payment, "DocDate"))
        if posted > cutoff_date or _cancelled(payment):
            continue
        lines = _field(payment, "PaymentInvoices")
        if not isinstance(lines, list):
            raise ValueError("The payment has no complete invoice application list.")
        for line in lines:
            if not isinstance(line, Mapping):
                raise ValueError("A SAP payment application is invalid.")
            category = _field(line, "InvType", "InvoiceType")
            if category not in ("13", 13, "it_Invoice"):
                continue
            if _key(_field(line, "DocEntry")) != control.invoice_entry:
                continue
            if _field(payment, "DocCurr", "DocCurrency") != "NPR":
                raise ValueError("The selected invoice has a non-NPR payment application.")
            row = _key(_field(line, "InvoiceId", "LineNum"), minimum=0)
            key = (entry, row)
            value = (_amount(_field(line, "SumApplied", "AppliedLC")), posted)
            if key in applications and applications[key] != value:
                raise ValueError("The snapshot contains conflicting payment application rows.")
            applications[key] = value
    return applications


def _csv(columns: tuple[str, ...], rows: Sequence[tuple[object, ...]]) -> bytes:
    with io.StringIO(newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)
        return stream.getvalue().encode()


def _decimal_text(number: Decimal) -> str:
    token = format(number, "f")
    if not number:
        return "0"
    return token.rstrip("0").rstrip(".") if "." in token else token


def project_sap_b1_collections(
    invoices: SapB1CollectionsSnapshot | None,
    payments: SapB1CollectionsSnapshot | None,
    control: SapB1CollectionsControl,
) -> SapB1CollectionsProjection:
    """Produce gross invoice and applied cash CSVs only after exact cutoff reconciliation."""
    if control.cutoff.utcoffset() is None:
        return SapB1CollectionsProjection("unverified", "Finance cutoff requires a time zone.")
    if (
        invoices is None
        or payments is None
        or any(
            not source.complete
            or source.company_db != control.company_db
            or source.cutoff.utcoffset() is None
            or source.cutoff != control.cutoff
            for source in (invoices, payments)
        )
    ):
        return SapB1CollectionsProjection(
            "unverified", "Both complete SAP snapshots must cover the Finance company and cutoff."
        )

    cutoff = control.cutoff.astimezone(KATHMANDU)
    try:
        if not control.company_db.strip() or not control.account.strip():
            raise ValueError("Finance must identify a SAP company and customer.")
        invoice = _by_entry(invoices.records).get(_key(control.invoice_entry))
        if invoice is None or _field(invoice, "CardCode") != control.account:
            raise ValueError("The selected customer invoice is absent from the SAP snapshot.")
        if _cancelled(invoice) or _business_date(_field(invoice, "DocDate")) > cutoff.date():
            raise ValueError("The selected invoice was not posted and active at the cutoff.")
        if _field(invoice, "DocCur", "DocCurrency") != "NPR":
            raise ValueError("The selected invoice is outside the NPR Collections scope.")
        due = _business_date(_field(invoice, "DocDueDate"))
        if due >= cutoff.date():
            raise ValueError("The selected invoice is not overdue at the cutoff.")
        gross = _amount(_field(invoice, "DocTotal"))
        paid_to_date = _amount(_field(invoice, "PaidToDate"))
        applications = _allocations(payments, control, cutoff.date())
        with localcontext() as context:
            context.prec = 40
            applied = sum((amount for amount, _ in applications.values()), Decimal(0))
            balance = gross - applied
        if paid_to_date != applied or balance != _amount(control.expected_open_npr):
            raise ValueError(
                "SAP gross amount and payment applications do not reconcile with paid-to-date "
                "and the independent Finance balance."
            )
    except ValueError as error:
        return SapB1CollectionsProjection("unverified", str(error))
    except ArithmeticError:
        return SapB1CollectionsProjection("unverified", "An exact SAP amount could not be decoded.")

    cutoff_text = cutoff.isoformat()
    bill = str(control.invoice_entry)
    company = quote(control.company_db, safe="")
    aged = _csv(
        ("account", "bill", "overdue_rupees", "days_late", "reporting_cutoff", "due_date"),
        [
            (
                control.account,
                bill,
                _decimal_text(gross),
                (cutoff.date() - due).days,
                cutoff_text,
                due,
            )
        ],
    )
    allocations = _csv(
        (
            "account",
            "bill",
            "posting",
            "allocated_rupees",
            "currency",
            "reporting_cutoff",
            "posting_date",
        ),
        [
            (
                control.account,
                bill,
                f"sap-b1:{company}:incoming-payment:{entry}:{row}",
                _decimal_text(amount),
                "NPR",
                cutoff_text,
                posted,
            )
            for (entry, row), (amount, posted) in sorted(applications.items())
        ],
    )
    return SapB1CollectionsProjection(
        "verified", open_npr=balance, aged_bills_csv=aged, bank_allocations_csv=allocations
    )
