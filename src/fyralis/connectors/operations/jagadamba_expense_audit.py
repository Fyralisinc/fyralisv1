"""Audit a controlled accounts-payable export with exact posted evidence."""

from collections import defaultdict
from datetime import date, datetime
from datetime import date as Date
from decimal import Decimal, InvalidOperation, localcontext
from hashlib import sha256
from typing import Annotated, Any, Literal, Self, cast
from zoneinfo import ZoneInfo

from pydantic import (
    Field,
    StringConstraints,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from fyralis.foundation import Contract
from fyralis.tools import canonical_json

_KATHMANDU = ZoneInfo("Asia/Kathmandu")
_ZERO = Decimal(0)
_Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$")]
_Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
_Reference = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]
_Kind = Literal[
    "invoice", "invoice_void", "payment", "payment_reversal", "credit", "credit_application"
]
_REQUIRED = {
    "invoice": {"reference"},
    "invoice_void": {"invoice_id"},
    "payment": {"invoice_id"},
    "payment_reversal": {"related_id"},
    "credit": {"due_date"},
    "credit_application": {"invoice_id", "related_id"},
}


class ExpensePosting(Contract):
    kind: _Kind | Literal["control"]
    date: date
    supplier_id: _Identifier
    currency: _Currency
    amount: Decimal
    record_id: _Identifier | None = None
    invoice_id: _Identifier | None = None
    reference: _Reference | None = None
    related_id: _Identifier | None = None
    approved_amount: Decimal | None = None
    due_date: Date | None = None
    control_kind: _Kind | None = None
    posting_count: Annotated[int, Field(ge=0, le=5000)] | None = None
    source_row: Annotated[int, Field(ge=2)]

    @field_validator("date", "due_date", mode="before")
    @classmethod
    def _date(cls, value: Any) -> Any:
        if isinstance(value, str):
            if not value:
                return None
            parsed = date.fromisoformat(value)
            if parsed.isoformat() != value:
                raise ValueError("Use YYYY-MM-DD for expense posting dates")
            return parsed
        return value

    @field_validator("amount", "approved_amount", mode="before")
    @classmethod
    def _amount(cls, value: Any) -> Any:
        if value is None or value == "":
            return None
        if type(value) not in {str, Decimal, int} or len(str(value)) > 40:
            raise ValueError("Use exact decimal accounting amounts")
        try:
            amount = Decimal(value)
        except InvalidOperation:
            raise ValueError("Use exact decimal accounting amounts") from None
        if (
            not amount.is_finite()
            or amount < 0
            or amount.adjusted() > 20
            or cast(int, amount.as_tuple().exponent) < -12
        ):
            raise ValueError("Accounting amounts require up to 21 whole and 12 decimal digits")
        return amount if amount else _ZERO

    @field_validator(
        "record_id",
        "invoice_id",
        "reference",
        "related_id",
        "control_kind",
        "posting_count",
        mode="before",
    )
    @classmethod
    def _blanks(cls, value: Any, info: ValidationInfo) -> Any:
        if value == "":
            return None
        if (
            info.field_name == "posting_count"
            and isinstance(value, str)
            and value.isascii()
            and value.isdigit()
        ):
            return int(value)
        return value

    @model_validator(mode="after")
    def _shape(self) -> Self:
        fields = {
            field
            for field in (
                "record_id",
                "invoice_id",
                "reference",
                "related_id",
                "approved_amount",
                "due_date",
                "control_kind",
                "posting_count",
            )
            if getattr(self, field) is not None
        }
        if self.kind == "control":
            if fields != {"control_kind", "posting_count"}:
                raise ValueError("Expense controls require a posting type and independent count")
            return self
        required = _REQUIRED[self.kind] | {"record_id"}
        allowed = required | ({"approved_amount"} if self.kind == "invoice" else set())
        if not required <= fields <= allowed or (self.amount == 0) != (self.kind == "invoice_void"):
            raise ValueError(f"Use the posted accounting fields for {self.kind}")
        if self.due_date is not None and self.due_date < self.date:
            raise ValueError("A supplier credit cannot be due before it posts")
        return self


