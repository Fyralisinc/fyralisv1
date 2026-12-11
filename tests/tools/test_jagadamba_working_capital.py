from datetime import date, datetime
from decimal import Decimal

import pytest

from fyralis.connectors.operations import jagadamba_working_capital as capital
from fyralis.execution.comparison_rules import UpperComparisonRule, replay_rule
from tests.support.jagadamba_working_capital_fixtures import expected_total, rows

_NOVEMBER = datetime.fromisoformat("2026-12-02T10:00:00+05:45")
_DECEMBER = datetime.fromisoformat("2027-01-02T10:00:00+05:45")
_OCTOBER = datetime.fromisoformat("2026-11-30T18:14:00+00:00")
_RULE = UpperComparisonRule(open_above_pct=110, recover_at_pct=105)


def _normalize(*exports):
    return capital.normalize(
        [
            {**row, "source_row": index}
            for index, row in enumerate((row for export in exports for row in export), start=2)
        ]
    )


def test_reconciles_stock_value_and_teaches_a_holding_band_with_exact_source_rows():
    export = rows()
    stock = _normalize(export)
    assert capital.control_total(stock) == expected_total(export) == {"2026-11-01": "3270"}
    readings = capital.measurements(stock, _NOVEMBER)
    assert tuple((item.subject, item.classify(_RULE), item.source_rows) for item in readings) == (
        ("P1|A", "open", (2, 3)),
        ("P1|B", "hold", (4, 5)),
        ("P1|C", "recover", (6, 7)),
    )
    view = capital.evaluate(stock, _NOVEMBER, {"plant_id": "P1", "sku": "A"})
    assert view["coverage"]["status"] == "complete"
    assert view["summary"]["stock_value_with_no_outbound_in_90_days_npr"] == "1150"
    assert view["rows"][0]["excess_at_approved_ceiling_npr"] == "150"
    assert view["rows"][0]["source_rows"] == [2, 3]
    assert capital.period(_OCTOBER) == date(2026, 10, 1)
    with pytest.raises(ValueError, match="completed Kathmandu"):
        capital.validate_cutoff(stock, _OCTOBER)


@pytest.mark.parametrize("missing_side", ("stock", "control"))
def test_omission_withholds_closure_and_an_explicit_matching_balance_can_recover(missing_side):
    unconfirmed = rows(
        "2026-12-01",
        a_value="1040",
        include_a=missing_side != "stock",
        include_a_control=missing_side != "control",
    )
    incomplete = _normalize(rows(), unconfirmed)
    omitted = tuple(
        item for item in capital.measurements(incomplete, _DECEMBER) if item.subject == "P1|A"
    )
    assert (
        replay_rule(_RULE, omitted, capital.period(_DECEMBER), started=capital.period(_NOVEMBER))
        == "unknown"
    )
    view = capital.evaluate(incomplete, _DECEMBER, {"sku": "A"})
    assert view["coverage"]["status"] == "partial"
    assert view["rows"][0]["coverage"] == "missing_" + missing_side

    completed = _normalize(rows(), rows("2026-12-01", a_value="0"))
    backed = tuple(
        item for item in capital.measurements(completed, _DECEMBER) if item.subject == "P1|A"
    )
    assert backed[-1].observed == Decimal(0)
    assert backed[-1].source_rows == (8, 9)
    assert (
        replay_rule(_RULE, backed, capital.period(_DECEMBER), started=capital.period(_NOVEMBER))
        == "recovered"
    )

    corrected = _normalize(rows(), rows("2026-12-01", a_value="1250"))
    backed = tuple(
        item for item in capital.measurements(corrected, _DECEMBER) if item.subject == "P1|A"
    )
    assert (
        replay_rule(_RULE, backed, capital.period(_DECEMBER), started=capital.period(_NOVEMBER))
        == "open"
    )


def test_conflicting_controls_cannot_drive_a_case_and_missing_movement_has_unknown_age():
    export = rows()
    export[1]["carrying_value_npr"] = "1300"
    export[2]["last_outbound_on"] = ""
    stock = _normalize(export)
    readings = capital.measurements(stock, _NOVEMBER)
    assert [item.subject for item in readings] == ["P1|B", "P1|C"]
    view = capital.evaluate(stock, _NOVEMBER, {})
    assert view["coverage"]["status"] == "partial"
    assert view["rows"][0]["coverage"] == "valuation_conflict"
    assert view["rows"][1]["dormant_stock"] is None
    assert view["summary"]["matched_stock_value_npr"] == "2120"
