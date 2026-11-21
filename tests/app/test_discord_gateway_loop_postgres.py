"""Heartbeat ownership alongside a blocked actual native REST backfill worker."""

import json
import queue
import threading
import time
from datetime import timedelta

import pytest

from fyralis.app.discord_gateway_runtime import DiscordGatewayManagedLoopV1
from fyralis.app.discord_gateway_transport import (
    DiscordGatewayTransportClosed,
    DiscordGatewayTransportUnavailable,
)
from fyralis.app.source_activation_discord import (
    DISCORD_MANAGED_PRODUCER_VERSIONS,
    DiscordGovernedRestWorkerV1,
    PersistedDiscordRestRawNormalizerV1,
)
from fyralis.connectors.discord import DiscordNativeExchangeV1
from fyralis.connectors.http import SourceAuthenticationError, SourceHttpUnavailable
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    InMemoryRawObjectStore,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from tests.app.test_discord_gateway_core import FakeSocket, ready
from tests.app.test_discord_gateway_runtime_postgres import attach, native, wire
from tests.app.test_source_onboarding_discord_runtime import ENGINEERING, GUILD, _message
from tests.connectors.test_chat_native_transport import NOW


class Duplex(FakeSocket):
    def __init__(self, *, resumed=False, disconnect=False, resume_sequence=2):
        super().__init__()
        self.frames = queue.Queue()
        self.frames.put(wire({"op": 10, "d": {"heartbeat_interval": 1000}}))
        self.heartbeat = threading.Event()
        self.authenticated = threading.Event()
        self.ack_count = 0
        self.resumed = resumed
        self.disconnect = disconnect
        self.resume_sequence = resume_sequence

    def send(self, raw):
        super().send(raw)
        operation = json.loads(raw)["op"]
        if operation in {2, 6}:
            self.frames.put(
                wire({"op": 0, "t": "RESUMED", "s": self.resume_sequence, "d": {}})
                if self.resumed
                else wire(ready())
            )
        elif operation == 1:
            self.frames.put(wire({"op": 11, "d": None}))
            self.heartbeat.set()

    def recv(self, timeout_seconds):
        try:
            value = self.frames.get(timeout=timeout_seconds)
        except queue.Empty:
            return None
        if isinstance(value, Exception):
            raise value
        payload = json.loads(value)
        if payload.get("t") in {"READY", "RESUMED"}:
            self.authenticated.set()
            if self.disconnect:
                self.frames.put(DiscordGatewayTransportClosed(1006))
        elif payload["op"] == 11:
            self.ack_count += 1
        return value


def wait_until(predicate, timeout=3):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert predicate()


