"""Bounded metadata-only ERP qualification counters and custody trace joins.

Retry scheduling uses the reviewed native per-cursor provider admission budget.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any, Literal, cast

from pydantic import Field

from fyralis.connectors.runtime.acquisition import (
    AcquisitionCaptureResultV1,
    AcquisitionLeaseV1,
    AcquisitionStateConflict,
)
from fyralis.connectors.runtime.types import (
    DurableDeliveryReceiptV1,
    NormalizationDeliveryReceiptV1,
    NormalizationOutputKindV1,
    RawCustodyReceiptV3,
)
from fyralis.foundation import Contract

from .acquisition import ErpCloudExecutorV1
from .types import ErpProviderFailure, ResourceKind

ErpLane = Literal["live", "backfill"]
ErpMetricOutcome = Literal[
    "captured",
    "retry_scheduled",
    "action_required",
    "deferred",
    "normalized",
    "control",
    "dlq",
    "canonical_complete",
]
_OUTCOMES = frozenset(
    {
        "captured",
        "retry_scheduled",
        "action_required",
        "deferred",
        "normalized",
        "control",
        "dlq",
        "canonical_complete",
    }
)
_RESOURCES = frozenset({"parties", "products", "invoices", "inventory_movements"})


class ErpMetricCounterV1(Contract):
    resource_kind: ResourceKind
    lane: ErpLane
    outcome: ErpMetricOutcome
    count: int = Field(ge=0)


@dataclass
class ErpCountersV1:
    """At most 4 resources x 2 lanes x 8 outcomes; identities/payloads are never labels."""

    _values: Counter[tuple[ResourceKind, ErpLane, ErpMetricOutcome]] = field(
        default_factory=Counter
    )

    def record(self, resource_kind: ResourceKind, lane: ErpLane, outcome: ErpMetricOutcome) -> None:
        if (
            resource_kind not in _RESOURCES
            or lane not in {"live", "backfill"}
            or outcome not in _OUTCOMES
        ):
            raise ValueError("metric labels are outside the bounded synthetic catalog")
        self._values[resource_kind, lane, outcome] += 1

    def snapshot(self) -> tuple[ErpMetricCounterV1, ...]:
        return tuple(
            ErpMetricCounterV1(resource_kind=resource, lane=lane, outcome=outcome, count=count)
            for (resource, lane, outcome), count in sorted(self._values.items())
        )


class ErpCaptureTraceV1(Contract):
    schema_version: Literal["erp-capture-trace-v1"] = "erp-capture-trace-v1"
    tenant_id: str
    source_instance_id: str
    connector_installation_id: str
    installation_generation: int = Field(ge=1)
    resource_kind: ResourceKind
    resource_id: str
    lane: ErpLane
    lease_fencing_token: int = Field(ge=1)
    capture_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    raw_object_key: str
    raw_object_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    raw_stream: str
    raw_partition: int = Field(ge=0)
    raw_offset: int = Field(ge=0)
    raw_message_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    normalization: NormalizationDeliveryReceiptV1 | None
    durable_receipts: tuple[DurableDeliveryReceiptV1, ...]


def capture_trace_v1(
    result: AcquisitionCaptureResultV1,
    lease: AcquisitionLeaseV1,
    *,
    normalization: NormalizationDeliveryReceiptV1 | None = None,
    durable_receipts: tuple[DurableDeliveryReceiptV1, ...] = (),
) -> ErpCaptureTraceV1:
    """Verify exact custody/offset/digest joins; this function makes no durable-write claim."""
    receipt = result.receipt
    if not isinstance(receipt, RawCustodyReceiptV3) or receipt.resource_kind not in _RESOURCES:
        raise ValueError("synthetic trace requires V3 custody")
    for name in (
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "installation_generation",
        "resource_id",
    ):
        if getattr(lease, name) != getattr(receipt, name) or getattr(
            result.attempt, name
        ) != getattr(receipt, name):
            raise ValueError("trace lease/capture authority binding differs")
    if result.attempt.lane != lease.lane or result.attempt.capture_id != receipt.capture_id:
        raise ValueError("trace capture identity differs")
    if (
        result.attempt.page_digest != receipt.object_receipt.content_digest
        or receipt.page_digest != receipt.object_receipt.content_digest
        or receipt.raw_message_digest != receipt.broker_receipt.message_digest
    ):
        raise ValueError("trace custody digest binding differs")
    raw = receipt.broker_receipt
    if normalization is not None and (
        normalization.raw_stream_name,
        normalization.raw_partition,
        normalization.raw_offset,
        normalization.raw_message_digest,
    ) != (raw.stream_name, raw.partition, raw.offset, raw.message_digest):
        raise ValueError("trace normalization does not match exact raw custody")
    if durable_receipts and normalization is None:
        raise ValueError("trace canonical outcome needs normalization publication")
    outputs = (
        set()
        if normalization is None
        else {
            (p.stream_name, p.partition, p.offset, p.message_digest)
            for p in normalization.publish_receipts
            if p.kind != NormalizationOutputKindV1.DLQ
        }
    )
    seen = set()
    for durable in durable_receipts:
        identity = (durable.stream_name, durable.partition, durable.offset, durable.message_digest)
        if identity not in outputs or identity in seen:
            raise ValueError("trace durable outcome does not match a distinct published output")
        seen.add(identity)
    return ErpCaptureTraceV1(
        tenant_id=str(receipt.tenant_id),
        source_instance_id=str(receipt.source_instance_id),
        connector_installation_id=receipt.connector_installation_id,
        installation_generation=receipt.installation_generation,
        resource_kind=cast(ResourceKind, receipt.resource_kind),
        resource_id=receipt.resource_id,
        lane=lease.lane.value,
        lease_fencing_token=lease.fencing_token,
        capture_id=receipt.capture_id,
        raw_object_key=receipt.object_receipt.object_key,
        raw_object_digest=receipt.object_receipt.content_digest,
        raw_stream=raw.stream_name,
        raw_partition=raw.partition,
        raw_offset=raw.offset,
        raw_message_digest=raw.message_digest,
        normalization=normalization,
        durable_receipts=durable_receipts,
    )


ErpFailureKind = Literal[
    "rate_limit",
    "outage",
    "timeout",
    "credential_expired",
    "terminal_denial",
    "malformed_response",
    "scope_or_cursor_mismatch",
    "payload_limit",
    "record_limit",
    "invalid_synthetic_endpoint",
]
_FAILURES = frozenset(
    {
        "rate_limit",
        "outage",
        "timeout",
        "credential_expired",
        "terminal_denial",
        "malformed_response",
        "scope_or_cursor_mismatch",
        "payload_limit",
        "record_limit",
        "invalid_synthetic_endpoint",
    }
)
_TRANSIENT = frozenset({"rate_limit", "outage", "timeout"})


class ErpFailureConditionV1(Contract):
    schema_version: Literal["erp-provider-condition-v1"] = "erp-provider-condition-v1"
    condition: Literal["retry_scheduled", "action_required"]
    failure_kind: ErpFailureKind
    reserved_attempt: int = Field(ge=1, le=3)
    installation_generation: int = Field(ge=1)
    resource_kind: ResourceKind
    resource_id: str
    lane: ErpLane
    lease_fencing_token: int = Field(ge=1)
    next_eligible_at: datetime
    attempt_budget_scope: Literal["durable-current-cursor-v1"] = "durable-current-cursor-v1"


@dataclass(frozen=True)
class ErpScheduleStepV1:
    status: Literal["captured", "complete", "deferred", "action_required", "retry_scheduled"]
    condition: ErpFailureConditionV1 | None = None
    captured: AcquisitionCaptureResultV1 | None = None
    trace: ErpCaptureTraceV1 | None = None


@dataclass
class ErpSchedulingPolicyV1:
    """One bounded step, no sleep/retry loop; native per-cursor budget survives restart.

    Each actual provider admission is durably reserved by the executor/gateway, before
    the held I/O guard. Lost/unused admissions conservatively consume a slot. Only a
    successful cursor CAS or explicit paused synthetic correction resets the budget.
    """

    counters: ErpCountersV1 = field(default_factory=ErpCountersV1)

    def failure_handler(
        self,
        executor: ErpCloudExecutorV1,
        lease: AcquisitionLeaseV1,
        kind: str,
        expected_cursor_version: int,
    ) -> dict[str, Any]:
        """Shared cloud/remote policy; remote gateway validates its assignment first."""
        if kind not in _FAILURES:
            raise ValueError("synthetic failure kind is outside the closed catalog")
        count = executor.state.provider_attempt_count(
            executor.installation, lease, now=executor.clock()
        )
        if not 1 <= count <= 3:
            raise AcquisitionStateConflict("provider failure has no reserved attempt")
        delay = 1 << (count - 1)
        now = executor.clock()
        deadline = now + timedelta(seconds=delay)
        action_required = kind not in _TRANSIENT or count == 3
        executor.state.apply_erp_provider_failure(
            executor.installation,
            lease,
            expected_cursor_version=expected_cursor_version,
            expected_attempt_count=count,
            next_eligible_at=deadline,
            action_required=action_required,
            rate_limited=kind == "rate_limit",
            reason=f"synthetic_provider_action_required:{kind}"
            if action_required
            else f"synthetic_provider_retry:{kind}",
            now=now,
        )
        condition = ErpFailureConditionV1(
            condition="action_required" if action_required else "retry_scheduled",
            failure_kind=cast(ErpFailureKind, kind),
            reserved_attempt=count,
            installation_generation=lease.installation_generation,
            resource_kind=cast(ResourceKind, executor.resource_kind),
            resource_id=lease.resource_id,
            lane=lease.lane.value,
            lease_fencing_token=lease.fencing_token,
            next_eligible_at=deadline,
        )
        self.counters.record(condition.resource_kind, condition.lane, condition.condition)
        return condition.model_dump(mode="json")

    def step(self, executor: ErpCloudExecutorV1) -> ErpScheduleStepV1:
        """Attempt at most one page; a deferred/paused native lease performs no provider I/O."""
        condition: ErpFailureConditionV1 | None = None
        observed: AcquisitionLeaseV1 | None = None

        def failure(
            lease: AcquisitionLeaseV1, error: ErpProviderFailure, expected_cursor_version: int
        ) -> None:
            nonlocal condition
            condition = ErpFailureConditionV1.model_validate_json(
                json.dumps(
                    self.failure_handler(executor, lease, error.kind, expected_cursor_version)
                )
            )

        def on_lease(lease: AcquisitionLeaseV1) -> None:
            nonlocal observed
            observed = lease
            executor.on_lease(lease)

        try:
            result = replace(executor, on_failure=failure, on_lease=on_lease).process_one()
        except ErpProviderFailure:
            if condition is None:
                raise
            return ErpScheduleStepV1(status=condition.condition, condition=condition)
        except AcquisitionStateConflict as error:
            if str(error) in {
                "installation is paused",
                "synthetic provider attempt budget exhausted",
            }:
                return ErpScheduleStepV1(status="action_required")
            if str(error) in {
                "installation is rate limited",
                "no acquisition resource is currently eligible",
            }:
                return ErpScheduleStepV1(status="deferred")
            raise
        if result is None:
            return ErpScheduleStepV1(status="complete")
        assert observed is not None
        trace = capture_trace_v1(result, observed)
        self.counters.record(trace.resource_kind, trace.lane, "captured")
        return ErpScheduleStepV1(status="captured", captured=result, trace=trace)
