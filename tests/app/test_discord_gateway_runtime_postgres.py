"""Native acquisition restart proof for the selected Gateway owner."""

import hashlib
import json
from contextlib import contextmanager
from datetime import timedelta

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.discord_gateway_core import DiscordGatewayReconnectRequired
from fyralis.app.discord_gateway_runtime import (
    DiscordGatewayManagedLoopV1,
    DiscordGatewayReconciliationRequired,
    DiscordGatewayRetryLater,
    DiscordGatewayRuntimeV1,
)
from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.app.source_activation_discord import discord_acquisition_installation_v1
from fyralis.connectors.http import SourceAuthenticationError, SourceHttpUnavailable
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    deserialize_raw_capture_message,
)
from tests.app.test_discord_gateway_core import FakeSocket, ready
from tests.app.test_source_activation_discord_postgres import (
    CrashAfterSeal,
    LostConfirmBroker,
)
from tests.app.test_source_onboarding_discord_runtime import (
    ENGINEERING,
    GUILD,
    _authority,
    _message,
)
from tests.connectors.test_chat_native_transport import NOW
from tests.deployment.test_database_access_postgres import _disposable_database


def wire(value):
    return json.dumps(value, separators=(",", ":")).encode()


@contextmanager
def native(
    *,
    objects=None,
    broker=None,
    clock=lambda: NOW,
    maximum_concurrent_leases=1,
    heartbeat_jitter=lambda: 0.5,
):
    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, "tenant-atlas")
            return connection

        selection = CurrentDiscordSelectionV1(
            _authority().model_copy(update={"enabled": True}), (ENGINEERING,)
        )
        current, token = [selection], [SecretStr("synthetic-reviewed-token")]
        state = PostgresAcquisitionState(connect)
        installation = discord_acquisition_installation_v1(
            selection,
            credential_reference="secret://fixture/discord",
            maximum_concurrent_leases=maximum_concurrent_leases,
        )
        state.register_installation(installation, now=NOW)
        objects = objects or InMemoryRawObjectStore()
        broker = broker or InMemoryRawBroker()

        def runtime(owner="first"):
            return DiscordGatewayRuntimeV1(
                state=PostgresAcquisitionState(connect),
                selection=selection,
                load_current=lambda: current[0],
                resolve_token=lambda selected: token[0],
                credential_reference="secret://fixture/discord",
                objects=objects,
                reader=objects,
                broker=broker,
                owner_id=owner,
                approved_privileged_intents=frozenset({"MESSAGE_CONTENT"}),
                remaining_session_starts=2,
                clock=clock,
                maximum_concurrent_leases=maximum_concurrent_leases,
                heartbeat_jitter=heartbeat_jitter,
            )

        yield state, runtime, current, token, objects, broker


def attach(runtime, at=0, socket=None):
    socket = socket or FakeSocket()
    runtime.attach(socket, now=NOW + timedelta(seconds=at), monotonic=at)
    runtime.receive(
        wire({"op": 10, "d": {"heartbeat_interval": 10000}}),
        now=NOW + timedelta(seconds=at),
        monotonic=at,
    )
    return socket


def dispatch(runtime, value, at):
    return runtime.receive(wire(value), now=NOW + timedelta(seconds=at), monotonic=at)


@pytest.mark.postgres
@pytest.mark.parametrize("fault", ["seal_before_prepare", "publish_before_confirm"])
@pytest.mark.parametrize("event", ["READY", "MESSAGE_CREATE"])
def test_gateway_pod_loss_retains_original_session_sequence_clock_and_pending_frame(fault, event):
    objects = CrashAfterSeal() if fault == "seal_before_prepare" else InMemoryRawObjectStore()
    broker = LostConfirmBroker() if fault == "publish_before_confirm" else InMemoryRawBroker()
    if isinstance(objects, CrashAfterSeal):
        objects.fail = False
    if isinstance(broker, LostConfirmBroker):
        broker.fail = False
    with native(objects=objects, broker=broker) as (state, factory, _, _, objects, broker):
        first = factory()
        first.start(now=NOW)
        attach(first)
        value, original_at = ready(), 0.1
        if event == "MESSAGE_CREATE":
            dispatch(first, value, original_at)
            value = {"op": 0, "t": "MESSAGE_CREATE", "s": 2, "d": {**_message(), "guild_id": GUILD}}
            original_at = 0.2
        if isinstance(objects, CrashAfterSeal):
            objects.fail = True
        else:
            broker.fail = True
        with pytest.raises(RuntimeError, match="synthetic"):
            dispatch(first, value, original_at)
        before = state.cursor(first.installation, first.resource)
        assert before.cursor_version == (1 if event == "MESSAGE_CREATE" else 0)
        # No graceful close: expire the original process lease and construct a
        # new source-runtime state/worker. Only object custody and PostgreSQL survive.
        cold = factory("replacement")
        core = cold.start(now=NOW + timedelta(minutes=2))
        assert core.resume_state.cursor.session_id == "session"
        assert core.resume_state.cursor.sequence == value["s"]
        checkpoint = state.cursor(cold.installation, cold.resource)
        assert checkpoint.cursor_version == before.cursor_version + 1
        messages = [deserialize_raw_capture_message(raw) for raw in broker.messages]
        message = messages[-1]
        assert message.captured_at == NOW + timedelta(seconds=original_at)
        assert objects.read(message.object_key) == wire(value)
        digest = hashlib.sha256(wire(value)).hexdigest()
        assert message.object_content_digest == digest
        # No provider refetch/Identify: the recovered core sends exact Resume.
        socket = attach(cold, at=120)
        assert socket.sent[-1]["op"] == 6
        assert socket.sent[-1]["d"]["seq"] == value["s"]
        # The previous lease is fenced even while its old clock is still supplied.
        with pytest.raises(AcquisitionStateConflict):
            dispatch(first, value, original_at + 0.01)
        cold.close(now=NOW + timedelta(seconds=121))


