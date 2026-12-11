"""Native measurements and source custody for installed workflow records."""

import csv
import io
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from hashlib import sha256
from typing import Annotated, Any, Literal, cast

from pydantic import AwareDatetime, Field

from fyralis.app.record_followups import FollowUpSource
from fyralis.app.staff_case_activation import ReviewPending
from fyralis.app.staff_cases import (
    StaffCase,
    StaffCaseProgress,
    StaffCaseService,
    StaffCaseSubscription,
    _observations,
)
from fyralis.app.staff_preset_runtime import SALES_RECOVERY_FLOOR_LABEL
from fyralis.connectors import (
    CSV,
    MEASURE_RECORDS,
    RecordCheck,
    RecordMeasurementsResult,
    RecordResult,
    RecordRow,
    evaluate_records,
    read_table_with_rows,
)
from fyralis.execution import WorkFrame
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef, ArtifactStore, canonical_json

Preset = Literal["collections", "orders", "lost_sales", "dispatch", "management", "daily"]
VisualKind = Literal[
    "payment_calendar",
    "receivable_balances",
    "order_pipeline",
    "sales_comparison",
    "movement_table",
    "electricity_comparison",
    "reconciliation_matrix",
]
Status = Literal[
    "unknown",
    "outstanding",
    "settled",
    "pending",
    "partial",
    "kept",
    "missed",
    "awaiting_clearance",
    "awaiting_acceptance",
    "approved_quantity_fulfilled",
    "fulfilled",
    "decline",
    "within_threshold",
    "recovered",
    "missing_receipt",
    "reconciled",
    "mismatch",
    "measured",
    "matched",
    "shortage",
    "surplus",
]
DecimalText = Annotated[str, Field(pattern=r"^-?\d+(?:\.\d+)?$")]
COLLECTION_POSTING_LIMIT = 12


class DomainSource(Contract):
    resource_id: str
    artifact_id: str
    logical_revision: int
    evidence_id: str | None
    row_numbers: tuple[int, ...]


class DomainCell(Contract):
    id: str
    label: str
    value: str | None
    unit: str | None = None


class DomainReport(Contract):
    question_id: str
    message_id: str
    recipient: str
    text: str
    reason: str | None
    received_at: AwareDatetime
    status: Literal["reported"] = "reported"


class DomainRow(Contract):
    id: str
    label: str
    status: Status
    case_ids: tuple[str, ...]
    cells: tuple[DomainCell, ...] = ()


class DomainCollectionsPromise(Contract):
    staff: str
    amount: str
    due_at: AwareDatetime
    reported_at: AwareDatetime
    text: str
    status: Literal["pending", "partial", "kept", "missed", "unknown"]
    posted_since_baseline: str | None
    source: DomainSource
    baseline_source: DomainSource


class DomainFinancePosting(Contract):
    posting: str
    amount: DecimalText
    posted_at: AwareDatetime | None
    source_row: int


class DomainRecord(DomainRow):
    key: tuple[str, ...]
    native_case_id: str | None
    source_record_id: str
    in_current_cohort: bool
    reason: str | None = None
    record_coverage: Literal["known", "unknown"] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    source_refs: tuple[DomainSource, ...]
    work_ids: tuple[str, ...]
    reports: tuple[DomainReport, ...]
    reviewed_promise: DomainCollectionsPromise | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    finance_postings: tuple[DomainFinancePosting, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )

    @property
    def citable_sources(self) -> tuple[DomainSource, ...]:
        promise = self.reviewed_promise
        if promise is None:
            return self.source_refs
        sources: dict[tuple[str | None, int], DomainSource] = {}
        for source in (*self.source_refs, promise.source, promise.baseline_source):
            key = (source.evidence_id, source.logical_revision)
            if previous := sources.get(key):
                source = source.model_copy(
                    update={
                        "row_numbers": tuple(
                            sorted(set(previous.row_numbers) | set(source.row_numbers))
                        ),
                    }
                )
            sources[key] = source
        return tuple(sources.values())


class DomainMetric(Contract):
    id: str
    label: str
    value: DecimalText | None
    unit: str
    status: Literal["known", "partial", "unknown", "not_applicable"]
    case_ids: tuple[str, ...]
    numerator: DecimalText | None = None
    denominator: DecimalText | None = None
    denominator_case_ids: tuple[str, ...] = ()
    reason: str | None = None
    definition_version: Literal["preset-v1"] = "preset-v1"
    time_basis: Literal["snapshot", "forecast"] = "snapshot"
    as_of: AwareDatetime


class DomainVisual(Contract):
    kind: VisualKind
    label: str
    rows: tuple[DomainRow, ...]


class DomainProjection(Contract):
    coverage_label: str
    inspected_count: int
    eligible_count: int
    excluded_count: int
    metrics: tuple[DomainMetric, ...]
    views: tuple[DomainVisual, ...]
    records: tuple[DomainRecord, ...]


@dataclass(frozen=True)
class CheckRow:
    row: RecordRow
    sources: tuple[ArtifactRef, ...]


