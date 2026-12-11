"""Project controlled cash snapshots within one account and currency."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date as Date
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, localcontext
from typing import Annotated, Any, Literal, cast
from zoneinfo import ZoneInfo

from pydantic import Field, ValidationInfo, field_validator, model_validator

from fyralis.foundation import Contract
from fyralis.tools import Measurement

_KATHMANDU = ZoneInfo("Asia/Kathmandu")
_WINDOW = timedelta(days=30)
_Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,119}$")]
_Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
_Movement = Literal["collection", "supplier_payment", "payroll", "debt_service"]
_MOVEMENTS = {"collection", "supplier_payment", "payroll", "debt_service"}


class CashRow(Contract):
    kind: Literal["opening", "reserve", "control"] | _Movement
    account_id: _Identifier
    currency: _Currency
    snapshot_date: Date
    amount: Decimal
    source_row: Annotated[int, Field(ge=2)]
    record_id: _Identifier | None = None
    date: Date | None = None
    expected_count: Annotated[int, Field(ge=0, le=5000)] | None = None
    expected_inflow: Decimal | None = None
    expected_outflow: Decimal | None = None
    covered_through: Date | None = None

    @field_validator("snapshot_date", "date", "covered_through", mode="before")
    @classmethod
    def cash_date(cls, value: Any) -> Any:
        if value == "":
            return None
        if isinstance(value, str):
            parsed = Date.fromisoformat(value)
            if value != parsed.isoformat():
                raise ValueError("Use ISO calendar dates for cash records.")
            return parsed
        return value

    @field_validator("amount", "expected_inflow", "expected_outflow", mode="before")
    @classmethod
    def cash_amount(cls, value: Any) -> Any:
        if value in (None, ""):
            return None
        if type(value) not in {str, int, Decimal} or len(str(value)) > 36:
            raise ValueError("Use exact decimal cash amounts.")
        try:
            amount = Decimal(value)
        except InvalidOperation:
            raise ValueError("Use exact decimal cash amounts.") from None
        if (
            not amount.is_finite()
            or amount.adjusted() > 20
            or cast(int, amount.as_tuple().exponent) < -12
        ):
            raise ValueError("The cash amount is outside the supported precision.")
        return amount

    @field_validator("record_id", "expected_count", mode="before")
    @classmethod
    def blanks(cls, value: Any, info: ValidationInfo) -> Any:
        if value == "":
            return None
        if (
            info.field_name == "expected_count"
            and isinstance(value, str)
            and value.isascii()
            and value.isdigit()
            and len(value) <= 4
        ):
            return int(value)
        return value

    @model_validator(mode="after")
    def consistent(self) -> "CashRow":
        if self.snapshot_date > Date.max - _WINDOW:
            raise ValueError("The cash snapshot date must allow a 30-day forecast.")
        controls = (
            self.expected_count,
            self.expected_inflow,
            self.expected_outflow,
            self.covered_through,
        )
        if self.kind in _MOVEMENTS:
            if (
                self.record_id is None
                or self.date is None
                or self.amount <= 0
                or not self.snapshot_date < self.date <= self.snapshot_date + _WINDOW
            ):
                raise ValueError(
                    "Supply a unique outstanding cash item, a positive amount and a date "
                    "in the 30 days after the posted opening balance."
                )
        elif self.record_id is not None or self.date is not None:
            raise ValueError("Only a scheduled cash item takes an obligation ID or due date.")
        if self.kind == "control":
            if (
                self.expected_count is None
                or self.expected_inflow is None
                or self.expected_outflow is None
                or self.covered_through is None
                or self.expected_inflow < 0
                or self.expected_outflow < 0
                or self.covered_through < self.snapshot_date
            ):
                raise ValueError(
                    "Give the independent opening, gross flows, count and coverage date."
                )
        elif any(value is not None for value in controls):
            raise ValueError("Place the independent totals and horizon on the control row.")
        if self.kind == "reserve" and self.amount <= 0:
            raise ValueError("The approved cash reserve must be positive.")
        return self


_SnapshotKey = tuple[Date, str, str]


def _group(entries: Iterable[CashRow]) -> dict[_SnapshotKey, list[CashRow]]:
    groups: dict[_SnapshotKey, list[CashRow]] = defaultdict(list)
    identities = set()
    for row in entries:
        key = row.snapshot_date, row.account_id, row.currency
        # A still-outstanding obligation can reappear in a later forecast.
        # Within a snapshot it cannot be counted twice across kinds or accounts.
        identity = (
            ("movement", row.snapshot_date, row.currency, row.record_id)
            if row.record_id is not None
            else ("summary", *key, row.kind)
        )
        if identity in identities:
            raise ValueError("Duplicate cash item or account control in the same snapshot.")
        identities.add(identity)
        groups[key].append(row)
    if not groups:
        raise ValueError("The forecast export has no cash rows.")
    return dict(groups)


def normalize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    entries = [CashRow.model_validate(row) for row in rows]
    _group(entries)
    return [row.model_dump(mode="json") for row in entries]


def _groups(rows: list[dict[str, Any]]) -> dict[_SnapshotKey, list[CashRow]]:
    return _group(CashRow.model_validate(row) for row in rows)


def _local_date(as_of: datetime) -> Date:
    if as_of.utcoffset() is None:
        raise ValueError("Cash forecasts require a Kathmandu cut-off with a timezone.")
    return as_of.astimezone(_KATHMANDU).date()


def period(as_of: datetime) -> Date:
    return _local_date(as_of).replace(day=1)


def validate_cutoff(rows: list[dict[str, Any]], as_of: datetime) -> None:
    current = _local_date(as_of)
    if any(snapshot > current for snapshot, _, _ in _groups(rows)):
        raise ValueError("A cash snapshot cannot be later than its accepted export cut-off.")


def _number(amount: Decimal) -> str:
    return format(amount, "f")


def control_total(rows: list[dict[str, Any]]) -> dict[str, str]:
    groups = _groups(rows)
    latest = max(key[0] for key in groups)
    totals: dict[str, Decimal] = defaultdict(Decimal)
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for (snapshot, _, currency), entries in groups.items():
            if snapshot == latest:
                for row in entries:
                    if row.kind == "opening":
                        totals[currency] += row.amount
    if not totals:
        raise ValueError("The latest snapshot needs a posted opening balance.")
    return {currency: _number(amount) for currency, amount in sorted(totals.items())}


@dataclass(frozen=True)
class _Forecast:
    opening: Decimal
    reserve: Decimal
    inflows: Decimal
    outflows: Decimal
    close: Decimal
    minimum: Decimal
    minimum_date: Date
    source_rows: tuple[int, ...]
    schedule: tuple[dict[str, Any], ...]


def _project(snapshot: Date, rows: list[CashRow]) -> _Forecast | str:
    opening = next((row for row in rows if row.kind == "opening"), None)
    reserve = next((row for row in rows if row.kind == "reserve"), None)
    control = next((row for row in rows if row.kind == "control"), None)
    if opening is None or reserve is None or control is None:
        return "A posted opening balance, approved reserve or independent control is missing."
    assert control.covered_through is not None
    if control.covered_through < snapshot + _WINDOW:
        return "The independent cash control does not cover all 30 days."
    movements: dict[Date, list[CashRow]] = defaultdict(list)
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        inflow = outflow = Decimal(0)
        for row in rows:
            if row.kind == "collection":
                inflow += row.amount
            elif row.kind in _MOVEMENTS:
                outflow += row.amount
            else:
                continue
            assert row.date is not None
            movements[row.date].append(row)
        if (opening.amount, inflow, outflow, sum(map(len, movements.values()))) != (
            control.amount,
            control.expected_inflow,
            control.expected_outflow,
            control.expected_count,
        ):
            return "Cash posting amounts or counts do not match the independent control."

        minimum = balance = opening.amount
        minimum_date = snapshot
        support = {opening.source_row, reserve.source_row, control.source_row}
        schedule = []
        for day, entries in sorted(movements.items()):
            support.update(row.source_row for row in entries)
            incoming = sum((row.amount for row in entries if row.kind == "collection"), Decimal(0))
            outgoing = sum((row.amount for row in entries if row.kind != "collection"), Decimal(0))
            trough = balance - outgoing
            balance = trough + incoming
            if trough < minimum:
                minimum = trough
                minimum_date = day
            schedule.append(
                {
                    "account_id": opening.account_id,
                    "currency": opening.currency,
                    "date": day.isoformat(),
                    "inflows": _number(incoming),
                    "outflows": _number(outgoing),
                    "minimum_balance": _number(trough),
                    "closing_balance": _number(balance),
                    "source_rows": sorted(support),
                }
            )
    return _Forecast(
        opening.amount,
        reserve.amount,
        inflow,
        outflow,
        balance,
        minimum,
        minimum_date,
        tuple(sorted(support)),
        tuple(schedule),
    )


def measurements(rows: list[dict[str, Any]], as_of: datetime) -> tuple[Measurement, ...]:
    today = _local_date(as_of)
    groups = _groups(rows)
    cutoffs: dict[Date, Date] = {}
    for snapshot, _, _ in groups:
        if snapshot < today:
            month = snapshot.replace(day=1)
            cutoffs[month] = max(snapshot, cutoffs.get(month, snapshot))
    cutoffs[period(as_of)] = today
    results = []
    for (snapshot, account, currency), entries in sorted(groups.items()):
        month = snapshot.replace(day=1)
        if snapshot != cutoffs.get(month):
            continue
        forecast = _project(snapshot, entries)
        if isinstance(forecast, _Forecast):
            results.append(
                Measurement(
                    subject=f"{account}/{currency}",
                    period=month,
                    observed=forecast.minimum,
                    baseline=forecast.reserve,
                    source_rows=forecast.source_rows,
                )
            )
    return tuple(results)


def evaluate(
    rows: list[dict[str, Any]], as_of: datetime, filters: dict[str, str]
) -> dict[str, Any]:
    view = filters.get("view", "cash_forecast")
    if set(filters) - {"view", "account_id", "currency"} or view not in {
        "cash_forecast",
        "cash_schedule",
    }:
        raise ValueError("Choose the cash forecast, cash schedule, account or currency.")
    current = _local_date(as_of)
    groups = _groups(rows)
    accounts = {
        (account, currency): snapshot
        for snapshot, account, currency in sorted(groups)
        if snapshot <= current
        and account == filters.get("account_id", account)
        and currency == filters.get("currency", currency)
    }
    data: list[dict[str, Any]] = []
    daily: list[dict[str, Any]] = []
    for (account, currency), latest in sorted(accounts.items()):
        row = {"account_id": account, "currency": currency, "snapshot_date": current.isoformat()}
        entries = groups.get((current, account, currency), [])
        if not entries:
            data.append(
                {
                    **row,
                    "status": "partial",
                    "source_rows": [],
                    "note": "This account has no snapshot at the selected cut-off.",
                    "last_available_date": latest.isoformat(),
                }
            )
            continue
        forecast = _project(current, entries)
        if isinstance(forecast, str):
            data.append(
                {
                    **row,
                    "status": "partial",
                    "note": forecast,
                    "source_rows": sorted(item.source_row for item in entries),
                }
            )
            continue
        data.append(
            {
                **row,
                "status": "complete",
                "horizon_end": (current + _WINDOW).isoformat(),
                "opening_balance": _number(forecast.opening),
                "reserve": _number(forecast.reserve),
                "projected_inflows": _number(forecast.inflows),
                "projected_outflows": _number(forecast.outflows),
                "closing_balance": _number(forecast.close),
                "minimum_balance": _number(forecast.minimum),
                "minimum_date": forecast.minimum_date.isoformat(),
                "source_rows": list(forecast.source_rows),
            }
        )
        daily.extend(forecast.schedule)
    complete = sum(row["status"] == "complete" for row in data)
    return {
        "rows": daily if view == "cash_schedule" else data,
        "summary": {
            "accounts": len(data),
            "complete_accounts": complete,
            "horizon_days": _WINDOW.days,
        },
        "coverage": {
            "status": "complete" if data and complete == len(data) else "partial",
            "source_rows": sorted({locator for row in data for locator in row["source_rows"]}),
            "note": (
                "Projected for 30 days after the accepted Kathmandu close using outstanding "
                "collections and obligations. Same-day outflows are applied first. "
                "Accounts without complete controls have no reserve comparison."
            ),
        },
    }
