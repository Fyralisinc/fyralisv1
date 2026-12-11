"""Exact contribution from controlled sales, costs and posted returns."""

from datetime import datetime
from decimal import Decimal

import pytest

from fyralis.connectors.operations import jagadamba_profitability as profitability
from fyralis.execution.comparison_rules import ComparisonRule, replay_rule
from tests.support.jagadamba_profitability_fixtures import sample_rows

CUTOFF = datetime.fromisoformat("2026-12-02T12:00:00+05:45")


def normalized(rows):
    return profitability.normalize([{**row, "source_row": i} for i, row in enumerate(rows, 2)])


def test_monthly_contribution_classifies_exact_margins_and_recovers():
    rows = normalized(sample_rows())
    profitability.validate_cutoff(rows, CUTOFF)
    assert profitability.control_total(rows) == {"NPR": Decimal("12000")}
    band = ComparisonRule(open_below_pct=90, recover_at_pct=100)
    messages = profitability.measurements(rows, CUTOFF)
    assert [item.classify(band) for item in messages] == ["open", "hold", "recover"]
    assert messages[0].observed == Decimal("800")
    assert messages[0].source_rows == (2, 3)
    selected = profitability.evaluate(rows, CUTOFF, {"dealer_id": "A"})["rows"]
    assert len(selected) == 1 and selected[0]["contribution_npr_per_tonne"] == "80.00"
    corrected_rows = normalized(sample_rows(105, month="2026-12", prior_margin=80))
    next_cutoff = datetime.fromisoformat("2027-01-02T12:00:00+05:45")
    new = profitability.measurements(corrected_rows, next_cutoff)
    a_history = tuple(item for item in new if item.subject == messages[0].subject)
    assert (
        replay_rule(
            band,
            a_history,
            profitability.period(next_cutoff),
            started=messages[0].period,
        )
        == "recovered"
    )


def test_missing_freight_withholds_contribution_and_corrected_controls_recover():
    raw = sample_rows()
    raw[0]["freight_npr"] = ""
    partial = normalized(raw)
    item = profitability.evaluate(partial, CUTOFF, {"dealer_id": "A"})
    assert item["coverage"]["status"] == "partial"
    assert item["rows"][0]["contribution_npr"] is None
    assert len(profitability.measurements(partial, CUTOFF)) == 2
    raw[0]["freight_npr"] = "250"
    with pytest.raises(ValueError, match="freight_npr"):
        normalized(raw)
    raw[1]["freight_npr"] = "250"
    corrected = normalized(raw)
    assert profitability.measurements(corrected, CUTOFF)[0].observed == Decimal("850")


def test_signed_posted_return_and_order_drilldown_preserve_source_rows():
    raw = sample_rows()[:2]
    raw.append(
        {
            **raw[0],
            "kind": "return",
            "posting_id": "RETURN-1",
            "tonnes": "2",
            "gross_npr": "-800",
            "discount_npr": "-20",
            "variable_cost_npr": "-520",
            "freight_npr": "100",
            "credit_cost_npr": "0",
        }
    )
    raw[1].update(
        {
            "tonnes": "8",
            "posting_count": "2",
            "gross_npr": "3200",
            "discount_npr": "80",
            "variable_cost_npr": "2080",
            "freight_npr": "400",
            "credit_cost_npr": "200",
        }
    )
    rows = normalized(raw)
    (result,) = profitability.evaluate(
        rows,
        CUTOFF,
        {
            "view": "orders",
            "order_id": "ORDER-A-2026-11",
        },
    )["rows"]
    assert result["net_tonnes"] == "8"
    assert result["contribution_npr"] == "440"
    assert result["contribution_npr_per_tonne"] == "55.00"
    assert result["source_rows"] == [2, 3, 4]
    with pytest.raises(ValueError, match="completed"):
        profitability.validate_cutoff(rows, datetime.fromisoformat("2026-11-30T23:59:59+05:45"))


def test_duplicate_posting_id_never_enters_the_snapshot():
    raw = sample_rows()
    raw[2]["posting_id"] = raw[0]["posting_id"]
    with pytest.raises(ValueError, match="unique"):
        normalized(raw)
