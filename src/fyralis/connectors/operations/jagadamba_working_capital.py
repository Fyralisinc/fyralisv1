"""Measure controlled month-end stock value against approved plant/SKU ceilings."""

from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, localcontext
from typing import Annotated, Any, Literal, cast
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract
from fyralis.tools import Measurement

_NEPAL = ZoneInfo("Asia/Kathmandu")
_DORMANT_DAYS = 90
_Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,69}$")]


def period(as_of: datetime) -> date:
    if as_of.utcoffset() is None:
        raise ValueError("Working capital requires a timezone-aware source cutoff.")
    first_of_month = as_of.astimezone(_NEPAL).date().replace(day=1)
    return (first_of_month - timedelta(days=1)).replace(day=1)


def _month_end(month: date) -> date:
    return month.replace(day=monthrange(month.year, month.month)[1])


class CapitalRow(Contract):
    record_type: Literal["stock", "control"]
    plant_id: _Identifier
    sku: _Identifier
    month: date
    carrying_value_npr: Decimal
    holding_limit_npr: Decimal | None = None
    last_outbound_on: date | None = None
    source_row: Annotated[int, Field(ge=2)]

    @field_validator("month", "last_outbound_on", mode="before")
    @classmethod
    def parse_date(cls, value: Any) -> Any:
        if value == "":
            return None
        return date.fromisoformat(value) if isinstance(value, str) else value

    @field_validator("carrying_value_npr", "holding_limit_npr", mode="before")
    @classmethod
    def exact_value(cls, value: Any) -> Any:
        if value is None or value == "":
            return None
        if type(value) not in {str, int, Decimal} or len(str(value)) > 36:
            raise ValueError("Use exact finite NPR valuations.")
        try:
            amount = Decimal(value)
        except InvalidOperation:
            raise ValueError("Use exact finite NPR valuations.") from None
        if (
            not amount.is_finite()
            or amount < 0
            or amount.adjusted() > 20
            or cast(int, amount.as_tuple().exponent) < -9
        ):
            raise ValueError("Inventory valuation is outside the supported NPR precision.")
        return amount

    @model_validator(mode="after")
    def validate_record(self) -> "CapitalRow":
        if self.month.day != 1:
            raise ValueError("Represent a stock month by its first date.")
        if self.record_type == "control":
            if not self.holding_limit_npr or self.last_outbound_on is not None:
                raise ValueError("Use a positive approved holding ceiling on each Finance control.")
        elif self.holding_limit_npr is not None:
            raise ValueError("Only a Finance control may supply an approved holding ceiling.")
        elif self.last_outbound_on is not None and self.last_outbound_on > _month_end(self.month):
            raise ValueError("An outbound movement cannot occur after its stock month.")
        return self


def _records(rows: list[dict[str, Any]]) -> list[CapitalRow]:
    records = [CapitalRow.model_validate(row) for row in rows]
    if not any(row.record_type == "stock" for row in records):
        raise ValueError("The working-capital export requires at least one month-end stock row.")
    keys = {(row.plant_id, row.sku, row.month, row.record_type) for row in records}
    if len(keys) != len(records) or len({row.source_row for row in records}) != len(records):
        raise ValueError("Use one stock and one Finance control per plant, SKU and month.")
    return records


def normalize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row.model_dump(mode="json") for row in _records(rows)]


def control_total(rows: list[dict[str, Any]]) -> dict[str, str]:
    """Sum closing valuations for comparison with independent monthly Finance totals."""
    totals: dict[date, Decimal] = {}
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for row in _records(rows):
            if row.record_type == "stock":
                totals[row.month] = totals.get(row.month, Decimal(0)) + row.carrying_value_npr
    return {month.isoformat(): format(value, "f") for month, value in sorted(totals.items())}


def validate_cutoff(rows: list[dict[str, Any]], as_of: datetime) -> None:
    latest = period(as_of)
    if any(row.month > latest for row in _records(rows)):
        raise ValueError("Working-capital values must cover completed Kathmandu calendar months.")