@pytest.mark.postgres
def test_gateway_heartbeat_advances_while_selected_rest_backfill_is_slow():
    entered, release = threading.Event(), threading.Event()
    clock_start = time.monotonic()

    def now():
        return NOW + timedelta(seconds=time.monotonic() - clock_start)

    with native(maximum_concurrent_leases=2, clock=now, heartbeat_jitter=lambda: 1.0) as (
        state,
        factory,
        current,
        _,
        objects,
        broker,
    ):
        gateway = factory()
        socket = Duplex()
        loop = DiscordGatewayManagedLoopV1(
            runtime=gateway, dial=lambda _: socket, now=now, receive_timeout_seconds=0.01
        )
        resource = AcquisitionResourceV1(
            tenant_id=gateway.installation.tenant_id,
            source_instance_id=gateway.installation.source_instance_id,
            connector_installation_id=gateway.installation.connector_installation_id,
            installation_generation=gateway.installation.installation_generation,
            resource_id=ENGINEERING,
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=NOW - timedelta(days=1),
            range_end=NOW,
        )
        state.register_resource(resource, now=now())

        class SlowClient:
            def execute(self, request):
                assert request.arguments["channel_id"] == ENGINEERING
                entered.set()
                assert release.wait(5)
                return DiscordNativeExchangeV1(200, b"[]")

        rest = DiscordGovernedRestWorkerV1(
            state=state,
            selection=current[0],
            load_current=lambda: current[0],
            credential_reference="secret://fixture/discord",
            new_client=lambda *_: SlowClient(),
            objects=objects,
            reader=objects,
            broker=broker,
            owner_id="backfill",
            maximum_concurrent_leases=2,
            backfill_only=True,
        )
        results, failures = [], []

        def backfill():
            try:
                results.append(rest.process_one(now=now()))
            except Exception as error:
                failures.append(error)

        poll = threading.Thread(target=backfill)
        poll.start()
        try:
            assert entered.wait(3)
            loop.start()
            wait_until(lambda: socket.ack_count >= 2 or loop.failure is not None)
            assert loop.failure is None, repr(loop.failure)
            assert entered.is_set() and not release.is_set()
            assert loop.running and loop.failure is None
            assert gateway.core.phase == "active"
            release.set()
            poll.join(3)
            assert not poll.is_alive() and not failures and len(results) == 1
            assert results[0].attempt.lane is AcquisitionLaneV1.BACKFILL
            assert state.cursor(gateway.installation, resource).cycle_complete
            rest_message = next(
                message
                for message in map(deserialize_raw_capture_message, broker.messages)
                if message.ingress_kind == "discord_rest"
            )
            decode = PersistedDiscordRestRawNormalizerV1(
                state=state,
                load_current=lambda: current[0],
                producer_versions=DISCORD_MANAGED_PRODUCER_VERSIONS,
                credential_reference="secret://fixture/discord",
                maximum_concurrent_leases=2,
            )
            outputs = decode(
                rest_message,
                objects.read(rest_message.object_key),
                RawDeliveryV1(
                    stream_name=rest_message.stream_name,
                    partition=0,
                    offset=1,
                    message=broker.messages[-1],
                ),
            )
            assert len(outputs) == 1 and outputs[0].kind.value == "control"
            # Native pause/selection revocation stops heartbeat and source effects.
            current[0] = None
            wait_until(lambda: not loop.running)
            assert isinstance(loop.failure, SourceAuthenticationError)
            count = (len(socket.sent), objects.write_count, len(broker.messages))
            loop.stop(timeout_seconds=2)
            assert not loop.running
            assert (len(socket.sent), objects.write_count, len(broker.messages)) == count
            assert socket.closed[-1] == 1000
            # No accidental REST LIVE lane exists in the managed composition.
            resources = state.registered_resources(gateway.installation)
            assert {(value.resource_id, value.lane) for value in resources} == {
                (ENGINEERING, AcquisitionLaneV1.BACKFILL),
                (gateway.resource.resource_id, AcquisitionLaneV1.LIVE),
            }
        finally:
            release.set()
            poll.join(5)
            loop.stop(timeout_seconds=2)


@pytest.mark.postgres
def test_gateway_managed_loop_transient_close_resumes_then_stops_cleanly():
    started = time.monotonic()

    def now():
        return NOW + timedelta(seconds=time.monotonic() - started)

    with native(clock=now, maximum_concurrent_leases=2, heartbeat_jitter=lambda: 1.0) as (
        state,
        factory,
        _,
        _,
        objects,
        broker,
    ):
        first, resumed = Duplex(disconnect=True), Duplex(resumed=True)
        transports = [first, resumed]
        dialed = []

        def dial(url):
            dialed.append(url)
            return transports.pop(0)

        worker = factory()
        loop = DiscordGatewayManagedLoopV1(
            runtime=worker, dial=dial, now=now, receive_timeout_seconds=0.01
        )
        loop.start()
        try:
            wait_until(lambda: resumed.ack_count >= 1 or loop.failure is not None, timeout=4)
            assert loop.failure is None, repr(loop.failure)
            assert len(dialed) == 2
            assert first.sent[0]["op"] == 2 and resumed.sent[0]["op"] == 6
            assert resumed.sent[0]["d"]["session_id"] == "session"
            assert resumed.sent[0]["d"]["seq"] == 1
            assert loop.running and loop.failure is None
            assert state.cursor(worker.installation, worker.resource).cursor_version == 2
            assert len(broker.messages) == 2
        finally:
            loop.stop(timeout_seconds=2)
        assert not loop.running and loop.failure is None
        assert worker.lease is None
        assert resumed.closed[-1] == 4000
        cold = factory("planned-restart")
        cold.start(now=now())
        cold_socket = attach(cold, at=(now() - NOW).total_seconds())
        assert cold_socket.sent[-1]["op"] == 6
        assert cold_socket.sent[-1]["d"]["seq"] == 2
        cold.close(now=now())
        count = (objects.write_count, len(broker.messages))
        with pytest.raises(ValueError, match="twice"):
            loop.start()
        assert (objects.write_count, len(broker.messages)) == count