def _records(rows: list[dict[str, Any]]) -> list[ExpensePosting]:
    records = []
    source_rows = set()
    for item in rows:
        try:
            row = ExpensePosting.model_validate(item)
        except ValidationError as error:
            raise ValueError(
                f"Invalid expense source row {item.get('source_row')}. {error.errors(include_input=False)[0]['msg']}"
            ) from None
        if row.source_row in source_rows:
            raise ValueError("Expense data repeats a physical source row")
        source_rows.add(row.source_row)
        records.append(row)
    return records


def _accounts(records: list[ExpensePosting]) -> dict[tuple[str, str], list[ExpensePosting]]:
    accounts: dict[tuple[str, str], list[ExpensePosting]] = defaultdict(list)
    for row in records:
        accounts[(row.supplier_id, row.currency)].append(row)
    return accounts


def _load_account(
    rows: list[ExpensePosting],
) -> tuple[dict[_Kind, ExpensePosting], dict[_Kind, dict[str | None, ExpensePosting]]]:
    controls = {}
    entries: dict[_Kind, dict[str | None, ExpensePosting]] = defaultdict(dict)
    for row in rows:
        if row.kind == "control":
            if row.control_kind in controls:
                raise ValueError("Expense data repeats a supplier and posting-type control")
            controls[cast(_Kind, row.control_kind)] = row
        else:
            if row.record_id in entries[row.kind]:
                raise ValueError("Expense data repeats an ERP posting identity")
            entries[row.kind][row.record_id] = row
    if not controls or entries.keys() - controls.keys():
        raise ValueError(
            "Each posted accounting record type requires an independent amount and count control"
        )
    if len({control.date for control in controls.values()}) != 1:
        raise ValueError("Supplier controls must cover the same business cutoff")
    for kind, control in controls.items():
        postings = entries[kind].values()
        if (
            control.posting_count != len(postings)
            or control.amount != sum((row.amount for row in postings), _ZERO)
            or any(row.date > control.date for row in postings)
        ):
            raise ValueError(
                f"Expense amount, count or date differs from control row {control.source_row}"
            )
    return controls, entries


def _posted_activity(
    entries: dict[_Kind, dict[str | None, ExpensePosting]],
) -> tuple[
    dict[str | None, ExpensePosting],
    dict[str | None, list[ExpensePosting]],
    dict[str | None, list[ExpensePosting]],
    dict[str | None, list[ExpensePosting]],
    dict[str | None, list[ExpensePosting]],
]:
    invoice = entries["invoice"]
    payment = entries["payment"]
    credit = entries["credit"]
    voided = {}
    paid = defaultdict(list)
    reversed_payments = defaultdict(list)
    applications = defaultdict(list)
    invoice_credits = defaultdict(list)

    def linked(
        posting: ExpensePosting,
        by_id: dict[str | None, ExpensePosting],
        identity: str | None,
        key: str,
    ) -> ExpensePosting:
        related = by_id.get(identity)
        if related is None or related.date > posting.date:
            raise ValueError(
                f"Expense row {posting.source_row} requires its exact earlier {key} posting"
            )
        return related

    for row in entries["invoice_void"].values():
        linked(row, invoice, row.invoice_id, "invoice")
        if row.invoice_id in voided:
            raise ValueError("An invoice may have one posted void")
        voided[row.invoice_id] = row
    for row in payment.values():
        linked(row, invoice, row.invoice_id, "invoice")
        paid[row.invoice_id].append(row)
    for row in entries["payment_reversal"].values():
        linked(row, payment, row.related_id, "payment")
        reversed_payments[row.related_id].append(row)
    for row in entries["credit_application"].values():
        linked(row, credit, row.related_id, "supplier credit")
        linked(row, invoice, row.invoice_id, "invoice")
        applications[row.related_id].append(row)
        invoice_credits[row.invoice_id].append(row)
    for related_id, rows in reversed_payments.items():
        if sum((row.amount for row in rows), _ZERO) > payment[related_id].amount:
            raise ValueError("Posted reversals exceed their original payment")
    for related_id, rows in applications.items():
        if sum((row.amount for row in rows), _ZERO) > credit[related_id].amount:
            raise ValueError("Posted applications exceed their original supplier credit")
    return voided, paid, reversed_payments, applications, invoice_credits


