"""Small adapters from governed source workers to activation lifecycle supervision."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
)


class GovernedAcquisitionWorkerV1(Protocol):
    def process_one(self, *, now: datetime) -> object | None: ...


InitialSyncProbeV1 = Callable[[], bool]


class CompletedCycleStateV1(Protocol):
    def completed_cycle_attempts(
        self,
        installation: AcquisitionInstallationV1,
        resource: AcquisitionResourceV1,
    ) -> tuple[object, ...]: ...


def durable_cycle_complete_probe_v1(
    state: CompletedCycleStateV1,
    installation: AcquisitionInstallationV1,
    resource: AcquisitionResourceV1,
) -> InitialSyncProbeV1:
    """Prove a source resource reached one contiguous, durable cycle fence."""

    def probe() -> bool:
        try:
            state.completed_cycle_attempts(installation, resource)
        except AcquisitionStateConflict as error:
            if str(error) == "resource has no complete cycle":
                return False
            raise
        return True

    return probe


@dataclass
class GovernedNativeAcquisitionRunnerV1:
    """Run one governed acquisition unit and report a proven initial-sync fence."""

    worker: GovernedAcquisitionWorkerV1
    initial_sync_probes: Sequence[InitialSyncProbeV1]
    now: Callable[[], datetime] = lambda: datetime.now(UTC)

    def __post_init__(self) -> None:
        self.initial_sync_probes = tuple(self.initial_sync_probes)
        if not self.initial_sync_probes:
            raise ValueError("native acquisition runner requires an initial-sync proof")

    def process_once(
        self, *, on_initial_backfill_complete: Callable[[], None]
    ) -> None:
        observed_at = self.now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("native acquisition runner clock must be timezone-aware")
        self.worker.process_one(now=observed_at)
        if all(probe() for probe in self.initial_sync_probes):
            on_initial_backfill_complete()


__all__ = [
    "GovernedAcquisitionWorkerV1",
    "GovernedNativeAcquisitionRunnerV1",
    "InitialSyncProbeV1",
    "durable_cycle_complete_probe_v1",
]
