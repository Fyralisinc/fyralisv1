"""One managed source owner: live health, native fences and reviewed successor."""

import hashlib
import json
import queue
import threading
from datetime import timedelta

import pytest

from fyralis.app.discord_gateway_authority_fence import DiscordGatewayAuthorityChanged
from fyralis.app.discord_gateway_hydration_runtime import DiscordGovernedHydrationWorkerV1
from fyralis.app.discord_sourceauthority import resolve_discord_selection_credential_v1
from fyralis.app.source_activation_discord import (
    DISCORD_MANAGED_PRODUCER_VERSIONS,
    PersistedDiscordRestRawNormalizerV1,
)
from fyralis.app.source_activation_discord_gateway import DiscordManagedGatewayBindingProviderV1
from fyralis.app.source_activation_supervisor import SourceActivationSupervisorV1
from fyralis.connectors.runtime import RawDeliveryV1, deserialize_raw_capture_message
from tests.app.test_discord_gateway_core import FakeSocket, ready
from tests.app.test_discord_gateway_ingestion_postgres import canonical_boundary, native
from tests.app.test_discord_gateway_loop_postgres import wait_until
from tests.app.test_discord_gateway_runtime_postgres import wire
from tests.app.test_source_onboarding_discord_runtime import (
    ENGINEERING,
    GUILD,
    _discovery_responses,
    _identity_responses,
    _message,
    _post,
)
from tests.connectors.test_chat_native_transport import NOW


class Socket(FakeSocket):
    def __init__(self, hold_ready=False):
        super().__init__()
        self.frames = queue.Queue()
        self.frames.put(wire({"op": 10, "d": {"heartbeat_interval": 10000}}))
        self.hold_ready = hold_ready

    def send(self, raw):
        super().send(raw)
        op = json.loads(raw)["op"]
        if op == 2 and not self.hold_ready:
            self.frames.put(wire(ready()))
        if op == 1:
            self.frames.put(wire({"op": 11, "d": None}))

    def recv(self, timeout_seconds):
        try:
            return self.frames.get(timeout=timeout_seconds)
        except queue.Empty:
            return None


def facts(remaining=1):
    return (
        200,
        {"Content-Type": "application/json"},
        json.dumps(
            {
                "url": "wss://gateway.discord.gg/",
                "shards": 1,
                "session_start_limit": {
                    "total": 2,
                    "remaining": remaining,
                    "reset_after": 1000,
                    "max_concurrency": 1,
                },
            }
        ).encode(),
    )


def normalize_rest(n, wire_value):
    message = deserialize_raw_capture_message(wire_value)
    return PersistedDiscordRestRawNormalizerV1(
        state=n.state,
        read_connect=n.authority,
        load_current=n.current,
        producer_versions=DISCORD_MANAGED_PRODUCER_VERSIONS,
        credential_reference=n.installation.credential_reference,
        maximum_concurrent_leases=2,
    )(
        message,
        n.objects.read(message.object_key),
        RawDeliveryV1(stream_name=message.stream_name, partition=0, offset=0, message=wire_value),
    )[0]