@pytest.mark.postgres
def test_gateway_positive_filter_lease_heartbeat_and_generation_credential_fences():
    with native() as (state, factory, current, token, objects, broker):
        worker = factory()
        with pytest.raises(ValueError, match="two-slot generation"):
            DiscordGatewayManagedLoopV1(runtime=worker, dial=lambda _: None, now=lambda: NOW)
        with pytest.raises(AcquisitionStateConflict, match="without a new generation"):
            state.register_installation(
                worker.installation.model_copy(update={"max_concurrent_leases": 2}), now=NOW
            )
        worker.start(now=NOW)
        socket = attach(worker)
        dispatch(worker, ready(), 0.1)
        count = (objects.write_count, len(broker.messages))
        outside = {
            "op": 0,
            "t": "MESSAGE_CREATE",
            "s": 2,
            "d": {**_message(), "guild_id": GUILD, "channel_id": "100000000000000099"},
        }
        assert dispatch(worker, outside, 0.2) == "filtered"
        assert (objects.write_count, len(broker.messages)) == count
        assert (
            json.loads(state.cursor(worker.installation, worker.resource).cursor_value)["cursor"][
                "sequence"
            ]
            == 1
        )
        with pytest.raises(SourceHttpUnavailable, match="busy"):
            factory("competitor").start(now=NOW + timedelta(seconds=1))
        assert worker.tick(now=NOW + timedelta(seconds=5), monotonic=5)
        assert socket.sent[-1] == {"op": 1, "d": 2}
        dispatch(worker, {"op": 11, "d": None}, 5.1)
        token[0] = SecretStr("synthetic-new-projection")
        with pytest.raises(SourceAuthenticationError, match="projection"):
            dispatch(worker, outside, 5.2)
        assert socket.closed[-1] == 1000
        assert (objects.write_count, len(broker.messages)) == count
        worker.close(now=NOW + timedelta(seconds=6))
        successor = factory("credential-corrected")
        successor.start(now=NOW + timedelta(seconds=7))
        new_socket = attach(successor, 7)
        # Exact Resume now reserves its durable retry slot before transmission.
        count = (objects.write_count, len(broker.messages))
        current[0] = None
        with pytest.raises(SourceAuthenticationError, match="selection"):
            successor.tick(now=NOW + timedelta(seconds=8), monotonic=8)
        assert new_socket.closed[-1] == 1000
        assert (objects.write_count, len(broker.messages)) == count


@pytest.mark.postgres
@pytest.mark.parametrize("gap", ["pre_ready_pod_loss", "invalid_session", "close_4009"])
def test_gateway_unknown_session_gap_remains_fenced_on_cold_restart(gap):
    with native() as (_, factory, _, _, objects, broker):
        worker = factory()
        worker.start(now=NOW)
        attach(worker)
        if gap != "pre_ready_pod_loss":
            dispatch(worker, ready(), 0.1)
            with pytest.raises(DiscordGatewayReconciliationRequired):
                if gap == "invalid_session":
                    dispatch(worker, {"op": 9, "d": False}, 0.2)
                else:
                    worker.on_close(4009, now=NOW + timedelta(seconds=0.2), monotonic=0.2)
        count = (objects.write_count, len(broker.messages))
        with pytest.raises(DiscordGatewayReconciliationRequired):
            factory("cold-gap").start(now=NOW + timedelta(minutes=2))
        assert (objects.write_count, len(broker.messages)) == count