@dataclass(frozen=True)
class DomainObservation:
    key: tuple[str, ...]
    case: StaffCase | None
    opening: CheckRow | None
    settlement: CheckRow | None
    measures: tuple[CheckRow | None, ...]
    finance_postings: tuple[DomainFinancePosting, ...] = ()


def read_finance_postings(
    store: ArtifactStore,
    principal: PrincipalContext,
    bank: ArtifactRef,
    amount_column: str,
) -> dict[int, DomainFinancePosting]:
    """Read the posting facts from a pinned accepted bank export, indexed by original row."""
    original = read_table_with_rows(store.read(principal, bank), bank.media_type)
    known: dict[int, DomainFinancePosting] = {}
    for position, row in original:
        posting = row.get("posting")
        amount = row.get(amount_column)
        if not posting or not amount:
            continue
        raw_date = row.get("posted_at")
        try:
            posted = datetime.fromisoformat(str(raw_date)) if raw_date else None
        except ValueError:
            posted = None
        try:
            known[position] = DomainFinancePosting(
                posting=str(posting),
                amount=str(amount),
                posted_at=posted if posted and posted.tzinfo else None,
                source_row=position,
            )
        except ValueError:
            continue
    return known


def read_preset_observations(
    service: StaffCaseService,
    principal: PrincipalContext,
    spec: StaffCaseSubscription,
    cases: Sequence[StaffCase],
    results: tuple[RecordResult, RecordResult],
    *,
    retained_keys: Iterable[tuple[str, ...]] = (),
    workspace_shared_view: bool = False,
) -> tuple[DomainObservation, ...]:
    """Join current authorized measurements and saved identities without changing native cases."""
    if service.presets is None:
        raise PermissionError("The installed workflow measurements are unavailable.")
    measurements = service.presets.measurements(
        principal,
        spec,
        results,
        for_workspace=True,
        **({"workspace_shared_view": True} if workspace_shared_view else {}),
    )
    current = tuple(
        {row.key: CheckRow(row, result.sources) for row in result.rows}
        for result in (*results, *(result for _, result in measurements))
    )
    opening, settlement, *measures = current
    saved = {case.key: case for case in cases}
    bank_postings = (
        read_finance_postings(
            service.host.artifacts,
            principal,
            results[1].sources[1],
            spec.settlement.sources[1].value,
        )
        if spec.collections_cutoff is not None
        else {}
    )
    return tuple(
        DomainObservation(
            key,
            saved.get(key),
            opening.get(key),
            settlement.get(key),
            tuple(measure.get(key) for measure in measures),
            tuple(
                bank_postings[row]
                for row in settlement[key].row.source_rows[1]
                if row in bank_postings
            )[-COLLECTION_POSTING_LIMIT:]
            if key in settlement
            else (),
        )
        for key in sorted(saved.keys() | measures[0].keys() | set(retained_keys))
    )


def _cell(id: str, label: str, value: str | None, unit: str | None = None) -> DomainCell:
    return DomainCell(id=id, label=label, value=value, unit=unit)


def _value(check: CheckRow | None) -> str | None:
    return check.row.value if check else None


def _operand(check: CheckRow | None, i: int) -> str | None:
    return check.row.operands[i] if check else None


def _unit(check: CheckRow | None, i: int) -> str | None:
    return check.row.units[i] if check and check.row.units else None


def _format(amount: Decimal) -> str:
    text = format(amount, "f") if amount else "0"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _positive_gap(a: str | None, b: str | None) -> str | None:
    return (
        _format(max(Decimal(0), Decimal(a) - Decimal(b)))
        if a is not None and b is not None
        else None
    )


def _group(
    records: Sequence[DomainRecord],
    width: int,
) -> dict[tuple[str, ...], list[DomainRecord]]:
    groups: dict[tuple[str, ...], list[DomainRecord]] = defaultdict(list)
    for record in records:
        groups[record.key[:width]].append(record)
    return groups


def _collection(
    observation: DomainObservation, as_of: datetime
) -> tuple[Status, list[DomainCell], tuple[StaffCaseProgress, ...]]:
    (primary,) = observation.measures
    status: Status = "unknown"
    balance = _value(primary)
    if balance is not None:
        balance = _format(max(Decimal(0), Decimal(balance)))
        status = "outstanding" if Decimal(balance) > 0 else "settled"
    cells = [
        _cell("aged_amount", "Aged invoice amount", _operand(primary, 0), "NPR"),
        _cell("net_posted", "Net Finance postings", _operand(primary, 1), "NPR"),
        _cell("overdue_balance", "Remaining overdue invoice balance", balance, "NPR"),
    ]
    promises: tuple[StaffCaseProgress, ...] = ()
    if observation.case:
        settled = observation.settlement
        progress = _observations(  # type: ignore[no-untyped-call]
            observation.case,
            1,
            settled.row if settled else None,
            settled.sources if settled else (),
            as_of,
        )
        promises = cast(
            tuple[StaffCaseProgress, ...],
            progress["commitments"] or ((progress["progress"],) if progress["progress"] else ()),
        )
    return status, cells, promises


