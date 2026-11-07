from __future__ import annotations

import threading
from collections.abc import Callable

import pytest

from fyralis.app.source_activation_supervisor import (
    SourceAcquisitionBindingV1,
    SourceActivationSupervisorV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)


class Runner:
    def __init__(self, *, complete_backfill: bool = False, fail: bool = False) -> None:
        self.complete_backfill = complete_backfill
        self.fail = fail
        self.calls = 0

    def process_once(
        self, *, on_initial_backfill_complete: Callable[[], None]
    ) -> None:
        self.calls += 1
        if self.fail:
            raise RuntimeError("native worker failed")
        if self.complete_backfill:
            on_initial_backfill_complete()
            on_initial_backfill_complete()


def lifecycle(*, state: SourceConnectionStateV1) -> SourceConnectionLifecycleV1:
    value = SourceConnectionLifecycleV1(
        connector_installation_id=f"installation-{state.value}",
        installation_generation=3,
        canary_item_limit=5,
    )
    value.record_authorization_ready(
        installation_generation=3,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source"),
    )
    value.record_authority_verified(
        installation_generation=3,
        authority_reference="provider-account-acme",
    )
    value.record_scope_selected(installation_generation=3, scope_ids=("scope-a",))
    value.record_bounded_canary_passed(installation_generation=3, item_count=1)
    value.record_ready(installation_generation=3)
    value.activate(installation_generation=3)
    if state is SourceConnectionStateV1.HEALTHY:
        value.record_initial_sync_healthy(installation_generation=3)
    elif state is SourceConnectionStateV1.PAUSED:
        value.pause(installation_generation=3)
    elif state is SourceConnectionStateV1.DISCONNECTED:
        value.disconnect(installation_generation=3)
    elif state is not SourceConnectionStateV1.ACTIVE:
        raise ValueError("unsupported test lifecycle state")
    return value


def test_active_backfill_completion_transitions_to_healthy_exactly_once() -> None:
    value = lifecycle(state=SourceConnectionStateV1.ACTIVE)
    runner = Runner(complete_backfill=True)
    supervisor = SourceActivationSupervisorV1(
        (SourceAcquisitionBindingV1(value, runner),)
    )

    assert supervisor.process_once() == 1

    assert value.snapshot.state is SourceConnectionStateV1.HEALTHY
    assert runner.calls == 1
    healthy_receipts = [
        receipt
        for receipt in value.receipts
        if receipt.to_state is SourceConnectionStateV1.HEALTHY
    ]
    assert len(healthy_receipts) == 1


def test_healthy_binding_continues_processing_live_updates() -> None:
    value = lifecycle(state=SourceConnectionStateV1.HEALTHY)
    runner = Runner(complete_backfill=True)
    supervisor = SourceActivationSupervisorV1(
        (SourceAcquisitionBindingV1(value, runner),)
    )
    receipt_count = len(value.receipts)

    assert supervisor.process_once() == 1
    assert supervisor.process_once() == 1

    assert runner.calls == 2
    assert value.snapshot.state is SourceConnectionStateV1.HEALTHY
    assert len(value.receipts) == receipt_count


def test_native_worker_error_requires_operator_action() -> None:
    for state in (SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY):
        value = lifecycle(state=state)
        runner = Runner(fail=True)
        supervisor = SourceActivationSupervisorV1(
            (SourceAcquisitionBindingV1(value, runner),)
        )

        assert supervisor.process_once() == 1

        assert runner.calls == 1
        assert value.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        assert supervisor.process_once() == 0
        assert runner.calls == 1


def test_binding_provider_observes_activation_after_supervisor_start() -> None:
    value = lifecycle(state=SourceConnectionStateV1.ACTIVE)
    runner = Runner()
    available = False

    def bindings() -> tuple[SourceAcquisitionBindingV1, ...]:
        if not available:
            return ()
        return (SourceAcquisitionBindingV1(value, runner),)

    supervisor = SourceActivationSupervisorV1(bindings)

    assert supervisor.process_once() == 0
    available = True
    assert supervisor.process_once() == 1
    assert runner.calls == 1


def test_paused_and_disconnected_bindings_do_no_work() -> None:
    paused = lifecycle(state=SourceConnectionStateV1.PAUSED)
    disconnected = lifecycle(state=SourceConnectionStateV1.DISCONNECTED)
    paused_runner = Runner()
    disconnected_runner = Runner()
    supervisor = SourceActivationSupervisorV1(
        (
            SourceAcquisitionBindingV1(paused, paused_runner),
            SourceAcquisitionBindingV1(disconnected, disconnected_runner),
        )
    )

    assert supervisor.process_once() == 0
    assert paused_runner.calls == 0
    assert disconnected_runner.calls == 0


def test_background_loop_starts_and_stops_cleanly() -> None:
    processed = threading.Event()

    class SignallingRunner(Runner):
        def process_once(
            self, *, on_initial_backfill_complete: Callable[[], None]
        ) -> None:
            super().process_once(
                on_initial_backfill_complete=on_initial_backfill_complete
            )
            processed.set()

    value = lifecycle(state=SourceConnectionStateV1.ACTIVE)
    runner = SignallingRunner()
    supervisor = SourceActivationSupervisorV1(
        (SourceAcquisitionBindingV1(value, runner),), poll_interval_seconds=0.01
    )

    supervisor.start()
    supervisor.start()
    assert processed.wait(timeout=1)
    assert supervisor.is_running

    supervisor.stop()
    supervisor.stop()

    assert not supervisor.is_running
    assert runner.calls >= 1


def test_background_loop_survives_transient_binding_discovery_failure() -> None:
    value = lifecycle(state=SourceConnectionStateV1.ACTIVE)
    runner = Runner()
    calls = 0
    processed = threading.Event()

    def bindings() -> tuple[SourceAcquisitionBindingV1, ...]:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("transient artifact read failure")
        processed.set()
        return (SourceAcquisitionBindingV1(value, runner),)

    supervisor = SourceActivationSupervisorV1(bindings, poll_interval_seconds=0.01)
    supervisor.start()
    assert processed.wait(timeout=1)
    supervisor.stop()

    assert calls >= 2
    assert runner.calls >= 1


def test_poll_interval_must_be_positive() -> None:
    with pytest.raises(ValueError, match="must be positive"):
        SourceActivationSupervisorV1((), poll_interval_seconds=0)