@pytest.mark.postgres
def test_gateway_slow_seal_cannot_use_an_expired_lease_clock_and_cold_owner_recovers():
    clock = [NOW]

    class SlowSeal(InMemoryRawObjectStore):
        slow = False

        def put_if_absent(self, key, raw, digest):
            receipt = super().put_if_absent(key, raw, digest)
            if self.slow:
                self.slow = False
                clock[0] = NOW + timedelta(minutes=2)
            return receipt

    objects = SlowSeal()
    with native(objects=objects, clock=lambda: clock[0]) as (state, factory, _, _, objects, broker):
        worker = factory()
        worker.start(now=NOW)
        socket = attach(worker)
        dispatch(worker, ready(), 0.1)
        objects.slow = True
        value = {"op": 0, "t": "MESSAGE_CREATE", "s": 2, "d": {**_message(), "guild_id": GUILD}}
        with pytest.raises(AcquisitionStateConflict, match="expired"):
            dispatch(worker, value, 0.2)
        assert socket.closed[-1] == 1000
        assert len(broker.messages) == 1
        assert state.cursor(worker.installation, worker.resource).cursor_version == 1
        replacement = factory("after-slow-custody")
        replacement.start(now=clock[0])
        assert replacement.core.resume_state.cursor.sequence == 2
        assert len(broker.messages) == 2
        message = deserialize_raw_capture_message(broker.messages[-1])
        assert message.captured_at == NOW + timedelta(seconds=0.2)
        assert objects.read(message.object_key) == wire(value)


@pytest.mark.postgres
def test_gateway_resume_retry_budget_survives_process_replacement():
    with native() as (_, factory, _, _, _, broker):
        worker = factory()
        worker.start(now=NOW)
        attach(worker)
        dispatch(worker, ready(), 0.1)
        worker.close(now=NOW + timedelta(seconds=0.2))
        for attempt in range(3):
            cold = factory(f"resume-{attempt}")
            at = 2 * (attempt + 1)
            cold.start(now=NOW + timedelta(seconds=at))
            with pytest.raises(DiscordGatewayReconnectRequired, match="transport"):
                attach(cold, at, socket=FakeSocket(fail_send=True))
            cold.close(now=NOW + timedelta(seconds=at + 0.1))
        exhausted = factory("exhausted")
        exhausted.start(now=NOW + timedelta(seconds=8))
        socket = FakeSocket()
        with pytest.raises(DiscordGatewayReconnectRequired) as caught:
            attach(exhausted, 8, socket=socket)
        assert isinstance(caught.value.__cause__, DiscordGatewayRetryLater)
        assert caught.value.__cause__.retry_after_seconds == 22
        assert not socket.sent
        exhausted.close(now=NOW + timedelta(seconds=8.1))
        recovered = factory("after-window-backoff")
        recovered.start(now=NOW + timedelta(seconds=31))
        resumed = attach(recovered, 31)
        assert resumed.sent[-1]["op"] == 6
        assert resumed.sent[-1]["d"]["seq"] == 1
        assert len(broker.messages) == 1


@pytest.mark.postgres
def test_gateway_terminal_provider_intent_failure_is_durable_without_retry():
    with native() as (_, factory, _, _, objects, broker):
        worker = factory()
        worker.start(now=NOW)
        attach(worker)
        dispatch(worker, ready(), 0.1)
        with pytest.raises(SourceAuthenticationError, match="intent correction"):
            worker.on_close(4014, now=NOW + timedelta(seconds=0.2), monotonic=0.2)
        count = (objects.write_count, len(broker.messages))
        with pytest.raises(DiscordGatewayReconciliationRequired):
            factory("cold-intent-denied").start(now=NOW + timedelta(seconds=120))
        assert (objects.write_count, len(broker.messages)) == count


@pytest.mark.postgres
def test_gateway_live_lease_does_not_starve_selected_rest_backfill():
    with native(maximum_concurrent_leases=2) as (state, factory, _, _, _, _):
        worker = factory()
        worker.start(now=NOW)
        resource = AcquisitionResourceV1(
            tenant_id=worker.installation.tenant_id,
            source_instance_id=worker.installation.source_instance_id,
            connector_installation_id=worker.installation.connector_installation_id,
            installation_generation=worker.installation.installation_generation,
            resource_id=ENGINEERING,
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=NOW - timedelta(days=1),
            range_end=NOW,
        )
        state.register_resource(resource, now=NOW)
        lease = state.acquire_next_lease(
            worker.installation,
            owner_id="rest-backfill",
            resource_id=ENGINEERING,
            now=NOW,
            ttl=timedelta(minutes=1),
        )
        assert lease.lane is AcquisitionLaneV1.BACKFILL
        with pytest.raises(AcquisitionStateConflict, match="concurrency limit"):
            state.acquire_next_lease(
                worker.installation,
                owner_id="third-owner",
                now=NOW,
                ttl=timedelta(minutes=1),
            )