def _orders(observation: DomainObservation) -> tuple[Status, list[DomainCell]]:
    primary, arrived, stock = observation.measures
    requested, cleared, accepted = (_operand(primary, i) for i in range(3))
    residual = _value(primary)
    unit = _unit(primary, 0)
    status: Status = "unknown"
    if residual is not None and cleared is not None and accepted is not None:
        if Decimal(residual) == 0:
            status = "fulfilled"
        elif Decimal(cleared) == 0:
            status = "awaiting_clearance"
        elif Decimal(accepted) == Decimal(cleared):
            status = "approved_quantity_fulfilled"
        elif Decimal(accepted) > 0:
            status = "partial"
        else:
            status = "awaiting_acceptance"
    elif (
        primary
        and not primary.row.source_rows[2]
        and requested is not None
        and cleared is not None
        and _unit(primary, 0) == _unit(primary, 1)
        and 0 <= Decimal(cleared) <= Decimal(requested)
    ):
        status = "awaiting_clearance" if Decimal(cleared) == 0 else "awaiting_acceptance"
    cells = [
        _cell("requested", "Original demand", requested, unit),
        _cell("cleared", "Finance cleared", cleared, _unit(primary, 1)),
        _cell("accepted", "Signed acceptance", accepted, _unit(primary, 2) or unit),
        _cell("arrived", "Physically arrived", _value(arrived), _unit(arrived, 0) or unit),
        _cell("stock", "Available stock in export", _value(stock), _unit(stock, 0) or unit),
        _cell("remaining_demand", "Original demand still unfulfilled", residual, unit),
    ]
    return status, cells


def _sales(observation: DomainObservation) -> tuple[Status, list[DomainCell]]:
    primary, comparison, contribution, later, floor = observation.measures
    status: Status = "unknown"
    if primary and primary.row.value is not None:
        if primary.row.status == "met":
            status = "within_threshold"
        elif later and later.row.status == "met":
            status = "recovered"
        else:
            status = "decline"
    cells = [
        _cell("baseline_volume", "Six-period mean volume", _operand(comparison, 0), "tonnes"),
        _cell("review_volume", "Recorded review volume", _operand(comparison, 1), "tonnes"),
        _cell("volume_decline", "Baseline less review volume", _value(comparison), "tonnes"),
        _cell("recovery_threshold", SALES_RECOVERY_FLOOR_LABEL, _value(floor), "tonnes"),
        _cell("later_posted", "Later posted volume", _operand(later, 1), "tonnes"),
        _cell("later_contribution", "Later posted contribution", _value(contribution)),
    ]
    return status, cells


def _dispatch(observation: DomainObservation) -> tuple[Status, list[DomainCell]]:
    primary, unloaded = observation.measures
    shipped, accepted = _operand(primary, 0), _operand(primary, 2)
    ship_unit, accepted_unit = _unit(primary, 0), _unit(primary, 2)
    unloaded_value, unloaded_unit = _value(unloaded), _unit(unloaded, 0)
    difference = _value(primary)
    signed_variance = _format(-Decimal(difference)) if difference is not None else None
    signed_overage = _dispatch_excess(shipped, ship_unit, accepted, accepted_unit)
    unloaded_overage = _dispatch_excess(shipped, ship_unit, unloaded_value, unloaded_unit)
    status: Status = "unknown"
    if primary:
        if primary.row.status == "met":
            status = "reconciled"
        elif primary.row.status == "unmet":
            status = "mismatch"
        elif _operand(primary, 0) is not None and not primary.row.source_rows[2]:
            status = "missing_receipt"
    if signed_overage is not None or unloaded_overage is not None:
        status = "mismatch"
        if signed_overage is not None:
            signed_variance = signed_overage
    cells = [
        _cell("shipped", "Gate load dispatched", shipped, ship_unit),
        _cell("unloaded", "Receiver notes unloaded", unloaded_value, unloaded_unit),
        _cell("accepted", "Signed acceptance", accepted, accepted_unit),
        _cell("signed_variance", "Signed acceptance less dispatch", signed_variance, ship_unit),
        _cell(
            "awaiting_acceptance",
            "Shipped less signed acceptance",
            difference,
            _unit(primary, 0),
        ),
    ]
    if unloaded_overage is not None:
        cells.append(
            _cell(
                "unloaded_overage",
                "Extra quantity recorded at unloading",
                unloaded_overage,
                ship_unit,
            )
        )
    return status, cells


def _dispatch_excess(
    shipped: str | None,
    ship_unit: str | None,
    received: str | None,
    receipt_unit: str | None,
) -> str | None:
    # The generic progress rule rejects excess receipts. Its independently measured
    # operands still establish the discrepancy when both valid quantities share a unit.
    if (
        shipped is not None
        and received is not None
        and ship_unit
        and ship_unit == receipt_unit
        and 0 <= Decimal(shipped) < Decimal(received)
    ):
        return _format(Decimal(received) - Decimal(shipped))
    return None


