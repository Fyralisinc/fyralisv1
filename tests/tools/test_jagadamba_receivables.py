from copy import deepcopy
from datetime import datetime

import pytest

from fyralis.connectors.operations.jagadamba_receivables import control_total, evaluate, normalize
from tests.support.jagadamba_receivables_fixtures import (
    BENCHMARK_CASES,
    EXPECTED_CONTROL,
    EXPORT_ROWS,
    SNAPSHOT_CUTOFF,
    as_datetime,
    row,
    with_source_rows,
)


@pytest.mark.parametrize("case", BENCHMARK_CASES, ids=lambda case: case["id"])
def test_receivables_benchmark_against_independent_controls(case):
    rows = normalize(with_source_rows(EXPORT_ROWS))
    result = evaluate(rows, as_datetime(case["as_of"]), case["filters"])
    actual = result
    for part in case["path"]:
        actual = actual[part]
    assert actual == case["expected"]
    assert set(case["source_rows"]).issubset(result["sources"])


def test_control_correction_recovers_full_mixed_currency_snapshot():
    invalid = deepcopy(EXPORT_ROWS)
    invalid[7]["amount"] = "4901"
    with pytest.raises(ValueError, match="control total"):
        normalize(with_source_rows(invalid))
    corrected = normalize(with_source_rows(EXPORT_ROWS))
    assert control_total(corrected) == EXPECTED_CONTROL
    result = evaluate(corrected, as_datetime(SNAPSHOT_CUTOFF), {})
    assert result["metrics"]["outstanding_by_currency"] == EXPECTED_CONTROL
    assert result["metrics"]["overdue_by_currency"] == {"NPR": "3900", "USD": "0"}
    assert result["accounts"][1]["credit_limit"] is None
    assert result["accounts"][2]["available_credit"] == "200"


def test_new_zero_snapshot_resolves_exposure_and_preserves_historical_answer():
    raw = [
        *EXPORT_ROWS,
        row("control", "2026-12-02", "D1", "NPR", "0"),
    ]
    rows = normalize(with_source_rows(raw))
    past = evaluate(rows, as_datetime(SNAPSHOT_CUTOFF), {"dealer_id": "D1"})
    current = evaluate(rows, as_datetime("2026-12-02T17:00:00+05:45"), {"dealer_id": "D1"})
    assert past["accounts"][0]["outstanding"] == "4900"
    assert {f["category"] for f in past["findings"]} == {
        "overdue_receivable",
        "credit_limit_exceeded",
    }
    assert current["accounts"][0]["outstanding"] == "0"
    assert current["accounts"][0]["credit_limit"] == "5000"
    assert current["rows"] == current["findings"] == []
    assert past["rows"][1]["source_rows"] == [3, 9]
    assert {item["key"] for item in past["findings"]}.issubset(current["resolved_finding_rows"])
    assert all(24 in original_rows for original_rows in current["resolved_finding_rows"].values())
    stale = evaluate(rows, as_datetime("2026-12-03T17:00:00+05:45"), {"dealer_id": "D1"})
    assert stale["resolved_finding_rows"] == {}


def test_unreconciled_collections_wait_for_the_independent_monthly_control():
    invalid = deepcopy(EXPORT_ROWS)
    invalid[14]["amount"] = "3999"
    with pytest.raises(ValueError, match="collection control total"):
        normalize(with_source_rows(invalid))
    result = evaluate(
        normalize(with_source_rows(EXPORT_ROWS)),
        datetime.fromisoformat("2026-12-01T12:00:00+05:45"),
        {"dealer_id": "D1"},
    )
    assert result["trends"][0]["period_change"] == "1000"
