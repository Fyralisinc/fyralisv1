"""Project the approved dealer-order lifecycle from current native workflow originals."""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, localcontext
from typing import Any, Literal

from fyralis.app import DomainRecord, read_staff_original_rows
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactStore, ToolRejected

DealerOrderStatus = Literal[
    "on_hold",
    "ready_for_finance",
    "evidence_requested",
    "released",
    "delivery_signed",
    "invoiced",
    "collected",
    "cancelled",
]


class DealerOrderRecord(Contract):
    subscription_id: str
    case_id: str


class DealerOrderJourney(Contract):
    dealer: str
    order_number: str
    order_line: str
    status: DealerOrderStatus
    hold_reason: str
    owner_label: str
    due_date: date | None = None
    next_action: str
    origin_invoice_number: str
    origin_invoice_balance: str | None = None
    origin_invoice_net_posted: str | None = None
    disputed_balance: str | None = None
    undisputed_balance: str | None = None
    origin_invoice_record: DealerOrderRecord | None = None
    order_record: DealerOrderRecord | None = None
    signed_delivery_reference: str | None = None
    issued_invoice_number: str | None = None
    issued_invoice_amount: str | None = None
    issued_invoice_balance: str | None = None
    issued_invoice_record: DealerOrderRecord | None = None
    currency: Literal["NPR"] = "NPR"
    evidence_ids: tuple[str, ...]


_Row = Mapping[str, Any]
_NativeRows = tuple[tuple[_Row, ...], tuple[_Row, ...]]


def _text(row: _Row, key: str) -> str:
    value = row.get(key)
    return str(value).strip() if value is not None else ""


def _key(row: _Row, *fields: str) -> tuple[str, ...]:
    return tuple(_text(row, field) for field in fields)


