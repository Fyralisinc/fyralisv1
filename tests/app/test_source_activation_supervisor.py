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

    def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None:
        self.calls += 1
        if self.fail:
            raise RuntimeError("native worker failed")
        if self.complete_backfill:
            on_initial_backfill_complete()
            on_initial_backfill_complete()


def lifecycle(
    *, state: SourceConnectionStateV1, generation: int = 3
) -> SourceConnectionLifecycleV1:
    value = SourceConnectionLifecycleV1(
        connector_installation_id=f"installation-{state.value}",
        installation_generation=generation,
        canary_item_limit=5,
    )
    value.record_authorization_ready(
        installation_generation=generation,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source"),
    )
    value.record_authority_verified(
        installation_generation=generation,
        authority_reference="provider-account-acme",
    )
    value.record_scope_selected(installation_generation=generation, scope_ids=("scope-a",))
    value.record_bounded_canary_passed(installation_generation=generation, item_count=1)
    value.record_ready(installation_generation=generation)
    value.activate(installation_generation=generation)
    if state is SourceConnectionStateV1.HEALTHY:
        value.record_initial_sync_healthy(installation_generation=generation)
    elif state is SourceConnectionStateV1.PAUSED:
        value.pause(installation_generation=generation)
    elif state is SourceConnectionStateV1.DISCONNECTED:
        value.disconnect(installation_generation=generation)
    elif state is not SourceConnectionStateV1.ACTIVE:
        raise ValueError("unsupported test lifecycle state")
    return value


def test_active_backfill_completion_transitions_to_healthy_exactly_once() -> None:
    value = lifecycle(state=SourceConnectionStateV1.ACTIVE)
    runner = Runner(complete_backfill=True)
    supervisor = SourceActivationSupervisorV1((SourceAcquisitionBindingV1(value, runner),))

    assert supervisor.process_once() == 1

    assert value.snapshot.state is SourceConnectionStateV1.HEALTHY
    assert runner.calls == 1
    healthy_receipts = [
        receipt for receipt in value.receipts if receipt.to_state is SourceConnectionStateV1.HEALTHY
    ]
    assert len(healthy_receipts) == 1


def test_healthy_binding_continues_processing_live_updates() -> None:
    value = lifecycle(state=SourceConnectionStateV1.HEALTHY)
    runner = Runner(complete_backfill=True)
    supervisor = SourceActivationSupervisorV1((SourceAcquisitionBindingV1(value, runner),))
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
        supervisor = SourceActivationSupervisorV1((SourceAcquisitionBindingV1(value, runner),))

        assert supervisor.process_once() == 1

        assert runner.calls == 1
        assert value.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        assert supervisor.process_once() == 0
        assert runner.calls == 1


def test_transport_backoff_recovers_and_resets_without_lifecycle_change() -> None:
    from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable

    value = lifecycle(state=SourceConnectionStateV1.HEALTHY)
    clock = [0.0]

    class TransportRunner(Runner):
        failure: Exception | None = KafkaTransportUnavailable("broker down")

        def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None:
            self.calls += 1
            if self.failure is not None:
                raise self.failure
            on_initial_backfill_complete()

    runner = TransportRunner()
    supervisor = SourceActivationSupervisorV1(
        [SourceAcquisitionBindingV1(value, runner)], monotonic=lambda: clock[0]
    )
    receipts = value.receipts
    for delay in (1, 2, 4, 8, 16, 30, 30):
        assert supervisor.process_once() == 1
        assert supervisor.process_once() == 0
        clock[0] += delay
    runner.failure = None
    assert supervisor.process_once() == 1
    assert value.snapshot.state is SourceConnectionStateV1.HEALTHY and value.receipts == receipts
    runner.failure = KafkaTransportUnavailable("broker down again")
    assert supervisor.process_once() == 1
    clock[0] += 1
    runner.failure = None
    assert supervisor.process_once() == 1


