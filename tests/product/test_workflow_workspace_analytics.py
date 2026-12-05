"""Accepted Analytics workflow reads bind values and original rows to one authorized scope."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from fyralis.app import AnalyticsService
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors import CSV
from fyralis.foundation import AccessLabel, PrincipalContext, PrincipalId
from fyralis.product.workflow_workspace_analytics import (
    WorkflowAnalyticsScope,
    WorkflowAnalyticsSnapshotChanged,
    WorkflowWorkspaceAnalytics,
)
from tests.tools.test_dispatch import P

AS_OF = datetime(2026, 12, 2, 5, tzinfo=UTC)
OTHER = PrincipalContext.model_validate({**P.model_dump(), "principal_id": PrincipalId("reader")})


def _receivables(amount):
    return (
        "kind,date,dealer_id,currency,amount,invoice_id,invoice_date,due_date,allocation_id\n"
        "balance,2026-11-30,NORTH,NPR,500,OLD,2026-10-01,2026-11-01,\n"
        "control,2026-11-30,NORTH,NPR,500,,,,\n"
        f"balance,2026-12-02,NORTH,NPR,{amount},I-1,2026-09-01,2026-09-15,\n"
        "balance,2026-12-02,NORTH,NPR,20.001,I-2,2026-12-01,2026-12-02,\n"
        f"control,2026-12-02,NORTH,NPR,{Decimal(amount) + Decimal('20.001')},,,,\n"
        "balance,2026-12-02,NORTH,USD,4,I-1,2026-10-01,2026-11-14,\n"
        "control,2026-12-02,NORTH,USD,4,,,,\n"
        "balance,2026-12-02,SOUTH,NPR,3800,I-1,2026-10-01,2026-11-01,\n"
        "control,2026-12-02,SOUTH,NPR,3800,,,,\n"
        "balance,2026-12-01,HILL,NPR,2100,LATE,2026-10-01,2026-11-01,\n"
        "control,2026-12-01,HILL,NPR,2100,,,,\n"
        "allocation,2026-11-04,NORTH,NPR,15,I-1,,,P-1\n"
        "collection_control,2026-11-30,NORTH,NPR,15,,,,\n"
        "collection_control,2026-11-30,NORTH,USD,0,,,,\n"
        "allocation,2026-11-04,SOUTH,NPR,200,I-1,,,P-2\n"
        "collection_control,2026-11-30,SOUTH,NPR,200,,,,\n"
    ).encode()


def _services(tmp_path, domain, scopes):
    resource = "erp-" + domain
    granted = {P, OTHER}
    artifacts = WorkArtifactService(
        {resource: (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda p, r: p in granted and r == resource,
    )
    service = AnalyticsService(
        artifacts,
        can_import=lambda p, d: p == P and d == domain,
        clock=lambda: AS_OF + timedelta(hours=1),
    )

    def authorize(principal, requested):
        if principal not in granted or requested != domain:
            raise PermissionError

    return service, WorkflowWorkspaceAnalytics(service, scopes=scopes, authorize=authorize), granted


def test_receivables_keeps_two_scopes_and_amounts_tied_to_accepted_original(tmp_path):
    service, workspace, granted = _services(
        tmp_path,
        "receivables",
        {
            "north": WorkflowAnalyticsScope(domain="receivables", dealer_ids=("NORTH", "HILL")),
            "south": WorkflowAnalyticsScope(domain="receivables", dealer_ids=("SOUTH",)),
        },
    )
    assert workspace.summary(P, "north", "collections").status == "missing"
    first = service.accept(
        P,
        "receivables",
        "first",
        _receivables("100.005"),
        CSV,
        16,
        AS_OF,
        expected_total={"NPR": "6020.006", "USD": "4"},
    )

    north = workspace.summary(P, "north", "collections")
    south = workspace.summary(P, "south", "collections")
    assert north.source_revision == south.source_revision == first.snapshot.logical_revision
    assert north.snapshot_id != south.snapshot_id
    metrics = {metric.id: metric for metric in north.metrics}
    assert metrics["erp-outstanding-NPR"].value == "120.006"
    assert metrics["erp-outstanding-NPR"].status == "partial"
    assert metrics["erp-overdue-NPR"].value == "100.005"
    assert metrics["erp-aging-61-plus-NPR"].value == "100.005"
    assert metrics["erp-aging-not-due-NPR"].value == "20.001"
    assert metrics["erp-outstanding-USD"].value == "4"
    assert metrics["erp-received-NPR"].value == "15"
    assert metrics["erp-received-NPR"].status == "partial"

    metric_id = "erp-outstanding-NPR"
    page = workspace.records(P, "north", "collections", metric_id, north.snapshot_id)
    assert page.snapshot_id == north.snapshot_id and page.metric == metrics[metric_id]
    assert {row.values["invoice_id"] for row in page.records} == {"I-1", "I-2"}
    assert sum(Decimal(row.amount) for row in page.records) == Decimal(page.metric.value)
    invoice = next(row for row in page.records if row.values["invoice_id"] == "I-1")
    opened = workspace.original(P, "north", "collections", metric_id, north.snapshot_id, invoice.id)
    assert opened.source_revision == first.snapshot.logical_revision
    assert opened.original == first.original
    assert [(row.number, row.cells["dealer_id"], row.cells["amount"]) for row in opened.rows] == [
        (4, "NORTH", "100.005"),
        (6, "NORTH", "120.006"),
    ]
    south_page = workspace.records(P, "south", "collections", metric_id, south.snapshot_id)
    assert south_page.metric.value == "3800"
    with pytest.raises(WorkflowAnalyticsSnapshotChanged):
        workspace.records(P, "south", "collections", metric_id, north.snapshot_id)
    with pytest.raises(WorkflowAnalyticsSnapshotChanged):
        workspace.records(OTHER, "north", "collections", metric_id, north.snapshot_id)
    with pytest.raises(LookupError):
        workspace.original(
            P, "north", "collections", metric_id, north.snapshot_id, south_page.records[0].id
        )
    assert workspace.summary(P, "north", "lost_sales") is None
    assert workspace.summary(P, "unknown", "collections") is None

    # Finance replaces the same business cutoff with a partial-payment correction.
    corrected = service.accept(
        P,
        "receivables",
        "late",
        _receivables("64.004"),
        CSV,
        16,
        AS_OF,
        expected_revision=1,
        expected_total={"NPR": "5984.005", "USD": "4"},
    )
    with pytest.raises(WorkflowAnalyticsSnapshotChanged):
        workspace.records(P, "north", "collections", metric_id, north.snapshot_id)
    after = workspace.summary(P, "north", "collections")
    assert after.source_revision == corrected.snapshot.logical_revision == 2
    corrected_page = workspace.records(P, "north", "collections", metric_id, after.snapshot_id)
    assert corrected_page.metric.value == "84.005"
    assert {row.id for row in corrected_page.records} == {row.id for row in page.records}
    assert service.read_original(P, "receivables", revision=1) == (
        first.original,
        _receivables("100.005"),
    )
    granted.remove(P)
    with pytest.raises(PermissionError):
        workspace.original(P, "north", "collections", metric_id, after.snapshot_id, invoice.id)


def test_sales_compares_identical_dealers_and_periods_without_expanding_scope(tmp_path):
    service, workspace, _ = _services(
        tmp_path,
        "sales",
        {
            "north": WorkflowAnalyticsScope(domain="sales", dealer_ids=("NORTH", "NEW")),
            "south": WorkflowAnalyticsScope(domain="sales", dealer_ids=("SOUTH",)),
        },
    )
    content = (
        b"kind,dealer_id,date,tonnes,posting_id,posting_count\n"
        b"control,NORTH,2025-11-01,9,,1\n"
        b"sale,NORTH,2025-11-09,9,S1,\n"
        b"control,NORTH,2026-11-01,4,,2\n"
        b"sale,NORTH,2026-11-07,6,S2,\n"
        b"return,NORTH,2026-11-20,2,R1,\n"
        b"control,NEW,2026-11-01,5,,1\n"
        b"sale,NEW,2026-11-24,5,S3,\n"
        b"control,SOUTH,2025-11-01,9,,1\n"
        b"sale,SOUTH,2025-11-09,9,S4,\n"
        b"control,SOUTH,2026-11-01,20,,1\n"
        b"sale,SOUTH,2026-11-09,20,S5,\n"
    )
    service.accept(P, "sales", "accepted", content, CSV, 11, AS_OF, expected_total={"t": "47"})
    north = workspace.summary(P, "north", "lost_sales")
    south = workspace.summary(P, "south", "lost_sales")
    actual = workspace.records(P, "north", "lost_sales", "erp-sales-net", north.snapshot_id)
    baseline = workspace.records(
        P, "north", "lost_sales", "erp-sales-prior-year", north.snapshot_id
    )
    assert (actual.metric.value, baseline.metric.value) == ("4", "9")
    assert actual.metric.status == baseline.metric.status == "partial"
    (dealer,) = actual.records
    assert dealer.values == {
        "dealer_id": "NORTH",
        "month": "2026-11-01",
        "net_t": "4",
        "prior_year_t": "9",
    }
    assert [row.id for row in baseline.records] == [dealer.id]
    assert south.metrics[0].value == "20" and south.metrics[0].status == "known"
    original = workspace.original(
        P, "north", "lost_sales", "erp-sales-net", north.snapshot_id, dealer.id
    )
    assert {row.cells["dealer_id"] for row in original.rows} == {"NORTH"}
    assert [(row.cells["kind"], row.cells["tonnes"]) for row in original.rows] == [
        ("control", "9"),
        ("sale", "9"),
        ("control", "4"),
        ("sale", "6"),
        ("return", "2"),
    ]


def test_internal_transfers_keep_distinct_counts_and_exclude_conflicting_route_rows(tmp_path):
    service, workspace, _ = _services(
        tmp_path,
        "inventory",
        {
            "north": WorkflowAnalyticsScope(
                domain="inventory", routes=({"from_warehouse": "A", "to_warehouse": "B"},)
            ),
            "south": WorkflowAnalyticsScope(
                domain="inventory", routes=({"from_warehouse": "C", "to_warehouse": "D"},)
            ),
        },
    )
    content = (
        b"record_type,record_id,warehouse_id,sku,quantity,unit,posted_at,transfer_id,from_warehouse,to_warehouse,expected_at\n"
        b"dispatch,T1-X,A,X,5,t,2026-12-01T06:00:00Z,T1,A,B,2026-12-01T12:00:00Z\n"
        b"dispatch,T1-Y,A,Y,3,ea,2026-12-01T06:00:00Z,T1,A,B,2026-12-01T12:00:00Z\n"
        b"receipt,R1-X,B,X,4,t,2026-12-01T07:00:00Z,T1,A,B,\n"
        b"dispatch,T2-X,C,X,6,t,2026-12-01T06:00:00Z,T2,C,D,2026-12-01T12:00:00Z\n"
        b"receipt,R2-X,D,X,6000,kg,2026-12-01T08:00:00Z,T2,C,D,\n"
        b"dispatch,T3-X,A,X,5,t,2026-12-01T06:00:00Z,T3,A,B,2026-12-01T12:00:00Z\n"
        b"receipt,R3-X,E,X,5000,kg,2026-12-01T08:00:00Z,T3,A,E,\n"
    )
    service.accept(P, "inventory", "accepted", content, CSV, 7, AS_OF)
    north = workspace.summary(P, "north", "dispatch")
    south = workspace.summary(P, "south", "dispatch")
    movements = workspace.records(
        P, "north", "dispatch", "erp-internal-transfers", north.snapshot_id
    )
    missing = workspace.records(
        P, "north", "dispatch", "erp-internal-missing-receipts", north.snapshot_id
    )
    assert movements.metric.value == "1" and movements.metric.status == "partial"
    (transfer,) = movements.records
    assert transfer.values == {"transfer_id": "T1", "routes": "A → B", "lines": "2"}
    assert missing.metric.value == "1" and missing.records == movements.records
    assert (
        workspace.records(
            P, "south", "dispatch", "erp-internal-reconciled", south.snapshot_id
        ).metric.value
        == "1"
    )
    source = workspace.original(
        P, "north", "dispatch", "erp-internal-transfers", north.snapshot_id, transfer.id
    )
    assert [row.number for row in source.rows] == [2, 3, 4]
    assert all(row.cells["to_warehouse"] == "B" for row in source.rows)
