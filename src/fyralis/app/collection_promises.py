"""Payment promises are staff updates. Verification comes from controlled ERP postings."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, localcontext
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, Field

from fyralis.connectors import ReceivableRow, overdue_invoice_key
from fyralis.execution import (
    PromiseAmount as PromiseAmount,
)
from fyralis.execution import (
    PromiseReading as PromiseReading,
)
from fyralis.foundation import AccessLabel, Contract, EvidenceId
from fyralis.tools import ArtifactRef

KATHMANDU = ZoneInfo("Asia/Kathmandu")
UpdateNote = Annotated[str, Field(min_length=1, max_length=1000, pattern=r"\S")]


class CollectionPromise(Contract):
    dealer_id: str
    invoice_id: str
    currency: str
    amount: PromiseAmount
    due_date: date
    note: UpdateNote
    recorded_at: AwareDatetime
    baseline: ArtifactRef
    prior_allocations: tuple[str, ...]
    next_follow_up: date
    follow_up_note: UpdateNote | None = None
    followed_up_at: AwareDatetime | None = None
    receipt_evidence_id: EvidenceId | None = None


class CollectionProgress(Contract):
    promise: CollectionPromise
    state: Literal["awaiting_payment", "checking_erp", "missed", "part_paid", "paid"]
    verified_amount: str
    follow_up_due: bool
    next_follow_up: date
    source: ArtifactRef
    snapshot_revision: int
    source_rows: tuple[Annotated[int, Field(ge=2)], ...]


@dataclass(frozen=True)
class CollectionSource:
    snapshot: ArtifactRef
    original: ArtifactRef
    as_of: datetime
    findings: dict[str, str]
    rows: tuple[ReceivableRow, ...]
    label: AccessLabel | None = None

    def open_invoice(self, finding_id: str) -> ReceivableRow | None:
        key = self.findings.get(finding_id)
        if key is None:
            return None
        for row in self.rows:
            if (
                row.kind == "balance"
                and row.invoice_id is not None
                and overdue_invoice_key(row.dealer_id, row.currency, row.invoice_id) == key
            ):
                account_date = max(
                    entry.date
                    for entry in self.rows
                    if entry.kind == "control"
                    and entry.dealer_id == row.dealer_id
                    and entry.currency == row.currency
                )
                return next(
                    (
                        entry
                        for entry in self.rows
                        if entry.kind == "balance"
                        and entry.dealer_id == row.dealer_id
                        and entry.currency == row.currency
                        and entry.invoice_id == row.invoice_id
                        and entry.date == account_date
                        and entry.amount > 0
                    ),
                    None,
                )
        return None

    def account_payment_rows(self, dealer_id: str, currency: str) -> tuple[ReceivableRow, ...]:
        return tuple(
            row
            for row in self.rows
            if row.kind in {"allocation", "payment_control"}
            and row.dealer_id == dealer_id
            and row.currency == currency
        )


def collection_progress(
    promise: CollectionPromise, ledger: CollectionSource, now: datetime
) -> CollectionProgress:
    rows = ledger.account_payment_rows(promise.dealer_id, promise.currency)
    start_day = promise.recorded_at.astimezone(KATHMANDU).date()
    today = now.astimezone(KATHMANDU).date()
    controls = {
        row.date: row.source_row
        for row in rows
        if row.kind == "payment_control" and row.date <= today
    }
    previous = frozenset(promise.prior_allocations)
    support: set[int] = set()
    uncertain_day = False
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        verified = Decimal(0)
        for row in rows:
            if (
                row.kind != "allocation"
                or row.invoice_id != promise.invoice_id
                or row.date not in controls
                or row.allocation_id in previous
                or not row.amount
            ):
                continue
            if row.posted_at is not None:
                if row.posted_at <= promise.recorded_at or row.posted_at > now:
                    continue
            elif row.date <= start_day:
                uncertain_day |= row.date == start_day
                continue
            verified += row.amount
            support.update((row.source_row, controls[row.date]))
    state: Literal["awaiting_payment", "checking_erp", "missed", "part_paid", "paid"]
    if verified >= Decimal(promise.amount):
        state = "paid"
    elif verified:
        state = "part_paid"
    elif today <= promise.due_date:
        state = "awaiting_payment"
    else:
        # A date-only same-day posting cannot prove whether it came in after the promise.
        # Zero is meaningful only when Finance supplied the complete promised period.
        days = (promise.due_date - start_day).days + 1
        covered = sum(start_day <= day <= promise.due_date for day in controls)
        source_day = min(today, ledger.as_of.astimezone(KATHMANDU).date())
        state = (
            "missed"
            if not uncertain_day and source_day > promise.due_date and covered == days
            else "checking_erp"
        )
        if state == "missed":
            support = {
                line for day, line in controls.items() if start_day <= day <= promise.due_date
            }
    amount = format(verified, "f")
    return CollectionProgress(
        promise=promise,
        state=state,
        verified_amount=amount.rstrip("0").rstrip(".") if "." in amount else amount,
        next_follow_up=promise.next_follow_up,
        follow_up_due=state != "paid" and today >= promise.next_follow_up,
        source=ledger.original,
        snapshot_revision=ledger.snapshot.logical_revision,
        source_rows=tuple(sorted(support)),
    )
