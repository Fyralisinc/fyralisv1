"""Native analytics custody covers correction, historical reads, and current grants."""

from datetime import UTC, datetime, timedelta

import pytest

from fyralis.app.jagadamba_analytics import ANALYTICS_RESOURCES, AnalyticsNotFound, AnalyticsService
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors import CSV, read_table_with_rows
from fyralis.foundation import AccessLabel, PrincipalContext, TenantId
from fyralis.tools import ToolRejected
from tests.tools.test_dispatch import P

FIRST = datetime(2026, 12, 2, 1, tzinfo=UTC)


def test_source_locators_follow_physical_lines_across_blank_and_multiline_csv():
    data = b'applies_to,note\nA,"line one\nline two"\n\nB,last\n'
    assert read_table_with_rows(data, CSV) == [
        (2, {"applies_to": "A", "note": "line one\nline two"}),
        (5, {"applies_to": "B", "note": "last"}),
    ]


def test_reconciliation_publication_is_owned_idempotent_and_revisable(tmp_path, monkeypatch):
    # An independent fixture adapter makes the storage and lifecycle failure unambiguous.
    resource = ANALYTICS_RESOURCES["inventory"]
    grants = {P}
    blocked_sources = set()
    artifacts = WorkArtifactService(
        {resource: (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource_id: principal in grants and resource_id == resource,
        authorize_occurrence=lambda _p, ref: ref.artifact_id not in blocked_sources,
    )
    service = AnalyticsService(artifacts, can_import=lambda p, d: p == P and d == "inventory")

    def evaluate(rows, as_of, filters, *, data_as_of):
        condition = rows[0]["condition"]
        findings = (
            [
                {
                    "key": "TRANSFER-T1",
                    "category": "overdue",
                    "severity": "high",
                    "amount": "5",
                    "description": "Five tonnes remain in transit.",
                    "source_rows": [rows[0]["source_row"]],
                }
            ]
            if condition == "open"
            else []
        )
        return {
            "rows": rows,
            "coverage": {"status": "partial" if condition == "unknown" else "complete"},
            "findings": findings,
            "resolved_finding_rows": (
                {"TRANSFER-T1": [rows[0]["source_row"]]} if condition == "closed" else {}
            ),
        }

    monkeypatch.setattr(
        "fyralis.app.jagadamba_analytics._domain_adapter",
        lambda _: (lambda rows: rows, evaluate, None),
    )

    open_transfer = b"condition\nopen\n"
    closed_transfer = b"condition\nclosed\n"
    with pytest.raises(ValueError, match="control row count"):
        service.accept(P, "inventory", "accept", open_transfer, CSV, 2, FIRST)
    with pytest.raises(AnalyticsNotFound):
        service.query(P, "inventory")
    first = service.accept(P, "inventory", "accept", open_transfer, CSV, 1, FIRST)
    assert service.accept(P, "inventory", "accept", open_transfer, CSV, 1, FIRST) == first
    with pytest.raises(ToolRejected, match="already"):
        service.accept(P, "inventory", "accept", closed_transfer, CSV, 1, FIRST)
    assert service.accept(P, "inventory", "repeat", open_transfer, CSV, 1, FIRST) == first
    inquiry = service.query(P, "inventory", as_of=FIRST)
    (finding,) = inquiry.findings
    assert finding.status == "open" and finding.source_rows == (2,)
    assert finding.source == first.original
    assert service.read_original(P, "inventory", first.snapshot.logical_revision) == (
        first.original,
        open_transfer,
    )

    with pytest.raises(ValueError, match="older"):
        service.accept(
            P,
            "inventory",
            "out-of-order",
            closed_transfer,
            CSV,
            1,
            FIRST - timedelta(days=1),
            expected_revision=1,
        )
    assert service.query(P, "inventory").snapshot == first.snapshot
    partial = service.accept(
        P,
        "inventory",
        "partial",
        b"condition\nunknown\n",
        CSV,
        1,
        FIRST + timedelta(days=1),
        expected_revision=1,
    )
    (retained,) = service.query(P, "inventory", revision=partial.snapshot.logical_revision).findings
    assert retained == finding
    truncated = service.accept(
        P,
        "inventory",
        "omitted",
        b"condition\nomitted\n",
        CSV,
        1,
        FIRST + timedelta(days=2),
        expected_revision=2,
    )
    truncated_query = service.query(P, "inventory", revision=truncated.snapshot.logical_revision)
    assert truncated_query.findings == (finding,)
    assert service.read_original(
        P, "inventory", truncated.snapshot.logical_revision, finding_id=finding.finding_id
    ) == (first.original, open_transfer)
    blocked_sources.add(first.original.artifact_id)
    with pytest.raises(PermissionError):
        service.query(P, "inventory", revision=truncated.snapshot.logical_revision)
    blocked_sources.clear()
    closed = service.accept(
        P,
        "inventory",
        "resolved",
        closed_transfer,
        CSV,
        1,
        FIRST + timedelta(days=3),
        expected_revision=3,
    )
    (closed_finding,) = service.query(P, "inventory", as_of=FIRST + timedelta(days=3)).findings
    assert closed_finding.status == "resolved" and closed_finding.finding_id == finding.finding_id
    assert closed_finding.source == closed.original and closed_finding.source_rows == (2,)
    reopened = service.accept(
        P,
        "inventory",
        "reopen",
        open_transfer,
        CSV,
        1,
        FIRST + timedelta(days=4),
        expected_revision=4,
    )
    query = service.query(P, "inventory", revision=reopened.snapshot.logical_revision)
    (reopened_finding,) = query.findings
    assert reopened_finding.status == "open" and reopened_finding.opened_at == finding.opened_at
    assert reopened_finding.finding_id == finding.finding_id
    assert service.query(P, "inventory", revision=first.snapshot.logical_revision).findings == (
        finding,
    )

    foreign = PrincipalContext.model_validate({**P.model_dump(), "tenant_id": TenantId("foreign")})
    with pytest.raises(PermissionError):
        service.query(foreign, "inventory")
    with pytest.raises(PermissionError):
        service.query(P, "receivables")
    grants.clear()
    with pytest.raises(PermissionError):
        service.read_original(P, "inventory", closed.snapshot.logical_revision)
    grants.add(P)
    assert service.read_original(P, "inventory", closed.snapshot.logical_revision)[1] == (
        closed_transfer
    )


def test_inventory_receipt_retry_publishes_once_and_reopens_exact_sources(tmp_path, monkeypatch):
    resource = ANALYTICS_RESOURCES["inventory"]
    artifacts = WorkArtifactService(
        {resource: (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource_id: principal == P and resource_id == resource,
    )
    service = AnalyticsService(artifacts, can_import=lambda p, d: p == P and d == "inventory")
    stock_export = (
        b"record_type,record_id,warehouse_id,sku,quantity,unit,posted_at,"
        b"transfer_id,from_warehouse,to_warehouse,expected_at\n"
        b"dispatch,D1,KTM,STEEL,5,t,2026-11-27T06:00:00Z,T1,KTM,SIM,2026-11-28T06:00:00Z\n"
    )
    received = stock_export + b"receipt,R1,SIM,STEEL,5000,kg,2026-12-02T12:00:00Z,T1,KTM,SIM,\n"
    effective = FIRST + timedelta(days=1)
    first = service.accept(P, "inventory", "dispatch", stock_export, CSV, 1, FIRST)
    overdue = service.query(P, "inventory", as_of=FIRST)
    (open_finding,) = overdue.findings
    assert (open_finding.category, open_finding.amount, open_finding.unit) == (
        "overdue_transfer",
        "5",
        "t",
    )

    put = artifacts.put

    def publish(*args, **kwargs):
        if args[1] == "arrival" and args[3] == "analytics-inventory":
            raise OSError("Rehearsed interruption before publication")
        return put(*args, **kwargs)

    with monkeypatch.context() as scoped:
        scoped.setattr(artifacts, "put", publish)
        with pytest.raises(OSError, match="before publication"):
            service.accept(
                P, "inventory", "arrival", received, CSV, 2, effective, expected_revision=1
            )
    assert service.query(P, "inventory", as_of=effective).snapshot == first.snapshot
    completed = service.accept(
        P, "inventory", "arrival", received, CSV, 2, effective, expected_revision=1
    )
    assert completed.snapshot.logical_revision == 2
    current = service.query(P, "inventory", as_of=effective)
    (record,) = current.data["transfers"]
    assert record["status"] == "reconciled" and record["gap"] == "0"
    (closed_finding,) = current.findings
    assert (closed_finding.finding_id, closed_finding.status, closed_finding.source_rows) == (
        open_finding.finding_id,
        "resolved",
        (2, 3),
    )
    assert service.read_original(P, "inventory", 2, finding_id=open_finding.finding_id)[1] == (
        received
    )
    assert service.read_original(P, "inventory", 1, finding_id=open_finding.finding_id)[1] == (
        stock_export
    )