def _electricity(observation: DomainObservation) -> tuple[Status, list[DomainCell]]:
    current, prior, billed, tariff, remaining = observation.measures
    status: Status = (
        "measured"
        if all(_value(check) is not None for check in observation.measures)
        else "unknown"
    )
    return status, [
        _cell("current_intensity", "Current electricity per tonne", _value(current), "kWh/t"),
        _cell("prior_intensity", "Prior electricity per tonne", _value(prior), "kWh/t"),
        _cell("billed_change", "Change in billed amount", _value(billed), "NPR"),
        _cell("tariff_effect", "Tariff effect at current use", _value(tariff), "NPR"),
        _cell(
            "remaining_bill_change", "Remaining change in billed amount", _value(remaining), "NPR"
        ),
    ]


def _daily(observation: DomainObservation) -> tuple[Status, list[DomainCell]]:
    (primary,) = observation.measures
    anchor_rows = primary.row.anchor_rows[0] if primary and primary.row.anchor_rows else None
    movement = _operand(primary, 0)
    signed = _value(primary)
    status: Status = "unknown"
    if signed is not None:
        variance = Decimal(signed)
        status = "shortage" if variance > 0 else "surplus" if variance < 0 else "matched"
    cells = [
        _cell(
            "expected_ledger",
            "Expected closing stock (posted ledger)",
            movement if anchor_rows == 1 else None,
            "tonnes",
        ),
        _cell("reported_count", "Reported physical count", _operand(primary, 1), "tonnes"),
        _cell("ledger_less_count", "Ledger less physical count", signed, "tonnes"),
        _cell("tolerance", "Comparison tolerance", "0", "tonnes"),
    ]
    if anchor_rows == 0 and movement is not None:
        cells.append(_cell("net_recorded_movement", "Net recorded movement", movement, "tonnes"))
    return status, cells


_BUILD = {
    "orders": _orders,
    "lost_sales": _sales,
    "dispatch": _dispatch,
    "management": _electricity,
    "daily": _daily,
}

_COVERAGE: dict[Preset, str] = {
    "collections": "Reviewed aged invoices and matched NPR Finance allocations. "
    "Invoice history and finance-wide receipt periods are outside this export.",
    "orders": "Reviewed demand-book lines and signed acceptances. "
    "The source has no dated intake cohort.",
    "lost_sales": "Reviewed outlet and territory groups with a six-period mean "
    "and a 75% recovery floor. "
    "Later trading is observed recovery. Staff explanations are reported.",
    "dispatch": "Reviewed gate-load shipments and signed receiving notes. "
    "The preset has no verified routes, arrival deadlines or approved loss adjustments.",
    "management": "Installed electricity cost investigation using reviewed bills "
    "and posted production at the reviewed sites.",
    "daily": "Reviewed yard ledger cutoffs compared with the physical survey "
    "at the same yard and cutoff. Only ledger-defined checks are eligible. "
    "Shortage and surplus use zero tolerance.",
}

_VISUALS: dict[Preset, tuple[VisualKind, str]] = {
    "collections": ("receivable_balances", "Reviewed overdue invoice balances"),
    "orders": ("order_pipeline", "Order pipeline by reviewed request"),
    "lost_sales": ("sales_comparison", "Six-period mean, review volume and later trading"),
    "dispatch": ("movement_table", "Dispatched, unloaded and signed accepted quantities"),
    "management": ("electricity_comparison", "Electricity use and bill comparison"),
    "daily": ("reconciliation_matrix", "Yard ledger and physical count by cutoff"),
}


def _domain_source(ref: ArtifactRef, positions: tuple[int, ...]) -> DomainSource:
    return DomainSource(
        resource_id=ref.resource_id,
        artifact_id=ref.artifact_id,
        logical_revision=ref.logical_revision,
        evidence_id=ref.evidence_id,
        row_numbers=positions,
    )


def _source_refs(observation: DomainObservation) -> tuple[DomainSource, ...]:
    by_source: dict[ArtifactRef, set[int]] = {}
    for checked in (observation.opening, observation.settlement, *observation.measures):
        if checked:
            for ref, rows in zip(checked.sources, checked.row.source_rows, strict=True):
                by_source.setdefault(ref, set()).update(rows)
    return tuple(_domain_source(ref, tuple(sorted(rows))) for ref, rows in by_source.items())


def _selected(
    observations: Sequence[DomainObservation], width: int
) -> tuple[DomainObservation, ...]:
    groups: dict[tuple[str, ...], list[DomainObservation]] = defaultdict(list)
    for observation in observations:
        groups[observation.key[:width]].append(observation)
    # Keep complete business groups together and show tracked or qualifying cases first.
    ordered = sorted(
        groups.values(),
        key=lambda group: (
            not any(
                row.case
                or (row.opening and row.opening.row.status == "met")
                or (row.settlement and _value(row.settlement) not in {None, "0"})
                for row in group
            )
        ),
    )
    selected: list[DomainObservation] = []
    for group in ordered:
        if len(selected) + len(group) <= 100:
            selected.extend(group)
    return tuple(selected)


def _values(record: DomainRecord) -> dict[str, DomainCell]:
    return {cell.id: cell for cell in record.cells}


