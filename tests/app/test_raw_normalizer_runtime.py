from __future__ import annotations

import hashlib
import os
from types import SimpleNamespace
from uuid import uuid4

import pytest

from fyralis.app.raw_normalizer import (
    RawNormalizerRegistrationV1,
    RawNormalizerWorker,
    StaticRawNormalizerRegistry,
)
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawObjectStore,
    InMemoryRawOffsetStore,
    NormalizationDlqReasonV1,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureCommandV1,
    RawDeliveryV1,
    capture_raw_page_v1,
    deserialize_normalization_dlq_v1,
    ingestion_topic_v1,
)
from fyralis.foundation import SourceInstanceId, TenantId


def _delivery(*, ingress_kind: str = "jira_poll") -> tuple[InMemoryRawObjectStore, RawDeliveryV1]:
    from fyralis.connectors.runtime import InMemoryRawBroker

    command = RawCaptureCommandV1(
        tenant_id=TenantId("tenant-a"),
        source_instance_id=SourceInstanceId("jira:a"),
        connector_installation_id="installation-a",
        installation_generation=1,
        capture_id="0123456789abcdef0123456789abcdef",
        ingress_kind=ingress_kind,
        stream_name=ingestion_topic_v1("raw", "jira"),
    )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    content = b'{"issues":[],"isLast":true}'
    receipt = capture_raw_page_v1(
        command,
        SimpleNamespace(
            installation_generation=1,
            raw_response=content,
            raw_digest=hashlib.sha256(content).hexdigest(),
        ),
        objects=objects,
        broker=broker,
    )
    return objects, RawDeliveryV1(
        stream_name=receipt.broker_receipt.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=broker.messages[0],
    )


def _registration() -> RawNormalizerRegistrationV1:
    return RawNormalizerRegistrationV1(
        source="jira",
        ingress_kinds=frozenset({"jira_poll"}),
        normalizer=lambda _message, _page, _delivery: (
            NormalizationOutputV1(
                stream_name="ignored.by.registry",
                kind=NormalizationOutputKindV1.CONTROL,
                message_key="a" * 64,
                payload=b'{"schema_version":"test-control-v1"}',
            ),
        ),
    )


def test_static_registry_is_closed_and_routes_outputs_to_manifest_topics() -> None:
    objects, delivery = _delivery()
    registry = StaticRawNormalizerRegistry((_registration(),))
    selected = registry.resolve(delivery)
    message = registry.decode_for_dispatch(delivery)
    outputs = selected.normalizer(message, objects.read(message.object_key), delivery)

    assert registry.sources == ("jira",)
    assert outputs[0].stream_name == ingestion_topic_v1("control", "jira")

    with pytest.raises(ValueError, match="duplicate source"):
        StaticRawNormalizerRegistry((_registration(), _registration()))


def test_worker_publishes_then_commits_one_contiguous_delivery() -> None:
    objects, delivery = _delivery()
    broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()

    class Consumer:
        def __init__(self) -> None:
            self.items = [delivery]

        def poll(self) -> RawDeliveryV1 | None:
            return self.items.pop() if self.items else None

        def commit(self, receipt) -> None:
            offsets.commit(receipt)

    worker = RawNormalizerWorker(
        consumer=Consumer(),
        objects=objects,
        broker=broker,
        registry=StaticRawNormalizerRegistry((_registration(),)),
    )
    receipt = worker.process_one()

    assert receipt is not None and receipt.outcome == "control"
    assert offsets.committed(delivery.stream_name, delivery.partition) == delivery.offset
    assert broker.messages[0].stream_name == ingestion_topic_v1("control", "jira")
    assert worker.process_one() is None