@pytest.mark.postgres
def test_backfill_completion_cannot_claim_healthy_before_gateway_session_ready(tmp_path):
    with native(tmp_path) as n:
        b = canonical_boundary(n)
        assert (
            b.ingest(normalize_rest(n, n.raw_broker.messages[0])).outcome
            == "EVIDENCE_STORED_PENDING_GROUNDING"
        )
        assert b.prethink.process_one()["ready"] == 1
        with n.authority() as c:
            (evidence_id,) = c.execute("SELECT evidence_id FROM evidence.items").fetchone()
        clock, retry_clock = [NOW], [0.0]
        first, second = Socket(hold_ready=True), Socket()
        sockets = [first, second]
        dialed = []

        def dial(url):
            if dialed:
                assert first.closed, "Old owner must close before successor network work"
            dialed.append(url)
            return sockets.pop(0)

        provider = DiscordManagedGatewayBindingProviderV1(
            state=n.state,
            connect=n.source,
            load_current=n.current,
            load_lifecycle=lambda value: n.store.load(
                connector_installation_id=value.authority.connector_installation_id,
                installation_generation=value.authority.installation_generation,
            ),
            resolve_token=lambda value: resolve_discord_selection_credential_v1(
                n.config, value, store=n.store, tenant_id="tenant-atlas"
            ),
            new_client=n.client,
            credential_reference=n.installation.credential_reference,
            objects=n.objects,
            reader=n.objects,
            broker=n.raw_broker,
            backfill_start=NOW - timedelta(days=1),
            backfill_end=NOW,
            owner_id="managed-gateway-provider",
            now=lambda: clock[0],
            limits=n.config.http_limits,
            api_base_url=n.base_url,
            confirm_projection=n.confirm,
            dial=dial,
            receive_timeout_seconds=0.01,
            heartbeat_jitter=lambda: 1.0,
        )
        supervisor = SourceActivationSupervisorV1(provider, monotonic=lambda: retry_clock[0])

        def lifecycle(generation):
            return n.store.load(
                connector_installation_id=n.selected.authority.connector_installation_id,
                installation_generation=generation,
            )

        n.responses.append(facts())
        try:
            assert supervisor.process_once() == 1
            wait_until(lambda: bool(first.sent) or provider.loop.failure is not None)
            assert provider.loop.failure is None
            assert lifecycle(3).snapshot.state.value == "active"
            first.frames.put(wire(ready()))
            wait_until(
                lambda: (
                    provider.loop.runtime.core is not None
                    and provider.loop.runtime.core.phase == "active"
                )
            )
            assert supervisor.process_once() == 1
            assert lifecycle(3).snapshot.state.value == "healthy"
            assert b.reader.get("tenant-atlas", evidence_id, b.principal) is not None
            before = len(n.raw_broker.messages)
            loss = {
                "op": 0,
                "s": 2,
                "t": "CHANNEL_UPDATE",
                "d": {
                    "guild_id": GUILD,
                    "id": "200000000000000099",
                    "type": 4,
                    "topic": "do-not-store-unselected-topic",
                    "name": "do-not-store-unselected-name",
                },
            }
            first.frames.put(wire(loss))
            wait_until(lambda: lifecycle(3).snapshot.state.value == "action_required")
            assert isinstance(provider.loop.failure, DiscordGatewayAuthorityChanged)
            proof = provider.last_authority_fence
            assert proof.original_frame_digest == hashlib.sha256(wire(loss)).hexdigest()
            assert proof.resource_id == loss["d"]["id"]
            assert b.reader.get("tenant-atlas", evidence_id, b.principal) is None
            assert len(n.raw_broker.messages) == before
            assert all(
                b"do-not-store-unselected" not in value for value in n.objects._objects.values()
            )
            calls = len(n.requests)
            assert not provider()
            assert not provider.loop
            assert len(n.requests) == calls

            # Explicit reviewed successor, same pinned bot/application/guild. Merely
            # opening SETUP cannot restart an old owner or perform discovery.
            assert _post(n.app, "/reconnect", "csrf", generation="3").status == 303
            assert not provider() and len(n.requests) == calls
            body = (
                200,
                {"Content-Type": "application/json"},
                json.dumps([_message(timestamp=(NOW - timedelta(hours=1)).isoformat())]).encode(),
            )
            n.responses.extend(
                _discovery_responses() + _identity_responses() + _identity_responses() + [body]
            )
            for path, values in (
                ("/connect", {"bot_token": "exact-reviewed-token"}),
                ("/guild", {"guild_id": GUILD}),
                ("/selection", {"channel_id": [ENGINEERING]}),
                ("/canary", {}),
                ("/ready", {}),
                ("/activate", {}),
            ):
                assert _post(n.app, path, "csrf", generation="4", **values).status == 303
            assert n.current().authority.installation_generation == 4
            clock[0] = NOW + timedelta(minutes=3)
            # Actual discovery quota zero is a retryable wait, with no dial/Identify
            # and no false HEALTHY transition while historical backfill can finish.
            n.responses.extend([facts(0), body])
            assert supervisor.process_once() == 1
            wait_until(lambda: provider.last_failure is not None)
            assert len(dialed) == 1 and lifecycle(4).snapshot.state.value == "active"
            supervisor.process_once()
            retry_clock[0] += 2
            n.responses.append(facts())
            assert supervisor.process_once() == 1
            wait_until(
                lambda: (
                    provider.loop.failure is not None
                    or (
                        provider.loop.runtime.core is not None
                        and provider.loop.runtime.core.phase == "active"
                    )
                ),
                timeout=15,
            )
            assert provider.loop.failure is None, repr(provider.loop.failure)
            assert supervisor.process_once() == 1
            assert lifecycle(4).snapshot.state.value == "healthy"
            assert len(dialed) == 2 and all("gateway.discord.gg" in url for url in dialed)
            fresh_wire = next(
                raw
                for raw in reversed(n.raw_broker.messages)
                if (value := deserialize_raw_capture_message(raw)).ingress_kind == "discord_rest"
                and value.installation_generation == 4
            )
            assert (
                b.ingest(normalize_rest(n, fresh_wire)).outcome
                == "EVIDENCE_STORED_PENDING_GROUNDING"
            )
            b.clock._instant = NOW + timedelta(minutes=4)
            b.prethink.process_one()
            assert b.reader.get("tenant-atlas", evidence_id, b.principal) is not None
            with n.authority() as c:
                assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        finally:
            provider.close()
        assert provider.loop is None