def _ids(records: Iterable[DomainRecord]) -> tuple[str, ...]:
    return tuple(record.id for record in records)


def source_record_id(scope_id: str, key: tuple[str, ...]) -> str:
    return "source-row:" + sha256(canonical_json([scope_id, key]).encode()).hexdigest()[:40]


def _record(
    observation: DomainObservation,
    scope_id: str,
    status: Status,
    cells: Sequence[DomainCell],
    *,
    reviewed_promise: DomainCollectionsPromise | None = None,
    record_coverage: Literal["known", "unknown"] | None = None,
) -> DomainRecord:
    case = observation.case
    native_id = case.case_id if case else None
    source_id = source_record_id(scope_id, observation.key)
    record_id = native_id or source_id
    primary = observation.measures[0]
    return DomainRecord(
        id=record_id,
        native_case_id=native_id,
        source_record_id=source_id,
        in_current_cohort=primary is not None,
        key=observation.key,
        label=" / ".join(observation.key),
        status=status,
        case_ids=(record_id,),
        cells=tuple(cells),
        reason=primary.row.reason
        if primary
        else "This key has no matching row in the current primary export.",
        record_coverage=record_coverage,
        source_refs=_source_refs(observation),
        reviewed_promise=reviewed_promise,
        finance_postings=observation.finance_postings,
        work_ids=case.work_ids if case else (),
        reports=tuple(
            DomainReport.model_validate(report.model_dump(include=set(DomainReport.model_fields)))
            for report in case.reports
        )
        if case
        else (),
    )


def project_workflow_record(
    kind: Preset,
    observation: DomainObservation,
    *,
    scope_id: str,
) -> DomainRecord:
    """The native business figures for one non-Collections record, without a display limit."""
    with localcontext() as exact:
        exact.prec = 512
        status, cells = _BUILD[kind](observation)
        record_coverage: Literal["known", "unknown"] | None = None
        if kind == "daily":
            record_coverage = "known" if status in {"matched", "shortage", "surplus"} else "unknown"
        record = _record(observation, scope_id, status, cells, record_coverage=record_coverage)
        if kind == "dispatch" and any(
            cell.id == "signed_variance" and cell.value is not None and Decimal(cell.value) > 0
            for cell in cells
        ):
            return record.model_copy(update={"reason": None})
        return record


def _sum(cells: Iterable[DomainCell]) -> Decimal:
    return sum((Decimal(cell.value) for cell in cells if cell.value is not None), start=Decimal(0))


def _remaining_term(term: StaffCaseProgress) -> str | None:
    paid = _format(max(Decimal(0), Decimal(term.posted))) if term.posted is not None else None
    return _positive_gap(term.promised, paid)


def _collection_rows(
    observation: DomainObservation, scope_id: str, as_of: datetime
) -> tuple[DomainRecord, tuple[DomainRow, ...], Decimal | None]:
    status, cells, promises = _collection(observation, as_of)
    upcoming = [
        term
        for term in promises
        if term.status not in {"kept", "missed"}
        and as_of.date()
        <= term.due_at.astimezone(as_of.tzinfo).date()
        < as_of.date() + timedelta(days=7)
    ]
    remaining_amounts = [_remaining_term(term) for term in promises]
    promise_remaining = _total_known(remaining_amounts) if remaining_amounts else None
    forecast = _total_known(_remaining_term(term) for term in upcoming)
    balance = cells[2].value
    if upcoming:
        forecast = min(forecast, Decimal(balance)) if forecast is not None and balance else None
    cells.append(
        _cell(
            "remaining_promise",
            "Unfulfilled reviewed promise",
            _format(promise_remaining) if promise_remaining is not None else None,
            "NPR",
        )
    )
    if upcoming:
        cells.append(
            _cell(
                "forecast_promise",
                "Upcoming commitment within open balance",
                _format(forecast) if forecast is not None else None,
                "NPR",
            )
        )
    reviewed = None
    if observation.case and observation.case.collection_promise and len(promises) == 1:
        promise = observation.case.collection_promise
        (progress,) = promises
        reviewed = DomainCollectionsPromise(
            staff=promise.staff,
            amount=promise.amount,
            due_at=promise.due_at,
            reported_at=promise.reported_at,
            text=promise.text,
            status=progress.status,
            posted_since_baseline=progress.posted,
            source=_domain_source(promise.source, (promise.source_row,)),
            baseline_source=_domain_source(progress.baseline_sources[1], progress.baseline_rows),
        )
    record = _record(observation, scope_id, status, cells, reviewed_promise=reviewed)
    calendar = tuple(
        DomainRow(
            id=f"{record.id}:promise:{i}",
            label=record.label,
            status=term.status,
            case_ids=(record.id,),
            cells=(
                _cell("due", "Promise due", term.due_at.isoformat()),
                _cell("promised", "Reported commitment", term.promised, "NPR"),
                _cell(
                    "remaining",
                    "Unfulfilled reviewed promise",
                    _remaining_term(term),
                    "NPR",
                ),
            ),
        )
        for i, term in enumerate(promises)
    )
    return record, calendar, forecast


