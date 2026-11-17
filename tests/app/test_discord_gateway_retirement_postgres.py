"""Original Gateway/GET/control retirement under a reviewed policy-two successor."""

import json
from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.app.discord_normalized_retirement import build_retired_discord_delivery_v1
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.app.source_activation_discord import discord_acquisition_installation_v1
from fyralis.connectors.runtime import RawDeliveryV1, deserialize_raw_capture_message
from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable
from fyralis.ingestion import deserialize_normalized_envelope, serialize_normalized_envelope_v1
from tests.app.test_discord_gateway_core import ready
from tests.app.test_discord_gateway_hydration_postgres import hydration, source_worker
from tests.app.test_discord_gateway_ingestion_postgres import canonical_boundary, decode, native
from tests.app.test_discord_gateway_runtime_postgres import attach, dispatch
from tests.app.test_source_onboarding_discord_runtime import (
    ENGINEERING,
    GUILD,
    _discovery_responses,
    _identity_responses,
    _message,
    _post,
)
from tests.connectors.test_chat_native_transport import NOW


class Retained:
    def __init__(self, deliveries):
        self.deliveries = deliveries
        self.position = 0
        self.commits = []
        self.fail_ack = False

    def poll(self):
        return self.deliveries[self.position] if self.position < len(self.deliveries) else None

    def commit_durable(self, receipt):
        if self.fail_ack:
            self.fail_ack = False
            raise KafkaTransportUnavailable("synthetic lost terminal ACK")
        self.commits.append(receipt)
        self.position += 1


def successor(n, *, activate=True):
    assert _post(n.app, "/reconnect", "csrf").status == 303
    assert n.current() is None
    raw = json.dumps([_message(timestamp=(NOW - timedelta(hours=1)).isoformat())]).encode()
    n.responses.extend(
        _discovery_responses()
        + _identity_responses()
        + _identity_responses()
        + [(200, {"Content-Type": "application/json"}, raw)] * 2
    )
    paths = [
        ("/connect", {"bot_token": "reviewed-successor"}),
        ("/guild", {"guild_id": GUILD}),
        ("/selection", {"channel_id": [ENGINEERING]}),
        ("/canary", {}),
        ("/ready", {}),
    ]
    for path, fields in paths:
        assert _post(n.app, path, "csrf", generation="4", **fields).status == 303
    return activate_successor(n) if activate else None


def activate_successor(n):
    assert _post(n.app, "/activate", "csrf", generation="4").status == 303
    selected = n.current()
    installation = discord_acquisition_installation_v1(
        selected,
        credential_reference=n.installation.credential_reference,
        maximum_concurrent_leases=2,
    )
    n.state.register_installation(installation, now=NOW + timedelta(minutes=1))
    return type(n)(**(vars(n) | {"selected": selected, "installation": installation}))


def original(n, kind, *, start_at=0):
    from fyralis.app.discord_gateway_hydration_runtime import (
        PersistedDiscordHydrationRawNormalizerV1,
    )

    g = source_worker(n)
    g.start(now=NOW + timedelta(seconds=start_at))
    attach(g, at=start_at)
    dispatch(g, ready(), start_at + 0.1)
    body = {**_message(timestamp=(NOW - timedelta(hours=1)).isoformat()), "guild_id": GUILD}
    dispatch(g, {"op": 0, "t": "MESSAGE_CREATE", "s": 2, "d": body}, start_at + 0.2)
    (full,) = decode(n, n.raw_broker.messages[-1], offset=len(n.raw_broker.messages) - 1)
    if kind == "gateway":
        g.close(now=NOW + timedelta(seconds=start_at + 1))
        return full
    dispatch(
        g,
        {
            "op": 0,
            "t": "MESSAGE_UPDATE",
            "s": 3,
            "d": {"id": body["id"], "guild_id": GUILD, "channel_id": ENGINEERING},
        },
        start_at + 0.3,
    )
    (partial,) = decode(n, n.raw_broker.messages[-1], offset=len(n.raw_broker.messages) - 1)
    if kind == "control":
        g.close(now=NOW + timedelta(seconds=start_at + 1))
        return partial
    n.responses.append((200, {"Content-Type": "application/json"}, json.dumps(body).encode()))
    assert hydration(n).process_one(now=NOW + timedelta(seconds=start_at + 0.4)) is not None
    wire = n.raw_broker.messages[-1]
    message = deserialize_raw_capture_message(wire)
    (output,) = PersistedDiscordHydrationRawNormalizerV1(
        read_connect=n.source,
        load_current=n.current,
        reader=n.objects,
        credential_reference=n.installation.credential_reference,
    )(
        message,
        n.objects.read(message.object_key),
        RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=len(n.raw_broker.messages) - 1,
            message=wire,
        ),
    )
    g.close(now=NOW + timedelta(seconds=start_at + 1))
    return output


