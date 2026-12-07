"""The workspace reads reviewed original exports and the current native case identity."""

import csv
import io
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from fyralis.app.jagadamba_staff_presets import PRESETS
from fyralis.app.staff_cases import StaffCase, StaffCaseProgress
from fyralis.app.staff_preset_runtime import preset_measurement_checks
from fyralis.app.staff_workflow_records import (
    build_workflow_domain,
    read_preset_observations,
)
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.local_formats import CSV
from fyralis.connectors.operations.workflow_records import evaluate_records
from fyralis.foundation import AccessLabel
from tests.app.test_jagadamba_staff_presets import CASES, P

NOW = datetime(2026, 12, 8, tzinfo=UTC)


@pytest.fixture
def domain(tmp_path):
    store = WorkArtifactService(
        {"records": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource: principal == P,
    )

    def build(name, *, revisions=0, added=(), cases=()):
        fixture = next(case for case in CASES if case["id"] == name)
        data = {filename: list(rows) for filename, rows in fixture["fresh"].items()}
        for filename, row in [*fixture["revisions"][:revisions], *added]:
            data[filename].append(row)
        refs = {}
        for filename, rows in data.items():
            raw = io.StringIO(newline="")
            csv.writer(raw).writerows(rows)
            current = store.head(P, "records", filename)
            revision = current.logical_revision if current else None
            refs[filename] = store.put(
                P,
                f"{filename}:{revision}",
                "records",
                filename,
                raw.getvalue().encode(),
                CSV,
                expected_revision=revision,
            )
        preset = PRESETS[name]
        _, opening, settlement, _ = preset.checks(refs)
        results = tuple(evaluate_records(store, P, rule) for rule in (opening, settlement))
        service = SimpleNamespace(
            presets=SimpleNamespace(
                measurements=lambda p, spec, results, *, for_workspace: tuple(
                    (label, evaluate_records(store, p, rule))
                    for label, rule in preset_measurement_checks(
                        name, refs, for_workspace=for_workspace
                    )
                )
            )
        )
        # These original unit fixtures model the undated workflow profile. The
        # current reader requires the subscription's explicit cutoff policy.
        spec = SimpleNamespace(collections_cutoff=None)
        observations = read_preset_observations(service, P, spec, cases, results)
        return build_workflow_domain(name, observations, as_of=NOW, scope_id="review-1")

    return build


def fields(record):
    return {cell.id: cell.value for cell in record.cells}


def find(view, key):
    return next(record for record in view.records if record.key == key)


def test_collection_partial_and_reversal_keep_balance_and_promise_separate(domain):
    key = ("Cobalt", "F-73")
    native = StaffCase(
        case_id="native-invoice-case",
        key=key,
        status="open",
        progress=StaffCaseProgress(
            question_id="question",
            message_id="message",
            promised="170000.25",
            baseline="0",
            baseline_sources=(),
            baseline_rows=(),
            unit=None,
            due_at=NOW + timedelta(days=2),
        ),
    )
    partial = find(domain("collections", revisions=1, cases=(native,)), key)
    reversed_posting = find(domain("collections", revisions=2, cases=(native,)), key)
    assert partial.id == reversed_posting.id == native.case_id
    assert fields(partial)["overdue_balance"] == "195000"
    assert fields(partial)["remaining_promise"] == "130000.25"
    assert fields(reversed_posting)["overdue_balance"] == "210000"
    assert fields(reversed_posting)["remaining_promise"] == "145000.25"
    bank = next(
        ref for ref in reversed_posting.source_refs if ref.artifact_id == "bank-allocations.csv"
    )
    assert bank.logical_revision == 2 and len(bank.row_numbers) == 3


def test_ten_lakh_promise_on_a_larger_invoice(domain):
    key = ("Triveni", "FIN-20")
    case = StaffCase(
        case_id="finance-acceptance-case",
        key=key,
        status="open",
        progress=StaffCaseProgress(
            question_id="sales-question",
            message_id="sales-reply",
            promised="1000000",
            baseline="0",
            baseline_sources=(),
            baseline_rows=(),
            unit=None,
            due_at=NOW + timedelta(days=2),
        ),
    )
    additions = [("aged-bills.csv", [*key, "1550000", "21", "sales"])]
    for posting, amount, invoice, promise in (
        ("part", "600000", "950000", "400000"),
        ("reverse-part", "-600000", "1550000", "1000000"),
        ("replacement", "550000", "1000000", "450000"),
    ):
        additions.append(("bank-allocations.csv", [*key, posting, amount, "NPR"]))
        record = find(domain("collections", added=additions, cases=(case,)), key)
        assert record.id == case.case_id
        assert fields(record)["overdue_balance"] == invoice
        assert fields(record)["remaining_promise"] == promise


def test_reversal_below_baseline_does_not_increase_the_reported_commitment(domain):
    key = ("Cobalt", "F-73")
    native = StaffCase(
        case_id="native-invoice-case",
        key=key,
        status="open",
        progress=StaffCaseProgress(
            question_id="question",
            message_id="message",
            promised="275000",
            baseline="40000",
            baseline_sources=(),
            baseline_rows=(),
            unit=None,
            due_at=NOW + timedelta(days=2),
        ),
    )
    view = domain("collections", revisions=2, cases=(native,))
    record = find(view, key)
    assert fields(record)["remaining_promise"] == "275000"
    assert fields(record)["forecast_promise"] == "210000"
    forecast = next(metric for metric in view.metrics if metric.time_basis == "forecast")
    assert (forecast.value, forecast.case_ids) == ("210000", (record.id,))


def test_order_keeps_original_demand_after_cleared_quantity_is_fulfilled(domain):
    view = domain("orders", revisions=2)
    (record,) = view.records
    assert (fields(record)["requested"], fields(record)["cleared"], fields(record)["accepted"]) == (
        "88",
        "61",
        "61",
    )
    assert fields(record)["remaining_demand"] == "27"
    assert record.status == "approved_quantity_fulfilled"
    assert view.metrics[0].case_ids == (record.id,)
    assert all(item.key != ("Sora", "N-47", "9") for item in view.records)


def test_sales_keeps_review_comparison_distinct_from_later_postings(domain):
    original = find(domain("lost_sales"), ("Oriel", "North"))
    recovered = find(domain("lost_sales", revisions=2), ("Oriel", "North"))
    assert (fields(original)["review_volume"], fields(recovered)["review_volume"]) == ("51", "51")
    assert fields(recovered)["baseline_volume"] == "84"
    assert fields(recovered)["later_posted"] == "64"
    assert fields(recovered)["later_contribution"] == "1712"
    assert original.status == "decline" and recovered.status == "recovered"


def test_sales_floor_uses_exact_weighted_baseline_and_requires_six_periods(domain):
    history = "outlet-months.csv"
    trading = "later-trading.csv"
    with_precision = ("Precision", "North")
    incomplete = ("Incomplete", "North")
    no_review = ("No review", "North")
    added = [
        (history, [*key, str(period), tonnes, "0", "sales", "baseline"])
        for key, volumes in (
            (with_precision, ["1", "0", "0", "0", "0", "0"]),
            (incomplete, ["1"] * 5),
            (no_review, ["2"] * 6),
        )
        for period, tonnes in enumerate(volumes, 1)
    ]
    added.extend(
        (history, [*key, "7", "0", "0", "sales", "review"]) for key in (with_precision, incomplete)
    )
    added.extend(
        (trading, [*key, str(posting), "0.125", "0", "8"])
        for posting, key in enumerate((with_precision, incomplete), 4)
    )
    view = domain("lost_sales", added=added)
    exact = find(view, with_precision)
    assert fields(exact)["baseline_volume"] == "0.1666666666666666666666666666666667"
    assert fields(exact)["recovery_threshold"] == "0.125"
    assert fields(exact)["later_posted"] == "0.125" and exact.status == "recovered"
    uncovered = find(view, incomplete)
    assert uncovered.status == "unknown" and fields(uncovered)["recovery_threshold"] is None
    unreviewed = find(view, no_review)
    assert unreviewed.status == "unknown" and fields(unreviewed)["review_volume"] is None
    assert fields(unreviewed)["recovery_threshold"] == "1.5"


def test_dispatch_distinguishes_unloaded_signed_accepted_and_missing_receipt(domain):
    view = domain("dispatch", added=(("gate-loads.csv", ["W53", "1", "Flint", "12", "bags"]),))
    shipment = find(view, ("W52", "4"))
    assert fields(shipment)["unloaded"] == "173"
    assert fields(shipment)["accepted"] == "165"
    assert fields(shipment)["awaiting_acceptance"] == "8"
    assert fields(shipment)["signed_variance"] == "-8"
    missing = find(view, ("W53", "1"))
    assert missing.status == "missing_receipt" and fields(missing)["accepted"] is None
    assert fields(missing)["awaiting_acceptance"] is None
    late = find(domain("dispatch", revisions=2), shipment.key)
    assert late.id == shipment.id and late.status == "reconciled"
    assert [row.key for row in view.records if row.key[0] == "W52"] == [("W52", "4")]


def test_dispatch_duplicate_note_is_incomplete_without_manufacturing_a_variance(domain):
    view = domain(
        "dispatch",
        added=(("receiver-notes.csv", ["W52", "4", "DA", "105", "98", "bags"]),),
    )
    (record,) = view.records
    assert record.status == "unknown"
    assert fields(record)["signed_variance"] is None
    assert fields(record)["accepted"] is None
    metric = next(metric for metric in view.metrics if metric.id == "tracked-reconciled-movements")
    assert metric.status == "partial" and metric.denominator_case_ids == (record.id,)


def test_source_row_has_a_stable_link_when_it_later_gains_native_work(domain):
    key = ("W52", "4")
    earlier = find(domain("dispatch"), key)
    native = StaffCase(case_id="scheduled-dispatch", key=key, status="open")
    later = find(domain("dispatch", cases=(native,)), key)
    assert earlier.id == later.source_record_id
    assert earlier.native_case_id is None and later.native_case_id == native.case_id
    assert all(ref.logical_revision == 2 for ref in later.source_refs)


def test_electricity_cost_scope_uses_actual_bill_and_output_comparison(domain):
    view = domain("management")
    (record,) = view.records
    assert "electricity" in view.coverage_label.lower()
    assert fields(record)["current_intensity"] == "22"
    assert fields(record)["prior_intensity"] == "20"
    assert fields(record)["billed_change"] == "17040"
    assert fields(record)["tariff_effect"] == "6160"
    assert fields(record)["remaining_bill_change"] == "10880"


def test_daily_includes_initial_surplus_ledger_only_and_later_match(domain):
    view = domain(
        "daily",
        added=(
            ("yard-movements.csv", ["Rewa", "D7", "G7", "opening", "9.50000100000000000001"]),
            ("physical-survey.csv", ["Rewa", "D7", "C7", "10"]),
        ),
    )
    shortage = find(view, ("Rewa", "D9"))
    surplus = find(view, ("Rewa", "D7"))
    missing = find(view, ("Rewa", "D8"))
    assert shortage.status == "shortage" and fields(shortage)["ledger_less_count"] == "14"
    assert (
        surplus.status == "surplus"
        and fields(surplus)["ledger_less_count"] == "-0.49999899999999999999"
    )
    assert surplus.native_case_id is None
    assert missing.status == "unknown" and fields(missing)["ledger_less_count"] is None
    amounts = {metric.id: metric for metric in view.metrics}
    assert set(amounts["yard-variance-checks"].case_ids) == {shortage.id, surplus.id}
    assert amounts["yard-checks-passed"].denominator == "3"
    settled = find(domain("daily", revisions=2), shortage.key)
    assert settled.id == shortage.id and settled.status == "matched"