def test_unsupported_resource_is_recoverably_parked_without_running_a_normalizer() -> None:
    objects, delivery = _delivery(ingress_kind="jira_unknown")
    broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()

    class Consumer:
        def poll(self) -> RawDeliveryV1:
            return delivery

        def commit(self, receipt) -> None:
            offsets.commit(receipt)

    receipt = RawNormalizerWorker(
        consumer=Consumer(),
        objects=objects,
        broker=broker,
        registry=StaticRawNormalizerRegistry((_registration(),)),
    ).process_one()

    assert receipt is not None and receipt.outcome == "dlq"
    record = deserialize_normalization_dlq_v1(broker.messages[0].payload)
    assert record.reason is NormalizationDlqReasonV1.UNSUPPORTED_RESOURCE
    assert record.attempt_generation == 1
    assert record.redrive_state == "parked"
    assert record.object_key is not None
    assert record.raw_message_digest == hashlib.sha256(delivery.message).hexdigest()


def test_raw_normalizer_runtime_has_no_canonical_or_database_dependency() -> None:
    from pathlib import Path

    repository = Path(__file__).resolve().parents[2]
    roots = (
        repository / "src/fyralis/connectors/runtime/normalization.py",
        repository / "src/fyralis/app/raw_normalizer.py",
    )
    forbidden = (
        "fyralis.evidence",
        "fyralis.objects",
        "fyralis.workflows",
        "psycopg",
    )
    for path in roots:
        source = path.read_text()
        assert all(item not in source for item in forbidden)


@pytest.mark.skipif(
    os.environ.get("FYRALIS_C5_INTEGRATION") != "1",
    reason="set FYRALIS_C5_INTEGRATION=1 with disposable MinIO and Kafka",
)
def test_disposable_s3_kafka_worker_confirms_output_before_contiguous_commit() -> None:
    from fyralis.connectors.runtime import (
        KafkaConfirmedPublisher,
        KafkaManualConsumer,
        KafkaNormalizationBroker,
        KafkaRuntimeConfig,
        S3RawObjectStore,
        S3RawObjectStoreConfig,
        provision_ingestion_topics_v1,
    )

    identity = uuid4().hex
    kafka = KafkaRuntimeConfig(
        bootstrap_servers=os.environ["FYRALIS_KAFKA_BOOTSTRAP_SERVERS"],
        client_id=f"fyralis-c5-{identity}",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        publish_timeout_seconds=10,
        flush_timeout_seconds=10,
        poll_timeout_seconds=0.25,
        admin_timeout_seconds=10,
    )
    provision_ingestion_topics_v1(kafka)
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket="fyralis-v1-raw",
            endpoint_url=os.environ["FYRALIS_C5_S3_ENDPOINT"],
            allow_insecure_http=True,
            region="us-east-1",
            retention_class="raw-30d",
            max_object_bytes=1024,
        )
    )
    publisher = KafkaConfirmedPublisher(kafka)
    raw_topic = ingestion_topic_v1("raw", "jira")
    content = b'{"issues":[],"isLast":true}'
    command = RawCaptureCommandV1(
        tenant_id=TenantId("tenant-c5"),
        source_instance_id=SourceInstanceId("jira:c5"),
        connector_installation_id="installation-c5",
        installation_generation=1,
        capture_id=identity,
        ingress_kind="jira_poll",
        stream_name=raw_topic,
    )
    consumer = KafkaManualConsumer(
        kafka,
        topics=(raw_topic,),
        group_id=f"fyralis-c5-normalizer-{identity}",
    )
    try:
        custody = capture_raw_page_v1(
            command,
            SimpleNamespace(
                installation_generation=1,
                raw_response=content,
                raw_digest=hashlib.sha256(content).hexdigest(),
            ),
            objects=objects,
            broker=publisher,
        )
        worker = RawNormalizerWorker(
            consumer=consumer,
            objects=objects,
            broker=KafkaNormalizationBroker(publisher),
            registry=StaticRawNormalizerRegistry((_registration(),)),
        )
        receipt = None
        for _ in range(40):
            candidate = worker.process_one()
            if candidate is not None and candidate.raw_message_digest == custody.raw_message_digest:
                receipt = candidate
                break
        assert receipt is not None and receipt.outcome == "control"
        assert receipt.publish_receipts[0].stream_name == ingestion_topic_v1("control", "jira")
        assert consumer.metrics().commits >= 1
        assert consumer.metrics().pending_deliveries == 0
    finally:
        consumer.close()
        publisher.close()
        objects.close()
