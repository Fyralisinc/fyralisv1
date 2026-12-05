import json
from datetime import datetime
from pathlib import Path

import pytest

from fyralis.app.jagadamba_analytics import ANALYTICS_RESOURCES, AnalyticsService
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.jagadamba_inventory import evaluate, normalize
from fyralis.connectors.operations.local_formats import CSV, read_table
from fyralis.foundation import AccessLabel
from fyralis.product.analytics_context import analytics_question_supported
from tests.tools.test_dispatch import P

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "jagadamba_analytics"
CASES = json.loads((FIXTURES / "inventory-benchmark.json").read_text())
AS_OF = datetime.fromisoformat("2026-12-02T12:00:00Z")
STALE = datetime.fromisoformat("2026-12-02T10:30:00Z")


def _raw(fixture="inventory.csv"):
    return read_table((FIXTURES / fixture).read_bytes(), CSV)


def _at(data, path):
    for key in path.split("."):
        data = data[int(key) if isinstance(data, list) else key]
    return data


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_erp_inventory_benchmark(case):
    assert analytics_question_supported("inventory", case["question"])
    actual = evaluate(
        normalize(_raw(case["fixture"])),
        datetime.fromisoformat(case["as_of"]),
        case["filters"],
        data_as_of=datetime.fromisoformat(case["data_as_of"]),
    )
    assert len(actual["rows"]) == 1, case["question"]
    for path, expected in case["expected"].items():
        assert _at(actual, path) == expected, case["question"]
    assert actual["rows"][0]["source_rows"] == case["expected_source_rows"]


def test_late_posted_receipt_requires_new_covered_revision_to_resolve():
    filters = {"view": "transfer_reconciliation", "transfer_id": "TR-LATE-1"}
    stale = normalize(_raw("inventory-stale.csv"))
    original = evaluate(stale, AS_OF, filters, data_as_of=STALE)
    assert [(row["category"], row["amount"]) for row in original["findings"]] == [
        ("overdue_transfer", "3")
    ]
    key = original["findings"][0]["key"]
    assert original["resolved_finding_rows"] == {}
    fresh = normalize(_raw())
    current = evaluate(fresh, AS_OF, filters, data_as_of=AS_OF)
    assert current["rows"][0]["status"] == "reconciled"
    assert current["rows"][0]["source_rows"] == [22, 23]
    assert current["findings"] == []
    assert current["resolved_finding_rows"][key] == [22, 23]
    historical = evaluate(fresh, STALE, filters, data_as_of=AS_OF)
    assert historical["findings"] == original["findings"]
    omission = evaluate(fresh[:-2], AS_OF, filters, data_as_of=AS_OF)
    assert key not in omission["resolved_finding_keys"]


def test_closed_transfer_respects_exact_approved_tolerance():
    rows = normalize(_raw())
    filters = {"view": "transfer_reconciliation", "transfer_id": "TR-SHORT-1"}
    exact = evaluate(rows, AS_OF, filters)
    assert exact["findings"][0]["category"] == "transfer_discrepancy"
    within = evaluate(rows, AS_OF, {**filters, "tolerance_quantity": "2"})
    assert within["rows"][0]["gap"] == "2"
    assert within["rows"][0]["status"] == "closed_within_tolerance"
    assert within["findings"] == []
    relative = evaluate(rows, AS_OF, {**filters, "tolerance_percent": "20"})
    assert relative["findings"] == []


def test_rows_keep_physical_positions_and_reject_duplicate_ids_before_publication():
    original = _raw()
    first = {**original[0], "source_row": 41}
    assert normalize([first])[0]["source_row"] == 41
    with pytest.raises(ValueError, match="Duplicate inventory record"):
        normalize([first, first])
    fixed = {**original[1], "source_row": 42}
    accepted = normalize([first, fixed])
    result = evaluate(accepted, AS_OF, {"view": "stock_balance", "warehouse_id": "WH-KTM"})
    assert result["rows"][0]["quantity"] == "120"
    assert result["rows"][0]["source_rows"] == [42]


def test_cancelled_transport_cannot_hide_a_conflicting_receipt():
    original = _raw()
    receipt = {
        **original[4],
        "record_id": "R-CANCEL",
        "transfer_id": "TR-CANCEL-1",
        "posted_at": "2026-12-01T10:00:00Z",
    }
    rows = normalize([*original, receipt])
    result = evaluate(
        rows, AS_OF, {"view": "transfer_reconciliation", "transfer_id": "TR-CANCEL-1"}
    )
    assert result["rows"][0]["status"] == "needs_review"
    assert result["rows"][0]["source_rows"] == [17, 18, 24]
    assert result["findings"][0]["category"] == "transfer_data_quality"


def test_accepted_inventory_resolves_only_on_new_exact_receipt(tmp_path):
    resource = ANALYTICS_RESOURCES["inventory"]
    store = WorkArtifactService(
        {resource: (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, requested: principal == P and requested == resource,
    )
    service = AnalyticsService(store, can_import=lambda p, domain: p == P and domain == "inventory")
    stale = (FIXTURES / "inventory-stale.csv").read_bytes()
    omitted = b"\n".join(stale.splitlines()[:-1]) + b"\n"
    fresh = (FIXTURES / "inventory.csv").read_bytes()
    first = service.accept(P, "inventory", "stale", stale, CSV, 21, STALE)

    def late_finding(revision):
        result = service.query(P, "inventory", as_of=AS_OF, revision=revision)
        return next(f for f in result.findings if f.key == "overdue_transfer|TR-LATE-1|COIL-HR")

    before = late_finding(first.snapshot.logical_revision)
    assert (before.status, before.source, before.source_rows) == ("open", first.original, (22,))
    second = service.accept(
        P,
        "inventory",
        "omitted",
        omitted,
        CSV,
        20,
        datetime.fromisoformat("2026-12-02T10:45:00Z"),
        expected_revision=first.snapshot.logical_revision,
    )
    assert late_finding(second.snapshot.logical_revision) == before
    third = service.accept(
        P,
        "inventory",
        "late-receipt",
        fresh,
        CSV,
        22,
        AS_OF,
        expected_revision=second.snapshot.logical_revision,
    )
    after = late_finding(third.snapshot.logical_revision)
    assert after.finding_id == before.finding_id
    assert (after.status, after.source, after.source_rows) == ("resolved", third.original, (22, 23))
    assert service.read_original(
        P, "inventory", third.snapshot.logical_revision, finding_id=after.finding_id
    ) == (third.original, fresh)
    assert late_finding(first.snapshot.logical_revision) == before