def normalize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records = _records(rows)
    if not records:
        raise ValueError("The expense export has no controlled accounting records")
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for account in _accounts(records).values():
            _, entries = _load_account(account)
            _posted_activity(entries)
    return [row.model_dump(mode="json", exclude_none=True) for row in records]


def control_total(rows: list[dict[str, Any]]) -> dict[str, str]:
    totals: dict[str, Decimal] = defaultdict(Decimal)
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for row in _records(rows):
            if row.kind == "control":
                totals[f"{row.currency}:{row.control_kind}"] += row.amount
    return {key: format(total, "f") for key, total in sorted(totals.items())}


def validate_cutoff(rows: list[dict[str, Any]], as_of: datetime) -> None:
    cutoff = as_of.astimezone(_KATHMANDU).date()
    if any(row.kind == "control" and row.date != cutoff for row in _records(rows)):
        raise ValueError("Use expense controls dated at the Kathmandu export cutoff")


def _project_account(
    rows: list[ExpensePosting],
    cutoff: date,
    findings: list[dict[str, Any]],
    resolved: dict[str, list[int]],
    projection: list[dict[str, Any]],
) -> int:
    controls, entries = _load_account(rows)
    voided, paid, reversed_payments, applications, invoice_credits = _posted_activity(entries)
    supplier, currency = rows[0].supplier_id, rows[0].currency
    active_references: dict[str, ExpensePosting] = {}

    def sources(*postings: ExpensePosting) -> list[int]:
        return sorted(
            {item.source_row for row in postings for item in (row, controls[cast(_Kind, row.kind)])}
        )

    def key(category: str, row: ExpensePosting) -> str:
        return (
            "expense-"
            + sha256(
                canonical_json([category, supplier, currency, row.record_id]).encode()
            ).hexdigest()
        )

    def flag(
        category: str,
        row: ExpensePosting,
        amount: Decimal,
        description: str,
        *evidence: ExpensePosting,
    ) -> None:
        findings.append(
            {
                "key": key(category, row),
                "category": category,
                "severity": "review",
                "amount": format(amount, "f"),
                "unit": currency,
                "description": description,
                "source_rows": sources(row, *evidence),
            }
        )

    def resolve(category: str, row: ExpensePosting, *evidence: ExpensePosting) -> None:
        resolved[key(category, row)] = sources(row, *evidence)

    # A second active document for the same supplier reference is a duplicate candidate.
    # Only the exact flagged document's posted void can settle its duplicate case.
    for row in sorted(
        entries["invoice"].values(), key=lambda posting: (posting.date, posting.record_id)
    ):
        reference = " ".join(cast(str, row.reference).casefold().split())
        void = voided.get(row.record_id)
        if void is not None:
            resolve("duplicate_invoice", row, void)
        elif reference in active_references:
            prior = active_references[reference]
            flag(
                "duplicate_invoice",
                row,
                row.amount,
                f"Supplier {supplier} documents {prior.record_id} and {row.record_id} share invoice reference {row.reference}.",
                prior,
            )
        else:
            active_references[reference] = row
        if void is not None:
            resolve("invoice_approval_variance", row, void)
        elif row.approved_amount is not None:
            if row.amount > row.approved_amount:
                flag(
                    "invoice_approval_variance",
                    row,
                    row.amount - row.approved_amount,
                    f"Invoice {row.record_id} exceeds its recorded approval for {supplier}.",
                )
            else:
                resolve("invoice_approval_variance", row)
        payments = paid[row.record_id]
        reversals = [
            entry for payment in payments for entry in reversed_payments[payment.record_id]
        ]
        credits = invoice_credits[row.record_id]
        net_paid = sum((item.amount for item in payments), _ZERO) - sum(
            (item.amount for item in reversals), _ZERO
        )
        applied = sum((item.amount for item in credits), _ZERO)
        gross = _ZERO if void is not None else row.amount
        proof = [*payments, *reversals, *credits] + ([void] if void is not None else [])
        if net_paid + applied > gross:
            flag(
                "payment_overrun",
                row,
                net_paid + applied - gross,
                f"Invoice {row.record_id} for {supplier} has posted payments and credits above its payable amount.",
                *proof,
            )
        elif reversals:
            resolve("payment_overrun", row, *proof)
        projection.append(
            {
                "kind": "invoice",
                "supplier_id": supplier,
                "currency": currency,
                "document_id": row.record_id,
                "amount": format(gross, "f"),
                "paid": format(net_paid, "f"),
                "credits_applied": format(applied, "f"),
                "source_rows": sources(row, *proof),
            }
        )
    for row in entries["credit"].values():
        credit_applications = applications[row.record_id]
        valid = [item for item in credit_applications if item.invoice_id not in voided]
        usable = sum((item.amount for item in valid), _ZERO)
        proof = [
            *credit_applications,
            *(entries["invoice"][item.invoice_id] for item in credit_applications),
            *(voided[item.invoice_id] for item in credit_applications if item.invoice_id in voided),
        ]
        if usable == row.amount:
            resolve("unapplied_supplier_credit", row, *proof)
        elif cutoff >= cast(Date, row.due_date):
            flag(
                "unapplied_supplier_credit",
                row,
                row.amount - usable,
                f"Supplier credit {row.record_id} for {supplier} remains unapplied to an active invoice at its due date.",
                *proof,
            )
        projection.append(
            {
                "kind": "supplier_credit",
                "supplier_id": supplier,
                "currency": currency,
                "document_id": row.record_id,
                "amount": format(row.amount, "f"),
                "credits_applied": format(usable, "f"),
                "source_rows": sources(row, *proof),
            }
        )
    return sum(
        row.approved_amount is None
        for row in entries["invoice"].values()
        if row.record_id not in voided
    )


