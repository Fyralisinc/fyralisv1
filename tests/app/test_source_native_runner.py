from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.app.source_native_runner import (
    GovernedNativeAcquisitionRunnerV1,
    durable_cycle_complete_probe_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
)


class Worker:
    def __init__(self) -> None:
        self.calls: list[datetime] = []

    def process_one(self, *, now: datetime) -> object | None:
        self.calls.append(now)
        return None


def test_reports_initial_sync_only_after_every_source_owned_probe_passes() -> None:
    worker = Worker()
    first_complete = True
    second_complete = False
    callbacks = 0

    def complete() -> None:
        nonlocal callbacks
        callbacks += 1

    runner = GovernedNativeAcquisitionRunnerV1(
        worker,
        (
            lambda: first_complete,
            lambda: second_complete,
        ),
        now=lambda: datetime(2026, 11, 7, tzinfo=UTC),
    )

    runner.process_once(on_initial_backfill_complete=complete)
    assert callbacks == 0

    second_complete = True
    runner.process_once(on_initial_backfill_complete=complete)

    assert callbacks == 1
    assert worker.calls == [
        datetime(2026, 11, 7, tzinfo=UTC),
        datetime(2026, 11, 7, tzinfo=UTC),
    ]


def test_runner_requires_a_source_owned_completion_probe() -> None:
    with pytest.raises(ValueError, match="initial-sync proof"):
        GovernedNativeAcquisitionRunnerV1(Worker(), ())


def test_runner_rejects_a_naive_clock() -> None:
    runner = GovernedNativeAcquisitionRunnerV1(
        Worker(),
        (lambda: False,),
        now=lambda: datetime(2026, 11, 7),
    )

    with pytest.raises(ValueError, match="timezone-aware"):
        runner.process_once(on_initial_backfill_complete=lambda: None)


def test_durable_cycle_probe_distinguishes_incomplete_from_corrupt_state() -> None:
    installation = AcquisitionInstallationV1(
        tenant_id="tenant-a",
        source_instance_id="source-a",
        connector_installation_id="installation-a",
        installation_generation=1,
        source_type="fireflies",
        authority_digest="a" * 64,
        credential_reference="secret://environment/FIREFLIES_TOKEN",
        enabled=True,
    )
    resource = AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        resource_id="transcripts",
        lane=AcquisitionLaneV1.BACKFILL,
        range_start=datetime(2026, 11, 1, tzinfo=UTC),
        range_end=datetime(2026, 11, 7, tzinfo=UTC),
    )

    class State:
        error: AcquisitionStateConflict | None = AcquisitionStateConflict(
            "resource has no complete cycle"
        )

        def completed_cycle_attempts(
            self,
            _installation: AcquisitionInstallationV1,
            _resource: AcquisitionResourceV1,
        ) -> tuple[object, ...]:
            if self.error is not None:
                raise self.error
            return (object(),)

    state = State()
    probe = durable_cycle_complete_probe_v1(state, installation, resource)

    assert not probe()
    state.error = None
    assert probe()
    state.error = AcquisitionStateConflict("resource complete cycle is not contiguous and durable")
    with pytest.raises(AcquisitionStateConflict, match="not contiguous"):
        probe()
