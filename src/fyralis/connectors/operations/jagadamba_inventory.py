"""Compute Jagadamba stock balances and transfer findings from accepted ERP rows."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, localcontext
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, Field, field_validator, model_validator

from fyralis.foundation import Contract

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$")]
RecordType = Literal["balance", "dispatch", "receipt", "cancellation", "return", "closure"]
Unit = Literal["kg", "t", "ea"]
NormalizedUnit = Literal["t", "ea"]

_VIEWS = {
    "stock_balance": "balances",
    "transfer_reconciliation": "transfers",
    "unreconciled_movements": "overdue_transfers",
    "route_discrepancies": "routes",
}
_SELECTORS = {"sku", "warehouse_id", "transfer_id", "from_warehouse", "to_warehouse"}
_RULE_FIELDS = {"grace_hours", "tolerance_quantity", "tolerance_percent"}
_QUANTITY_TYPES = {"balance", "dispatch", "receipt", "return"}


def _decimal(value: object) -> Decimal:
    token = str(value)
    if len(token) > 40:
        raise ValueError("Inventory quantities require bounded decimals")
    try:
        result = Decimal(token)
    except InvalidOperation as error:
        raise ValueError("Inventory quantities require bounded decimals") from error
    if not result.is_finite() or result.adjusted() > 17 or int(result.as_tuple().exponent) < -9:
        raise ValueError("Inventory quantities require finite decimals within ERP precision")
    return result


def _text(value: Decimal) -> str:
    if value == 0:
        return "0"
    rendered = format(value, "f")
    return rendered.rstrip("0").rstrip(".") if "." in rendered else rendered


class InventoryRow(Contract):
    record_type: RecordType
    record_id: Identifier
    warehouse_id: Identifier
    sku: Identifier
    posted_at: AwareDatetime
    quantity: Decimal | None = None
    unit: Unit | None = None
    transfer_id: Identifier | None = None
    from_warehouse: Identifier | None = None
    to_warehouse: Identifier | None = None
    expected_at: AwareDatetime | None = None
    source_row: Annotated[int, Field(ge=2)]

    @field_validator("posted_at", "expected_at", mode="before")
    @classmethod
    def parse_timestamp(cls, value: object) -> object:
        return datetime.fromisoformat(value) if isinstance(value, str) else value

    @field_validator("quantity", mode="before")
    @classmethod
    def parse_quantity(cls, value: object) -> Decimal | None:
        return None if value is None else _decimal(value)

    @model_validator(mode="after")
    def check_record(self) -> "InventoryRow":
        if self.record_type in _QUANTITY_TYPES:
            if self.quantity is None or self.unit is None or self.quantity < 0:
                raise ValueError("Use a nonnegative quantity and a supported inventory unit")
            if self.record_type != "balance" and not self.quantity:
                raise ValueError("Transfer movements require a positive quantity")
            if self.unit == "ea" and self.quantity != self.quantity.to_integral_value():
                raise ValueError("Piece counts require whole units")
        elif self.quantity not in {None, Decimal(0)}:
            raise ValueError("Closure and cancellation records have no movement quantity")
        if self.record_type == "balance":
            if any((self.transfer_id, self.from_warehouse, self.to_warehouse, self.expected_at)):
                raise ValueError("A stock balance cannot represent a transfer movement")
            return self
        if not self.transfer_id or not self.from_warehouse or not self.to_warehouse:
            raise ValueError("Transfer movements require a shared ID, origin and destination")
        if self.from_warehouse == self.to_warehouse:
            raise ValueError("Transfer origin and destination must differ")
        warehouse = (
            self.to_warehouse if self.record_type in {"receipt", "return"} else self.from_warehouse
        )
        if self.warehouse_id != warehouse:
            raise ValueError("The reporting warehouse must match the movement direction")
        if self.record_type == "dispatch":
            if self.expected_at is None or self.expected_at < self.posted_at:
                raise ValueError("A dispatch requires an expected arrival on or after dispatch")
        elif self.expected_at is not None:
            raise ValueError("Expected arrival belongs to the dispatch record")
        return self

    @property
    def normalized_unit(self) -> NormalizedUnit | None:
        if self.unit == "ea":
            return "ea"
        return "t" if self.unit in {"kg", "t"} else None

    @property
    def quantity_in_unit(self) -> Decimal:
        quantity = self.quantity or Decimal(0)
        return quantity / 1000 if self.unit == "kg" else quantity


def normalize(rows: list[dict[str, object]]) -> list[dict[str, Any]]:
    if not rows:
        raise ValueError("The inventory export contains no stock or movement rows")
    normalized = []
    seen_ids: set[str] = set()
    seen_rows: set[int] = set()
    for index, row in enumerate(rows, start=2):
        inputs = {key: value for key, value in row.items() if value is not None and value != ""}
        inputs.setdefault("source_row", index)
        record = InventoryRow.model_validate(inputs)
        if record.record_id in seen_ids:
            raise ValueError(f"Duplicate inventory record {record.record_id}")
        if record.source_row in seen_rows:
            raise ValueError(f"Duplicate inventory source row {record.source_row}")
        seen_ids.add(record.record_id)
        seen_rows.add(record.source_row)
        normalized.append(record.model_dump(mode="json", exclude_none=True))
    return normalized


class TransferPolicy(Contract):
    grace_hours: Annotated[int, Field(ge=0, le=720)] = 72
    tolerance_quantity: Decimal = Decimal(0)
    tolerance_percent: Decimal = Decimal(0)

    @field_validator("tolerance_quantity", "tolerance_percent", mode="before")
    @classmethod
    def parse_nonnegative_decimal(cls, value: object) -> Decimal:
        parsed = _decimal(value)
        if parsed < 0:
            raise ValueError("Transfer tolerances must be nonnegative")
        return parsed

    @model_validator(mode="after")
    def valid_percent(self) -> "TransferPolicy":
        if self.tolerance_percent > 100:
            raise ValueError("Transfer tolerance percent cannot exceed 100")
        return self


def _finding(
    key: tuple[str, ...],
    category: str,
    description: str,
    source_rows: list[int],
    amount: Decimal | None = None,
    unit: NormalizedUnit | None = None,
) -> dict[str, Any]:
    # The separator cannot occur in validated ERP identifiers.
    result: dict[str, Any] = {
        "key": _finding_key(category, *key),
        "category": category,
        "severity": "warning",
        "description": description,
        "source_rows": source_rows,
    }
    if amount is not None:
        result["amount"] = _text(abs(amount))
        result["unit"] = unit
    return result


def _finding_key(category: str, *key: str) -> str:
    return "|".join((category, *key))


def _balances(
    rows: list[InventoryRow],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    groups: dict[tuple[str, str, str], list[InventoryRow]] = defaultdict(list)
    for row in rows:
        assert row.normalized_unit is not None
        key = (row.warehouse_id, row.sku, row.normalized_unit)
        newest = groups[key]
        if not newest or row.posted_at > newest[0].posted_at:
            groups[key] = [row]
        elif row.posted_at == newest[0].posted_at:
            newest.append(row)
    balances = []
    findings = []
    for (warehouse, sku, unit), records in sorted(groups.items()):
        values = {row.quantity_in_unit for row in records}
        source_rows = sorted(row.source_row for row in records)
        if len(values) != 1:
            findings.append(
                _finding(
                    (warehouse, sku, unit),
                    "stock_balance_conflict",
                    f"{sku} at {warehouse} has conflicting balances at the latest timestamp.",
                    source_rows,
                )
            )
            continue
        balances.append(
            {
                "warehouse_id": warehouse,
                "sku": sku,
                "unit": unit,
                "quantity": _text(values.pop()),
                "posted_at": records[0].posted_at.isoformat(),
                "source_rows": source_rows,
            }
        )
    return balances, findings


def _matches_dispatch(
    row: InventoryRow,
    route: tuple[str | None, str | None],
    unit: NormalizedUnit | None,
) -> bool:
    movement_route = (row.from_warehouse, row.to_warehouse)
    if row.record_type == "return":
        movement_route = (row.to_warehouse, row.from_warehouse)
    return movement_route == route and row.normalized_unit in {unit, None}


def _transfer(
    key: tuple[str, str],
    rows: list[InventoryRow],
    cutoff: datetime,
    policy: TransferPolicy,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    transfer_id, sku = key
    dispatches = [row for row in rows if row.record_type == "dispatch"]
    source_rows = sorted(row.source_row for row in rows)
    first = min(dispatches or rows, key=lambda row: (row.posted_at, row.source_row))
    route = (first.from_warehouse, first.to_warehouse)
    unit = first.normalized_unit
    expected = first.expected_at
    received = returned = dispatched = Decimal(0)
    state = "needs_review"
    closed = cancelled = False
    findings = []

    if len(dispatches) != 1:
        amount = None
        reason = "has conflicting dispatch records" if dispatches else "has no matched dispatch"
        findings.append(
            _finding(key, "transfer_data_quality", f"{transfer_id} {reason}.", source_rows)
        )
    else:
        dispatched = first.quantity_in_unit
        assert expected is not None
        incompatible = []
        inconsistent = []
        for row in sorted(rows, key=lambda item: (item.posted_at, item.source_row)):
            if row.record_type == "dispatch":
                continue
            if not _matches_dispatch(row, route, unit):
                incompatible.append(row.source_row)
            elif row.posted_at < first.posted_at:
                inconsistent.append(row.source_row)
            elif row.record_type == "receipt":
                received += row.quantity_in_unit
            elif row.record_type == "return":
                if returned + row.quantity_in_unit > received:
                    inconsistent.append(row.source_row)
                else:
                    returned += row.quantity_in_unit
            elif row.record_type == "closure":
                closed = True
            else:
                cancelled = True
        amount = dispatched - received
        if incompatible:
            findings.append(
                _finding(
                    key,
                    "route_discrepancy",
                    f"{transfer_id} has movements on a different route or unit.",
                    sorted({first.source_row, *incompatible}),
                    amount,
                    unit,
                )
            )
        if inconsistent or (cancelled and (received or returned or closed)):
            findings.append(
                _finding(
                    key,
                    "transfer_data_quality",
                    f"{transfer_id} has inconsistent movement timing, quantities or cancellation.",
                    source_rows,
                    amount,
                    unit,
                )
            )
        if not findings:
            state, finding = _transfer_state(
                key,
                expected,
                cutoff,
                policy,
                source_rows,
                dispatched,
                received,
                returned,
                cancelled,
                closed,
                unit,
            )
            if finding is not None:
                findings.append(finding)
    return {
        "transfer_id": transfer_id,
        "sku": sku,
        "from_warehouse": route[0],
        "to_warehouse": route[1],
        "unit": unit,
        "status": state,
        "expected_at": expected.isoformat() if expected is not None else None,
        "dispatched": _text(dispatched) if amount is not None else None,
        "received": _text(received) if amount is not None else None,
        "net_received": _text(received - returned) if amount is not None else None,
        "returned": _text(returned) if amount is not None else None,
        "gap": _text(amount) if amount is not None else None,
        "source_rows": source_rows,
    }, findings


def _transfer_state(
    key: tuple[str, str],
    expected: datetime,
    cutoff: datetime,
    policy: TransferPolicy,
    source_rows: list[int],
    dispatched: Decimal,
    received: Decimal,
    returned: Decimal,
    cancelled: bool,
    closed: bool,
    unit: NormalizedUnit | None,
) -> tuple[str, dict[str, Any] | None]:
    gap = dispatched - received
    tolerance = max(policy.tolerance_quantity, dispatched * policy.tolerance_percent / 100)
    if cancelled:
        return "cancelled", None
    if gap == 0:
        return ("returned" if returned else "reconciled"), None
    if closed or gap < 0:
        if abs(gap) <= tolerance:
            return "closed_within_tolerance", None
        return "closed_discrepancy", _finding(
            key,
            "transfer_discrepancy",
            f"{key[0]} exceeds its approved quantity tolerance.",
            source_rows,
            gap,
            unit,
        )
    if cutoff - expected > timedelta(hours=policy.grace_hours):
        return "overdue", _finding(
            key,
            "overdue_transfer",
            f"{key[0]} has unmatched quantity after its grace window.",
            source_rows,
            gap,
            unit,
        )
    return ("partial" if received else "in_transit"), None


def _routes(transfers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for transfer in transfers:
        if transfer["unit"] is not None:
            key = (transfer["from_warehouse"], transfer["to_warehouse"], transfer["unit"])
            grouped[key].append(transfer)
    routes = []
    for (origin, destination, unit), records in sorted(grouped.items()):
        discrepancies = [Decimal(r["gap"]) for r in records if r["status"] == "closed_discrepancy"]
        shortage = sum((gap for gap in discrepancies if gap > 0), Decimal(0))
        overage = -sum((gap for gap in discrepancies if gap < 0), Decimal(0))
        unmatched = sum(
            (Decimal(r["gap"]) for r in records if r["status"] == "overdue"), Decimal(0)
        )
        routes.append(
            {
                "from_warehouse": origin,
                "to_warehouse": destination,
                "unit": unit,
                "transfer_count": len(records),
                "discrepant_count": len(discrepancies),
                "closed_gap": _text(shortage + overage),
                "closed_shortage": _text(shortage),
                "closed_overage": _text(overage),
                "unmatched_quantity": _text(unmatched),
                "route_error_count": sum(r["status"] == "needs_review" for r in records),
                "source_rows": sorted({row for record in records for row in record["source_rows"]}),
            }
        )
    return routes


def _selected_transfer(row: dict[str, Any], filters: dict[str, str]) -> bool:
    for name in ("transfer_id", "from_warehouse", "to_warehouse"):
        if name in filters and row[name] != filters[name]:
            return False
    warehouse = filters.get("warehouse_id")
    return warehouse is None or warehouse in {row["from_warehouse"], row["to_warehouse"]}


def _resolved_findings(
    stock: list[dict[str, Any]], transfers: list[dict[str, Any]]
) -> dict[str, list[int]]:
    resolved = {
        _finding_key("stock_balance_conflict", row["warehouse_id"], row["sku"], row["unit"]): row[
            "source_rows"
        ]
        for row in stock
    }
    for row in transfers:
        status = row["status"]
        if status == "needs_review":
            continue
        categories = ["transfer_data_quality"]
        if status not in {"in_transit", "partial", "overdue"}:
            categories.extend(("overdue_transfer", "route_discrepancy"))
            if status != "closed_discrepancy":
                categories.append("transfer_discrepancy")
        for category in categories:
            key = _finding_key(category, row["transfer_id"], row["sku"])
            resolved[key] = row["source_rows"]
    return resolved


def evaluate(
    rows: list[dict[str, Any]],
    as_of: datetime,
    filters: dict[str, str] | None = None,
    *,
    data_as_of: datetime | None = None,
) -> dict[str, Any]:
    """Return known balances, transfer states, and active findings at the covered cutoff."""
    options = filters or {}
    if unknown := options.keys() - _SELECTORS - _RULE_FIELDS - {"view"}:
        raise ValueError(f"Unknown inventory filters: {', '.join(sorted(unknown))}")
    view = options.get("view", "stock_balance")
    if view not in _VIEWS:
        raise ValueError("Choose a supported inventory query")
    if as_of.utcoffset() is None or (data_as_of is not None and data_as_of.utcoffset() is None):
        raise ValueError("Inventory cutoffs require timezone offsets")
    policy_fields: dict[str, Any] = {key: options[key] for key in _RULE_FIELDS if key in options}
    if "grace_hours" in policy_fields:
        policy_fields["grace_hours"] = int(policy_fields["grace_hours"])
    policy = TransferPolicy.model_validate(policy_fields)
    cutoff = min(as_of, data_as_of) if data_as_of is not None else as_of
    balances = []
    transfers = []
    groups: dict[tuple[str, str], list[InventoryRow]] = defaultdict(list)
    for values in rows:
        record = InventoryRow.model_validate(values)
        if record.posted_at > cutoff or ("sku" in options and record.sku != options["sku"]):
            continue
        if record.record_type == "balance":
            if "warehouse_id" not in options or record.warehouse_id == options["warehouse_id"]:
                balances.append(record)
        else:
            assert record.transfer_id is not None
            groups[(record.transfer_id, record.sku)].append(record)

    with localcontext() as context:
        context.prec = 48
        stock, findings = _balances(balances)
        for key, movements in sorted(groups.items()):
            if "transfer_id" in options and key[0] != options["transfer_id"]:
                continue
            transfer, issues = _transfer(key, movements, cutoff, policy)
            if _selected_transfer(transfer, options):
                transfers.append(transfer)
                findings.extend(issues)
        tables = {
            "balances": stock,
            "transfers": transfers,
            "overdue_transfers": [r for r in transfers if r["status"] == "overdue"],
            "routes": _routes(transfers),
        }
    if any(key in options for key in ("transfer_id", "from_warehouse", "to_warehouse")):
        findings = [
            finding for finding in findings if finding["category"] != "stock_balance_conflict"
        ]
    stale = cutoff < as_of
    incomplete_categories = {"stock_balance_conflict", "transfer_data_quality", "route_discrepancy"}
    partial = any(finding["category"] in incomplete_categories for finding in findings)
    resolved = {} if stale else _resolved_findings(stock, transfers)
    coverage = {
        "status": "stale" if stale else "partial" if partial else "complete",
        "effective_as_of": cutoff.isoformat(),
        "source_as_of": data_as_of.isoformat() if data_as_of is not None else None,
    }
    if stale:
        coverage["note"] = (
            f"Accepted inventory data covers {cutoff.isoformat()}. "
            "Transfers with missing evidence remain open."
        )
    elif partial:
        coverage["note"] = "Some inventory records need review. Open the original ERP source."
    return {
        "rows": tables[_VIEWS[view]],
        **tables,
        "findings": findings,
        "resolved_finding_keys": sorted(resolved),
        "resolved_finding_rows": resolved,
        "coverage": coverage,
    }