def delivery(output, offset=0):
    return RawDeliveryV1(
        stream_name=output.stream_name, partition=0, offset=offset, message=output.payload
    )


@pytest.mark.postgres
@pytest.mark.parametrize("kind", ["gateway", "hydration"])
@pytest.mark.parametrize("mode", ["pending", "lost_ack"])
def test_old_unseen_gateway_or_get_full_wire_retires_and_same_consumer_reaches_current(
    tmp_path, kind, mode
):
    with native(tmp_path) as n:
        b = canonical_boundary(n)
        old = original(n, kind)

        class Reader:
            def __init__(self):
                self.calls = 0
                self.fail = False

            def read(self, key):
                self.calls += 1
                if self.fail:
                    raise RuntimeError("retired objects unavailable after terminal journal")
                return n.objects.read(key)

        reader = Reader()
        retire = build_retired_discord_delivery_v1(
            n.config,
            tenant_id="tenant-atlas",
            connect=n.canonical,
            authority_connect=n.authority,
            reader=reader,
            cluster_id="discord-gateway-retired",
            managed_gateway=True,
            maximum_concurrent_leases=2,
        )
        consumer = Retained([delivery(old)])
        worker = EvidenceCoordinatorWorker(
            consumer=consumer,
            registry=StaticEvidenceCapabilityRegistry(
                (replace(b.registration, retire_delivery=retire),)
            ),
            non_evidence_store=PostgresPipelineDeliveryStore(n.canonical, clock=b.clock.now),
            cluster_id="discord-gateway-retired",
        )
        if mode == "lost_ack":
            consumer.fail_ack = True
            with pytest.raises(KafkaTransportUnavailable):
                worker.process_one()
            assert consumer.position == 0
        successor(n, activate=False)
        with pytest.raises((PermissionError, ValueError, AttributeError, TypeError)):
            worker.process_one()
        assert consumer.position == 0
        current = activate_successor(n)
        exact = consumer.deliveries[0]
        envelope = deserialize_normalized_envelope(exact.message)
        forged = envelope.model_copy(
            update={
                "root": envelope.root.model_copy(
                    update={
                        "payload": envelope.root.payload.model_copy(
                            update={"content": "forged old full body"}
                        )
                    }
                )
            }
        )
        consumer.deliveries[0] = exact.model_copy(
            update={"message": serialize_normalized_envelope_v1(forged)}
        )
        with pytest.raises(PermissionError):
            worker.process_one()
        assert consumer.position == 0
        consumer.deliveries[0] = exact
        calls = len(n.requests)
        consumer.fail_ack = True
        with pytest.raises(KafkaTransportUnavailable):
            worker.process_one()
        assert consumer.position == 0
        before = reader.calls
        reader.fail = True
        assert worker.process_one().outcome == "QUARANTINED"
        assert reader.calls == before
        assert len(n.requests) == calls
        latest = original(current, "gateway", start_at=60)
        consumer.deliveries.append(delivery(latest, 1))
        assert worker.process_one().outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert b.prethink.process_one()["ready"] == 1
        assert consumer.position == 2
        assert len(n.requests) == calls


