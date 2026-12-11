"""Calculate dealer receivables from reconciled ERP balance and activity snapshots."""

from calendar import monthrange
from collections import defaultdict
from datetime import date as CalendarDate
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, localcontext
from hashlib import sha256
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, Field, ValidationError, field_validator, model_validator

from fyralis.foundation import Contract
from fyralis.tools import canonical_json

_KATHMANDU = ZoneInfo("Asia/Kathmandu")
_ZERO = Decimal(0)
_BUCKETS = ("current", "days_1_30", "days_31_60", "days_61_90", "days_91_plus")
_FILTERS = frozenset({"dealer_id", "currency", "invoice_id", "view"})
_VIEWS = frozenset({"aging", "exposure", "credit_limits", "collections_trend", "collections_queue"})
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$")]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
EntryKind = Literal[
    "balance", "control", "limit", "allocation", "collection_control", "payment_control"
]
Account = tuple[str, str]


def _amount_text(amount: Decimal) -> str:
    raw = format(amount, "f")
    return raw.rstrip("0").rstrip(".") if "." in raw else raw


def _month_start(value: CalendarDate) -> CalendarDate:
    return value.replace(day=1)


def _previous_month(value: CalendarDate) -> CalendarDate | None:
    if value.year == 1 and value.month == 1:
        return None
    return _month_start(value.replace(day=1) - timedelta(days=1))


