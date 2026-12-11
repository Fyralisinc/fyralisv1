"""Jagadamba landed costs, comparable suppliers, and purchase variance."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext
from typing import Any
from zoneinfo import ZoneInfo

from fyralis.tools import Measurement
from fyralis.tools import canonical_json

_BUSINESS_ZONE = ZoneInfo("Asia/Kathmandu")
_CENTS = Decimal("0.01")
_TONNE = Decimal(1000)
_KEYS = ("plant_id", "material_id", "grade", "month")
_FILTERS = frozenset((*_KEYS, "supplier_id", "price_threshold_pct", "volume_threshold_pct"))
_COMMON = frozenset(
    {
        "record_type",
        "row_id",
        "source_row",
        "posted_at",
        "plant_id",
        "shipment_id",
        "currency",
        "fx_rate_to_npr",
        "amount",
    }
)
_PURCHASE = frozenset(
    {"supplier_id", "material_id", "grade", "quantity", "unit", "recoverable_credit"}
)
_FIELDS = _COMMON | _PURCHASE | {"allocation_tonnes"}
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}")
_GroupKey = tuple[str, str, str, str, str]


def _identifier(value: object, label: str, *, required: bool = True) -> str:
    if value in (None, "") and not required:
        return ""
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"Use a valid {label}")
    return value


def _number(value: object, label: str, *, minimum: Decimal | None = None) -> Decimal:
    if isinstance(value, bool) or len(str(value)) > 45:
        raise ValueError(f"Use a bounded decimal for {label}")
    try:
        number = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError(f"Use a decimal for {label}") from error
    if (
        not number.is_finite()
        or number.adjusted() > 15
        or int(number.as_tuple().exponent) < -9
        or (minimum is not None and number < minimum)
    ):
        raise ValueError(f"Use an allowed decimal for {label}")
    return number


def _timestamp(value: object) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Use a purchase posting timestamp with a timezone offset")
    return value


def _source_row(value: object) -> int:
    if not (
        type(value) is int or (isinstance(value, str) and value.isascii() and value.isdecimal())
    ):
        raise ValueError("Use a positive original source row")
    row = int(str(value))
    if not 2 <= row <= 1_048_576:
        raise ValueError("Use an original data row after the header")
    return row


def _applicable(row: dict[str, Any], *, excluded: frozenset[str]) -> None:
    if any(row.get(name) not in (None, "") for name in excluded):
        raise ValueError("The purchase and freight record types use different fields")


def normalize(rows: list[dict[str, object]]) -> list[dict[str, Any]]:
    """Validate a complete ERP revision and preserve its exact original row locators."""
    parsed: list[dict[str, Any]] = []
    record_ids: set[str] = set()
    physical_rows: set[int] = set()
    for raw in rows:
        if set(raw) - _FIELDS:
            raise ValueError("Unexpected procurement export column")
        kind = raw.get("record_type")
        if kind not in ("purchase", "freight"):
            raise ValueError("Every procurement row must be a purchase or freight record")
        row_id = _identifier(raw.get("row_id"), "ERP line or charge ID")
        source_row = _source_row(raw.get("source_row"))
        if row_id in record_ids or source_row in physical_rows:
            raise ValueError("ERP record IDs and original rows must be unique in a revision")
        record_ids.add(row_id)
        physical_rows.add(source_row)
        currency = raw.get("currency")
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError("Use an uppercase three-letter currency for procurement costs")
        fx_value = raw.get("fx_rate_to_npr")
        fx = _number(fx_value, "NPR exchange rate") if fx_value not in (None, "") else None
        if (fx is not None and fx <= 0) or (currency == "NPR" and fx not in (None, 1)):
            raise ValueError("Exchange rates must be positive and NPR must have a 1:1 rate")
        fx = Decimal(1) if currency == "NPR" else fx
        amount = _number(raw.get("amount"), "extended amount", minimum=Decimal(0))
        row: dict[str, Any] = {
            "record_type": kind,
            "row_id": row_id,
            "source_row": source_row,
            "posted_at": _timestamp(raw.get("posted_at")).isoformat(),
            "plant_id": _identifier(raw.get("plant_id"), "plant ID"),
            "shipment_id": _identifier(
                raw.get("shipment_id"), "shipment ID", required=kind == "freight"
            ),
            "currency": currency,
            "fx_rate_to_npr": str(fx) if fx is not None else None,
            "amount": str(amount),
        }
        if kind == "freight":
            _applicable(raw, excluded=_PURCHASE)
            basis = raw.get("allocation_tonnes")
            row["allocation_tonnes"] = (
                str(_number(basis, "approved freight allocation tonnes", minimum=Decimal(0)))
                if basis not in (None, "")
                else None
            )
        else:
            _applicable(raw, excluded=frozenset({"allocation_tonnes"}))
            quantity = _number(raw.get("quantity"), "purchase quantity")
            unit = raw.get("unit")
            if quantity <= 0 or unit not in ("t", "kg"):
                raise ValueError("Use positive comparable purchase quantities in t or kg")
            raw_credit = raw.get("recoverable_credit")
            credit = _number(
                raw_credit if raw_credit not in (None, "") else "0",
                "recoverable credit",
                minimum=Decimal(0),
            )
            if credit > amount:
                raise ValueError("Recoverable credit exceeds the extended purchase amount")
            row.update(
                supplier_id=_identifier(raw.get("supplier_id"), "supplier ID"),
                material_id=_identifier(raw.get("material_id"), "material ID"),
                grade=_identifier(raw.get("grade"), "material grade", required=False),
                unit=unit,
                quantity=str(quantity),
                recoverable_credit=str(credit),
            )
        parsed.append(row)
    if not parsed:
        raise ValueError("An ERP procurement export must contain data rows")
    return parsed


def control_total(rows: list[dict[str, Any]]) -> Decimal | None:
    """Gross extended purchase amount in NPR, before freight and credits."""
    purchases = [row for row in rows if row["record_type"] == "purchase"]
    if any(row["fx_rate_to_npr"] is None for row in purchases):
        return None
    with localcontext() as context:
        context.prec = 128
        return sum(
            (Decimal(row["amount"]) * Decimal(row["fx_rate_to_npr"]) for row in purchases),
            Decimal(0),
        )


def _tonnes(row: dict[str, Any]) -> Decimal:
    supplied = Decimal(row["quantity"])
    return supplied / _TONNE if row["unit"] == "kg" else supplied


def _sources(rows: list[dict[str, Any]]) -> set[int]:
    return {row["source_row"] for row in rows}


def _shown(value: Decimal | None) -> str | None:
    if value is None:
        return None
    rounded = value.quantize(_CENTS, rounding=ROUND_HALF_UP)
    return f"{abs(rounded) if rounded == 0 else rounded:f}"


def _scalar(value: Decimal) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _finding(
    category: str,
    identity: tuple[str, ...],
    description: str,
    rows: set[int],
    amount: Decimal | None = None,
) -> dict[str, Any]:
    suffix = hashlib.sha256(canonical_json([category, *identity]).encode()).hexdigest()[:24]
    return {
        "key": f"procurement:{category}:{suffix}",
        "category": category,
        "description": description,
        "severity": "review",
        "amount": _shown(amount),
        "unit": "%" if amount is not None else None,
        "source_rows": sorted(rows),
    }


@dataclass
class _LandedLine:
    purchase: dict[str, Any]
    tonnes: Decimal
    cost: Decimal | None
    references: set[int]
    issues: list[dict[str, Any]]


def _landed_rows(visible: list[dict[str, Any]]) -> tuple[list[_LandedLine], list[dict[str, Any]]]:
    shipments: dict[tuple[str, str], list[_LandedLine]] = defaultdict(list)
    freight: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    lines: list[_LandedLine] = []
    orphan_charges = []
    for row in visible:
        shipment = (row["plant_id"], row["shipment_id"])
        if row["record_type"] == "freight":
            freight[shipment].append(row)
            continue
        cost = None
        issues = []
        if row["fx_rate_to_npr"] is not None:
            net = Decimal(row["amount"]) - Decimal(row["recoverable_credit"])
            cost = net * Decimal(row["fx_rate_to_npr"])
        else:
            issues.append(
                _finding(
                    "missing_fx",
                    (row["row_id"],),
                    f"Purchase {row['row_id']} needs a confirmed {row['currency']} to NPR rate.",
                    {row["source_row"]},
                )
            )
        if not row["grade"]:
            issues.append(
                _finding(
                    "missing_grade",
                    (row["row_id"],),
                    f"Purchase {row['row_id']} needs a confirmed material grade.",
                    {row["source_row"]},
                )
            )
            cost = None
        line = _LandedLine(row, _tonnes(row), cost, {row["source_row"]}, issues)
        lines.append(line)
        if shipment[1]:
            shipments[shipment].append(line)

    for shipment, charges in freight.items():
        members = shipments[shipment]
        tonnes = sum((line.tonnes for line in members), Decimal(0))
        references = _sources(charges) | {line.purchase["source_row"] for line in members}
        can_allocate = tonnes > 0 and all(
            charge["allocation_tonnes"] is not None
            and Decimal(charge["allocation_tonnes"]) == tonnes
            and charge["fx_rate_to_npr"] is not None
            for charge in charges
        )
        if not can_allocate:
            issue = _finding(
                "unallocatable_freight",
                shipment,
                f"Shipment {shipment[1]} needs matched purchase tonnes, approved freight totals "
                "and exchange rates before its cost can be compared.",
                references,
            )
            for line in members:
                line.cost = None
                line.references |= references
                line.issues.append(issue)
            if not members:
                orphan_charges.append({**issue, "plant_id": shipment[0]})
            continue
        total = sum(
            (Decimal(charge["amount"]) * Decimal(charge["fx_rate_to_npr"]) for charge in charges),
            Decimal(0),
        )
        for line in members:
            line.references |= references
            if line.cost is not None:
                line.cost += total * line.tonnes / tonnes
    return lines, orphan_charges


@dataclass
class _Group:
    key: _GroupKey
    tonnes: Decimal
    cost: Decimal | None
    references: set[int]
    issues: list[dict[str, Any]]

    @property
    def price(self) -> Decimal | None:
        return None if self.cost is None else self.cost / self.tonnes

    def display(self) -> dict[str, Any]:
        return {
            **dict(zip((*_KEYS, "supplier_id"), self.key, strict=True)),
            "quantity_t": _scalar(self.tonnes),
            "landed_cost_npr": _shown(self.cost),
            "unit_cost_npr_per_t": _shown(self.price),
            "source_rows": sorted(self.references),
            "complete": self.cost is not None,
        }


def _groups(lines: list[_LandedLine]) -> dict[_GroupKey, _Group]:
    grouped: dict[_GroupKey, list[_LandedLine]] = defaultdict(list)
    for line in lines:
        row = line.purchase
        month = _timestamp(row["posted_at"]).astimezone(_BUSINESS_ZONE).strftime("%Y-%m")
        grouped[
            (row["plant_id"], row["material_id"], row["grade"], month, row["supplier_id"])
        ].append(line)
    return {
        key: _Group(
            key,
            sum((line.tonnes for line in members), Decimal(0)),
            sum((line.cost for line in members if line.cost is not None), Decimal(0))
            if all(line.cost is not None for line in members)
            else None,
            set().union(*(line.references for line in members)),
            [issue for line in members for issue in line.issues],
        )
        for key, members in grouped.items()
    }


def comparison_period(as_of: datetime) -> date:
    return (as_of.astimezone(_BUSINESS_ZONE).date().replace(day=1) - timedelta(days=1)).replace(
        day=1
    )


def price_measurements(rows: list[dict[str, Any]], as_of: datetime) -> tuple[Measurement, ...]:
    """Expose the existing landed-cost totals and weights from comparable closed months."""
    latest = comparison_period(as_of)
    visible = [row for row in rows if _timestamp(row["posted_at"]) <= as_of]
    result = []
    with localcontext() as context:
        context.prec = 128
        lines, orphan_charges = _landed_rows(visible)
        groups = _groups(lines)
        orphan_rows = {row for issue in orphan_charges for row in issue["source_rows"]}
        affected = {
            (
                row["plant_id"],
                _timestamp(row["posted_at"]).astimezone(_BUSINESS_ZONE).strftime("%Y-%m"),
            )
            for row in visible
            if row["source_row"] in orphan_rows
        }
        for (plant, material, grade, label, supplier), group in sorted(groups.items()):
            period = date.fromisoformat(label + "-01")
            if period > latest or period.year <= 1 or group.cost is None:
                continue
            prior_label = period.replace(year=period.year - 1).strftime("%Y-%m")
            prior = groups.get((plant, material, grade, prior_label, supplier))
            if (
                prior is None
                or prior.cost is None
                or (plant, label) in affected
                or (plant, prior_label) in affected
            ):
                continue
            result.append(
                Measurement(
                    subject=" / ".join((supplier, plant, material, grade)),
                    period=period,
                    observed=group.cost,
                    baseline=prior.cost,
                    observed_divisor=group.tonnes,
                    baseline_divisor=prior.tonnes,
                    source_rows=tuple(sorted(group.references | prior.references)),
                )
            )
    return tuple(result)


def _previous_month(month: str) -> str:
    year, number = map(int, month.split("-"))
    return f"{year:04d}-{number - 1:02d}" if number > 1 else f"{year - 1:04d}-12"


def _change(previous: Decimal | None, current: Decimal | None) -> Decimal | None:
    if previous is None or current is None or previous == 0:
        return None
    return (current - previous) * 100 / previous


def _trend(
    group: _Group,
    previous: _Group,
    thresholds: dict[str, Decimal],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    current_cost, previous_cost = group.price, previous.price
    change = {
        "price": _change(previous_cost, current_cost),
        "volume": _change(previous.tonnes, group.tonnes),
    }
    references = group.references | previous.references
    result = {
        **dict(zip((*_KEYS, "supplier_id"), group.key, strict=True)),
        "prior_month": previous.key[3],
        "source_rows": sorted(references),
        **{f"{name}_change_pct": _shown(delta) for name, delta in change.items()},
    }
    findings = []
    for name, delta in change.items():
        if name not in thresholds or delta is None or abs(delta) < thresholds[name] or delta == 0:
            continue
        direction = "increase" if delta > 0 else "decrease"
        findings.append(
            _finding(
                f"{name}_{direction}",
                group.key,
                f"{group.key[4]} purchase {name} {direction} reached the approved monthly "
                "threshold.",
                references,
                delta,
            )
        )
    return result, findings


def evaluate(
    rows: list[dict[str, Any]],
    as_of: datetime,
    filters: dict[str, str],
) -> dict[str, Any]:
    """Calculate from visible accepted ERP lines. No writes or model calls occur here."""
    if set(filters) - _FILTERS:
        raise ValueError("Use supported procurement filters")
    cutoff = _timestamp(as_of)
    if "month" in filters and not re.fullmatch(r"\d{4}-(?:0[1-9]|1[0-2])", filters["month"]):
        raise ValueError("Select a month in YYYY-MM format")
    thresholds = {
        name: _number(filters[key], key, minimum=Decimal(0))
        for name in ("price", "volume")
        if (key := f"{name}_threshold_pct") in filters
    }
    visible = [row for row in rows if _timestamp(row["posted_at"]) <= cutoff]
    with localcontext() as context:
        context.prec = 128
        return _evaluate(visible, filters, thresholds)


def _evaluate(
    visible: list[dict[str, Any]],
    filters: dict[str, str],
    thresholds: dict[str, Decimal],
) -> dict[str, Any]:
    lines, orphan_charges = _landed_rows(visible)
    all_groups = _groups(lines)
    selected = [
        group
        for key, group in sorted(all_groups.items())
        if all(
            filters.get(name, value) == value
            for name, value in zip((*_KEYS, "supplier_id"), key, strict=True)
        )
    ]
    peers: dict[tuple[str, ...], list[_Group]] = defaultdict(list)
    trends = []
    findings: dict[str, dict[str, Any]] = {}
    for group in selected:
        peers[group.key[:4]].append(group)
        for issue in group.issues:
            findings[issue["key"]] = issue
        plant, material, grade, month, supplier = group.key
        previous = all_groups.get((plant, material, grade, _previous_month(month), supplier))
        if previous is not None:
            trend, exceptions = _trend(group, previous, thresholds)
            trends.append(trend)
            findings.update((finding["key"], finding) for finding in exceptions)
    for issue in orphan_charges:
        if "plant_id" not in filters or filters["plant_id"] == issue["plant_id"]:
            findings[issue["key"]] = {
                key: value for key, value in issue.items() if key != "plant_id"
            }

    comparisons = []
    for key, candidates in peers.items():
        complete = all(candidate.price is not None and candidate.key[2] for candidate in candidates)
        if complete:
            candidates.sort(key=lambda group: (group.price or Decimal(0), group.key[4]))
        comparisons.append(
            {
                **dict(zip(_KEYS, key, strict=True)),
                "suppliers": [group.display() for group in candidates],
                "complete": complete,
                "source_rows": sorted(set().union(*(group.references for group in candidates))),
            }
        )
    invalid = [group for group in selected if group.cost is None]
    missing_rows = set().union(*(group.references for group in invalid))
    for issue in orphan_charges:
        if issue["key"] in findings:
            missing_rows.update(issue["source_rows"])
    references = set().union(*(group.references for group in selected), missing_rows)
    for trend in trends:
        references.update(trend["source_rows"])
    status = "partial" if missing_rows else "complete" if selected else "unavailable"
    reason = (
        "Some costs are withheld until freight, currency, or grade can be verified."
        if status == "partial"
        else "No accepted purchase lines match the selected scope."
        if not selected
        else None
    )
    displays = [group.display() for group in selected]
    return {
        "summary": "Monthly landed cost in NPR per tonne, weighted by purchased quantity. "
        "Supplier comparisons use the same plant, material, grade, and month.",
        "rows": displays,
        "groups": displays,
        "comparisons": comparisons,
        "trends": trends,
        "findings": sorted(findings.values(), key=lambda item: item["key"]),
        "coverage": {
            "status": status,
            "reason": reason,
            "included_rows": len(references - missing_rows),
            "excluded_rows": len(missing_rows),
            "source_rows": sorted(missing_rows),
        },
        "source_rows": sorted(references),
    }