def _total_known(amounts: Iterable[str | None]) -> Decimal | None:
    total = Decimal(0)
    for amount in amounts:
        if amount is None:
            return None
        total += Decimal(amount)
    return total


def _order_stage(lines: Sequence[DomainRecord]) -> Status:
    states = {line.status for line in lines}
    if "unknown" in states:
        return "unknown"
    if states == {"fulfilled"}:
        return "fulfilled"
    if states <= {"fulfilled", "approved_quantity_fulfilled"}:
        return "approved_quantity_fulfilled"
    if states & {"partial", "approved_quantity_fulfilled", "fulfilled"}:
        return "partial"
    return "awaiting_clearance" if "awaiting_clearance" in states else "awaiting_acceptance"


def _pipeline_cells(lines: Sequence[DomainRecord]) -> tuple[DomainCell, ...]:
    count = _cell("lines", "Demand lines", str(len(lines)))
    operands = [_values(line) for line in lines]
    units = {line["requested"].unit for line in operands}
    if len(units) != 1 or None in units:
        return (count,)
    (unit,) = units
    measures = []
    for field, label in (
        ("requested", "Original demand"),
        ("cleared", "Finance cleared"),
        ("accepted", "Signed acceptance"),
    ):
        value = _total_known(
            line[field].value if line[field].unit == unit else None for line in operands
        )
        measures.append(_cell(field, label, _format(value) if value is not None else None, unit))
    return (count, *measures)


def find_workflow_records(
    kind: Preset,
    observations: Sequence[DomainObservation],
    selectors: set[str],
    *,
    as_of: datetime,
    scope_id: str,
) -> dict[str, DomainRecord]:
    """Open exact authorized rows even when their groups fall outside the summary limit."""
    found = {}
    for observation in observations:
        matching = selectors & {source_record_id(scope_id, observation.key)}
        if observation.case and observation.case.case_id in selectors:
            matching.add(observation.case.case_id)
        if matching:
            with localcontext() as exact:
                exact.prec = 512
                record = (
                    _collection_rows(observation, scope_id, as_of)[0]
                    if kind == "collections"
                    else project_workflow_record(kind, observation, scope_id=scope_id)
                )
            found.update(dict.fromkeys(matching, record))
            if found.keys() == selectors:
                break
    return found


def build_workflow_domain(
    kind: Preset,
    observations: Sequence[DomainObservation],
    *,
    as_of: datetime,
    scope_id: str,
) -> DomainProjection:
    """Project one authorized installation and bind each metric to its displayed records."""
    width = 2 if kind == "orders" else 1 if kind in {"dispatch", "lost_sales"} else 4
    selected = _selected(observations, width)
    eligible = sum(row.measures[0] is not None for row in observations)
    with localcontext() as exact:
        exact.prec = 512
        return _build_domain(kind, selected, eligible, as_of, scope_id)


