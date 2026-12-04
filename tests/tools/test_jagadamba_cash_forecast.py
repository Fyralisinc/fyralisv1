"""Prove exact reserve comparisons and incomplete-cash containment."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from fyralis.connectors.operations import jagadamba_cash_forecast as forecast
from fyralis.execution.comparison_rules import ComparisonRule, replay_rule
from tests.support.jagadamba_cash_forecast_fixtures import cash_rows


def cutoff(day):
    return datetime.fromisoformat(f"{day}T20:00:00+05:45")


def located(rows):
    return [{**row, "source_row": index} for index, row in enumerate(rows, start=2)]


def test_controlled_cash_projection_and_rule_recovery():
    raw = located(
        cash_rows("2026-11-30") + cash_rows("2026-12-02", [("A", 105), ("B", 95), ("C", 110)])
    )
    rows = forecast.normalize(raw)
    assert [row["source_row"] for row in rows] == [row["source_row"] for row in raw]
    forecast.validate_cutoff(rows, cutoff("2026-12-02"))
    assert forecast.control_total(rows) == {"NPR": "420"}

    november = forecast.evaluate(rows, cutoff("2026-11-30"), {})
    assert november["coverage"]["status"] == "complete"
    assert november["rows"][0] == {
        "account_id": "A",
        "currency": "NPR",
        "snapshot_date": "2026-11-30",
        "horizon_end": "2026-12-30",
        "opening_balance": "140",
        "reserve": "100",
        "projected_inflows": "25",
        "projected_outflows": "60",
        "closing_balance": "105",
        "minimum_balance": "80",
        "minimum_date": "2026-12-03",
        "status": "complete",
        "source_rows": list(range(2, 9)),
    }
    rule = ComparisonRule(open_below_pct=90, recover_at_pct=100)
    measurements = forecast.measurements(rows, cutoff("2026-12-02"))
    first_month = [item for item in measurements if item.period == date(2026, 11, 1)]
    assert [(item.subject, item.classify(rule)) for item in first_month] == [
        ("A/NPR", "open"),
        ("B/NPR", "hold"),
        ("C/NPR", "recover"),
    ]
    a = tuple(item for item in measurements if item.subject == "A/NPR")
    assert replay_rule(rule, a, forecast.period(cutoff("2026-12-02"))) == "recovered"
    schedule = forecast.evaluate(
        rows, cutoff("2026-11-30"), {"view": "cash_schedule", "account_id": "A"}
    )
    assert schedule["rows"][0] == {
        "account_id": "A",
        "currency": "NPR",
        "date": "2026-12-03",
        "inflows": "25",
        "outflows": "60",
        "minimum_balance": "80",
        "closing_balance": "105",
        "source_rows": list(range(2, 9)),
    }


def test_omission_and_short_coverage_do_not_supply_current_cash_evidence():
    incomplete = cash_rows("2026-12-02", [("B", 105), ("C", 110)])
    incomplete[-1]["covered_through"] = "2026-12-19"
    raw = located(cash_rows("2026-12-01") + incomplete)
    rows = forecast.normalize(raw)
    current = forecast.evaluate(rows, cutoff("2026-12-02"), {})
    assert [(row["account_id"], row["status"]) for row in current["rows"]] == [
        ("A", "partial"),
        ("B", "complete"),
        ("C", "partial"),
    ]
    assert current["coverage"]["status"] == "partial"
    assert "minimum_balance" not in current["rows"][0]
    assert "minimum_balance" not in current["rows"][2]
    measurements = forecast.measurements(rows, cutoff("2026-12-02"))
    assert [(item.subject, item.observed) for item in measurements] == [("B/NPR", Decimal(105))]


def test_independent_controls_and_obligation_identity_prevent_false_cash():
    raw = cash_rows("2026-12-02", [("A", 80), ("B", 95)])
    raw[3]["record_id"] = raw[10]["record_id"]
    with pytest.raises(ValueError, match="Duplicate cash"):
        forecast.normalize(located(raw))

    raw = cash_rows("2026-12-02", [("A", 80)])
    raw[-1]["expected_inflow"] = "27"
    incomplete = forecast.normalize(located(raw))
    assert forecast.measurements(incomplete, cutoff("2026-12-02")) == ()
    assert (
        forecast.evaluate(incomplete, cutoff("2026-12-02"), {})["coverage"]["status"] == "partial"
    )
    with pytest.raises(ValueError, match="later than"):
        forecast.validate_cutoff(incomplete, cutoff("2026-12-01"))