class ReceivableRow(Contract):
    kind: EntryKind
    date: CalendarDate
    dealer_id: Identifier
    currency: Currency
    amount: Decimal
    invoice_id: Identifier | None = None
    invoice_date: CalendarDate | None = None
    due_date: CalendarDate | None = None
    allocation_id: Identifier | None = None
    posted_at: AwareDatetime | None = None
    source_row: Annotated[int, Field(ge=2)]

    @field_validator("date", "invoice_date", "due_date", mode="before")
    @classmethod
    def _read_date(cls, value: object) -> CalendarDate | None:
        if value is None or value == "":
            return None
        if type(value) is CalendarDate:
            return value
        if isinstance(value, str):
            parsed = CalendarDate.fromisoformat(value)
            if parsed.isoformat() != value:
                raise ValueError("Use ERP dates in YYYY-MM-DD format")
            return parsed
        raise ValueError("Use ERP dates in YYYY-MM-DD format")

    @field_validator("amount", mode="before")
    @classmethod
    def _read_amount(cls, value: object) -> Decimal:
        if type(value) not in {str, int, Decimal} or len(str(value)) > 48:
            raise ValueError("Use an exact decimal amount")
        try:
            amount = Decimal(str(value))
        except InvalidOperation as error:
            raise ValueError("Use an exact decimal amount") from error
        if (
            not amount.is_finite()
            or amount < 0
            or amount.adjusted() > 20
            or int(amount.as_tuple().exponent) < -12
        ):
            raise ValueError("Use nonnegative amounts with up to 21 integer and 12 decimal digits")
        return amount if amount else _ZERO

    @field_validator("invoice_id", "allocation_id", mode="before")
    @classmethod
    def _blank_id(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("posted_at", mode="before")
    @classmethod
    def _read_posting_time(cls, value: object) -> object:
        if isinstance(value, str):
            return datetime.fromisoformat(value) if value else None
        return value

    @model_validator(mode="after")
    def _relevant_fields(self) -> "ReceivableRow":
        if self.posted_at is not None and (
            self.kind != "allocation" or self.posted_at.astimezone(_KATHMANDU).date() != self.date
        ):
            raise ValueError("Allocation posting time must match its Kathmandu posting date")
        if self.kind == "balance":
            if self.invoice_id is None or self.invoice_date is None or self.due_date is None:
                raise ValueError("Each balance row requires an invoice ID, issue date and due date")
            if self.invoice_date > min(self.date, self.due_date) or self.allocation_id is not None:
                raise ValueError("Balance dates and allocation fields must match the ERP mapping")
        elif self.kind == "allocation":
            if not self.invoice_id or not self.allocation_id:
                raise ValueError("Each collection allocation requires an invoice and allocation ID")
            if self.invoice_date is not None or self.due_date is not None:
                raise ValueError("Collection allocations use their posting date only")
        elif any((self.invoice_id, self.invoice_date, self.due_date, self.allocation_id)):
            raise ValueError("Control and limit rows use dealer, currency, date and amount only")
        last_day = monthrange(self.date.year, self.date.month)[1]
        if self.kind == "collection_control" and self.date.day != last_day:
            raise ValueError("Collection controls require the last date of a calendar month")
        return self

    def identity(self) -> tuple[object, ...]:
        account = (self.kind, self.dealer_id, self.currency)
        if self.kind == "allocation":
            return (*account, self.allocation_id)
        return (*account, self.date, self.invoice_id)


def _grouped(records: list[dict[str, Any]]) -> dict[Account, list[ReceivableRow]]:
    groups: dict[Account, list[ReceivableRow]] = defaultdict(list)
    physical_rows = set()
    identities = set()
    for record in records:
        try:
            row = ReceivableRow.model_validate(record)
        except ValidationError as error:
            detail = error.errors(include_input=False)[0]["msg"]
            number = record.get("source_row")
            raise ValueError(f"Invalid receivables source row {number}. {detail}") from None
        identity = row.identity()
        if row.source_row in physical_rows or identity in identities:
            raise ValueError("Duplicate receivable record identity or physical source row")
        physical_rows.add(row.source_row)
        identities.add(identity)
        groups[(row.dealer_id, row.currency)].append(row)
    return groups


def _reconcile(groups: dict[Account, list[ReceivableRow]]) -> None:
    if not any(row.kind == "control" for rows in groups.values() for row in rows):
        raise ValueError("A receivables export requires at least one dated Finance control total")
    for (dealer, currency), rows in groups.items():
        balances: dict[CalendarDate, Decimal] = defaultdict(Decimal)
        allocations: dict[CalendarDate, Decimal] = defaultdict(Decimal)
        posted_daily: dict[CalendarDate, Decimal] = defaultdict(Decimal)
        for row in rows:
            if row.kind == "balance":
                balances[row.date] += row.amount
            elif row.kind == "allocation":
                allocations[_month_start(row.date)] += row.amount
                posted_daily[row.date] += row.amount
        controls = {row.date: row for row in rows if row.kind == "control"}
        if set(balances) - set(controls):
            raise ValueError(f"Missing dated Finance control total for {dealer} in {currency}")
        for balance_date, control in controls.items():
            if balances[balance_date] != control.amount:
                raise ValueError(f"Receivables control total differs at row {control.source_row}")
        for row in rows:
            if row.kind == "payment_control" and posted_daily[row.date] != row.amount:
                raise ValueError(f"Daily posted payment control differs at row {row.source_row}")
            if (
                row.kind == "collection_control"
                and allocations[_month_start(row.date)] != row.amount
            ):
                raise ValueError(
                    f"Monthly collection control total differs at row {row.source_row}"
                )


def normalize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate complete Finance controls and preserve physical rows in immutable export JSON."""
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        groups = _grouped(rows)
        _reconcile(groups)
    return [
        item.model_dump(mode="json", exclude_none=True)
        for item in sorted(
            (item for group in groups.values() for item in group), key=lambda row: row.source_row
        )
    ]


def control_total(rows: list[dict[str, Any]]) -> dict[str, str]:
    """Return the newest controlled balance for each account, totaled by currency."""
    groups = _grouped(rows)
    totals: dict[str, Decimal] = defaultdict(Decimal)
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for (_, currency), rows_in_account in groups.items():
            latest = _latest(rows_in_account, "control", CalendarDate.max)
            if latest is not None:
                totals[currency] += latest.amount
    return {currency: _amount_text(value) for currency, value in sorted(totals.items())}


def _latest(
    entries: list[ReceivableRow], kind: EntryKind, cutoff: CalendarDate
) -> ReceivableRow | None:
    return max(
        (row for row in entries if row.kind == kind and row.date <= cutoff),
        default=None,
        key=lambda row: row.date,
    )


def _bucket(days: int) -> str:
    for end, name in zip((0, 30, 60, 90), _BUCKETS[:-1], strict=True):
        if days <= end:
            return name
    return _BUCKETS[-1]


def _finding(
    category: str,
    identity: list[str],
    amount: Decimal,
    currency: str,
    description: str,
    source_rows: list[int],
) -> dict[str, Any]:
    return {
        "key": _finding_key(category, identity),
        "category": category,
        "severity": "warning",
        "amount": _amount_text(amount),
        "unit": currency,
        "description": description,
        "source_rows": source_rows,
    }


def _finding_key(category: str, identity: list[str]) -> str:
    fingerprint = sha256(canonical_json(identity).encode()).hexdigest()
    return f"{category}:{fingerprint}"


def overdue_invoice_key(dealer: str, currency: str, invoice: str) -> str:
    return _finding_key("overdue_receivable", [dealer, currency, invoice])


def payment_rows(rows: list[dict[str, Any]], source_as_of: datetime) -> tuple[ReceivableRow, ...]:
    """Return only accepted rows effective by the Finance export's cutoff."""
    cutoff = _cutoff(source_as_of)
    return tuple(
        row
        for group in _grouped(rows).values()
        for row in group
        if row.date <= cutoff and (row.posted_at is None or row.posted_at <= source_as_of)
    )


def validate_payment_cutoff(rows: list[dict[str, Any]], source_as_of: datetime) -> None:
    if not any(row["kind"] == "payment_control" for row in rows):
        return
    cutoff = _cutoff(source_as_of)
    for entries in _grouped(rows).values():
        controlled_days = {row.date for row in entries if row.kind == "payment_control"}
        if any(day > cutoff for day in controlled_days) or any(
            row.kind == "allocation"
            and row.date in controlled_days
            and row.posted_at is not None
            and row.posted_at > source_as_of
            for row in entries
        ):
            raise ValueError(
                "Controlled payment postings must fall within the Finance export cutoff"
            )


def _balances(
    entries: list[ReceivableRow],
    control: ReceivableRow,
    invoice_filter: str | None,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]] | None:
    balance_rows = [
        row
        for row in entries
        if row.kind == "balance"
        and row.date == control.date
        and (invoice_filter is None or row.invoice_id == invoice_filter)
    ]
    if invoice_filter is not None and not balance_rows:
        return None
    aging = dict.fromkeys(_BUCKETS, _ZERO)
    invoices: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    dealer, currency = control.dealer_id, control.currency
    sources = [control.source_row]
    for row in sorted(balance_rows, key=lambda value: value.invoice_id or ""):
        assert row.invoice_id and row.invoice_date and row.due_date
        days = max((control.date - row.due_date).days, 0)
        bucket = _bucket(days)
        aging[bucket] += row.amount
        invoice_sources = sorted((row.source_row, control.source_row))
        sources.append(row.source_row)
        invoices.append(
            {
                "dealer_id": dealer,
                "currency": currency,
                "invoice_id": row.invoice_id,
                "invoice_date": row.invoice_date.isoformat(),
                "due_date": row.due_date.isoformat(),
                "balance_as_of": control.date.isoformat(),
                "days_overdue": days,
                "bucket": bucket,
                "outstanding": _amount_text(row.amount),
                "source_rows": invoice_sources,
            }
        )
        if days > 0 and row.amount:
            findings.append(
                _finding(
                    "overdue_receivable",
                    [dealer, currency, row.invoice_id],
                    row.amount,
                    currency,
                    f"Invoice {row.invoice_id} for {dealer} was {days} days overdue "
                    f"on {control.date}.",
                    invoice_sources,
                )
            )
    overdue = sum((aging[name] for name in _BUCKETS[1:]), _ZERO)
    outstanding = overdue + aging["current"]
    limit = None if invoice_filter else _latest(entries, "limit", control.date)
    available_credit = over_limit = None
    if limit is not None:
        sources.append(limit.source_row)
        available_credit = max(limit.amount - outstanding, _ZERO)
        over_limit = max(outstanding - limit.amount, _ZERO)
        if over_limit:
            findings.append(
                _finding(
                    "credit_limit_exceeded",
                    [dealer, currency],
                    over_limit,
                    currency,
                    f"Dealer {dealer} exceeds its approved {currency} credit limit.",
                    sorted((control.source_row, limit.source_row)),
                )
            )
    return (
        invoices,
        {
            "dealer_id": dealer,
            "currency": currency,
            "balance_as_of": control.date.isoformat(),
            "outstanding": _amount_text(outstanding),
            "overdue": _amount_text(overdue),
            "aging": {name: _amount_text(value) for name, value in aging.items()},
            "credit_limit": _amount_text(limit.amount) if limit else None,
            "available_credit": (
                _amount_text(available_credit) if available_credit is not None else None
            ),
            "over_limit": _amount_text(over_limit) if over_limit is not None else None,
            "source_rows": sorted(sources),
        },
        findings,
    )


