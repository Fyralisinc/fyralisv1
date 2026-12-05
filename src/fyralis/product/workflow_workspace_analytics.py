"""Accepted ERP readings for explicitly bound workflow installations."""

from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal, localcontext
from hashlib import sha256
from typing import Annotated, Any, Literal, cast
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, Field, model_validator

from fyralis.app.jagadamba_analytics import (
    AnalyticsDomain,
    AnalyticsNotFound,
    AnalyticsResult,
    AnalyticsService,
)
from fyralis.app.staff_case_activation import ReviewPending
from fyralis.connectors import read_table_with_rows
from fyralis.connectors.operations.jagadamba_receivables import ReceivableRow
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef, canonical_json

_ID = Annotated[str, Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")]
_DECIMAL = Annotated[str, Field(pattern=r"^-?[0-9]+(\.[0-9]+)?$")]
_DIGEST = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_REVISION = Annotated[int, Field(ge=1)]
_OFFSET = Annotated[int, Field(ge=0)]
_NEPAL = ZoneInfo("Asia/Kathmandu")
_PAGE_SIZE = 50
_DOMAINS = {"collections": "receivables", "lost_sales": "sales", "dispatch": "inventory"}


class WorkflowInventoryRoute(Contract):
    from_warehouse: _ID
    to_warehouse: _ID


class WorkflowAnalyticsScope(Contract):
    domain: Literal["receivables", "sales", "inventory"]
    dealer_ids: tuple[_ID, ...] = Field(default=(), max_length=100)
    routes: tuple[WorkflowInventoryRoute, ...] = Field(default=(), max_length=100)

    @model_validator(mode="after")
    def exact_scope(self) -> "WorkflowAnalyticsScope":
        routes = {(route.from_warehouse, route.to_warehouse) for route in self.routes}
        if self.domain == "inventory":
            if (
                self.dealer_ids
                or not routes
                or len(routes) != len(self.routes)
                or any(a == b for a, b in routes)
            ):
                raise ValueError("Bind inventory analytics to distinct directed warehouse routes.")
        elif (
            self.routes or not self.dealer_ids or len(set(self.dealer_ids)) != len(self.dealer_ids)
        ):
            raise ValueError("Bind dealer analytics to distinct exact dealer IDs.")
        return self


class WorkflowAnalyticsMetric(Contract):
    id: str
    label: str
    formula: str
    unit: str
    value: _DECIMAL | None
    status: Literal["known", "partial", "unknown"]
    time_basis: Literal["snapshot", "period_flow", "cohort"]
    period: str
    reason: str | None
    record_count: _OFFSET


class WorkflowAnalyticsSummary(Contract):
    scope: WorkflowAnalyticsScope
    source_revision: _REVISION | None
    as_of: AwareDatetime | None
    status: Literal["current", "stale", "missing"]
    snapshot_id: _DIGEST | None
    timezone: Literal["Asia/Kathmandu"] = "Asia/Kathmandu"
    metrics: tuple[WorkflowAnalyticsMetric, ...] = ()


class WorkflowAnalyticsRecord(Contract):
    id: _DIGEST
    type: Literal["receivable", "allocation", "sales_comparison", "internal_transfer"]
    label: str
    amount: _DECIMAL
    values: dict[str, str]
    source_rows: tuple[Annotated[int, Field(ge=2)], ...]


class WorkflowAnalyticsRecords(Contract):
    snapshot_id: _DIGEST
    source_revision: _REVISION
    metric: WorkflowAnalyticsMetric
    records: tuple[WorkflowAnalyticsRecord, ...]
    next_offset: _OFFSET | None
    previous_offset: _OFFSET | None


class WorkflowAnalyticsOriginalRow(Contract):
    number: Annotated[int, Field(ge=2)]
    cells: dict[str, str | None]


class WorkflowAnalyticsOriginal(Contract):
    snapshot_id: _DIGEST
    source_revision: _REVISION
    original: ArtifactRef
    sheet: str | None
    rows: tuple[WorkflowAnalyticsOriginalRow, ...]


class WorkflowAnalyticsSnapshotChanged(ReviewPending):
    """Require a refresh before changing the scope or revision of any displayed metric."""


_MetricRows = tuple[WorkflowAnalyticsMetric, tuple[WorkflowAnalyticsRecord, ...]]


@dataclass(frozen=True)
class _AnalyticsRead:
    result: AnalyticsResult
    snapshot_id: _DIGEST
    metrics: tuple[_MetricRows, ...]

    def metric(self, metric_id: str) -> _MetricRows:
        for metric, rows in self.metrics:
            if metric.id == metric_id:
                return metric, rows
        raise LookupError("The metric is unavailable in this workflow snapshot.")


def _digest(*values: object) -> str:
    return sha256(canonical_json(values).encode()).hexdigest()


def _text(value: Decimal) -> str:
    digits = format(value, "f")
    return digits.rstrip("0").rstrip(".") if "." in digits else digits


def _metric(
    metric_id: str,
    label: str,
    formula: str,
    unit: str,
    period: str,
    records: tuple[WorkflowAnalyticsRecord, ...],
    *,
    reported: bool,
    incomplete: bool,
    time_basis: Literal["snapshot", "period_flow", "cohort"] = "snapshot",
    reason: str = "Some bound inputs are missing or older than the accepted cutoff.",
) -> _MetricRows:
    return WorkflowAnalyticsMetric(
        id=metric_id,
        label=label,
        formula=formula,
        unit=unit,
        period=period,
        value=_text(sum((Decimal(row.amount) for row in records), Decimal(0)))
        if reported
        else None,
        status="unknown" if not reported else "partial" if incomplete else "known",
        time_basis=time_basis,
        reason=reason if incomplete or not reported else None,
        record_count=len(records),
    ), records


def _invoice(row: dict[str, Any]) -> WorkflowAnalyticsRecord:
    dealer, currency, invoice = row["dealer_id"], row["currency"], row["invoice_id"]
    return WorkflowAnalyticsRecord(
        id=_digest("invoice", dealer, currency, invoice),
        type="receivable",
        label=f"{invoice} · {dealer}",
        amount=row["outstanding"],
        values={
            key: row[key]
            for key in ("dealer_id", "currency", "invoice_id", "due_date", "balance_as_of")
        },
        source_rows=tuple(row["source_rows"]),
    )


def _receivables(result: AnalyticsResult, scope: WorkflowAnalyticsScope) -> Iterator[_MetricRows]:
    data = cast(dict[str, Any], result.data)
    cutoff = result.source_as_of.astimezone(_NEPAL).date().isoformat()
    accounts = [row for row in data["accounts"] if row["dealer_id"] in scope.dealer_ids]
    missing = [
        row for row in data["coverage"]["missing_snapshots"] if row["dealer_id"] in scope.dealer_ids
    ]
    absent = set(scope.dealer_ids) - {row["dealer_id"] for row in (*accounts, *missing)}
    currencies = sorted({row["currency"] for row in (*accounts, *missing)})
    current = [row for row in accounts if row["balance_as_of"] == cutoff]
    invoices = [
        row
        for row in data["rows"]
        if row["dealer_id"] in scope.dealer_ids
        and row["balance_as_of"] == cutoff
        and Decimal(row["outstanding"]) > 0
    ]
    for currency in currencies or ("",):
        selected = [row for row in invoices if row["currency"] == currency]
        reported = any(row["currency"] == currency for row in current)
        incomplete = bool(
            absent
            or any(row["currency"] == currency for row in missing)
            or any(
                row["currency"] == currency and row["balance_as_of"] != cutoff for row in accounts
            )
        )
        suffix = f"-{currency}" if currency else ""
        overdue = [row for row in selected if row["days_overdue"] > 0]
        definitions = (
            (
                "outstanding",
                "Outstanding receivables",
                "Sum of positive controlled open invoice balances at cutoff.",
                selected,
            ),
            (
                "overdue",
                "Overdue receivables",
                "Sum of positive open balances with due dates before the business date.",
                overdue,
            ),
            (
                "aging-not-due",
                "Not due",
                "Sum of positive open balances due on or after the business date.",
                [row for row in selected if row["days_overdue"] == 0],
            ),
            (
                "aging-1-30",
                "1 to 30 days overdue",
                "Sum of open balances 1 to 30 days past due.",
                [row for row in overdue if row["days_overdue"] <= 30],
            ),
            (
                "aging-31-60",
                "31 to 60 days overdue",
                "Sum of open balances 31 to 60 days past due.",
                [row for row in overdue if 31 <= row["days_overdue"] <= 60],
            ),
            (
                "aging-61-plus",
                "61+ days overdue",
                "Sum of open balances at least 61 days past due.",
                [row for row in overdue if row["days_overdue"] >= 61],
            ),
        )
        for key, label, formula, rows in definitions:
            yield _metric(
                f"erp-{key}{suffix}",
                label,
                formula,
                currency,
                cutoff,
                tuple(map(_invoice, rows)),
                reported=reported,
                incomplete=incomplete,
            )


def _receipts(
    result: AnalyticsResult,
    scope: WorkflowAnalyticsScope,
    ledger: tuple[ReceivableRow, ...],
) -> Iterator[_MetricRows]:
    cutoff = result.source_as_of.astimezone(_NEPAL).date()
    last_day = cutoff.replace(day=1) - timedelta(days=1)
    first_day = last_day.replace(day=1)
    accounts = {
        (row.dealer_id, row.currency) for row in ledger if row.dealer_id in scope.dealer_ids
    }
    absent = set(scope.dealer_ids) - {dealer for dealer, _ in accounts}
    control = {
        (row.dealer_id, row.currency): row.source_row
        for row in ledger
        if row.kind == "collection_control"
        and row.date == last_day
        and row.dealer_id in scope.dealer_ids
    }
    receipts: dict[str, list[WorkflowAnalyticsRecord]] = {}
    for row in ledger:
        key = row.dealer_id, row.currency
        if row.kind != "allocation" or not first_day <= row.date <= last_day or key not in control:
            continue
        assert row.invoice_id and row.allocation_id
        receipts.setdefault(row.currency, []).append(
            WorkflowAnalyticsRecord(
                id=_digest("allocation", *key, row.allocation_id),
                type="allocation",
                label=f"{row.allocation_id} · {row.dealer_id}",
                amount=_text(row.amount),
                values={
                    "dealer_id": row.dealer_id,
                    "currency": row.currency,
                    "invoice_id": row.invoice_id,
                    "allocation_id": row.allocation_id,
                    "posting_date": row.date.isoformat(),
                },
                source_rows=tuple(sorted((row.source_row, control[key]))),
            )
        )
    for currency in sorted({currency for _, currency in accounts}) or ("",):
        keys = {(dealer, code) for dealer, code in accounts if code == currency}
        yield _metric(
            "erp-received" + (f"-{currency}" if currency else ""),
            "Allocated payments received",
            "Sum of posted invoice allocations covered by a reconciled Finance control "
            "for the completed month.",
            currency,
            first_day.strftime("%Y-%m"),
            tuple(receipts.get(currency, ())),
            reported=bool(keys & control.keys()),
            incomplete=bool(absent or keys - control.keys()),
            time_basis="period_flow",
            reason="Some bound accounts lack a reconciled monthly payment control.",
        )


def _sales(result: AnalyticsResult, scope: WorkflowAnalyticsScope) -> Iterator[_MetricRows]:
    rows = [
        row
        for row in cast(list[dict[str, Any]], result.data["rows"])
        if row["dealer_id"] in scope.dealer_ids
    ]
    incomplete = bool(set(scope.dealer_ids) - {row["dealer_id"] for row in rows})
    cutoff = result.source_as_of.astimezone(_NEPAL).date()
    month = (cutoff.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    for field, key, label, period, formula in (
        (
            "net_t",
            "net",
            "Net sales for comparable dealers",
            month,
            "Sum of controlled posted sales less returns for dealers with both comparable months.",
        ),
        (
            "prior_year_t",
            "prior-year",
            "Same month last year",
            f"{int(month[:4]) - 1:04}{month[4:]}",
            "Sum of controlled posted sales less returns in the same month last year "
            "for the same dealers.",
        ),
    ):
        records = tuple(
            WorkflowAnalyticsRecord(
                id=_digest("dealer-month", row["dealer_id"], row["month"]),
                type="sales_comparison",
                label=f"{row['dealer_id']} · {row['month'][:7]}",
                amount=row[field],
                values={
                    name: row[name] for name in ("dealer_id", "month", "net_t", "prior_year_t")
                },
                source_rows=tuple(row["source_rows"]),
            )
            for row in rows
        )
        yield _metric(
            f"erp-sales-{key}",
            label,
            formula,
            "t",
            period,
            records,
            reported=bool(records),
            incomplete=incomplete,
            time_basis="period_flow",
            reason="Some bound dealers lack controlled postings for either comparable month.",
        )


def _transfers(result: AnalyticsResult, scope: WorkflowAnalyticsScope) -> Iterator[_MetricRows]:
    routes = {(route.from_warehouse, route.to_warehouse) for route in scope.routes}
    lines = defaultdict(list)
    observed_routes = set()
    questionable = set()
    for row in cast(list[dict[str, Any]], result.data["transfers"]):
        route = row["from_warehouse"], row["to_warehouse"]
        if route not in routes:
            continue
        observed_routes.add(route)
        if row["status"] == "needs_review":
            # The native adapter can attach a misrouted receipt to the disputed line.
            questionable.add(row["transfer_id"])
        elif row["status"] != "cancelled":
            lines[row["transfer_id"]].append(row)

    movements = []
    reconciled = []
    missing = []
    for transfer_id, rows in sorted(lines.items()):
        if transfer_id in questionable:
            continue
        route_summary = sorted({f"{row['from_warehouse']} → {row['to_warehouse']}" for row in rows})
        record = WorkflowAnalyticsRecord(
            id=_digest("internal-transfer", transfer_id),
            type="internal_transfer",
            label=transfer_id,
            amount="1",
            values={
                "transfer_id": transfer_id,
                "routes": ", ".join(route_summary),
                "lines": str(len(rows)),
            },
            source_rows=tuple(sorted({line for row in rows for line in row["source_rows"]})),
        )
        movements.append(record)
        if all(row["status"] == "reconciled" for row in rows):
            reconciled.append(record)
        if any(
            row["status"] in {"in_transit", "overdue", "partial", "closed_discrepancy"}
            and Decimal(row["received"]) == 0
            for row in rows
        ):
            missing.append(record)

    period = result.source_as_of.astimezone(_NEPAL).date().isoformat()
    incomplete = bool(questionable or routes - observed_routes)
    for name, label, formula, records in (
        (
            "transfers",
            "Internal transfers",
            "Distinct transfer IDs with eligible dispatched lines in the bound routes.",
            movements,
        ),
        (
            "reconciled",
            "Matched internal transfers",
            "Distinct transfer IDs with matching receipt quantities on every eligible bound line.",
            reconciled,
        ),
        (
            "missing-receipts",
            "Missing internal receiving evidence",
            "Distinct transfer IDs with an eligible bound line and no posted receipt.",
            missing,
        ),
    ):
        yield _metric(
            f"erp-internal-{name}",
            label,
            formula,
            "transfers",
            period,
            tuple(records),
            reported=bool(movements or (observed_routes and not questionable)),
            incomplete=incomplete,
            time_basis="cohort",
            reason="Some bound routes lack reporting or include conflicting movement evidence.",
        )


class WorkflowWorkspaceAnalytics:
    def __init__(
        self,
        service: AnalyticsService,
        *,
        scopes: Mapping[str, WorkflowAnalyticsScope],
        authorize: Callable[[PrincipalContext, AnalyticsDomain], None],
    ) -> None:
        self.service = service
        self.scopes = {key: value.model_copy(deep=True) for key, value in scopes.items()}
        self.authorize = authorize

    def _scope(self, subscription_id: str, kind: str) -> WorkflowAnalyticsScope | None:
        scope = self.scopes.get(subscription_id)
        return scope if scope is not None and _DOMAINS.get(kind) == scope.domain else None

    def _read(
        self, principal: PrincipalContext, subscription_id: str, scope: WorkflowAnalyticsScope
    ) -> _AnalyticsRead:
        self.authorize(principal, scope.domain)
        result = self.service.query(principal, scope.domain)
        with localcontext() as arithmetic:
            arithmetic.prec = 48
            if scope.domain == "receivables":
                source = self.service.collection_source(principal, result.snapshot.logical_revision)
                if source is None or source.snapshot != result.snapshot:
                    raise AnalyticsNotFound("Accepted Finance source changed")
                metrics = (*_receivables(result, scope), *_receipts(result, scope, source.rows))
            elif scope.domain == "sales":
                metrics = tuple(_sales(result, scope))
            else:
                metrics = tuple(_transfers(result, scope))
        snapshot_id = _digest(
            "workflow-analytics-v1",
            principal.model_dump(mode="json"),
            subscription_id,
            scope.model_dump(mode="json"),
            result.snapshot.model_dump(mode="json"),
            result.stale,
        )
        return _AnalyticsRead(result, snapshot_id, metrics)

    def summary(
        self, principal: PrincipalContext, subscription_id: str, kind: str
    ) -> WorkflowAnalyticsSummary | None:
        scope = self._scope(subscription_id, kind)
        if scope is None:
            return None
        try:
            reading = self._read(principal, subscription_id, scope)
        except PermissionError:
            return None
        except AnalyticsNotFound:
            return WorkflowAnalyticsSummary(
                scope=scope,
                status="missing",
                source_revision=None,
                as_of=None,
                snapshot_id=None,
            )
        return WorkflowAnalyticsSummary(
            scope=scope,
            source_revision=reading.result.snapshot.logical_revision,
            as_of=reading.result.source_as_of,
            status="stale" if reading.result.stale else "current",
            snapshot_id=reading.snapshot_id,
            metrics=tuple(metric for metric, _ in reading.metrics),
        )

    def _pinned(
        self,
        principal: PrincipalContext,
        subscription_id: str,
        kind: str,
        snapshot_id: str,
    ) -> _AnalyticsRead:
        scope = self._scope(subscription_id, kind)
        if scope is None:
            raise LookupError("Accepted ERP metrics are unavailable for this workflow.")
        try:
            reading = self._read(principal, subscription_id, scope)
        except AnalyticsNotFound:
            raise WorkflowAnalyticsSnapshotChanged(
                "Refresh to open the latest accepted ERP metrics."
            ) from None
        if reading.snapshot_id != snapshot_id:
            raise WorkflowAnalyticsSnapshotChanged(
                "Refresh to open the latest accepted ERP metrics."
            )
        return reading

    def records(
        self,
        principal: PrincipalContext,
        subscription_id: str,
        kind: str,
        metric_id: str,
        snapshot_id: str,
        offset: int = 0,
    ) -> WorkflowAnalyticsRecords:
        if offset < 0:
            raise ValueError("A metric record offset cannot be negative.")
        reading = self._pinned(principal, subscription_id, kind, snapshot_id)
        metric, rows = reading.metric(metric_id)
        stop = offset + _PAGE_SIZE
        return WorkflowAnalyticsRecords(
            snapshot_id=reading.snapshot_id,
            source_revision=reading.result.snapshot.logical_revision,
            metric=metric,
            records=rows[offset:stop],
            next_offset=stop if stop < len(rows) else None,
            previous_offset=max(0, offset - _PAGE_SIZE) if offset else None,
        )

    def _record(
        self,
        principal: PrincipalContext,
        subscription_id: str,
        kind: str,
        metric_id: str,
        snapshot_id: str,
        record_id: str,
    ) -> tuple[AnalyticsResult, WorkflowAnalyticsRecord]:
        reading = self._pinned(principal, subscription_id, kind, snapshot_id)
        _, rows = reading.metric(metric_id)
        record = next((row for row in rows if row.id == record_id), None)
        if record is None:
            raise LookupError("The record does not contribute to this metric.")
        return reading.result, record

    def contribution(
        self,
        principal: PrincipalContext,
        subscription_id: str,
        kind: str,
        metric_id: str,
        snapshot_id: str,
        record_id: str,
    ) -> tuple[WorkflowAnalyticsRecord, ArtifactRef]:
        result, record = self._record(
            principal, subscription_id, kind, metric_id, snapshot_id, record_id
        )
        return record, result.original

    def original(
        self,
        principal: PrincipalContext,
        subscription_id: str,
        kind: str,
        metric_id: str,
        snapshot_id: str,
        record_id: str,
    ) -> WorkflowAnalyticsOriginal:
        result, record = self._record(
            principal, subscription_id, kind, metric_id, snapshot_id, record_id
        )
        source, content = self.service.read_original(
            principal, result.domain, result.snapshot.logical_revision
        )
        if source != result.original:
            raise PermissionError("Accepted ERP original changed.")
        locators = set(record.source_rows)
        rows = tuple(
            WorkflowAnalyticsOriginalRow(
                number=number,
                cells={
                    key: str(value) if value is not None else None for key, value in cells.items()
                },
            )
            for number, cells in read_table_with_rows(content, source.media_type, result.sheet)
            if number in locators
        )
        if {row.number for row in rows} != locators:
            raise PermissionError("Accepted ERP row locations changed.")
        return WorkflowAnalyticsOriginal(
            snapshot_id=snapshot_id,
            source_revision=result.snapshot.logical_revision,
            original=source,
            sheet=result.sheet,
            rows=rows,
        )
