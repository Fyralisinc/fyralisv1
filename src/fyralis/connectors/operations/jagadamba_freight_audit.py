"""Compare posted freight with approved shipment costs over controlled carrier routes."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, localcontext
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.operations.jagadamba_sales import last_complete_month as period
from fyralis.foundation import Contract
from fyralis.tools import Measurement

_NEPAL = ZoneInfo("Asia/Kathmandu")
_Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$")]
_Count = Annotated[int, Field(ge=0, le=5000)]
_Group = tuple[str, str, str, date]


class _FreightEntry(Contract):
    kind: Literal["shipment", "bill", "credit", "control"]
    carrier_id: _Id
    route_id: _Id
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    month: date
    shipment_id: _Id | None = None
    posting_id: _Id | None = None
    bill_id: _Id | None = None
    amount: Decimal | None = None
    posted_on: date | None = None
    shipment_count: _Count | None = None
    posting_count: _Count | None = None
    source_row: Annotated[int, Field(ge=2)]

    @field_validator("month", "posted_on", mode="before")
    @classmethod
    def _date(cls, value: Any) -> Any:
        if value == "":
            return None
        return date.fromisoformat(value) if isinstance(value, str) else value

    @field_validator("amount", mode="before")
    @classmethod
    def _amount(cls, value: object) -> Decimal | None:
        if value in (None, ""):
            return None
        if type(value) not in {str, int, Decimal} or len(str(value)) > 36:
            raise ValueError("Enter an exact freight amount")
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            raise ValueError("Enter an exact freight amount") from None
        if (
            not number.is_finite()
            or number.adjusted() > 20
            or int(number.as_tuple().exponent) < -12
        ):
            raise ValueError("Freight amount exceeds the supported precision")
        return number

    @field_validator("shipment_id", "posting_id", "bill_id", mode="before")
    @classmethod
    def _empty_id(cls, value: Any) -> Any:
        return None if value == "" else value

    @field_validator("shipment_count", "posting_count", mode="before")
    @classmethod
    def _count(cls, value: Any) -> Any:
        if value == "":
            return None
        if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 4:
            return int(value)
        return value

    @model_validator(mode="after")
    def _check_kind(self) -> "_FreightEntry":
        if self.month.day != 1:
            raise ValueError("Use the first day of the shipment service month")
        if self.kind == "control":
            if (
                self.shipment_count is None
                or self.posting_count is None
                or self.amount is None
                or any((self.shipment_id, self.posting_id, self.bill_id, self.posted_on))
            ):
                raise ValueError("Supply independent shipment and posting counts and a net total")
        elif (
            self.shipment_id is None
            or self.posted_on is None
            or self.posted_on < self.month
            or self.shipment_count is not None
            or self.posting_count is not None
        ):
            raise ValueError("Shipment evidence requires an ID and posting date without controls")
        elif self.kind == "shipment":
            if self.posting_id or self.bill_id or (self.amount is not None and self.amount <= 0):
                raise ValueError("Use a positive approved shipment cost or leave it blank")
        elif (
            not self.posting_id
            or self.amount is None
            or self.amount <= 0
            or (self.kind == "credit") != bool(self.bill_id)
        ):
            raise ValueError(
                "Provide a positive amount, posting ID, and the bill ID for each credit"
            )
        return self

    @property
    def group(self) -> _Group:
        return self.carrier_id, self.route_id, self.currency, self.month


def _entries(rows: list[dict[str, Any]]) -> list[_FreightEntry]:
    identities = set()
    positions = set()
    result = []
    for raw in rows:
        row = _FreightEntry.model_validate(raw)
        identity = (
            ("control", row.group)
            if row.kind == "control"
            else ("shipment", row.shipment_id)
            if row.kind == "shipment"
            else ("posting", row.posting_id)
        )
        if identity in identities or row.source_row in positions:
            raise ValueError("Use unique freight posting, shipment and control IDs and source rows")
        identities.add(identity)
        positions.add(row.source_row)
        result.append(row)
    return result


def normalize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row.model_dump(mode="json") for row in _entries(rows)]


def control_total(rows: list[dict[str, Any]]) -> dict[str, Decimal]:
    """Reconcile net posted freight to independently supplied totals by currency."""
    totals: dict[str, Decimal] = defaultdict(Decimal)
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for row in _entries(rows):
            if row.kind in {"bill", "credit"}:
                assert row.amount is not None
                totals[row.currency] += row.amount if row.kind == "bill" else -row.amount
            elif row.kind == "control":
                totals.setdefault(row.currency, Decimal(0))
    return dict(totals)


def validate_cutoff(rows: list[dict[str, Any]], as_of: datetime) -> None:
    cutoff = as_of.astimezone(_NEPAL).date()
    latest = period(as_of)
    for row in _entries(rows):
        if row.posted_on is not None and row.posted_on > cutoff:
            raise ValueError("A freight posting falls after the ERP cutoff")
        if row.month > latest:
            raise ValueError("Freight audits require completed Kathmandu service months")


@dataclass
class _RouteCosts:
    shipments: dict[str, _FreightEntry] = field(default_factory=dict)
    postings: list[_FreightEntry] = field(default_factory=list)
    control: _FreightEntry | None = None
    related_rows: set[int] = field(default_factory=set)
    issues: set[str] = field(default_factory=set)

    @property
    def source_rows(self) -> tuple[int, ...]:
        return tuple(sorted(self.related_rows))

    @property
    def posted_cost(self) -> Decimal:
        total = Decimal(0)
        for row in self.postings:
            assert row.amount is not None
            total += row.amount if row.kind == "bill" else -row.amount
        return total

    @property
    def expected_cost(self) -> Decimal | None:
        costs = [row.amount for row in self.shipments.values() if row.amount is not None]
        if not costs or len(costs) != len(self.shipments):
            return None
        return sum(costs, Decimal(0))


def _groups(rows: list[dict[str, Any]], as_of: datetime) -> dict[_Group, _RouteCosts]:
    as_of_day = as_of.astimezone(_NEPAL).date()
    latest = period(as_of)
    groups: dict[_Group, _RouteCosts] = defaultdict(_RouteCosts)
    shipments: dict[str, _FreightEntry] = {}
    bills: dict[str, _FreightEntry] = {}
    for row in _entries(rows):
        if row.month > latest or (row.posted_on is not None and row.posted_on > as_of_day):
            continue
        group = groups[row.group]
        group.related_rows.add(row.source_row)
        if row.kind == "shipment":
            assert row.shipment_id is not None
            group.shipments[row.shipment_id] = shipments[row.shipment_id] = row
        elif row.kind == "control":
            group.control = row
        else:
            group.postings.append(row)
            if row.kind == "bill":
                assert row.posting_id is not None
                bills[row.posting_id] = row

    def mismatch(row: _FreightEntry, other: _FreightEntry, reason: str) -> None:
        for item, related in ((row, other), (other, row)):
            groups[item.group].issues.add(reason)
            groups[item.group].related_rows.add(related.source_row)

    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for key, group in groups.items():
            credited: dict[str, Decimal] = defaultdict(Decimal)
            billed: set[str] = set()
            for posting in group.postings:
                assert posting.shipment_id is not None
                shipment = shipments.get(posting.shipment_id)
                if shipment is None:
                    group.issues.add("Posting lacks an accepted shipment")
                elif shipment.group != key:
                    mismatch(
                        posting,
                        shipment,
                        "Shipment carrier, route, currency or service month does not match",
                    )
                elif posting.kind == "bill":
                    billed.add(posting.shipment_id)
                if posting.kind == "credit":
                    assert posting.bill_id and posting.posted_on and posting.amount is not None
                    bill = bills.get(posting.bill_id)
                    reason = "Credit does not match a posted bill for this shipment"
                    if bill is None:
                        group.issues.add(reason)
                    elif (
                        bill.group != key
                        or bill.shipment_id != posting.shipment_id
                        or bill.posted_on is None
                        or bill.posted_on > posting.posted_on
                    ):
                        mismatch(posting, bill, reason)
                    else:
                        credited[posting.bill_id] += posting.amount
            if set(group.shipments) - billed:
                group.issues.add("A shipment is missing its posted bill")
            for bill_id, amount in credited.items():
                billed_amount = bills[bill_id].amount
                if billed_amount is not None and amount > billed_amount:
                    group.issues.add("Matched credits exceed the original bill")
            if group.expected_cost is None:
                group.issues.add("No complete set of approved shipment costs")
            if group.control is None:
                group.issues.add("Independent freight control is missing")
            else:
                if (len(group.shipments), len(group.postings)) != (
                    group.control.shipment_count,
                    group.control.posting_count,
                ):
                    group.issues.add(
                        "Shipment or posting count differs from the independent control"
                    )
                if group.posted_cost != group.control.amount:
                    group.issues.add("Net billed freight differs from the independent control")
    return dict(groups)


def _subject(carrier: str, route: str, currency: str) -> str:
    return f"{carrier} / {route} [{currency}]"


def measurements(rows: list[dict[str, Any]], as_of: datetime) -> tuple[Measurement, ...]:
    result = []
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for (carrier, route, currency, month), group in sorted(_groups(rows, as_of).items()):
            if group.issues:
                continue
            baseline = group.expected_cost
            assert baseline is not None
            result.append(
                Measurement(
                    subject=_subject(carrier, route, currency),
                    period=month,
                    observed=group.posted_cost,
                    baseline=baseline,
                    source_rows=group.source_rows,
                )
            )
    return tuple(result)


def evaluate(
    rows: list[dict[str, Any]],
    as_of: datetime,
    filters: dict[str, str],
) -> dict[str, Any]:
    if (
        set(filters) - {"view", "carrier_id", "route_id", "currency", "month"}
        or filters.get(
            "view",
            "freight_audit",
        )
        != "freight_audit"
    ):
        raise ValueError("Choose the freight cost view and valid route filters")
    month_filter = date.fromisoformat(filters.get("month", period(as_of).isoformat()))
    if month_filter.day != 1 or month_filter > period(as_of):
        raise ValueError("Choose a completed freight service month")
    result = []
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for (carrier, route, currency, month), group in sorted(_groups(rows, as_of).items()):
            if (
                month != month_filter
                or carrier != filters.get("carrier_id", carrier)
                or route != filters.get("route_id", route)
                or currency != filters.get("currency", currency)
            ):
                continue
            expected = group.expected_cost
            result.append(
                {
                    "carrier_id": carrier,
                    "route_id": route,
                    "currency": currency,
                    "month": month.isoformat(),
                    "shipment_count": len(group.shipments),
                    "net_billed": format(group.posted_cost, "f"),
                    "approved_cost": format(expected, "f") if expected is not None else None,
                    "status": "unverified" if group.issues else "covered",
                    "issues": sorted(group.issues),
                    "source_rows": list(group.source_rows),
                }
            )
    covered = sum(item["status"] == "covered" for item in result)
    return {
        "rows": result,
        "summary": {"covered_routes": covered, "review_routes": len(result) - covered},
        "coverage": {
            "status": "complete" if covered and covered == len(result) else "partial",
            "note": "Compares net posted freight to approved cost by carrier, route and currency. "
            "Unverified routes cannot resolve a freight variance case.",
        },
    }
