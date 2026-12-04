from datetime import datetime
from decimal import Decimal

import pytest

from fyralis.connectors.operations.jagadamba_freight_audit import (
    control_total,
    evaluate,
    measurements,
    normalize,
    period,
    validate_cutoff,
)
from fyralis.execution.comparison_rules import UpperComparisonRule, replay_rule
from tests.support.jagadamba_freight_audit_fixtures import freight_rows

AS_OF = datetime.fromisoformat("2026-12-02T09:00:00+05:45")
RULE = UpperComparisonRule(open_above_pct=110, recover_at_pct=105)


def test_three_outcomes_and_recovery_use_controlled_shipments_and_posted_credits():
    november = freight_rows("2026-11-01", (115, 108, 105), source_start=11)
    october = freight_rows("2026-10-01", source_start=2)
    rows = normalize(october + november)
    validate_cutoff(rows, AS_OF)
    observed = measurements(rows, AS_OF)
    current = [item for item in observed if item.period == period(AS_OF)]
    assert len(current) == 3
    assert [item.classify(RULE) for item in current] == ["open", "hold", "recover"]
    assert current[0].source_rows == (11, 12, 13)
    assert control_total(rows) == {"NPR": Decimal("6550")}

    corrected = freight_rows("2026-11-01", (115, 108, 105), credit=100, source_start=11)
    rows = normalize(october + corrected)
    validate_cutoff(rows, AS_OF)
    first_carrier = tuple(
        item for item in measurements(rows, AS_OF) if item.subject == current[0].subject
    )
    assert first_carrier[-1].values() == ("1050", "1000")
    assert first_carrier[-1].source_rows == (11, 12, 13, 14)
    assert (
        replay_rule(RULE, first_carrier, period(AS_OF), started=first_carrier[0].period)
        == "recovered"
    )
    assert control_total(rows) == {"NPR": Decimal("6450")}


def test_partial_price_or_mismatched_bill_cannot_close_an_open_route():
    october = freight_rows("2026-10-01", source_start=2)
    november = freight_rows("2026-11-01", (103, 108, 104), approved_first=False, source_start=11)
    rows = normalize(october + november)
    result = evaluate(rows, AS_OF, {"carrier_id": "C-A"})
    assert result["coverage"]["status"] == "partial"
    (item,) = result["rows"]
    assert item["approved_cost"] is None
    assert item["source_rows"] == [11, 12, 13]
    current_a = tuple(item for item in measurements(rows, AS_OF) if item.subject.startswith("C-A "))
    assert len(current_a) == 1
    assert replay_rule(RULE, current_a, period(AS_OF), started=current_a[0].period) == "unknown"

    november[0]["amount"] = "1000"
    november[1]["currency"] = "USD"
    rows = normalize(october + november)
    result = evaluate(rows, AS_OF, {"carrier_id": "C-A"})
    assert all(item["status"] == "unverified" for item in result["rows"])
    assert "Shipment carrier, route, currency or service month does not match" in {
        issue for item in result["rows"] for issue in item["issues"]
    }
    assert all(
        item.period != period(AS_OF) or not item.subject.startswith("C-A ")
        for item in measurements(rows, AS_OF)
    )


def test_credit_without_its_bill_and_bad_control_do_not_issue_measurements():
    rows = freight_rows("2026-11-01", credit=100)
    rows[2]["bill_id"] = "different-bill"
    rows[3]["posting_count"] = "1"
    normalized = normalize(rows)
    issue_rows = evaluate(normalized, AS_OF, {"carrier_id": "C-A"})["rows"]
    (item,) = issue_rows
    assert item["status"] == "unverified"
    assert "Credit does not match a posted bill for this shipment" in item["issues"]
    assert "Shipment or posting count differs from the independent control" in item["issues"]
    assert not any(item.subject.startswith("C-A ") for item in measurements(normalized, AS_OF))


def test_rejects_a_future_posting_and_duplicate_posting_ids():
    rows = freight_rows("2026-11-01", credit=100)
    rows[2]["posted_on"] = "2026-12-03"
    with pytest.raises(ValueError, match="after the ERP cutoff"):
        validate_cutoff(normalize(rows), AS_OF)
    rows[2]["posting_id"] = rows[1]["posting_id"]
    with pytest.raises(ValueError, match="unique freight posting"):
        normalize(rows)