def evaluate(
    rows: list[dict[str, Any]], as_of: datetime, filters: dict[str, str]
) -> dict[str, Any]:
    if (
        set(filters) - {"view", "supplier_id", "currency"}
        or filters.get("view", "expense_exceptions") != "expense_exceptions"
    ):
        raise ValueError("Choose the expense exceptions view or a supplier and currency filter")
    cutoff = as_of.astimezone(_KATHMANDU).date()
    findings: list[dict[str, Any]] = []
    resolved: dict[str, list[int]] = {}
    projection: list[dict[str, Any]] = []
    covered = missing_approvals = withheld = 0
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for (supplier, currency), records in sorted(_accounts(_records(rows)).items()):
            if supplier != filters.get("supplier_id", supplier) or currency != filters.get(
                "currency", currency
            ):
                continue
            if any(row.date > cutoff for row in records):
                withheld += 1
                continue
            covered += 1
            missing_approvals += _project_account(records, cutoff, findings, resolved, projection)
    return {
        "rows": projection,
        "findings": findings,
        "resolved_finding_rows": resolved,
        "summary": {
            "covered_accounts": covered,
            "open_exceptions": len(findings),
            "missing_invoice_approvals": missing_approvals,
        },
        "coverage": {
            "status": "complete"
            if covered and not withheld and not missing_approvals
            else "partial",
            "note": "Checks posted accounts-payable records against supplier and currency controls. "
            "Missing approvals and uncovered records supply no clearance.",
        },
    }