@pytest.mark.postgres
@pytest.mark.parametrize("race", ["already_fenced", "human_pause", "new_generation"])
def test_provider_supervisor_does_not_repeat_stale_action_or_override_human_transition(
    tmp_path, monkeypatch, race
):
    with native(tmp_path) as n:
        socket, armed = Socket(), [False]

        def load_lifecycle(selection):
            value = n.store.load(
                connector_installation_id=selection.authority.connector_installation_id,
                installation_generation=selection.authority.installation_generation,
            )
            if (
                not armed[0]
                or threading.current_thread().name != "fyralis-discord-gateway"
                or race == "already_fenced"
            ):
                return value

            class RacingLifecycle:
                snapshot = value.snapshot

                def require_action(self, **kwargs):
                    armed[0] = False
                    if race == "human_pause":
                        n.store.load(
                            connector_installation_id=selection.authority.connector_installation_id,
                            installation_generation=selection.authority.installation_generation,
                        ).pause(installation_generation=selection.authority.installation_generation)
                    else:
                        assert _post(n.app, "/reconnect", "csrf", generation="3").status == 303
                    return value.require_action(**kwargs)

            return RacingLifecycle()

        provider = DiscordManagedGatewayBindingProviderV1(
            state=n.state,
            connect=n.source,
            load_current=n.current,
            load_lifecycle=load_lifecycle,
            resolve_token=lambda selection: resolve_discord_selection_credential_v1(
                n.config, selection, store=n.store, tenant_id="tenant-atlas"
            ),
            confirm_projection=n.confirm,
            new_client=n.client,
            credential_reference=n.installation.credential_reference,
            objects=n.objects,
            reader=n.objects,
            broker=n.raw_broker,
            backfill_start=NOW - timedelta(days=1),
            backfill_end=NOW,
            owner_id="racing-native-owner",
            limits=n.config.http_limits,
            api_base_url=n.base_url,
            now=lambda: NOW,
            dial=lambda _: socket,
            receive_timeout_seconds=0.01,
            heartbeat_jitter=lambda: 1.0,
        )

        def during_runner(self, *, now):
            wait_until(
                lambda: (
                    provider.loop.runtime.core is not None
                    and provider.loop.runtime.core.phase == "active"
                ),
                timeout=10,
            )
            armed[0] = True
            socket.frames.put(
                wire(
                    {
                        "op": 0,
                        "s": 2,
                        "t": "CHANNEL_DELETE",
                        "d": {"guild_id": GUILD, "id": ENGINEERING},
                    }
                )
            )
            wait_until(lambda: n.current() is None, timeout=10)
            return None

        monkeypatch.setattr(DiscordGovernedHydrationWorkerV1, "process_one", during_runner)
        n.responses.append(facts())
        try:
            # The shared supervisor owns an earlier ACTIVE lifecycle while the
            # source-owned background callback changes a fresh native lifecycle.
            assert SourceActivationSupervisorV1(provider).process_once() == 1
            old = n.store.load(
                connector_installation_id=n.selected.authority.connector_installation_id,
                installation_generation=3,
            )
            assert (
                old.snapshot.state.value
                == {
                    "already_fenced": "action_required",
                    "human_pause": "paused",
                    "new_generation": "disconnected",
                }[race]
            )
            if race == "new_generation":
                assert (
                    n.store.load(
                        connector_installation_id=n.selected.authority.connector_installation_id,
                        installation_generation=4,
                    ).snapshot.state.value
                    == "setup"
                )
            assert not provider()
        finally:
            provider.close()
