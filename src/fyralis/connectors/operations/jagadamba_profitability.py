"""Contribution margins from controlled, fully allocated NPR sales postings."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from datetime import date as Date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext
from typing import Annotated, Any, Literal, Self, cast

from pydantic import Field, ValidationInfo, field_validator, model_validator

from fyralis.connectors.operations.jagadamba_sales import last_complete_month
from fyralis.foundation import Contract
from fyralis.tools import Measurement

_Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$")]
_Dimensions = tuple[str, str, str]
_DIMENSION_FIELDS = ("dealer_id", "product_id", "region_id")
_COMPONENTS = ("gross_npr", "discount_npr", "freight_npr", "credit_cost_npr", "variable_cost_npr")
_COSTS = ("freight_npr", "credit_cost_npr", "variable_cost_npr")
_CENTS = Decimal("0.01")


class ProfitabilityEntry(Contract):
    kind: Literal["sale", "return", "control"]
    dealer_id: _Identifier
    product_id: _Identifier
    region_id: _Identifier
    date: date
    posting_id: _Identifier | None = None
    order_id: _Identifier | None = None
    tonnes: Decimal
    gross_npr: Decimal
    discount_npr: Decimal | None = None
    freight_npr: Decimal | None = None
    credit_cost_npr: Decimal | None = None
    variable_cost_npr: Decimal | None = None
    posting_count: Annotated[int, Field(ge=0, le=5000)] | None = None
    target_npr_per_tonne: Decimal | None = None
    source_row: Annotated[int, Field(ge=2)]

    @field_validator("date", mode="before")
    @classmethod
    def _iso_date(cls, value: Any) -> Any:
        return date.fromisoformat(value) if isinstance(value, str) else value

    @field_validator("tonnes", *_COMPONENTS, "target_npr_per_tonne", mode="before")
    @classmethod
    def _exact_decimal(cls, value: Any) -> Any:
        if value is None or value == "":
            return None
        if type(value) not in {str, int, Decimal} or len(str(value)) > 36:
            raise ValueError("Use exact decimal amounts from the NPR export")
        try:
            parsed = Decimal(value)
        except InvalidOperation:
            raise ValueError("Use exact decimal amounts from the NPR export") from None
        if (
            not parsed.is_finite()
            or parsed.adjusted() > 20
            or cast(int, parsed.as_tuple().exponent) < -12
        ):
            raise ValueError("The amount exceeds the supported ERP precision")
        return parsed

    @field_validator("posting_id", "order_id", "posting_count", mode="before")
    @classmethod
    def _blanks(cls, value: Any, info: ValidationInfo) -> Any:
        if value == "":
            return None
        if (
            info.field_name == "posting_count"
            and isinstance(value, str)
            and len(value) <= 4
            and value.isascii()
            and value.isdecimal()
        ):
            return int(value)
        return value

    @model_validator(mode="after")
    def _posting_contract(self) -> Self:
        if self.kind == "control":
            if self.posting_id or self.order_id or self.posting_count is None or self.date.day != 1:
                raise ValueError("Use a monthly Finance control without a posting or order ID")
            if self.target_npr_per_tonne is not None and self.target_npr_per_tonne <= 0:
                raise ValueError("An approved minimum contribution target must be positive")
            return self
        if not self.posting_id or not self.order_id or self.tonnes <= 0:
            raise ValueError(
                "A posted sale or return needs its posting ID, order ID and positive tonnes"
            )
        if self.posting_count is not None or self.target_npr_per_tonne is not None:
            raise ValueError(
                "Put the period posting count and approved target on the Finance control"
            )
        gross, discount = self.gross_npr, self.discount_npr
        if self.kind == "return":
            gross = gross.copy_negate()
            if discount is not None:
                discount = discount.copy_negate()
        if gross < 0 or (discount is not None and not 0 <= discount <= gross):
            raise ValueError("Sale and return revenue and discounts must use their posted signs")
        return self

    @property
    def dimensions(self) -> _Dimensions:
        return self.dealer_id, self.product_id, self.region_id

    @property
    def month(self) -> Date:
        return self.date.replace(day=1)

    @property
    def net_tonnes(self) -> Decimal:
        return -self.tonnes if self.kind == "return" else self.tonnes


@dataclass(frozen=True)
class _PeriodGroup:
    control: ProfitabilityEntry
    postings: tuple[ProfitabilityEntry, ...]
    amounts: dict[str, Decimal | None]


def _totals(postings: tuple[ProfitabilityEntry, ...]) -> dict[str, Decimal | None]:
    output = {}
    for name in _COMPONENTS:
        amounts = tuple(getattr(row, name) for row in postings)
        output[name] = None if None in amounts else sum(amounts, Decimal(0))
    return output


def _checked_periods(entries: list[ProfitabilityEntry]) -> tuple[_PeriodGroup, ...]:
    postings = defaultdict(list)
    controls = {}
    posting_ids = set()
    source_rows = set()
    for entry in entries:
        key = entry.dimensions, entry.month
        if entry.source_row in source_rows:
            raise ValueError("Profitability source rows must be unique")
        source_rows.add(entry.source_row)
        if entry.kind == "control":
            if key in controls:
                raise ValueError("A dealer, product and region month needs one Finance control")
            controls[key] = entry
        else:
            if entry.posting_id in posting_ids:
                raise ValueError("Profitability posting IDs must be unique")
            posting_ids.add(entry.posting_id)
            postings[key].append(entry)
    if not controls or set(postings) - controls.keys():
        raise ValueError("Each posted dealer, product and region month needs its Finance control")
    groups = []
    with localcontext() as arithmetic:
        arithmetic.prec = 128
        for key, control in sorted(controls.items()):
            posted = tuple(postings[key])
            if (
                len(posted) != control.posting_count
                or sum((row.net_tonnes for row in posted), Decimal(0)) != control.tonnes
            ):
                raise ValueError(
                    f"Posted count or net tonnes differs from Finance row {control.source_row}"
                )
            amounts = _totals(posted)
            for name, amount in amounts.items():
                expected = getattr(control, name)
                if amount is None or expected is None:
                    amounts[name] = None
                elif amount != expected:
                    raise ValueError(f"Posted {name} differs from Finance row {control.source_row}")
            groups.append(_PeriodGroup(control, posted, amounts))
    return tuple(groups)


def _read(rows: list[dict[str, Any]]) -> list[ProfitabilityEntry]:
    return [ProfitabilityEntry.model_validate(row) for row in rows]


def normalize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    entries = _read(rows)
    _checked_periods(entries)
    return [entry.model_dump(mode="json") for entry in entries]


def control_total(rows: list[dict[str, Any]]) -> dict[str, Decimal]:
    """Reconcile the independently supplied signed gross sales total in NPR."""
    groups = _checked_periods(_read(rows))
    with localcontext() as arithmetic:
        arithmetic.prec = 128
        return {"NPR": sum((group.control.gross_npr for group in groups), Decimal(0))}


def period(as_of: datetime) -> date:
    return last_complete_month(as_of)


def validate_cutoff(rows: list[dict[str, Any]], as_of: datetime) -> None:
    latest = period(as_of)
    if any(date.fromisoformat(row["date"]).replace(day=1) > latest for row in rows):
        raise ValueError("Contribution evidence must cover completed Kathmandu calendar months")


def _net_and_contribution(
    amounts: dict[str, Decimal | None],
) -> tuple[Decimal | None, Decimal | None]:
    gross, discount = amounts["gross_npr"], amounts["discount_npr"]
    net = None if gross is None or discount is None else gross - discount
    costs = tuple(amounts[name] for name in _COSTS)
    contribution = (
        None
        if net is None or None in costs
        else net - sum(cast(tuple[Decimal, ...], costs), Decimal(0))
    )
    return net, contribution


def _source_rows(group: _PeriodGroup, postings: tuple[ProfitabilityEntry, ...]) -> tuple[int, ...]:
    return tuple(sorted((group.control.source_row, *(row.source_row for row in postings))))


def measurements(rows: list[dict[str, Any]], as_of: datetime) -> tuple[Measurement, ...]:
    latest = period(as_of)
    output = []
    with localcontext() as arithmetic:
        arithmetic.prec = 128
        for group in _checked_periods(_read(rows)):
            control = group.control
            target = control.target_npr_per_tonne
            _, contribution = _net_and_contribution(group.amounts)
            if (
                control.month <= latest
                and target is not None
                and control.tonnes > 0
                and contribution is not None
            ):
                output.append(
                    Measurement(
                        subject=" / ".join(control.dimensions),
                        period=control.month,
                        observed=contribution,
                        observed_divisor=control.tonnes,
                        baseline=target,
                        source_rows=_source_rows(group, group.postings),
                    )
                )
    return tuple(output)


def _display(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def evaluate(
    rows: list[dict[str, Any]], as_of: datetime, filters: dict[str, str]
) -> dict[str, Any]:
    view = filters.get("view", "contribution_margin")
    if set(filters) - {"view", *_DIMENSION_FIELDS, "order_id"} or view not in {
        "contribution_margin",
        "orders",
    }:
        raise ValueError("Choose a contribution margin or order profitability view")
    latest = period(as_of)
    details = []
    with localcontext() as arithmetic:
        arithmetic.prec = 128
        for group in _checked_periods(_read(rows)):
            control = group.control
            dimensions = dict(zip(_DIMENSION_FIELDS, control.dimensions, strict=True))
            if control.month != latest or any(
                filters.get(key, value) != value for key, value in dimensions.items()
            ):
                continue
            selected: dict[str | None, tuple[ProfitabilityEntry, ...]] = {None: group.postings}
            if view == "orders" or "order_id" in filters:
                orders = defaultdict(list)
                for posting in group.postings:
                    if filters.get("order_id", posting.order_id) == posting.order_id:
                        orders[posting.order_id].append(posting)
                selected = {key: tuple(value) for key, value in sorted(orders.items())}
            for order, postings in selected.items():
                net_tonnes = (
                    control.tonnes
                    if order is None
                    else sum((row.net_tonnes for row in postings), Decimal(0))
                )
                amounts = group.amounts
                if order is not None:
                    amounts = {
                        key: value if group.amounts[key] is not None else None
                        for key, value in _totals(postings).items()
                    }
                net, contribution = _net_and_contribution(amounts)
                margin = (
                    (contribution / net_tonnes).quantize(_CENTS, rounding=ROUND_HALF_UP)
                    if contribution is not None and net_tonnes > 0
                    else None
                )
                details.append(
                    {
                        **dimensions,
                        **({"order_id": order} if order is not None else {}),
                        "month": latest.isoformat(),
                        "net_tonnes": _display(net_tonnes),
                        "net_sales_npr": _display(net),
                        "freight_npr": _display(amounts["freight_npr"]),
                        "credit_cost_npr": _display(amounts["credit_cost_npr"]),
                        "variable_cost_npr": _display(amounts["variable_cost_npr"]),
                        "contribution_npr": _display(contribution),
                        "contribution_npr_per_tonne": _display(margin),
                        "target_npr_per_tonne": _display(control.target_npr_per_tonne),
                        "source_rows": list(_source_rows(group, postings)),
                    }
                )
    return {
        "rows": details,
        "coverage": {
            "status": "complete"
            if details and all(row["contribution_npr_per_tonne"] is not None for row in details)
            else "partial",
            "note": "Contribution uses net posted NPR sales and signed freight, credit and variable cost "
            "allocations from one controlled completed month. Comparisons require positive net "
            "tonnes and an approved positive minimum target.",
        },
    }