def _by_subject(rows: list[dict[str, Any]]) -> dict[tuple[str, str, date], dict[str, CapitalRow]]:
    subjects: dict[tuple[str, str, date], dict[str, CapitalRow]] = {}
    for row in _records(rows):
        subjects.setdefault((row.plant_id, row.sku, row.month), {})[row.record_type] = row
    return subjects


def _matched(
    stock: CapitalRow | None,
    control: CapitalRow | None,
) -> bool:
    return (
        stock is not None
        and control is not None
        and stock.carrying_value_npr == control.carrying_value_npr
    )


def measurements(rows: list[dict[str, Any]], as_of: datetime) -> tuple[Measurement, ...]:
    latest = period(as_of)
    result = []
    for (plant, sku, month), sides in sorted(_by_subject(rows).items()):
        stock = sides.get("stock")
        control = sides.get("control")
        if month > latest or not _matched(stock, control):
            continue
        assert stock is not None and control is not None and control.holding_limit_npr is not None
        result.append(
            Measurement(
                subject=f"{plant}|{sku}",
                period=month,
                observed=stock.carrying_value_npr,
                baseline=control.holding_limit_npr,
                source_rows=tuple(sorted((stock.source_row, control.source_row))),
            )
        )
    return tuple(result)


def evaluate(
    rows: list[dict[str, Any]], as_of: datetime, filters: dict[str, str]
) -> dict[str, Any]:
    if (
        set(filters) - {"view", "plant_id", "sku"}
        or filters.get("view", "inventory_capital") != "inventory_capital"
    ):
        raise ValueError("Choose the inventory capital view or filter by plant and SKU.")
    latest = period(as_of)
    close = _month_end(latest)
    records: list[dict[str, Any]] = []
    total = Decimal(0)
    dormant = Decimal(0)
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for (plant, sku, month), sides in sorted(_by_subject(rows).items()):
            if (
                month != latest
                or plant != filters.get("plant_id", plant)
                or sku != filters.get("sku", sku)
            ):
                continue
            stock = sides.get("stock")
            control = sides.get("control")
            record = {
                "plant_id": plant,
                "sku": sku,
                "month": month.isoformat(),
                "source_rows": sorted(row.source_row for row in sides.values()),
            }
            if not _matched(stock, control):
                record["coverage"] = (
                    "missing_stock"
                    if stock is None
                    else "missing_control"
                    if control is None
                    else "valuation_conflict"
                )
                records.append(record)
                continue
            assert (
                stock is not None and control is not None and control.holding_limit_npr is not None
            )
            value = stock.carrying_value_npr
            total += value
            age = (
                (close - stock.last_outbound_on).days
                if stock.last_outbound_on is not None
                else None
            )
            is_dormant = (age >= _DORMANT_DAYS and value > 0) if age is not None else None
            if is_dormant:
                dormant += value
            records.append(
                {
                    **record,
                    "coverage": "complete",
                    "carrying_value_npr": format(value, "f"),
                    "holding_limit_npr": format(control.holding_limit_npr, "f"),
                    "excess_at_approved_ceiling_npr": format(
                        max(Decimal(0), value - control.holding_limit_npr), "f"
                    ),
                    "days_since_outbound": age,
                    "dormant_stock": is_dormant,
                    "last_outbound_on": stock.last_outbound_on.isoformat()
                    if stock.last_outbound_on
                    else None,
                }
            )
    return {
        "rows": records,
        "summary": {
            "month": latest.isoformat(),
            "matched_stock_value_npr": format(total, "f"),
            "stock_value_with_no_outbound_in_90_days_npr": format(dormant, "f"),
            "source_rows": sorted(
                row
                for record in records
                if record["coverage"] == "complete"
                for row in record["source_rows"]
            ),
        },
        "coverage": {
            "status": "complete"
            if records and all(row["coverage"] == "complete" for row in records)
            else "partial",
            "note": "Stock values need a matching closing balance and Finance control. "
            "Dormancy also requires a recorded last outbound date.",
        },
    }