@pytest.mark.postgres
@pytest.mark.parametrize("lost_confirm", [False, True])
def test_gateway_custody_deadline_closes_before_stall_then_original_replay_resumes(lost_confirm):
    original_timers = {
        id(thread) for thread in threading.enumerate() if isinstance(thread, threading.Timer)
    }
    entered, release, closed = threading.Event(), threading.Event(), threading.Event()
    started = time.monotonic()

    def now():
        return NOW + timedelta(seconds=time.monotonic() - started)

    class SlowCustody(InMemoryRawObjectStore):
        slow = True
        original = None

        def put_if_absent(self, key, raw, digest):
            receipt = super().put_if_absent(key, raw, digest)
            if (
                self.slow
                and b'"discord-managed-gateway-seal-v1"' in raw
                and json.loads(raw)["event_type"] == "MESSAGE_CREATE"
            ):
                self.slow = False
                self.original = raw
                entered.set()
                assert release.wait(6)
                if lost_confirm:
                    raise SourceHttpUnavailable(
                        "synthetic custody timeout", retry_after_seconds=0.01
                    )
            return receipt

    class DeadlineSocket(Duplex):
        def send(self, raw):
            super().send(raw)
            if json.loads(raw)["op"] == 2:
                self.frames.put(
                    wire(
                        {
                            "op": 0,
                            "t": "MESSAGE_CREATE",
                            "s": 2,
                            "d": {**_message(), "guild_id": GUILD},
                        }
                    )
                )

        def close(self, code):
            super().close(code)
            if code == 4000:
                closed.set()

    objects = SlowCustody()
    with native(
        objects=objects, clock=now, maximum_concurrent_leases=2, heartbeat_jitter=lambda: 1.0
    ) as (
        state,
        factory,
        _,
        _,
        objects,
        broker,
    ):
        first, resumed = DeadlineSocket(), Duplex(resumed=True, resume_sequence=3)
        transports = [first, resumed]
        loop = DiscordGatewayManagedLoopV1(
            runtime=factory(),
            dial=lambda _: transports.pop(0),
            now=now,
            receive_timeout_seconds=0.01,
        )
        loop.start()
        try:
            assert entered.wait(3)
            assert closed.wait(1), "Custody stall must close the socket at its heartbeat deadline"
            assert not release.is_set() and loop.running
            # Keep actual custody blocked beyond the one-second HELLO interval.
            time.sleep(1.1)
            release.set()
            wait_until(lambda: resumed.ack_count >= 1 or loop.failure is not None, timeout=5)
            assert loop.failure is None, repr(loop.failure)
            assert resumed.ack_count >= 1
            assert resumed.sent[0]["op"] == 6
            assert resumed.sent[0]["d"]["session_id"] == "session"
            assert resumed.sent[0]["d"]["seq"] == 2
            original = json.loads(objects.original)
            first_message = deserialize_raw_capture_message(broker.messages[1])
            assert (
                first_message.captured_at.isoformat().replace("+00:00", "Z")
                == original["command"]["captured_at"]
            )
            assert first_message.capture_id == original["command"]["capture_id"]
            assert objects.read(first_message.object_key) == wire(
                {
                    "op": 0,
                    "t": "MESSAGE_CREATE",
                    "s": 2,
                    "d": {**_message(), "guild_id": GUILD},
                }
            )
            assert len(broker.messages) == 3
            assert (
                state.cursor(loop.runtime.installation, loop.runtime.resource).cursor_version == 3
            )
            assert not loop.runtime.has_pending_custody
        finally:
            release.set()
            loop.stop(timeout_seconds=2)
        assert {
            id(thread) for thread in threading.enumerate() if isinstance(thread, threading.Timer)
        } <= original_timers


@pytest.mark.postgres
def test_gateway_transient_window_exhaustion_automatically_backs_off_and_recovers():
    started = time.monotonic()

    def now():
        return NOW + timedelta(seconds=time.monotonic() - started)

    with native(clock=now, maximum_concurrent_leases=2, heartbeat_jitter=lambda: 1.0) as (
        _,
        factory,
        _,
        _,
        _,
        broker,
    ):
        socket = Duplex()
        attempts = []

        def dial(url):
            attempts.append(now())
            if len(attempts) <= 3:
                raise DiscordGatewayTransportUnavailable("synthetic transient network loss")
            return socket

        loop = DiscordGatewayManagedLoopV1(
            runtime=factory(), dial=dial, now=now, receive_timeout_seconds=0.02
        )
        loop.start()
        try:
            wait_until(lambda: socket.ack_count >= 1 or loop.failure is not None, timeout=35)
            assert loop.failure is None, repr(loop.failure)
            assert socket.ack_count >= 1 and len(attempts) == 4
            windows = [int(value.timestamp()) // 30 for value in attempts]
            assert windows[0] == windows[1] == windows[2] < windows[3]
            assert loop.running and len(broker.messages) == 1
            assert socket.sent[0]["op"] == 2
            assert loop.runtime.core.remaining_session_starts == 1
        finally:
            loop.stop(timeout_seconds=2)
