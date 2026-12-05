from datetime import datetime
from decimal import Decimal

import pytest

from fyralis.connectors.operations.jagadamba_procurement import control_total, evaluate, normalize
from tests.support.jagadamba_procurement_fixtures import (
    ASK_CASES,
    EXPORTS,
    SOURCE_AS_OF,
    base_rows,
    freight,
    purchase,
)

AS_OF = datetime.fromisoformat(SOURCE_AS_OF)


def group(result, month="2026-12", supplier="alpha", grade="A"):
    return next(
        item
        for item in result["groups"]
        if (item["month"], item["supplier_id"], item["grade"]) == (month, supplier, grade)
    )


def test_weighted_landed_cost_and_freight_uses_original_rows():
    rows = normalize(base_rows())
    result = evaluate(rows, AS_OF, {"month": "2026-12", "grade": "A"})
    first = group(result)
    assert first["quantity_t"] == "15"
    assert first["landed_cost_npr"] == "160000.00"
    assert first["unit_cost_npr_per_t"] == "10666.67"
    assert first["source_rows"] == [3, 4, 8]
    assert group(result, supplier="beta")["unit_cost_npr_per_t"] == "12333.33"
    assert control_total(rows) == Decimal("420000")
    peer = result["comparisons"][0]
    assert [row["supplier_id"] for row in peer["suppliers"]] == ["alpha", "beta"]


def test_freight_allocation_uses_full_shipment_even_when_filter_selects_one_supplier():
    rows = normalize(
        [
            purchase("A", 2, "alpha", "2", "20000", shipment="shared"),
            purchase("B", 3, "beta", "3000", "30000", unit="kg", shipment="shared"),
            freight("F", 4, "shared", "100", "5", currency="USD", fx="130"),
        ]
    )
    result = evaluate(rows, AS_OF, {"supplier_id": "alpha"})
    assert group(result)["landed_cost_npr"] == "25200.00"
    assert group(result)["unit_cost_npr_per_t"] == "12600.00"
    assert group(result)["source_rows"] == [2, 3, 4]


def test_trend_approval_and_grade_scope():
    result = evaluate(
        normalize(base_rows()),
        AS_OF,
        {
            "month": "2026-12",
            "price_threshold_pct": "6",
            "volume_threshold_pct": "150",
        },
    )
    alpha = next(t for t in result["trends"] if t["supplier_id"] == "alpha")
    assert (alpha["price_change_pct"], alpha["volume_change_pct"]) == ("6.67", "200.00")
    assert alpha["source_rows"] == [2, 3, 4, 8]
    assert {(item["category"], item["amount"]) for item in result["findings"]} == {
        ("price_increase", "6.67"),
        ("volume_increase", "200.00"),
    }
    assert {
        item["grade"]: [entry["supplier_id"] for entry in item["suppliers"]]
        for item in result["comparisons"]
    } == {"A": ["alpha", "beta"], "B": ["beta"]}


def test_incomplete_freight_blocks_cost_then_corrected_export_restores_it():
    rows = base_rows()
    rows[-1]["allocation_tonnes"] = "11"
    before = evaluate(normalize(rows), AS_OF, {"supplier_id": "alpha", "month": "2026-12"})
    assert before["coverage"]["status"] == "partial"
    assert group(before)["unit_cost_npr_per_t"] is None
    assert before["findings"][0]["category"] == "unallocatable_freight"
    assert before["findings"][0]["source_rows"] == [3, 8]
    rows[-1]["allocation_tonnes"] = "10"
    after = evaluate(normalize(rows), AS_OF, {"supplier_id": "alpha", "month": "2026-12"})
    assert after["coverage"]["status"] == "complete"
    assert after["findings"] == []
    assert group(after)["unit_cost_npr_per_t"] == "10666.67"


def test_missing_fx_excludes_unqualified_amount_and_control():
    rows = base_rows()
    rows[3]["fx_rate_to_npr"] = ""
    normalized = normalize(rows)
    result = evaluate(normalized, AS_OF, {"supplier_id": "beta", "grade": "A"})
    assert control_total(normalized) is None
    assert group(result, supplier="beta")["landed_cost_npr"] is None
    assert result["coverage"]["status"] == "partial"
    assert result["findings"][0]["category"] == "missing_fx"


def test_uncounted_future_rows_and_malformed_keys_fail_before_acceptance():
    records = [
        *base_rows(),
        purchase("future", 9, "alpha", "20", "600000", date="2026-12-27"),
    ]
    assert group(evaluate(normalize(records), AS_OF, {}))["quantity_t"] == "15"
    records[-1]["row_id"] = "A-one"
    with pytest.raises(ValueError, match="unique"):
        normalize(records)


def test_subcent_findings_compare_unrounded_percent_and_report_at_approved_precision():
    rows = normalize(
        [
            purchase("previous", 2, "alpha", "1", "100000", date="2026-11-20"),
            purchase("current", 3, "alpha", "1", "100999.9"),
        ]
    )
    result = evaluate(rows, AS_OF, {"price_threshold_pct": "1"})
    assert result["trends"][0]["price_change_pct"] == "1.00"
    assert result["findings"] == []


@pytest.mark.parametrize("case", ASK_CASES, ids=lambda case: case["id"])
def test_independent_procurement_benchmark(case):
    export = EXPORTS[case["export"]]
    rows = normalize(export["rows"])
    expected_total = export["control_total"]
    assert control_total(rows) == (None if expected_total is None else Decimal(expected_total))
    result = evaluate(rows, datetime.fromisoformat(case["as_of"]), case["filters"])
    for pointer, expected in case["expected"].items():
        actual = result
        for component in pointer.split("."):
            actual = actual[int(component) if isinstance(actual, list) else component]
        assert actual == expected, pointer
    assert set(case["expected_source_rows"]) <= set(result["source_rows"])
