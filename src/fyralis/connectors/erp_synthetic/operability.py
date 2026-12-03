"""Read-only, bounded synthetic ERP operational observations; no telemetry datastore."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, cast

from psycopg.rows import dict_row
from pydantic import Field

from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLeaseV1,
    AcquisitionStateConflict,
    DurableDeliveryReceiptV1,
    NormalizationDeliveryReceiptV1,
    NormalizationRedriveReceiptV1,
    PostgresAcquisitionState,
)
from fyralis.connectors.runtime.acquisition import ConnectionFactory
from fyralis.foundation import Contract

from .scheduling import ErpCaptureTraceV1, ErpFailureConditionV1, capture_trace_v1
from .types import ResourceKind

Lane = Literal["live", "backfill"]
Event = Literal[
    "captured", "failure", "dlq", "redrive_resolved", "redrive_parked", "stale_rejected"
]
_RESOURCES = frozenset({"parties", "products", "invoices", "inventory_movements"})
_EVENTS = frozenset(
    {"captured", "failure", "dlq", "redrive_resolved", "redrive_parked", "stale_rejected"}
)


class OperationalCounterV1(Contract):
    resource_kind: ResourceKind
    lane: Lane
    event: Event
    count: int = Field(ge=1)


class ResourceHealthV1(Contract):
    resource_kind: ResourceKind
    lane: Lane
    eligible_work_age_seconds: float | None
    cursor_progress_age_seconds: float | None
    rate_delay_seconds: float = Field(ge=0)
    eligibility_delay_seconds: float = Field(ge=0)
    provider_attempts_for_cursor: int = Field(ge=0, le=3)


class CaptureExpectationV1(Contract):
    capture_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    length: int = Field(ge=0)


class ReconciliationV1(Contract):
    condition: Literal["healthy", "reconcile_required"]
    missing_captures: int = Field(ge=0)
    unexpected_captures: int = Field(ge=0)
    changed_captures: int = Field(ge=0)
    snapshot_revision_delta: int


def _scope(current: AcquisitionInstallationV1) -> tuple[str, str, str, int]:
    if current.source_type != "erp_synthetic" or not str(current.tenant_id).startswith(
        "synthetic_company_"
    ):
        raise ValueError("operability requires an explicit fabricated ERP installation")
    return (
        str(current.tenant_id),
        str(current.source_instance_id),
        current.connector_installation_id,
        current.installation_generation,
    )


def resource_health_v1(
    connect: ConnectionFactory, current: AcquisitionInstallationV1, *, now: datetime
) -> tuple[ResourceHealthV1, ...]:
    """Read at most eight current resources; no cursor, credential, payload or token is selected.

    Progress age is unknown before the first completed cursor CAS. Resource updated_at
    cannot substitute: lease/rate changes update it without cursor progress.
    """
    if now.utcoffset() is None:
        raise ValueError("operability clock must be timezone aware")
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """SELECT r.resource_id,r.lane,r.enabled,r.cycle_complete,r.next_eligible_at,
            r.provider_attempts_for_cursor,i.enabled AS installation_enabled,i.paused,i.rate_limited_until,
            (SELECT max(a.updated_at) FROM connector_runtime.raw_capture_attempts a
             WHERE a.tenant_id=r.tenant_id AND a.source_instance_id=r.source_instance_id
             AND a.connector_installation_id=r.connector_installation_id
             AND a.installation_generation=r.installation_generation AND a.resource_id=r.resource_id
             AND a.lane=r.lane AND a.status='complete'
             AND a.cursor_version_before+1<=r.cursor_version) AS progress_at
            FROM connector_runtime.ingestion_resources r
            JOIN connector_runtime.ingestion_installations i USING(tenant_id,source_instance_id,connector_installation_id)
            WHERE (r.tenant_id,r.source_instance_id,r.connector_installation_id,r.installation_generation)=(%s,%s,%s,%s)
              AND i.installation_generation=r.installation_generation
            ORDER BY r.resource_id,r.lane LIMIT 9""",
            _scope(current),
        )
        rows = cursor.fetchall()
    if len(rows) > 8:
        raise ValueError("synthetic resource observation exceeds retained eight-resource bound")
    result = []
    for row in rows:
        kind = row["resource_id"].split(":")[0]
        if kind not in _RESOURCES or row["resource_id"] not in {kind, f"{kind}:{row['lane']}"}:
            raise ValueError("resource is outside the synthetic label catalog")
        rate = (
            max(0.0, (row["rate_limited_until"] - now).total_seconds())
            if row["rate_limited_until"]
            else 0.0
        )
        eligible = (
            row["enabled"]
            and row["installation_enabled"]
            and not row["paused"]
            and not row["cycle_complete"]
            and rate == 0
            and row["next_eligible_at"] <= now
        )
        result.append(
            ResourceHealthV1(
                resource_kind=kind,
                lane=row["lane"],
                eligible_work_age_seconds=max(0.0, (now - row["next_eligible_at"]).total_seconds())
                if eligible
                else None,
                cursor_progress_age_seconds=max(0.0, (now - row["progress_at"]).total_seconds())
                if row["progress_at"]
                else None,
                rate_delay_seconds=rate,
                eligibility_delay_seconds=max(0.0, (row["next_eligible_at"] - now).total_seconds()),
                provider_attempts_for_cursor=row["provider_attempts_for_cursor"],
            )
        )
    return tuple(result)


def reconcile_v1(
    connect: ConnectionFactory,
    current: AcquisitionInstallationV1,
    expected: tuple[CaptureExpectationV1, ...],
    *,
    expected_snapshot_revisions: int,
) -> ReconciliationV1:
    """Compare independent fixture expectations with durable metadata, never export business rows."""
    scope = _scope(current)
    if (
        len(expected) > 64
        or len({e.capture_id for e in expected}) != len(expected)
        or expected_snapshot_revisions < 0
    ):
        raise ValueError("invalid bounded reconciliation expectations")
    with connect() as connection:
        rows = connection.execute(
            """SELECT capture_id,page_digest,
            (receipt_payload->'object_receipt'->>'content_length')::bigint
            FROM connector_runtime.raw_capture_attempts
            WHERE (tenant_id,source_instance_id,connector_installation_id,installation_generation)=(%s,%s,%s,%s)
            AND status='complete' LIMIT 65""",
            scope,
        ).fetchall()
        revision_row = connection.execute(
            "SELECT count(*) FROM evidence.items WHERE tenant_id=%s AND source_instance_id=%s",
            scope[:2],
        ).fetchone()
        assert revision_row is not None
        revisions = revision_row[0]
    if len(rows) > 64:
        raise ValueError("durable reconciliation exceeds retained capture bound")
    actual = {row[0]: (row[1], row[2]) for row in rows}
    wanted = {e.capture_id: (e.digest, e.length) for e in expected}
    missing = len(wanted.keys() - actual.keys())
    extra = len(actual.keys() - wanted.keys())
    changed = sum(actual[key] != wanted[key] for key in wanted.keys() & actual.keys())
    delta = revisions - expected_snapshot_revisions
    return ReconciliationV1(
        condition="reconcile_required" if missing or extra or changed or delta else "healthy",
        missing_captures=missing,
        unexpected_captures=extra,
        changed_captures=changed,
        snapshot_revision_delta=delta,
    )


@dataclass
class ErpOperationalObserverV1:
    """Process-lifetime counters only: 4 resources x2 lanes x6 events, no identity labels.

    Explicit composition must call these hooks after the named confirmed outcome.
    They do not claim durable totals or automatic instrumentation of other runtimes.
    """

    _counts: Counter[tuple[ResourceKind, Lane, Event]] = field(default_factory=Counter)

    def _record(self, resource: ResourceKind, lane: Lane, event: Event) -> None:
        if resource not in _RESOURCES or lane not in {"live", "backfill"} or event not in _EVENTS:
            raise ValueError("unbounded operational label")
        self._counts[resource, lane, event] += 1

    def snapshot(self) -> tuple[OperationalCounterV1, ...]:
        return tuple(
            OperationalCounterV1(resource_kind=key[0], lane=key[1], event=key[2], count=value)
            for key, value in sorted(self._counts.items())
        )

    def failure(self, condition: ErpFailureConditionV1) -> None:
        self._record(condition.resource_kind, condition.lane, "failure")

    def normalization(
        self, resource: ResourceKind, lane: Lane, receipt: NormalizationDeliveryReceiptV1
    ) -> None:
        if receipt.outcome == "dlq":
            self._record(resource, lane, "dlq")

    def redrive(
        self, resource: ResourceKind, lane: Lane, receipt: NormalizationRedriveReceiptV1
    ) -> None:
        # The existing redrive owner emits this only after its audit publication confirms.
        self._record(
            resource,
            lane,
            "redrive_resolved" if receipt.outcome == "resolved" else "redrive_parked",
        )

    def rejected_lease(
        self, resource: ResourceKind, lane: Lane, error: AcquisitionStateConflict
    ) -> None:
        if not isinstance(error, AcquisitionStateConflict):
            raise ValueError("stale observation requires the native rejection")
        self._record(resource, lane, "stale_rejected")

    def confirmed_outcomes(
        self,
        connect: ConnectionFactory,
        current: AcquisitionInstallationV1,
        result: AcquisitionCaptureResultV1,
        normalization: NormalizationDeliveryReceiptV1,
        durable: tuple[DurableDeliveryReceiptV1, ...],
    ) -> None:
        """Observe actual receipt joins without inventing unavailable historical leases."""
        _scope(current)
        stored = PostgresAcquisitionState(connect).capture_attempt(
            current, result.attempt.capture_id
        )
        if stored != result.attempt or stored.status != "complete":
            raise ValueError("trace does not match durable native capture")
        raw = result.receipt.broker_receipt
        if (
            normalization.raw_stream_name,
            normalization.raw_partition,
            normalization.raw_offset,
            normalization.raw_message_digest,
        ) != (raw.stream_name, raw.partition, raw.offset, raw.message_digest):
            raise ValueError("normalization does not join exact raw receipt")
        expected = {
            (p.stream_name, p.partition, p.offset, p.message_digest)
            for p in normalization.publish_receipts
            if p.kind.value != "dlq"
        }
        actual = {(d.stream_name, d.partition, d.offset, d.message_digest) for d in durable}
        if actual != expected or len(durable) != len(expected):
            raise ValueError("trace is missing a distinct durable output outcome")
        kind = cast(ResourceKind, result.attempt.resource_id.split(":")[0])
        self._record(kind, result.attempt.lane.value, "captured")
        self.normalization(kind, result.attempt.lane.value, normalization)

    def confirmed_trace(
        self,
        connect: ConnectionFactory,
        current: AcquisitionInstallationV1,
        result: AcquisitionCaptureResultV1,
        lease: AcquisitionLeaseV1,
        normalization: NormalizationDeliveryReceiptV1,
        durable: tuple[DurableDeliveryReceiptV1, ...],
    ) -> ErpCaptureTraceV1:
        _scope(current)
        stored = PostgresAcquisitionState(connect).capture_attempt(
            current, result.attempt.capture_id
        )
        if stored != result.attempt or stored.status != "complete":
            raise ValueError("trace does not match durable native capture")
        trace = capture_trace_v1(
            result, lease, normalization=normalization, durable_receipts=durable
        )
        non_dlq = [p for p in normalization.publish_receipts if p.kind.value != "dlq"]
        if len(durable) != len(non_dlq):
            raise ValueError("trace is missing a durable output outcome")
        self.confirmed_outcomes(connect, current, result, normalization, durable)
        return trace