def _cleared_findings(
    entries: list[ReceivableRow],
    control: ReceivableRow,
    invoices: list[dict[str, Any]],
    account: dict[str, Any],
    invoice_filter: str | None,
) -> dict[str, list[int]]:
    """Cite current positive evidence for conditions that are no longer active."""
    dealer_scope = [control.dealer_id, control.currency]
    cleared = {
        _finding_key("overdue_receivable", [*dealer_scope, invoice["invoice_id"]]): invoice[
            "source_rows"
        ]
        for invoice in invoices
        if invoice["days_overdue"] == 0 or invoice["outstanding"] == "0"
    }
    if account["over_limit"] == "0":
        limit = _latest(entries, "limit", control.date)
        if limit is not None:
            key = _finding_key("credit_limit_exceeded", dealer_scope)
            cleared[key] = sorted((control.source_row, limit.source_row))
    if not invoice_filter and account["outstanding"] == "0":
        for prior in entries:
            if prior.kind == "balance" and prior.date < control.date and prior.invoice_id:
                key = _finding_key("overdue_receivable", [*dealer_scope, prior.invoice_id])
                cleared.setdefault(key, sorted((prior.source_row, control.source_row)))
    return cleared


def _trend(account: Account, entries: list[ReceivableRow], cutoff: CalendarDate) -> dict[str, Any]:
    month = _month_start(cutoff)
    latest = _previous_month(month)
    previous = _previous_month(latest) if latest else None
    totals: dict[CalendarDate, Decimal] = {}
    sources: dict[CalendarDate, list[int]] = defaultdict(list)
    for entry in entries:
        if entry.kind == "allocation":
            sources[_month_start(entry.date)].append(entry.source_row)
    periods = []
    for control in sorted(entries, key=lambda row: row.date):
        if control.kind != "collection_control" or control.date >= month:
            continue
        start = _month_start(control.date)
        periods.append(
            {
                "month": start.strftime("%Y-%m"),
                "collections": _amount_text(control.amount),
                "source_rows": sorted([control.source_row, *sources[start]]),
            }
        )
        totals[start] = control.amount
    change = (
        totals[latest] - totals[previous]
        if latest is not None and previous is not None and latest in totals and previous in totals
        else None
    )
    return {
        "dealer_id": account[0],
        "currency": account[1],
        "periods": periods,
        "status": "complete" if change is not None else "insufficient_history",
        "period_change": _amount_text(change) if change is not None else None,
    }