def test_retry_does_not_block_other_source_and_disconnect_cancels_it() -> None:
    from fyralis.connectors.runtime.s3 import RawObjectStoreUnavailable

    first = lifecycle(state=SourceConnectionStateV1.ACTIVE)
    second = lifecycle(state=SourceConnectionStateV1.HEALTHY)

    class TransportRunner(Runner):
        def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None:
            self.calls += 1
            raise RawObjectStoreUnavailable("unavailable")

    broken, healthy = TransportRunner(), Runner()
    clock = [0.0]
    supervisor = SourceActivationSupervisorV1(
        [SourceAcquisitionBindingV1(first, broken), SourceAcquisitionBindingV1(second, healthy)],
        monotonic=lambda: clock[0],
    )
    assert supervisor.process_once() == 2
    assert supervisor.process_once() == 1
    first.disconnect(installation_generation=3)
    clock[0] = 60
    assert supervisor.process_once() == 1
    assert broken.calls == 1 and healthy.calls == 3


def test_successor_does_not_inherit_predecessor_retry_schedule() -> None:
    from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable

    class Unavailable(Runner):
        def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None:
            self.calls += 1
            raise KafkaTransportUnavailable("down")

    old = lifecycle(state=SourceConnectionStateV1.ACTIVE)
    original = Unavailable()
    bindings = [SourceAcquisitionBindingV1(old, original)]
    supervisor = SourceActivationSupervisorV1(lambda: bindings, monotonic=lambda: 0.0)
    assert supervisor.process_once() == 1
    old.disconnect(installation_generation=3)
    successor = lifecycle(state=SourceConnectionStateV1.ACTIVE, generation=4)
    fresh = Runner(complete_backfill=True)
    bindings[:] = [SourceAcquisitionBindingV1(successor, fresh)]
    assert supervisor.process_once() == 1
    assert successor.snapshot.state is SourceConnectionStateV1.HEALTHY
    assert original.calls == fresh.calls == 1


def test_retry_then_authority_failure_still_permanently_fences() -> None:
    from fyralis.connectors.github.errors import GitHubAcquisitionError
    from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable

    value = lifecycle(state=SourceConnectionStateV1.HEALTHY)
    failures = [KafkaTransportUnavailable("down"), GitHubAcquisitionError("revoked")]

    class Faults(Runner):
        def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None:
            self.calls += 1
            raise failures.pop(0)

    clock = [0.0]
    runner = Faults()
    supervisor = SourceActivationSupervisorV1(
        [SourceAcquisitionBindingV1(value, runner)], monotonic=lambda: clock[0]
    )
    assert supervisor.process_once() == 1
    clock[0] = 1
    assert supervisor.process_once() == 1
    assert value.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
    clock[0] = 60
    assert supervisor.process_once() == 0 and runner.calls == 2


def test_transient_discovery_failure_backs_off_then_reloads_current_binding() -> None:
    from psycopg.errors import CannotConnectNow

    clock = [0.0]
    calls = []
    runner = Runner()
    value = lifecycle(state=SourceConnectionStateV1.HEALTHY)

    def bindings():  # type: ignore[no-untyped-def]
        calls.append(1)
        if len(calls) == 1:
            raise CannotConnectNow()
        return [SourceAcquisitionBindingV1(value, runner)]

    supervisor = SourceActivationSupervisorV1(bindings, monotonic=lambda: clock[0])
    assert supervisor.process_once() == 0
    assert supervisor.process_once() == 0 and len(calls) == 1
    clock[0] = 1
    assert supervisor.process_once() == 1 and runner.calls == 1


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
        def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None:
            super().process_once(on_initial_backfill_complete=on_initial_backfill_complete)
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


def test_github_provider_deadline_recovers_then_credential_failure_stays_fenced() -> None:
    from fyralis.connectors.github.errors import (
        GitHubAcquisitionError,
        GitHubAcquisitionUnavailable,
    )

    value = lifecycle(state=SourceConnectionStateV1.HEALTHY)
    clock = [0.0]

    class GithubRunner(Runner):
        failure = GitHubAcquisitionUnavailable("provider throttled", retry_after_seconds=120)

        def process_once(self, *, on_initial_backfill_complete):
            self.calls += 1
            if self.failure is not None:
                raise self.failure

    runner = GithubRunner()
    supervisor = SourceActivationSupervisorV1(
        [SourceAcquisitionBindingV1(value, runner)], monotonic=lambda: clock[0]
    )
    assert supervisor.process_once() == 1
    clock[0] = 119
    assert supervisor.process_once() == 0
    clock[0] = 120
    runner.failure = None
    assert (
        supervisor.process_once() == 1 and value.snapshot.state is SourceConnectionStateV1.HEALTHY
    )
    runner.failure = GitHubAcquisitionError("revoked credential")
    assert (
        supervisor.process_once() == 1
        and value.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
    )
    clock[0] = 1000
    assert supervisor.process_once() == 0


