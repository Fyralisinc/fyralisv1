"""Exact uncommitted retry over real worker/consumer/runtime with a synthetic Kafka client."""

from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace

import pytest

from fyralis.app.raw_normalizer import (
    RawNormalizerRegistrationV1,
    RawNormalizerWorker,
    StaticRawNormalizerRegistry,
)
from fyralis.app.worker import PollingRoleRuntime
from fyralis.connectors.http import SourceHttpUnavailable
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    KafkaManualConsumer,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureCommandV3,
    capture_raw_page_v3,
)
from tests.connectors.test_kafka_runtime import FakeConsumedMessage, FakeConsumer, _config

TOPIC = "fyralis.v1.raw.discord"


class SeekingClient(FakeConsumer):
    def __init__(self, wires):
        super().__init__()
        self.wires = wires
        self.position = 7
        self.poll_offsets = []
        self.seek_offsets = []
        self.seek_failure = None
        self.during_seek = None
        self.partition_for_offset = {}

    def poll(self, timeout):
        assert timeout == 1
        if self.position not in self.wires:
            return None
        n = self.position
        self.poll_offsets.append(n)
        self.position += 1
        message = FakeConsumedMessage(offset=n, value=self.wires[n], topic=TOPIC)
        message._partition = self.partition_for_offset.get(n, 0)
        return message

    def seek(self, partition):
        assert partition.topic == TOPIC and partition.partition == 0
        self.seek_offsets.append(partition.offset)
        if self.seek_failure is not None:
            raise self.seek_failure
        if self.during_seek is not None:
            self.during_seek()
        self.position = partition.offset


def boundary(*, max_pending=1):
    objects, raw = InMemoryRawObjectStore(), InMemoryRawBroker()
    for index in (1, 2):
        body = f'{{"synthetic_dispatch":{index}}}'.encode()
        command = RawCaptureCommandV3(
            tenant_id="tenant-raw-hold",
            source_instance_id="discord:raw-hold",
            connector_installation_id="discord-raw-hold",
            installation_generation=1,
            capture_id=f"{index:032x}",
            captured_at=datetime(2026, 11, 18, tzinfo=UTC),
            ingress_kind="discord_gateway",
            resource_kind="discord_gateway_dispatch",
            resource_id="discord-gateway-guild:123",
            stream_name=TOPIC,
        )
        capture_raw_page_v3(
            command,
            SimpleNamespace(
                installation_generation=1, raw_response=body, raw_digest=sha256(body).hexdigest()
            ),
            objects=objects,
            broker=raw,
        )
    client = SeekingClient({7: raw.messages[0], 8: raw.messages[1]})
    consumer = KafkaManualConsumer(
        _config(max_pending_deliveries=max_pending),
        topics=(TOPIC,),
        group_id="raw-hold-proposal",
        consumer=client,
    )
    client.on_assign(client, [SimpleNamespace(topic=TOPIC, partition=0)])
    return objects, client, consumer


def test_pending_custody_retries_via_real_manual_consumer_seek_before_N_plus_1():
    objects, client, consumer = boundary()
    calls, waits = [], []
    corrected = False

    def normalize(message, raw_page, delivery):
        calls.append((delivery.offset, sha256(delivery.message).hexdigest()))
        if not corrected:
            raise SourceHttpUnavailable("original custody is pending its completion")
        payload = f'{{"schema_version":"raw-retry-control-v1","offset":{delivery.offset}}}'.encode()
        return (
            NormalizationOutputV1(
                stream_name="ignored",
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=sha256(payload).hexdigest(),
                payload=payload,
            ),
        )

    broker = InMemoryNormalizationBroker()
    worker = RawNormalizerWorker(
        consumer,
        objects,
        broker,
        StaticRawNormalizerRegistry(
            (RawNormalizerRegistrationV1("discord", frozenset({"discord_gateway"}), normalize),)
        ),
    )

    def idle():
        nonlocal corrected
        waits.append(True)
        assert client.poll_offsets == [7] and client.seek_offsets == [7]
        assert client.commits == [] and not broker.messages
        assert consumer.metrics().pending_deliveries == 0
        corrected = True

    runtime = PollingRoleRuntime(
        worker.process_one,
        shutdown_requested=lambda: len(client.commits) == 2,
        idle_wait=idle,
        readiness=lambda: True,
        close=consumer.close,
    )
    runtime.run()
    assert len(waits) == 1
    assert client.poll_offsets == [7, 7, 8]
    assert client.seek_offsets == [7]
    assert [o for _, _, o in client.commits] == [8, 9]
    assert [n for n, _ in calls] == [7, 7, 8] and calls[0] == calls[1]
    assert len(broker.messages) == 2 and client.closed