@pytest.mark.postgres
@pytest.mark.parametrize("mode", ["pending", "known"])
def test_original_old_gateway_control_terminal_recovery_never_writes_successor_heads(
    tmp_path, mode
):
    from fyralis.app.discord_gateway_ingestion import DiscordGatewayLifecycleControlHandlerV2

    with native(tmp_path) as n:
        b = canonical_boundary(n)
        old = original(n, "control")
        consumer = Retained([delivery(old)])
        worker = EvidenceCoordinatorWorker(
            consumer=consumer,
            registry=b.registry,
            non_evidence_store=PostgresPipelineDeliveryStore(n.canonical, clock=b.clock.now),
            cluster_id="discord-gateway-control-retired",
            control_handlers={"discord": b.control},
        )
        if mode == "known":
            consumer.fail_ack = True
            with pytest.raises(KafkaTransportUnavailable):
                worker.process_one()
            assert consumer.position == 0
        successor(n, activate=False)
        with pytest.raises(PermissionError):
            worker.process_one()
        assert consumer.position == 0
        current = activate_successor(n)
        with pytest.raises(PermissionError):
            worker.process_one()  # The unchanged default handler still rejects old controls.
        assert consumer.position == 0
        from fyralis.app.discord_gateway_ingestion import DiscordGatewayControlV2
        from fyralis.app.discord_normalized_retirement import (
            build_retired_discord_gateway_control_v2,
        )

        class Reader:
            def __init__(self):
                self.calls = 0
                self.fail = False

            def read(self, key):
                self.calls += 1
                if self.fail:
                    raise RuntimeError("retired raw reader unavailable after terminal journal")
                return n.objects.read(key)

        reader = Reader()
        retire = build_retired_discord_gateway_control_v2(
            n.config,
            tenant_id="tenant-atlas",
            connect=n.canonical,
            authority_connect=n.authority,
            reader=reader,
            managed_gateway=True,
            maximum_concurrent_leases=2,
        )
        worker.control_handlers = {
            "discord": DiscordGatewayLifecycleControlHandlerV2(
                connect=n.authority,
                load_current=n.current,
                reader=n.objects,
                credential_reference=n.installation.credential_reference,
                retire_control=retire,
            )
        }

        def heads():
            with n.authority() as c:
                return tuple(
                    c.execute("SELECT to_jsonb(head) FROM ingestion." + table + " head").fetchall()
                    for table in (
                        "item_lifecycle_heads",
                        "scope_authorization_heads",
                        "installation_authorization_heads",
                    )
                )

        original_heads = heads()
        exact = consumer.deliveries[0]
        control = DiscordGatewayControlV2.model_validate_json(exact.message, strict=True)
        forged = control.model_copy(
            update={"captured_at": control.captured_at + timedelta(microseconds=1)}
        )
        consumer.deliveries[0] = exact.model_copy(
            update={"message": forged.model_dump_json().encode()}
        )
        with pytest.raises(PermissionError):
            worker.process_one()
        assert consumer.position == 0 and heads() == original_heads
        consumer.deliveries[0] = exact
        calls = len(n.requests)
        consumer.fail_ack = True
        with pytest.raises(KafkaTransportUnavailable):
            worker.process_one()
        assert consumer.position == 0 and heads() == original_heads
        before = reader.calls
        reader.fail = True
        assert worker.process_one().outcome == "CONTROL_COMPLETE"
        assert reader.calls == before and heads() == original_heads
        latest = original(current, "gateway", start_at=60)
        consumer.deliveries.append(delivery(latest, 1))
        assert worker.process_one().outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert b.prethink.process_one()["ready"] == 1
        assert consumer.position == 2 and len(n.requests) == calls