def _cutoff(as_of: CalendarDate | datetime | str) -> CalendarDate:
    if isinstance(as_of, str):
        as_of = (
            CalendarDate.fromisoformat(as_of) if len(as_of) == 10 else datetime.fromisoformat(as_of)
        )
    if isinstance(as_of, datetime):
        if as_of.utcoffset() is None:
            raise ValueError("Receivables cutoffs require a timezone")
        return as_of.astimezone(_KATHMANDU).date()
    return as_of


def _collections_queue(
    accounts: list[dict[str, Any]], invoices: list[dict[str, Any]], expected_date: CalendarDate
) -> list[dict[str, Any]]:
    overdue: dict[Account, list[dict[str, Any]]] = defaultdict(list)
    for invoice in invoices:
        if invoice["days_overdue"] and Decimal(invoice["outstanding"]) > 0:
            overdue[(invoice["dealer_id"], invoice["currency"])].append(invoice)
    expected = expected_date.isoformat()
    queue = []
    for account in accounts:
        key = (account["dealer_id"], account["currency"])
        lines = overdue.get(key)
        if not lines:
            continue
        queue.append(
            {
                "dealer_id": key[0],
                "currency": key[1],
                "overdue": account["overdue"],
                "overdue_invoices": len(lines),
                "oldest_due": min(line["due_date"] for line in lines),
                "balance_as_of": account["balance_as_of"],
                "balance_status": (
                    "Current balance" if account["balance_as_of"] == expected else "Older balance"
                ),
                "source_rows": sorted({row for line in lines for row in line["source_rows"]}),
            }
        )
    return sorted(
        queue,
        key=lambda row: (
            row["currency"],
            row["balance_status"] == "Older balance",
            Decimal(row["overdue"]).copy_negate(),
            row["oldest_due"],
            row["dealer_id"],
        ),
    )