def _build_domain(
    kind: Preset,
    selected: Sequence[DomainObservation],
    eligible: int,
    as_of: datetime,
    scope_id: str,
) -> DomainProjection:
    current = [row for row in selected if row.measures[0] is not None]
    excluded = eligible - len(current)
    all_records: list[DomainRecord] = []
    metrics: list[DomainMetric] = []
    views: list[DomainVisual] = []

    def metric(
        id: str,
        label: str,
        value: str | int | None,
        unit: str,
        contributing: Iterable[str],
        *,
        incomplete: bool = False,
        denominator: int | None = None,
        denominator_cases: Sequence[str] = (),
        forecast: bool = False,
    ) -> None:
        partial = bool(incomplete or excluded)
        metrics.append(
            DomainMetric(
                id=id,
                label=label,
                value=None if value is None else str(value),
                unit=unit,
                status=(
                    ("unknown" if value is None else "partial" if partial else "known")
                    if current
                    else ("unknown" if eligible else "not_applicable")
                ),
                case_ids=tuple(contributing),
                numerator=str(value) if value is not None and denominator is not None else None,
                denominator=None if denominator is None else str(denominator),
                denominator_case_ids=tuple(denominator_cases),
                reason="Coverage is incomplete for this measure." if partial else None,
                as_of=as_of,
                time_basis="forecast" if forecast else "snapshot",
            )
        )

    if kind == "collections":
        calendar: list[DomainRow] = []
        forecast_records: list[DomainRecord] = []
        forecast_total = Decimal(0)
        forecast_incomplete = False
        for observation in selected:
            record, entries, forecast = _collection_rows(observation, scope_id, as_of)
            all_records.append(record)
            calendar.extend(entries)
            if not record.in_current_cohort:
                continue
            if forecast is None:
                forecast_incomplete = True
            elif forecast:
                forecast_records.append(record)
                forecast_total += forecast
        known_balance = [row for row in all_records if row.status != "unknown"]
        metric(
            "tracked-overdue-balance",
            "Remaining overdue in reviewed invoices",
            _format(_sum(_values(row)["overdue_balance"] for row in known_balance))
            if known_balance
            else None,
            "NPR",
            _ids(known_balance),
            incomplete=len(known_balance) < len(current),
        )
        metric(
            "tracked-promises-next-seven-days",
            "Reviewed promises due in the next 7 calendar days",
            None if forecast_incomplete and not forecast_records else _format(forecast_total),
            "NPR",
            _ids(forecast_records),
            incomplete=forecast_incomplete,
            forecast=True,
        )
        views.append(
            DomainVisual(
                kind="payment_calendar", label="Reviewed payment promises", rows=tuple(calendar)
            )
        )
    else:
        all_records.extend(
            project_workflow_record(kind, observation, scope_id=scope_id)
            for observation in selected
        )

    visual_kind, visual_label = _VISUALS[kind]
    records = [row for row in all_records if row.in_current_cohort]
    rows = [
        DomainRow(
            id=row.id, label=row.label, status=row.status, case_ids=row.case_ids, cells=row.cells
        )
        for row in records
    ]
    if kind == "orders":
        groups = _group(records, 2)
        rows = [
            DomainRow(
                id=lines[0].id,
                label=" / ".join(key),
                status=_order_stage(lines),
                case_ids=_ids(lines),
                cells=_pipeline_cells(lines),
            )
            for key, lines in groups.items()
        ]
        fulfilled = [row for row in rows if row.status == "fulfilled"]
        known_states = all(row.status != "unknown" for row in rows)
        metric("tracked-orders", "Reviewed dealer requests", len(rows), "requests", _ids(records))
        metric(
            "tracked-fulfilled-orders",
            "Original demand fulfilled",
            len(fulfilled),
            "requests",
            (id for row in fulfilled for id in row.case_ids),
            incomplete=not known_states,
        )
        blocked = [
            row
            for row in records
            if any(
                (requested := _values(row)["requested"]).value is not None
                and (other := _values(row)[field]).value is not None
                and other.unit == requested.unit
                and Decimal(other.value) < Decimal(requested.value)
                for field in ("cleared", "stock")
            )
        ]
        metric(
            "tracked-blocked-orders",
            "Requests with a recorded finance or stock constraint",
            len(_group(blocked, 2)),
            "requests",
            _ids(blocked),
            incomplete=not known_states,
        )
        unit_groups: dict[str, list[DomainRecord]] = defaultdict(list)
        for row in records:
            cell = _values(row)["requested"]
            if cell.value is not None and cell.unit:
                unit_groups[cell.unit].append(row)
        for i, (unit, unit_rows) in enumerate(sorted(unit_groups.items())):
            metric(
                f"tracked-requested-quantity-{i}",
                "Original demand by recorded unit",
                _format(_sum(_values(row)["requested"] for row in unit_rows)),
                unit,
                _ids(unit_rows),
                incomplete=sum(map(len, unit_groups.values())) < len(records),
            )
    elif kind == "lost_sales":
        declines = [row for row in records if row.status in {"decline", "recovered"}]
        known = [row for row in records if _values(row)["review_volume"].value is not None]
        metric(
            "tracked-declining-dealers",
            "Outlets below the review threshold",
            len(_group(declines, 1)),
            "outlets",
            _ids(declines),
            incomplete=any(row.status == "unknown" for row in records),
        )
        metric(
            "tracked-sales-volume",
            "Recorded review volume across reviewed groups",
            _format(_sum(_values(row)["review_volume"] for row in known)) if known else None,
            "tonnes",
            _ids(known),
            incomplete=len(known) != len(records),
        )
        recovered = [row for row in records if row.status == "recovered"]
        metric(
            "tracked-sales-recovered",
            "Outlets with later postings at the recovery floor",
            len(_group(recovered, 1)),
            "outlets",
            _ids(recovered),
            incomplete=any(_values(row)["later_posted"].value is None for row in declines),
        )
    elif kind == "dispatch":
        movements = _group(records, 1)
        reconciled = [
            lines
            for lines in movements.values()
            if all(row.status == "reconciled" for row in lines)
        ]
        missing_movements = [
            lines
            for lines in movements.values()
            if any(row.status == "missing_receipt" for row in lines)
        ]
        mismatched = [
            lines for lines in movements.values() if any(row.status == "mismatch" for row in lines)
        ]
        metric(
            "tracked-dispatched-movements",
            "Reviewed dispatched shipments",
            len(movements),
            "shipments",
            _ids(records),
        )
        metric(
            "tracked-reconciled-movements",
            "Shipments fully signed accepted",
            len(reconciled) if movements else None,
            "shipments",
            _ids(row for lines in reconciled for row in lines),
            denominator=len(movements) if movements else None,
            denominator_cases=_ids(records),
            incomplete=any(row.status == "unknown" for row in records),
        )
        metric(
            "tracked-missing-receipts",
            "Shipments missing a signed receiving note",
            len(missing_movements),
            "shipments",
            _ids(row for lines in missing_movements for row in lines),
        )
        metric(
            "tracked-dispatch-mismatches",
            "Shipments with an acceptance discrepancy",
            len(mismatched),
            "shipments",
            _ids(row for lines in mismatched for row in lines),
        )
    elif kind == "management":
        measured = [row for row in records if row.status == "measured"]
        metric(
            "electricity-investigations",
            "Sites with a complete electricity comparison",
            len(measured),
            "sites",
            _ids(measured),
            denominator=len(records) if records else None,
            denominator_cases=_ids(records),
        )
    elif kind == "daily":
        matched = [row for row in records if row.status == "matched"]
        variance = [row for row in records if row.status in {"shortage", "surplus"}]
        missing = [row for row in records if row.status == "unknown"]
        metric(
            "yard-checks-passed",
            "Yard checks within tolerance",
            len(matched) if records else None,
            "checks",
            _ids(matched),
            denominator=len(records) if records else None,
            denominator_cases=_ids(records),
        )
        metric(
            "yard-variance-checks",
            "Yard checks with shortage or surplus",
            len(variance),
            "checks",
            _ids(variance),
        )
        metric(
            "yard-missing-checks",
            "Yard checks with incomplete evidence",
            len(missing),
            "checks",
            _ids(missing),
        )
    views.insert(0, DomainVisual(kind=visual_kind, label=visual_label, rows=tuple(rows)))
    coverage = _COVERAGE[kind]
    if excluded:
        coverage = (
            f"{coverage} Showing {len(records)} checked records. "
            f"{excluded} outside the display limit."
        )
    if len(all_records) > len(records):
        coverage = f"{coverage} Saved cases missing from the current export remain available."
    return DomainProjection(
        coverage_label=coverage,
        inspected_count=len(records),
        eligible_count=eligible,
        excluded_count=excluded,
        records=tuple(all_records),
        metrics=tuple(metrics),
        views=tuple(views),
    )


