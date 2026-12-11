"""Reconcile monthly dealer sales postings and furnish paired net-tonnage measurements."""

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, localcontext
from typing import Annotated, Any, Literal, cast
from zoneinfo import ZoneInfo

from pydantic import Field, ValidationInfo, field_validator, model_validator

from fyralis.foundation import Contract
from fyralis.tools import Measurement

_NEPAL = ZoneInfo("Asia/Kathmandu")
_Dealer = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$")]


class SalesEntry(Contract):
    kind: Literal["sale", "return", "control"]
    dealer_id: _Dealer
    date: date
    tonnes: Decimal
    posting_id: _Dealer | None
    posting_count: Annotated[int, Field(ge=0, le=5000)] | None
    source_row: Annotated[int, Field(ge=2)]

    @field_validator("date", mode="before")
    @classmethod
    def iso_date(cls, value: Any) -> Any:
        return date.fromisoformat(value) if isinstance(value, str) else value

    @field_validator("tonnes", mode="before")
    @classmethod
    def exact_amount(cls, value: Any) -> Any:
        if type(value) not in {str, int, Decimal} or len(str(value)) > 36:
            raise ValueError("Use exact posted metric tonnes.")
        try:
            amount = Decimal(value)
        except InvalidOperation:
            raise ValueError("Use exact posted metric tonnes.") from None
        if (
            not amount.is_finite()
            or amount.adjusted() > 20
            or cast(int, amount.as_tuple().exponent) < -12
        ):
            raise ValueError("Posted tonnes are outside the supported precision.")
        return amount

    @field_validator("posting_id", "posting_count", mode="before")
    @classmethod
    def blanks(cls, value: Any, info: ValidationInfo) -> Any:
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
    def check_kind(self) -> "SalesEntry":
        if self.kind == "control":
            if self.posting_id or self.posting_count is None or self.date.day != 1:
                raise ValueError(
                    "Use one independently counted control per dealer and calendar month."
                )
        elif not self.posting_id or self.posting_count is not None or self.tonnes <= 0:
            raise ValueError("Sales and returns require a posting ID and positive tonnes.")
        return self


def _periods(rows: list[dict[str, Any]]) -> dict[tuple[str, date], tuple[Decimal, tuple[int, ...]]]:
    postings = defaultdict(list)
    controls = {}
    identities = set()
    for fields in rows:
        entry = SalesEntry.model_validate(fields)
        key = entry.dealer_id, entry.date.replace(day=1)
        identity = (entry.dealer_id, entry.posting_id) if entry.posting_id else key
        if identity in identities:
            raise ValueError("The export contains a duplicate sales posting or monthly control.")
        identities.add(identity)
        if entry.kind == "control":
            controls[key] = entry
        else:
            postings[key].append(entry)
    if not controls or set(postings) - set(controls):
        raise ValueError("Each dealer month with postings needs its independent control.")
    result = {}
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for key, control in controls.items():
            rows_for_month = postings[key]
            net = sum(
                (row.tonnes if row.kind == "sale" else -row.tonnes for row in rows_for_month),
                Decimal(0),
            )
            if net != control.tonnes or len(rows_for_month) != control.posting_count:
                raise ValueError(
                    f"Sales posting amount or count differs from ERP control row {control.source_row}."
                )
            result[key] = (
                net,
                tuple(sorted([control.source_row, *(row.source_row for row in rows_for_month)])),
            )
    return result


def normalize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    _periods(rows)
    return [SalesEntry.model_validate(row).model_dump(mode="json") for row in rows]


def control_total(rows: list[dict[str, Any]]) -> dict[str, str]:
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        return {"t": format(sum((item[0] for item in _periods(rows).values()), Decimal(0)), "f")}


def last_complete_month(as_of: datetime) -> date:
    return (as_of.astimezone(_NEPAL).date().replace(day=1) - timedelta(days=1)).replace(day=1)


def validate_cutoff(rows: list[dict[str, Any]], as_of: datetime) -> None:
    if any(
        date.fromisoformat(row["date"]).replace(day=1) > last_complete_month(as_of) for row in rows
    ):
        raise ValueError("Sales evidence must cover completed Kathmandu calendar months.")


def measurements(rows: list[dict[str, Any]], as_of: datetime) -> tuple[Measurement, ...]:
    periods = _periods(rows)
    latest = last_complete_month(as_of)
    result = []
    for (dealer, month), (observed, locators) in sorted(periods.items()):
        if month > latest or month.year <= 1:
            continue
        previous = periods.get((dealer, month.replace(year=month.year - 1)))
        if previous is not None:
            baseline, prior_rows = previous
            result.append(
                Measurement(
                    subject=dealer,
                    period=month,
                    observed=observed,
                    baseline=baseline,
                    source_rows=tuple(sorted((*locators, *prior_rows))),
                )
            )
    return tuple(result)


def evaluate(
    rows: list[dict[str, Any]], as_of: datetime, filters: dict[str, str]
) -> dict[str, Any]:
    if (
        set(filters) - {"view", "dealer_id"}
        or filters.get("view", "dealer_sales") != "dealer_sales"
    ):
        raise ValueError("Choose the dealer sales view or a dealer filter.")
    latest = last_complete_month(as_of)
    comparisons = [
        {
            "dealer_id": item.subject,
            "month": item.period.isoformat(),
            "net_t": format(item.observed, "f"),
            "prior_year_t": format(item.baseline, "f"),
            "source_rows": list(item.source_rows),
        }
        for item in measurements(rows, as_of)
        if item.period == latest and item.subject == filters.get("dealer_id", item.subject)
    ]
    return {
        "rows": comparisons,
        "coverage": {
            "status": "complete" if comparisons else "partial",
            "note": "Compares controlled net sales in the latest complete month with the same month last year.",
        },
    }
