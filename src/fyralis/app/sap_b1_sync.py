"""Bounded SAP scans composed with existing delivery and grounding owners.

The local supervisor supplies the ordinary native workers as callbacks. This
module owns no cursor, allowance, canonical writer, scheduler or release worker.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fyralis.app.sap_b1_collections import (
    SapB1CollectionsControl,
    SapB1CollectionsProjection,
    SapB1CollectionsSnapshot,
    project_sap_b1_collections,
)
from fyralis.connectors import (
    AcquisitionLaneV1,
    AcquisitionStateConflict,
    SapB1CloudExecutorV1,
    SapB1CoverageControlV1,
    SapB1CoverageReportV1,
    SapB1CoverageVerifierV1,
)
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG


@dataclass(frozen=True)
class SapB1SyncCycleResultV1:
    pages: int
    completed_resources: tuple[str, ...]
    stopped: bool


@dataclass(frozen=True)
class SapB1VerifiedSyncCycleResultV1:
    transport: SapB1SyncCycleResultV1
    coverage: SapB1CoverageReportV1


@dataclass
class SapB1SyncRunnerV1:
    """The local supervisor's explicit native worker callback bundle."""

    executors: tuple[SapB1CloudExecutorV1, ...]
    deliver_pending: Callable[[], object]
    ground_and_authorize: Callable[[], object]
    shutdown_requested: Callable[[], bool] = lambda: False
    max_pages: int = 256

    def run_verified_cycle(
        self, controls: tuple[SapB1CoverageControlV1, ...]
    ) -> SapB1VerifiedSyncCycleResultV1:
        """Deliver and ground ordinary work before checking declared coverage controls."""
        transport = self.run_cycle()
        coverage = (
            SapB1CoverageReportV1("incomplete", (), False)
            if transport.stopped
            else SapB1CoverageVerifierV1(self.executors).verify(controls)
        )
        return SapB1VerifiedSyncCycleResultV1(transport, coverage)

    def project_collections(
        self,
        controls: tuple[SapB1CoverageControlV1, ...],
        finance: SapB1CollectionsControl,
    ) -> SapB1CollectionsProjection:
        """Project exact, admitted retained cycles at the Finance cutoff without SAP I/O."""
        selected = {}
        for executor in self.executors:
            resource = executor.config.resource
            if resource not in ("Invoices", "IncomingPayments"):
                continue
            if resource in selected or executor.config.company_db != finance.company_db:
                raise ValueError("Collections SAP sources differ from the Finance company")
            selected[resource] = executor
        if set(selected) != {"Invoices", "IncomingPayments"}:
            return project_sap_b1_collections(None, None, finance)

        by_resource = {}
        for control in controls:
            if (
                control.resource.lane is not AcquisitionLaneV1.LIVE
                or control.cutoff != finance.cutoff
            ):
                raise ValueError("Collections needs current live cycle controls at the Finance cutoff")
            matches = [
                name
                for name, executor in selected.items()
                if control.installation == executor.installation
                and control.resource.resource_id in (name, name + ":live")
            ]
            if len(matches) != 1 or matches[0] in by_resource:
                raise ValueError("Collections controls must identify one live cycle per source")
            by_resource[matches[0]] = control
        if set(by_resource) != set(selected):
            return project_sap_b1_collections(None, None, finance)

        # Reuse the source verifier's exact permissions, durable cursor, raw custody and
        # membership checks. Read only the live resources selected by these controls.
        batches = SapB1CoverageVerifierV1(tuple(selected.values())).verified_records(controls)
        snapshots = {
            name: SapB1CollectionsSnapshot(finance.company_db, control.cutoff, True, records)
            for name, control in by_resource.items()
            if (records := batches.get(control.resource)) is not None
        }
        return project_sap_b1_collections(
            snapshots.get("Invoices"), snapshots.get("IncomingPayments"), finance
        )

    def run_cycle(self) -> SapB1SyncCycleResultV1:
        """Resume each approved scan, or start one new scan of terminal live work.

        Delivery and grounding run first to recover an earlier stop after capture or
        canonical commit. Exceptions stop this invocation; they never reset a native
        provider allowance or replan historical work. A new scan remains a new
        observation, while replay of an existing capture retains its native identity.
        """
        if not 1 <= len(self.executors) <= len(RESOURCE_CATALOG) or not 1 <= self.max_pages <= 256:
            raise ValueError("SAP sync requires a bounded resource set and a 1-256 page bound")
        pages = 0
        completed: list[str] = []

        def outcome() -> SapB1SyncCycleResultV1:
            return SapB1SyncCycleResultV1(pages, tuple(completed), self.shutdown_requested())

        def finish_pending() -> None:
            self.deliver_pending()
            if not self.shutdown_requested():
                self.ground_and_authorize()

        if self.shutdown_requested():
            return outcome()
        finish_pending()
        for executor in self.executors:
            if self.shutdown_requested():
                return outcome()
            # Native registration is the authority for live/backfill selection.
            resources = tuple(
                row
                for row in executor.state.registered_resources(executor.installation)
                if row.resource_id
                in {
                    executor.config.resource,
                    executor.config.resource + ":live",
                    executor.config.resource + ":backfill",
                }
            )
            if not resources:
                raise AcquisitionStateConflict("SAP sync has no approved resource")
            for resource in resources:
                if self.shutdown_requested():
                    return outcome()
                position = executor.state.cursor(executor.installation, resource)
                if position.cycle_complete and resource.lane is AcquisitionLaneV1.BACKFILL:
                    continue
                refresh = position.cycle_complete and resource.lane is AcquisitionLaneV1.LIVE
                while not self.shutdown_requested():
                    if pages >= self.max_pages:
                        raise AcquisitionStateConflict(
                            "SAP sync page bound reached; resume unfinished scan"
                        )
                    result = executor.process_one(
                        resource_id=resource.resource_id, start_new_cycle=refresh
                    )
                    refresh = False
                    if result is None:
                        break
                    pages += 1
                    finish_pending()
                    if result.cursor.cycle_complete:
                        completed.append(resource.resource_id)
                        break
        return outcome()