def _instant(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.utcoffset() is not None else None


def _day(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _decimal(value: str | None) -> Decimal | None:
    if value is None or len(value) > 100 or not re.fullmatch(r"-?\d+(?:\.\d+)?", value):
        return None
    return Decimal(value)


def _amount(amount: Decimal) -> str:
    return format(amount.normalize(), "f")


def _cell(record: DomainRecord, key: str) -> str | None:
    return next((cell.value for cell in record.cells if cell.id == key), None)


class _Originals:
    def __init__(self, artifacts: ArtifactStore, principal: PrincipalContext):
        self.artifacts = artifacts
        self.principal = principal
        self.cache: dict[tuple[str, str, int, str], dict[int, _Row] | None] = {}

    def _read(self, key: tuple[str, str, int, str]) -> dict[int, _Row] | None:
        resource_id, artifact_id, revision, evidence_id = key
        if key not in self.cache:
            self.cache[key] = None
            try:
                head = self.artifacts.head(self.principal, resource_id, artifact_id)
                if (
                    head is not None
                    and head.logical_revision == revision
                    and head.evidence_id in {None, evidence_id}
                    and self.artifacts.is_current(self.principal, head)
                ):
                    self.cache[key] = dict(
                        read_staff_original_rows(
                            self.artifacts,
                            self.principal,
                            head,
                            None,
                        )
                    )
            except (LookupError, OSError, ToolRejected, ValueError):
                pass
        return self.cache[key]

    def rows(self, record: DomainRecord) -> _NativeRows | None:
        # Native preset measurements order the primary table before its companion.
        if not record.in_current_cohort or len(record.source_refs) != 2:
            return None
        first, second = record.source_refs
        if not first.evidence_id or not second.evidence_id:
            return None
        first_table = self._read(
            (first.resource_id, first.artifact_id, first.logical_revision, first.evidence_id),
        )
        second_table = self._read(
            (second.resource_id, second.artifact_id, second.logical_revision, second.evidence_id),
        )
        if first_table is None or second_table is None:
            return None
        try:
            return (
                tuple(first_table[position] for position in first.row_numbers),
                tuple(second_table[position] for position in second.row_numbers),
            )
        except KeyError:
            return None


@dataclass(frozen=True)
class _Order:
    record: DomainRecord
    row: _Row
    signed: tuple[_Row, ...]
    held_bill: str
    state: str
    reason: str
    owner: str
    decided_at: datetime


def _orders(
    originals: _Originals,
    records: Iterable[DomainRecord],
    as_of: datetime | None,
) -> Iterable[_Order]:
    for record in records:
        originals_rows = originals.rows(record)
        if originals_rows is None:
            continue
        rows, signed = originals_rows
        if len(rows) != 1 or _key(rows[0], "dealer", "request", "line") != record.key:
            continue
        (row,) = rows
        bill, state, reason, owner = _key(
            row,
            "credit_hold_bill",
            "credit_state",
            "credit_reason",
            "credit_owner",
        )
        decided_at = _instant(_text(row, "credit_decided_at"))
        if (
            bill
            and reason
            and owner
            and decided_at is not None
            and (as_of is None or decided_at <= as_of)
            and state in {"held", "released", "evidence_requested", "cancelled"}
        ):
            yield _Order(record, row, signed, bill, state, reason, owner, decided_at)


def has_dealer_order_candidates(
    artifacts: ArtifactStore,
    principal: PrincipalContext,
    orders: Iterable[DomainRecord],
    *,
    as_of: datetime | None = None,
) -> bool:
    return next(iter(_orders(_Originals(artifacts, principal), orders, as_of)), None) is not None


@dataclass(frozen=True)
class _Invoice:
    record: DomainRecord
    aging: _Row
    postings: tuple[_Row, ...]
    balance: str | None


def _invoices(originals: _Originals, records: Iterable[DomainRecord]) -> Iterable[_Invoice]:
    for record in records:
        if (originals_rows := originals.rows(record)) is None:
            continue
        aging, postings = originals_rows
        if len(aging) == 1 and _key(aging[0], "account", "bill") == record.key:
            yield _Invoice(record, aging[0], postings, _cell(record, "overdue_balance"))


def _paid_since(invoice: _Invoice, decision: datetime) -> bool:
    cutoff = _instant(_text(invoice.aging, "reporting_cutoff"))
    if invoice.balance is None or cutoff is None or decision >= cutoff:
        return False
    total = Decimal(0)
    for row in invoice.postings:
        if (
            _key(row, "account", "bill", "currency") != (*invoice.record.key, "NPR")
            or _instant(_text(row, "reporting_cutoff")) != cutoff
        ):
            return False
        when = _instant(_text(row, "posted_at"))
        amount = _decimal(_text(row, "allocated_rupees"))
        if when is None or amount is None or when > cutoff:
            return False
        if decision < when:
            total += amount
    return total > 0


def _dispatch_by_order(
    originals: _Originals,
    records: Iterable[DomainRecord],
) -> dict[tuple[str, ...], list[tuple[DomainRecord, tuple[_Row, ...]]]]:
    groups = defaultdict(list)
    for record in records:
        if record.status != "reconciled" or (originals_rows := originals.rows(record)) is None:
            continue
        gate, receiver = originals_rows
        if len(gate) != 1 or _key(gate[0], "shipment", "product_line") != record.key:
            continue
        link = _key(gate[0], "dealer", "request", "order_line")
        if all(link):
            groups[link].append((record, receiver))
    return groups


def _signed_delivery(
    order: _Order,
    shipments: Iterable[tuple[DomainRecord, tuple[_Row, ...]]],
) -> tuple[tuple[str, ...], tuple[DomainRecord, ...]]:
    if order.record.status != "fulfilled":
        return (), ()
    proof = {}
    for record, received in shipments:
        for row in received:
            note, unit, quantity = _key(row, "note", "unit", "accepted")
            amount = _decimal(quantity)
            if (
                note
                and unit
                and amount is not None
                and amount > 0
                and _key(row, "shipment", "product_line") == record.key
            ):
                if note in proof:
                    return (), ()
                proof[note] = (record, unit, amount)

    references = {}
    for row in order.signed:
        note, unit, quantity = _key(row, "receipt", "unit", "accepted_bags")
        amount = _decimal(quantity)
        if amount == 0:
            continue
        match = proof.get(note)
        if (
            match is None
            or match[1:] != (unit, amount)
            or note in references
            or _key(row, "dealer", "request", "line") != order.record.key
        ):
            return (), ()
        references[note] = match[0]
    return tuple(references), tuple({record.id: record for record in references.values()}.values())


def _scope(record: DomainRecord, subscriptions: Mapping[str, str]) -> DealerOrderRecord | None:
    if subscription := subscriptions.get(record.id):
        return DealerOrderRecord(subscription_id=subscription, case_id=record.id)
    return None


def _project(
    order: _Order,
    origin: _Invoice,
    latest: Sequence[_Invoice],
    shipments: Iterable[tuple[DomainRecord, tuple[_Row, ...]]],
    subscriptions: Mapping[str, str],
) -> DealerOrderJourney | None:
    dealer, number, line = order.record.key
    sources = [origin.record, order.record]
    owner = order.owner
    due = _day(_text(order.row, "credit_due_date"))
    receipts: tuple[str, ...] = ()
    issued = None
    status: DealerOrderStatus
    if order.state == "cancelled":
        status, action = "cancelled", "Order cancelled."
    elif order.state == "evidence_requested":
        status, action = "evidence_requested", "Gather the evidence requested by Finance."
    elif order.state == "held":
        if _paid_since(origin, order.decided_at):
            status = "ready_for_finance"
            action = "Review the posted payment and decide on the credit hold."
        else:
            status, action = "on_hold", "Follow up on the held invoice."
    else:
        cleared = _decimal(_cell(order.record, "cleared"))
        if cleared is None or cleared <= 0:
            return None
        status, action = "released", "Track signed delivery for the released order."
        owner = _text(order.row, "fulfilment_owner") or "Dispatch"
        due = _day(_text(order.row, "delivery_due_date"))
        receipts, delivery_records = _signed_delivery(order, shipments)
        if receipts:
            sources.extend(delivery_records)
            status, action = "delivery_signed", "Confirm the invoice issued for this order."
            owner, due = "Finance", None
            # This journey expects one resulting invoice for the complete order line.
            issued = latest[0] if len(latest) == 1 else None
            if issued is not None:
                sources.append(issued.record)
                net = _decimal(_cell(issued.record, "net_posted"))
                aged = _decimal(_cell(issued.record, "aged_amount"))
                paid = (
                    issued.record.status == "settled"
                    and net is not None
                    and aged is not None
                    and net >= aged > 0
                )
                if paid:
                    status, action = "collected", "Payment allocated to the issued invoice."
                else:
                    status, action = "invoiced", "Track payment for the issued invoice."
                owner = _text(issued.aging, "rep") or "Finance"
                due = _day(_text(issued.aging, "due_date"))

    balance = _decimal(origin.balance)
    disputed = _decimal(_text(origin.aging, "disputed_rupees"))
    undisputed = None
    if disputed is not None and balance is not None and 0 <= disputed <= balance:
        undisputed = _amount(balance - disputed)
    else:
        disputed = None
    return DealerOrderJourney(
        dealer=dealer,
        order_number=number,
        order_line=line,
        status=status,
        hold_reason=order.reason,
        owner_label=owner,
        due_date=due,
        next_action=action,
        origin_invoice_number=origin.record.key[1],
        origin_invoice_balance=origin.balance,
        origin_invoice_net_posted=_cell(origin.record, "net_posted"),
        disputed_balance=_amount(disputed) if disputed is not None else None,
        undisputed_balance=undisputed,
        origin_invoice_record=_scope(origin.record, subscriptions),
        order_record=_scope(order.record, subscriptions),
        signed_delivery_reference=", ".join(receipts) or None,
        issued_invoice_number=issued.record.key[1] if issued is not None else None,
        issued_invoice_amount=_cell(issued.record, "aged_amount") if issued is not None else None,
        issued_invoice_balance=issued.balance if issued is not None else None,
        issued_invoice_record=_scope(issued.record, subscriptions) if issued is not None else None,
        evidence_ids=tuple(
            dict.fromkeys(
                source.evidence_id
                for record in sources
                for source in record.source_refs
                if source.evidence_id
            )
        ),
    )


def dealer_order_journeys(
    artifacts: ArtifactStore,
    principal: PrincipalContext,
    *,
    collections: Iterable[DomainRecord],
    orders: Iterable[DomainRecord],
    dispatch: Iterable[DomainRecord],
    subscription_ids: Mapping[str, str] | None = None,
    as_of: datetime | None = None,
) -> dict[str, tuple[DealerOrderJourney, ...]]:
    """Read authorized workflow records linked by exact ERP keys in reviewed source rows."""
    originals = _Originals(artifacts, principal)
    admitted = tuple(_orders(originals, orders, as_of))
    if not admitted:
        return {}
    invoices: dict[tuple[str, ...], list[_Invoice]] = defaultdict(list)
    issued: dict[tuple[str, ...], list[_Invoice]] = defaultdict(list)
    for invoice in _invoices(originals, collections):
        invoices[invoice.record.key].append(invoice)
        order_number, line = _key(invoice.aging, "request", "order_line")
        if order_number and line:
            issued[(invoice.record.key[0], order_number, line)].append(invoice)
    shipments = _dispatch_by_order(originals, dispatch)
    order_occurrences = Counter(order.record.key for order in admitted)
    journeys: dict[str, list[DealerOrderJourney]] = defaultdict(list)
    with localcontext() as exact:
        exact.prec = 512
        for order in admitted:
            key = order.record.key
            origins = invoices[(key[0], order.held_bill)]
            if len(origins) != 1 or order_occurrences[key] != 1:
                continue
            (origin,) = origins
            new_invoices = [item for item in issued[key] if item.record.key != origin.record.key]
            journey = _project(
                order,
                origin,
                new_invoices,
                shipments[key],
                subscription_ids or {},
            )
            if journey is not None:
                journeys[origin.record.id].append(journey)
    return {record_id: tuple(journeys) for record_id, journeys in journeys.items()}