@pytest.mark.postgres
@pytest.mark.parametrize("expired", [False, True])
def test_pending_projection_tick_recovers_cached_runner_after_restart_or_fences_expiry(
    connection_factory,
    expired,
):
    from datetime import UTC, datetime, timedelta

    from pydantic import SecretStr

    from fyralis.app.source_credential_projection import VersionedSourceCredentialResolverV1
    from fyralis.app.source_credential_versions import PostgresSourceCredentialVersionStoreV1
    from fyralis.foundation import FrozenClock

    now = datetime(2026, 11, 15, 10, tzinfo=UTC)
    current = lifecycle(state=SourceConnectionStateV1.ACTIVE, generation=4)
    other = lifecycle(state=SourceConnectionStateV1.HEALTHY)
    versions = PostgresSourceCredentialVersionStoreV1(
        connection_factory,
        tenant_id="tenant-projection-tick",
        source_key="jira",
        connector_installation_id=current.snapshot.connector_installation_id,
        installation_generation=4,
    )
    old, successor = SecretStr("cached-prior-bundle"), SecretStr("already-issued-successor-bundle")
    versions.stage_projection(old, now=now, provider_expires_at=now + timedelta(hours=1))
    versions.confirm_projection(1, old, now=now)
    versions.stage_projection(
        successor, now=now, provider_expires_at=now + timedelta(seconds=5 if expired else 3600)
    )
    mounted = [old]
    reads = []
    reference = SourceSecretReferenceV1(secret_id="vault://acme/projection-tick")

    def mounted_bundle(actual_reference):
        assert actual_reference == reference
        reads.append(True)
        return mounted[0]

    clock = FrozenClock(now)

    def resolver():
        return VersionedSourceCredentialResolverV1(mounted_bundle, versions, clock=clock)

    class CachedRunner(Runner):
        def process_once(self, *, on_initial_backfill_complete):
            # No credential-manager resolve or OAuth exchange occurs inside this cached worker.
            assert versions.pending() is None
            assert versions.active().credential_version == 2
            super().process_once(on_initial_backfill_complete=on_initial_backfill_complete)

    cached, independent = CachedRunner(), Runner()
    monotonic = [0.0]
    supervisor = SourceActivationSupervisorV1(
        [
            SourceAcquisitionBindingV1(
                current,
                cached,
                confirm_credential_projection=lambda: resolver().confirm_pending(reference),
            ),
            SourceAcquisitionBindingV1(other, independent),
        ],
        monotonic=lambda: monotonic[0],
    )
    receipts = current.receipts
    assert supervisor.process_once() == 2
    assert cached.calls == 0 and independent.calls == 1
    assert current.snapshot.state is SourceConnectionStateV1.ACTIVE and current.receipts == receipts
    assert supervisor.process_once() == 1  # Projection backoff does not block another source.
    assert cached.calls == 0 and independent.calls == 2 and len(reads) == 1
    current = SourceConnectionLifecycleV1.restore(
        snapshot=current.snapshot, receipts=current.receipts
    )
    if expired:
        clock._instant = now + timedelta(seconds=6)
    else:
        mounted[0] = successor
    # Fresh supervisor/resolver reconstruct the pending intent from durable state.
    restarted = SourceActivationSupervisorV1(
        [
            SourceAcquisitionBindingV1(
                current,
                cached,
                confirm_credential_projection=lambda: resolver().confirm_pending(reference),
            ),
            SourceAcquisitionBindingV1(other, independent),
        ],
        monotonic=lambda: monotonic[0],
    )
    assert restarted.process_once() == 2
    assert independent.calls == 3
    if expired:
        assert cached.calls == 0
        assert current.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        assert versions.pending() is None
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT state FROM connector_runtime.source_credential_versions "
                "WHERE tenant_id=%s AND connector_installation_id=%s AND credential_version=2",
                ("tenant-projection-tick", current.snapshot.connector_installation_id),
            ).fetchone() == ("reconnect_required",)
    else:
        assert current.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert versions.active().credential_version == 2 and versions.pending() is None
        assert cached.calls == 1 and len(reads) == 2
        assert restarted.process_once() == 2
        assert cached.calls == 2 and len(reads) == 2  # No pending intent means no mount I/O.
