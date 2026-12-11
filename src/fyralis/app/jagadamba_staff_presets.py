"""Versioned Jagadamba workflows bound to issued originals at setup time."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from fyralis.connectors import (
    NumericPredicate,
    ProductTerm,
    RecordCheck,
    RecordComparison,
    RecordGroupAnchor,
    RecordSource,
)
from fyralis.tools import ArtifactRef

_Refs = Mapping[str, ArtifactRef]
_Checks = tuple[RecordCheck, RecordCheck, RecordCheck, tuple[RecordCheck, ...]]

_COLLECTION_FILES = ("aged-bills.csv", "bank-allocations.csv")
_ORDER_FILES = ("demand-book.csv", "signed-acceptances.csv")
_LOST_SALES_FILES = ("outlet-months.csv", "later-trading.csv")
_DISPATCH_FILES = ("gate-loads.csv", "receiver-notes.csv")
_MANAGEMENT_FILES = ("meter-bills.csv", "plant-output.csv")
_DAILY_FILES = ("yard-movements.csv", "physical-survey.csv")


@dataclass(frozen=True)
class StaffWorkflowPreset:
    label: str
    primary_label: str
    sources: tuple[str, ...]
    staff_questions: tuple[tuple[str, str], ...]
    checks: Callable[[_Refs], _Checks]
    measurement_labels: tuple[str, ...] = ()
    progress_source: int | None = None
    version: int = 1

    @property
    def roles(self) -> tuple[str, ...]:
        return tuple(role for role, _ in self.staff_questions)

    @property
    def questions(self) -> tuple[str, ...]:
        return tuple(question for _, question in self.staff_questions)


def _check(
    operation: str,
    *sources: RecordSource,
    comparison: RecordComparison = "le",
    threshold: str = "0",
    products: tuple[ProductTerm, ...] = (),
) -> RecordCheck:
    return RecordCheck.model_validate(
        {
            "sources": sources,
            "operation": operation,
            "comparison": comparison,
            "threshold": threshold,
            "products": products,
        }
    )


def _following(
    primary: RecordCheck,
    *,
    opening_sources: tuple[RecordSource, ...] | None = None,
    opening_threshold: str = "0",
    settlement_sources: tuple[RecordSource, ...] | None = None,
    supplemental: tuple[RecordCheck, ...] = (),
) -> _Checks:
    opening = _check(
        primary.operation,
        *(opening_sources or primary.sources),
        comparison="gt",
        threshold=opening_threshold,
    )
    settlement = _check(primary.operation, *settlement_sources) if settlement_sources else primary
    return primary, opening, settlement, supplemental


def _collections(refs: _Refs) -> _Checks:
    bills, bank = (refs[name] for name in _COLLECTION_FILES)
    keys = ("account", "bill")
    billed = RecordSource(source=bills, keys=keys, value="overdue_rupees")
    at_least_15_days_late = RecordSource(
        source=bills,
        keys=keys,
        value="overdue_rupees",
        where_numeric=(NumericPredicate(column="days_late", comparison="ge", threshold="15"),),
    )
    posted = RecordSource(
        source=bank,
        keys=keys,
        value="allocated_rupees",
        aggregate="sum",
        row_id="posting",
        where={"currency": "NPR"},
    )
    return _following(
        _check("difference", billed, posted),
        opening_sources=(at_least_15_days_late, posted),
        opening_threshold="100000",
    )


def _orders(refs: _Refs) -> _Checks:
    demand, receipts = (refs[name] for name in _ORDER_FILES)
    keys = ("dealer", "request", "line")
    requested = RecordSource(source=demand, keys=keys, value="requested_bags", unit="unit")
    cleared = RecordSource(source=demand, keys=keys, value="credit_approved_bags", unit="unit")
    available = RecordSource(source=demand, keys=keys, value="available_bags", unit="unit")
    accepted = RecordSource(
        source=receipts,
        keys=keys,
        value="accepted_bags",
        aggregate="sum",
        row_id="receipt",
        unit="unit",
    )
    arrived = RecordSource(
        source=receipts,
        keys=keys,
        value="arrived_bags",
        aggregate="sum",
        row_id="receipt",
        unit="unit",
    )
    return _following(
        _check("unfulfilled", requested, cleared, accepted),
        supplemental=(
            _check("sum", arrived, comparison="ge"),
            _check("sum", available, comparison="ge"),
        ),
    )


def _lost_sales(refs: _Refs) -> _Checks:
    history, trading = (refs[name] for name in _LOST_SALES_FILES)
    keys = ("outlet", "territory")

    def average(weight: str) -> RecordSource:
        return RecordSource(
            source=history,
            keys=keys,
            value="tonnes",
            where={"window": "baseline"},
            aggregate="average",
            row_id="period",
            row_id_scope="group",
            expected_rows=6,
            weight=weight,
        )

    floor = average("0.75")
    latest = RecordSource(source=history, keys=keys, value="tonnes", where={"window": "review"})
    later = RecordSource(
        source=trading,
        keys=keys,
        value="actual_tonnes",
        aggregate="sum",
        row_id="posting",
    )
    contribution = RecordSource(
        source=trading,
        keys=keys,
        value="actual_tonnes",
        aggregate="sum",
        row_id="posting",
        multiply_by="margin_per_tonne",
    )
    return _following(
        _check("difference", floor, latest),
        settlement_sources=(floor, later),
        supplemental=(
            _check("difference", average("1"), latest, comparison="ge"),
            _check("sum", contribution, comparison="ge"),
        ),
    )


def _dispatch(refs: _Refs) -> _Checks:
    loads, receipts = (refs[name] for name in _DISPATCH_FILES)
    keys = ("shipment", "product_line")
    sent = RecordSource(source=loads, keys=keys, value="shipped", unit="unit")
    accepted = RecordSource(
        source=receipts,
        keys=keys,
        value="accepted",
        aggregate="sum",
        row_id="note",
        unit="unit",
    )
    unloaded = RecordSource(
        source=receipts,
        keys=keys,
        value="unloaded",
        aggregate="sum",
        row_id="note",
        unit="unit",
    )
    return _following(
        _check("unfulfilled", sent, sent, accepted),
        supplemental=(_check("sum", unloaded, comparison="ge"),),
    )


def _management(refs: _Refs) -> _Checks:
    bills, production = (refs[name] for name in _MANAGEMENT_FILES)
    keys = ("site",)

    def bill(period: str, value: str, weight: str = "1") -> RecordSource:
        return RecordSource(
            source=bills, keys=keys, value=value, where={"period": period}, weight=weight
        )

    def output(period: str) -> RecordSource:
        return RecordSource(
            source=production, keys=keys, value="posted_tonnes", where={"period": period}
        )

    current_kwh, prior_kwh = bill("current", "kwh"), bill("prior", "kwh")
    current_bill, prior_bill = (
        bill("current", "billed_rupees"),
        bill("prior", "billed_rupees", "-1"),
    )
    return _following(
        _check("ratio", current_kwh, output("current")),
        supplemental=(
            _check("ratio", prior_kwh, output("prior"), comparison="ge"),
            _check("sum", current_bill, prior_bill, comparison="ge"),
            _check(
                "sum_products",
                current_kwh,
                bill("current", "tariff_per_kwh"),
                bill("prior", "tariff_per_kwh", "-1"),
                comparison="ge",
                products=((0, 1), (0, 2)),
            ),
            _check(
                "sum_products",
                current_bill,
                prior_bill,
                current_kwh,
                bill("current", "tariff_per_kwh", "-1"),
                bill("prior", "tariff_per_kwh"),
                comparison="ge",
                products=((0,), (1,), (2, 3), (2, 4)),
            ),
        ),
    )


def require_daily_opening(check: RecordCheck) -> RecordCheck:
    """Apply the opening-balance rule to a previously reviewed Daily ledger selector."""
    ledger, survey = check.sources
    if ledger.group_anchor is None:
        ledger = ledger.model_copy(
            update={
                "group_anchor": RecordGroupAnchor(column="movement", value="opening"),
            }
        )
    return check.model_copy(update={"sources": (ledger, survey)})


def _daily(refs: _Refs) -> _Checks:
    movements, survey = (refs[name] for name in _DAILY_FILES)
    keys = ("yard", "cutoff")
    # The movement original is the posted ledger. Suggested transfers stay in staff replies.
    closing = RecordSource(
        source=movements,
        keys=keys,
        value="tonnes",
        aggregate="sum",
        row_id="event",
    )
    counted = RecordSource(source=survey, keys=keys, value="counted_tonnes")
    return _following(require_daily_opening(_check("difference", closing, counted)))


PRESETS: Mapping[str, StaffWorkflowPreset] = MappingProxyType(
    {
        "collections": StaffWorkflowPreset(
            label="Cash collections",
            primary_label="Outstanding overdue balance (NPR)",
            sources=_COLLECTION_FILES,
            staff_questions=(
                (
                    "sales",
                    "For {key_0}, invoice {key_1}, NPR {value} remains overdue. "
                    "Which amounts and dates did the customer promise, and why is it late?",
                ),
            ),
            checks=_collections,
            progress_source=1,
        ),
        "orders": StaffWorkflowPreset(
            label="Sales order fulfilment",
            primary_label="Original demand still unfulfilled (bags)",
            sources=_ORDER_FILES,
            staff_questions=(
                (
                    "sales",
                    "Forward the original order from {key_0} for {key_1}, line {key_2}, "
                    "and confirm grade, price, destination and requested date.",
                ),
                (
                    "finance",
                    "How many bags can Finance clear for {key_0}, order {key_1}, "
                    "line {key_2}, under the current credit limit?",
                ),
            ),
            checks=_orders,
            measurement_labels=("Arrived bags", "Available stock in bags"),
        ),
        "lost_sales": StaffWorkflowPreset(
            label="Dealer sales recovery",
            primary_label="Sales volume gap to the recovery threshold (tonnes)",
            sources=_LOST_SALES_FILES,
            staff_questions=(
                (
                    "sales",
                    "What did outlet {key_0} in {key_1} report about the sales decline, "
                    "local demand and competitors' terms?",
                ),
                (
                    "commercial",
                    "What follow-up do you approve for {key_0} in {key_1} "
                    "under the existing prices and credit terms?",
                ),
            ),
            checks=_lost_sales,
            measurement_labels=("Decline from the six-month average", "Later posted contribution"),
        ),
        "dispatch": StaffWorkflowPreset(
            label="Dispatch and receipt reconciliation",
            primary_label="Shipped bags awaiting signed acceptance",
            sources=_DISPATCH_FILES,
            staff_questions=(
                (
                    "dispatch",
                    "What does the carrier report about the {value} bags still open "
                    "for shipment {key_0}, line {key_1}? Include any signed evidence.",
                ),
                (
                    "receiving",
                    "For shipment {key_0}, line {key_1}, how many additional bags "
                    "can Receiving sign for, and which bags remain disputed?",
                ),
            ),
            checks=_dispatch,
            measurement_labels=("Unloaded bags",),
        ),
        "management": StaffWorkflowPreset(
            label="Electricity cost investigation",
            primary_label="Current electricity use per tonne (kWh/t)",
            sources=_MANAGEMENT_FILES,
            staff_questions=(
                (
                    "finance",
                    "Confirm the prior and current electricity bills and tariffs for {key_0}.",
                ),
                ("production", "Confirm the posted tonnes for {key_0} in both billing periods."),
                (
                    "engineering",
                    "What may explain the change in electricity use per tonne at {key_0}? "
                    "Share signed measurements and the cost of any proposed investigation.",
                ),
            ),
            checks=_management,
            measurement_labels=(
                "Prior electricity use per tonne",
                "Change in billed amount",
                "Tariff effect at current use",
                "Remaining change in billed amount",
            ),
        ),
        "daily": StaffWorkflowPreset(
            label="Daily stock reconciliation",
            primary_label="Ledger stock less physical count (tonnes)",
            sources=_DAILY_FILES,
            staff_questions=(
                (
                    "stores",
                    "The ledger for {key_0} at {key_1} differs from the count by "
                    "{value} tonnes. Where might they have gone, and is there a signed "
                    "transfer for this yard and cutoff?",
                ),
            ),
            checks=_daily,
        ),
    }
)