STAFF_EXPORT_MEDIA_TYPE = CSV


def workflow_work_inputs_changed(frame: WorkFrame, refs: tuple[ArtifactRef, ...]) -> bool:
    current = {(ref.resource_id, ref.artifact_id): ref for ref in refs}
    for result in frame.results:
        if (
            result.tool != MEASURE_RECORDS
            or result.status != "completed"
            or result.command_id in frame.invalidated_commands
        ):
            continue
        measures = RecordMeasurementsResult.model_validate_json(result.data_json)
        for measure in measures.results:
            for ref in measure.sources:
                head = current.get((ref.resource_id, ref.artifact_id))
                if head and (head.logical_revision, head.sha256) != (
                    ref.logical_revision,
                    ref.sha256,
                ):
                    return True
    return False


def historical_workflow_collection_postings(
    service: StaffCaseService,
    principal: PrincipalContext,
    spec: StaffCaseSubscription,
    source: FollowUpSource,
) -> dict[tuple[str, ...], RecordRow]:
    """Replay the accepted bank revision with the subscription's reviewed NPR selector."""
    bank = spec.settlement.sources[1]
    if (bank.source.resource_id, bank.source.artifact_id) != (
        source.resource_id,
        source.artifact_id,
    ):
        return {}
    ref = service.host.artifacts.reference(
        principal,
        source.resource_id,
        source.artifact_id,
        source.logical_revision,
    )
    accepted = service._accepted(principal, ref)
    if accepted.evidence_id != source.evidence_id:
        return {}
    result = evaluate_records(
        service.host.artifacts,
        principal,
        RecordCheck(
            sources=(bank.model_copy(update={"source": accepted}),),
            operation="sum",
            comparison="ge",
            threshold="0",
        ),
    )
    return {row.key: row for row in result.rows}


def read_staff_original_rows(
    store: ArtifactStore,
    principal: PrincipalContext,
    ref: ArtifactRef,
    positions: frozenset[int] | None,
) -> list[tuple[int, dict[str, Any]]]:
    """Read an authorized accepted CSV, optionally restricted to exact contributing rows."""
    if ref.media_type != STAFF_EXPORT_MEDIA_TYPE:
        raise LookupError("The original table format cannot be opened in this workflow.")
    original = read_table_with_rows(store.read(principal, ref), ref.media_type)
    if positions is None:
        return original
    rows = [(number, cells) for number, cells in original if number in positions]
    if {number for number, _ in rows} != positions:
        raise ReviewPending("The contributing rows changed. Open the current records.")
    return rows


def inspect_staff_export(
    raw: bytes,
    media_type: str,
    columns: Sequence[str],
) -> tuple[int, tuple[int, dict[str, str]] | None]:
    """Check the preset's required columns and return its reviewed row count and sample."""
    if media_type != STAFF_EXPORT_MEDIA_TYPE:
        raise ValueError("Export this input as CSV.")
    try:
        rows = read_table_with_rows(raw, media_type)
        headers = (
            rows[0][1].keys()
            if rows
            else next(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline="")), ())
        )
    except csv.Error as error:
        raise ValueError(str(error)) from error
    missing = tuple(field for field in columns if field not in headers)
    if missing:
        raise ValueError("Required columns are missing: " + ", ".join(missing) + ".")
    if not rows:
        return 0, None
    row, record = rows[0]
    return len(rows), (
        row,
        {field: str(record[field])[:240] if record[field] is not None else "" for field in columns},
    )
