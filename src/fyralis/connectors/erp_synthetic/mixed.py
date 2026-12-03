"""Bounded live and backfill execution for the approved provider-free workload."""

from __future__ import annotations

import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import cast

from fyralis.connectors.runtime.acquisition import (
    AcquisitionCaptureResultV1,
    AcquisitionCursorV1,
    AcquisitionLeaseV1,
)

from .acquisition import ErpCloudExecutorV1
from .scheduling import ErpCaptureTraceV1, ErpScheduleStepV1, ErpSchedulingPolicyV1


@dataclass(frozen=True)
class ErpMixedCaptureReceiptV1:
    results: tuple[AcquisitionCaptureResultV1, ...]
    elapsed_seconds: float
    maximum_active_pages: int
    maximum_active_per_installation: int
    maximum_live_scheduling_seconds: float
    live_pages: int
    backfill_pages: int
    admission_events: tuple[dict[str, object], ...]
    traces: tuple[ErpCaptureTraceV1, ...]
    conditions: tuple[ErpScheduleStepV1, ...]
    leases: tuple[AcquisitionLeaseV1, ...] = field(repr=False)


def run_mixed_cloud_v1(
    executors: tuple[ErpCloudExecutorV1, ...], *, operational_ready_at: datetime
) -> ErpMixedCaptureReceiptV1:
    """Run at most 64 bounded pages; requeue each resource behind eligible peers."""
    if operational_ready_at.tzinfo is None:
        raise ValueError("operational readiness must be an aware native readiness timestamp")
    if not 1 <= len(executors) <= 16:
        raise ValueError("synthetic mixed workload requires one to sixteen resources")
    keys = [
        (item.company_id, item.installation.connector_installation_id, item.resource_id)
        for item in executors
    ]
    if len(set(keys)) != len(keys) or any(
        item.installation.source_type != "erp_synthetic"
        or item.installation.max_concurrent_leases != 2
        or item.resource_id not in {f"{item.resource_kind}:live", f"{item.resource_kind}:backfill"}
        for item in executors
    ):
        raise ValueError("synthetic mixed workload scope differs from approved profile")
    started = time.monotonic()
    ready = deque(range(len(executors)))
    eligible_order = {index: operational_ready_at for index in ready}
    active: dict[
        Future[tuple[ErpScheduleStepV1, dict[str, object], AcquisitionLeaseV1 | None]], int
    ] = {}
    installation_active: dict[tuple[str, str], int] = {}
    installation_dispatches: dict[tuple[str, str], int] = {}
    results: list[AcquisitionCaptureResultV1] = []
    maximum_active = maximum_per_installation = 0
    maximum_live_delay = 0.0
    live_pages = backfill_pages = 0
    policies = tuple(ErpSchedulingPolicyV1() for _ in executors)
    admissions: list[dict[str, object]] = []
    traces: list[ErpCaptureTraceV1] = []
    conditions: list[ErpScheduleStepV1] = []
    leases: list[AcquisitionLeaseV1] = []

    def capture(
        index: int,
    ) -> tuple[ErpScheduleStepV1, dict[str, object], AcquisitionLeaseV1 | None]:
        executor = executors[index]
        event: dict[str, object] = {"worker_started_monotonic": time.monotonic(), "stages": []}
        eligible_at: datetime | None = None
        observed: AcquisitionLeaseV1 | None = None

        def leased(lease: AcquisitionLeaseV1) -> None:
            nonlocal eligible_at, observed
            observed = lease
            event.update(
                company_id=executor.company_id,
                resource_id=lease.resource_id,
                resource_kind=executor.resource_kind,
                lane=lease.lane.value,
                lease_admitted_at=executor.clock().isoformat(),
                lease_fencing_token=lease.fencing_token,
            )
            executor.on_lease(lease)

        def positioned(lease: AcquisitionLeaseV1, position: AcquisitionCursorV1) -> None:
            nonlocal eligible_at
            eligible_at = position.next_eligible_at
            event.update(
                eligible_at=eligible_at.isoformat(),
                operational_eligible_at=max(eligible_at, operational_ready_at).isoformat(),
            )
            executor.on_position(lease, position)

        def credential() -> str:
            value = executor.resolve_credential()
            admitted_at = executor.clock()
            assert eligible_at is not None
            event.update(
                provider_admitted_at=admitted_at.isoformat(),
                scheduling_seconds=max(
                    0.0, (admitted_at - max(eligible_at, operational_ready_at)).total_seconds()
                ),
                total_native_eligible_age_seconds=max(
                    0.0, (admitted_at - eligible_at).total_seconds()
                ),
            )
            return value

        def stage(name: str) -> None:
            cast(list[dict[str, object]], event["stages"]).append(
                {"stage": name, "monotonic": time.monotonic()}
            )
            executor.after_stage(name)

        # The real policy owns durable failure scheduling; the runner never spins on a deferral.
        step = policies[index].step(
            replace(
                executor,
                on_lease=leased,
                on_position=positioned,
                resolve_credential=credential,
                after_stage=stage,
            )
        )
        event["worker_finished_monotonic"] = time.monotonic()
        return step, event, observed

    with ThreadPoolExecutor(max_workers=4, thread_name_prefix="erp-capture") as pool:
        while ready or active:
            # A blocked installation never occupies a worker or hides another company.
            for _ in range(len(ready)) if not conditions else ():
                if len(active) == 4:
                    break
                # Four live admissions followed by one backfill admission per
                # installation; finite cursors retain progress in both lanes.
                selectable = [
                    item for item in ready if installation_active.get(keys[item][:2], 0) < 2
                ]
                if not selectable:
                    break
                preferred = [
                    item
                    for item in selectable
                    if (executors[item].resource_id or "").endswith(
                        ":backfill"
                        if installation_dispatches.get(keys[item][:2], 0) % 5 == 4
                        else ":live"
                    )
                ]
                index = min(preferred or selectable, key=lambda item: eligible_order[item])
                ready.remove(index)
                installation = keys[index][:2]
                count = installation_active.get(installation, 0)
                if count >= 2:
                    ready.append(index)
                    continue
                if len(results) + len(active) >= 64:
                    raise ValueError("synthetic mixed capture exceeds approved page bound")
                active[pool.submit(capture, index)] = index
                installation_dispatches[installation] = (
                    installation_dispatches.get(installation, 0) + 1
                )
                installation_active[installation] = count + 1
                maximum_active = max(maximum_active, len(active))
                maximum_per_installation = max(maximum_per_installation, count + 1)
            if not active and conditions:
                break
            if not active:
                raise RuntimeError("synthetic mixed workload made no bounded progress")
            finished, _ = wait(tuple(active), return_when=FIRST_COMPLETED)
            for future in finished:
                index = active.pop(future)
                installation = keys[index][:2]
                installation_active[installation] -= 1
                step, event, lease = future.result()
                if "lane" in event:
                    admissions.append(event)
                    if event["lane"] == "live":
                        maximum_live_delay = max(
                            maximum_live_delay, cast(float, event.get("scheduling_seconds", 0.0))
                        )
                if step.status not in {"captured", "complete"}:
                    conditions.append(step)
                    continue
                result = step.captured
                if result is None:
                    continue
                results.append(result)
                assert lease is not None
                leases.append(lease)
                assert step.trace is not None
                traces.append(step.trace)
                if result.cursor.lane.value == "live":
                    live_pages += 1
                else:
                    backfill_pages += 1
                if not result.cursor.cycle_complete:
                    eligible_order[index] = max(
                        result.cursor.next_eligible_at, operational_ready_at
                    )
                    ready.append(index)
    return ErpMixedCaptureReceiptV1(
        tuple(results),
        time.monotonic() - started,
        maximum_active,
        maximum_per_installation,
        maximum_live_delay,
        live_pages,
        backfill_pages,
        tuple(admissions),
        tuple(traces),
        tuple(conditions),
        tuple(leases),
    )