def output(*_):
    payload = b'{"schema_version":"raw-retry-control-v1"}'
    return (
        NormalizationOutputV1(
            stream_name="ignored",
            kind=NormalizationOutputKindV1.CONTROL,
            message_key=sha256(payload).hexdigest(),
            payload=payload,
        ),
    )


def worker_for(objects, consumer, broker, normalize):
    return RawNormalizerWorker(
        consumer,
        objects,
        broker,
        StaticRawNormalizerRegistry(
            (RawNormalizerRegistrationV1("discord", frozenset({"discord_gateway"}), normalize),)
        ),
    )


def test_idle_shutdown_after_rewind_does_not_poll_or_commit_again():
    objects, client, consumer = boundary()
    broker = InMemoryNormalizationBroker()
    stopped = False

    def pending(*_):
        raise SourceHttpUnavailable("original custody is pending")

    def idle():
        nonlocal stopped
        stopped = True

    runtime = PollingRoleRuntime(
        worker_for(objects, consumer, broker, pending).process_one,
        shutdown_requested=lambda: stopped,
        idle_wait=idle,
        readiness=lambda: True,
        close=consumer.close,
    )
    runtime.run()
    assert client.poll_offsets == [7] and client.seek_offsets == [7]
    assert client.commits == [] and not broker.messages and client.closed


def test_corrected_pending_authority_rejection_uses_original_dlq_before_ack():
    from fyralis.connectors.runtime import (
        NormalizationDlqReasonV1,
        NormalizationRejected,
        deserialize_normalization_dlq_v1,
    )

    objects, client, consumer = boundary()
    broker = InMemoryNormalizationBroker()
    calls = 0

    def normalize(*_):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise SourceHttpUnavailable("original custody is pending")
        raise NormalizationRejected(NormalizationDlqReasonV1.NORMALIZATION_REJECTED)

    worker = worker_for(objects, consumer, broker, normalize)
    assert worker.process_one() is None and not broker.messages and not client.commits
    receipt = worker.process_one()
    assert receipt.outcome == "dlq" and len(client.commits) == 1
    dlq = deserialize_normalization_dlq_v1(broker.messages[0].payload)
    assert dlq.reason is NormalizationDlqReasonV1.NORMALIZATION_REJECTED
    assert dlq.raw_message_digest == sha256(client.wires[7]).hexdigest()
    assert client.poll_offsets == [7, 7] and client.seek_offsets == [7]


@pytest.mark.parametrize("stage", ["objects", "broker", "commit", "normalizer_unknown"])
def test_unrelated_port_failures_propagate_without_rewind(stage):
    from fyralis.connectors.runtime import KafkaAdapterError, NormalizationDeliveryError

    objects, client, consumer = boundary()
    broker = InMemoryNormalizationBroker()
    error = SourceHttpUnavailable("synthetic unrelated transport unavailable")
    normalize = output
    expected = SourceHttpUnavailable
    if stage == "objects":

        class BrokenObjects:
            def read(self, key):
                raise error

        objects = BrokenObjects()
    elif stage == "broker":

        class BrokenBroker:
            def publish_confirmed(self, value):
                raise error

        broker = BrokenBroker()
        expected = NormalizationDeliveryError
    elif stage == "commit":
        client.commit_failure = error
        expected = KafkaAdapterError
    else:

        def unknown(*_):
            raise RuntimeError("synthetic unknown normalizer failure")

        normalize = unknown
        expected = RuntimeError
    with pytest.raises(expected):
        worker_for(objects, consumer, broker, normalize).process_one()
    assert not client.seek_offsets and not client.commits
    assert consumer.metrics().pending_deliveries == 1