def evaluate(
    rows: list[dict[str, Any]],
    as_of: CalendarDate | datetime | str,
    filters: dict[str, str] | None = None,
    *,
    expected_as_of: datetime | None = None,
) -> dict[str, Any]:
    """Project reconciled invoice balances, aging, limits, trends and active findings."""
    filters = filters or {}
    view = filters.get("view", "aging")
    if set(filters) - _FILTERS or view not in _VIEWS:
        raise ValueError("Use an approved receivables view and dealer, currency or invoice filter")
    cutoff = _cutoff(as_of)
    expected = _cutoff(expected_as_of) if expected_as_of is not None else cutoff
    groups = _grouped(rows)
    all_invoices: list[dict[str, Any]] = []
    accounts: list[dict[str, Any]] = []
    trends: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    resolved_finding_rows: dict[str, list[int]] = {}
    outstanding: dict[str, Decimal] = defaultdict(Decimal)
    overdue: dict[str, Decimal] = defaultdict(Decimal)
    missing = []
    historical = []
    missing_limit = []
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for account, group in sorted(groups.items()):
            dealer, currency = account
            if (
                filters.get("dealer_id", dealer) != dealer
                or filters.get("currency", currency) != currency
            ):
                continue
            invoice_id = filters.get("invoice_id")
            if not invoice_id:
                trends.append(_trend(account, group, cutoff))
            control = _latest(group, "control", cutoff)
            if control is None:
                if not invoice_id:
                    missing.append({"dealer_id": dealer, "currency": currency})
                continue
            report = _balances(group, control, invoice_id)
            if report is None:
                continue
            invoices, account_report, active = report
            if control.date < expected:
                historical.append(
                    {
                        "dealer_id": dealer,
                        "currency": currency,
                        "balance_as_of": control.date.isoformat(),
                    }
                )
            else:
                resolved_finding_rows.update(
                    _cleared_findings(group, control, invoices, account_report, invoice_id)
                )
            if not invoice_id and account_report["credit_limit"] is None:
                missing_limit.append({"dealer_id": dealer, "currency": currency})
            all_invoices.extend(invoices)
            accounts.append(account_report)
            findings.extend(active)
            outstanding[currency] += Decimal(account_report["outstanding"])
            overdue[currency] += Decimal(account_report["overdue"])
    totals = {currency: _amount_text(value) for currency, value in outstanding.items()}
    has_history = any(trend["status"] == "complete" for trend in trends)
    if view == "collections_trend":
        summary = "Collections use reconciled allocations from completed calendar months."
        if not has_history:
            summary = "Insufficient reconciled history for a month-to-month collections comparison."
    elif not totals:
        summary = "No reconciled receivables balance matches this scope and posting cutoff."
    else:
        amounts = ", ".join(f"{amount} {currency}" for currency, amount in totals.items())
        summary = f"Outstanding receivables at the reconciled balance dates total {amounts}."
    all_sources = {row for account in accounts for row in account["source_rows"]}
    all_sources.update(
        row for trend in trends for period in trend["periods"] for row in period["source_rows"]
    )
    all_sources.update(row for source_rows in resolved_finding_rows.values() for row in source_rows)
    coverage_complete = bool(accounts) and not (missing or historical or missing_limit)
    queue_data: dict[str, Any] = {}
    coverage_status = "complete" if coverage_complete else "partial"
    coverage_note = {}
    if view == "collections_queue":
        queue_data["queue"] = _collections_queue(accounts, all_invoices, expected)
        coverage_status = "complete" if accounts and not (missing or historical) else "partial"
        if cutoff < expected or (accounts and len(historical) == len(accounts)):
            coverage_status = "stale"
        summary = "Overdue dealer balances are ranked within each currency."
        if not queue_data["queue"]:
            summary = "No overdue balances appear in the accepted data for this view."
        if missing or historical or cutoff < expected:
            coverage_note["note"] = (
                "Some current balances are unavailable. Confirm a fresh export before follow-up."
            )
    return {
        "as_of": cutoff.isoformat(),
        "summary": summary,
        "rows": all_invoices,
        "accounts": accounts,
        "trends": trends,
        **queue_data,
        "findings": findings,
        "resolved_finding_rows": resolved_finding_rows,
        "metrics": {
            "outstanding_by_currency": totals,
            "overdue_by_currency": {code: _amount_text(value) for code, value in overdue.items()},
            "accounts": len(accounts),
            "accounts_over_limit": sum(
                account["over_limit"] not in {None, "0"} for account in accounts
            ),
        },
        "coverage": {
            "status": coverage_status,
            "missing_snapshots": missing,
            "historical_balances": historical,
            "missing_credit_limits": missing_limit,
            "collections_history": "available" if has_history else "insufficient",
            **coverage_note,
        },
        "sources": sorted(all_sources),
    }
