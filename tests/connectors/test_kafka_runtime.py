from __future__ import annotations

import hashlib
import os
from typing import Any

import pytest
from pydantic import ValidationError

from fyralis.connectors.runtime import (
    DurableDeliveryReceiptV1,
    KafkaAdapterError,
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaNormalizationBroker,
    KafkaRuntimeConfig,
    KafkaShutdownError,
    KafkaTopicDrift,
    NormalizationDeliveryReceiptV1,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    NormalizationPublishReceiptV1,
    RawDeliveryV1,
    all_ingestion_topics_v1,
    ingestion_topic_v1,
    provision_ingestion_topics_v1,
)

RAW_TOPIC = "fyralis.v1.raw.jira"
NORMALIZED_TOPIC = "fyralis.v1.normalized.jira"
KEY = "a" * 64
MESSAGE = b'{"safe":"message"}'


class FakeProducedMessage:
    def __init__(self, topic: str, key: bytes, partition: int = 2, offset: int = 7) -> None:
        self._topic = topic
        self._key = key
        self._partition = partition
        self._offset = offset

    def topic(self) -> str:
        return self._topic

    def key(self) -> bytes:
        return self._key

    def partition(self) -> int:
        return self._partition

    def offset(self) -> int:
        return self._offset


class FakeProducer:
    def __init__(self) -> None:
        self.pending: list[tuple[Any, FakeProducedMessage]] = []
        self.failure: object | None = None
        self.never_deliver = False
        self.flush_remaining = 0
        self.queue_full_attempts = 0
        self.requests: list[dict[str, Any]] = []

    def produce(self, **values: Any) -> None:
        if self.queue_full_attempts:
            self.queue_full_attempts -= 1
            raise BufferError
        self.requests.append(values)
        self.pending.append(
            (
                values["on_delivery"],
                FakeProducedMessage(
                    values["topic"],
                    values["key"],
                    partition=values.get("partition", 2),
                ),
            )
        )

    def poll(self, _timeout: float) -> int:
        if self.pending and not self.never_deliver:
            callback, message = self.pending.pop(0)
            callback(self.failure, message)
        return 0

    def flush(self, _timeout: float) -> int:
        return self.flush_remaining

    def list_topics(self, *, timeout: float) -> object:
        assert timeout == 30
        return type(
            "Metadata",
            (),
            {"topics": {topic: object() for topic in all_ingestion_topics_v1()}},
        )()


class FakeConsumedMessage(FakeProducedMessage):
    def __init__(
        self,
        *,
        offset: int,
        value: bytes = MESSAGE,
        error: object | None = None,
        topic: str = RAW_TOPIC,
    ) -> None:
        super().__init__(topic, KEY.encode(), partition=0, offset=offset)
        self._value = value
        self._error = error

    def value(self) -> bytes:
        return self._value

    def error(self) -> object | None:
        return self._error


class FakeConsumer:
    def __init__(self) -> None:
        self.messages: list[FakeConsumedMessage] = []
        self.commits: list[tuple[str, int, int]] = []
        self.commit_failure: Exception | None = None
        self.closed = False
        self.on_assign: Any = None
        self.on_revoke: Any = None

    def subscribe(self, _topics: list[str], *, on_assign: Any, on_revoke: Any) -> None:
        self.on_assign = on_assign
        self.on_revoke = on_revoke

    def assign(self, _partitions: list[object]) -> None:
        return None

    def unassign(self) -> None:
        return None

    def poll(self, _timeout: float) -> FakeConsumedMessage | None:
        return self.messages.pop(0) if self.messages else None

    def commit(self, *, offsets: list[Any], asynchronous: bool) -> list[Any]:
        assert asynchronous is False
        if self.commit_failure is not None:
            raise self.commit_failure
        offset = offsets[0]
        self.commits.append((offset.topic, offset.partition, offset.offset))
        return offsets

    def close(self) -> None:
        self.closed = True

    def list_topics(self, *, timeout: float) -> object:
        assert timeout == 30
        return type(
            "Metadata",
            (),
            {"topics": {topic: object() for topic in all_ingestion_topics_v1()}},
        )()


def _config(**updates: object) -> KafkaRuntimeConfig:
    values: dict[str, object] = {
        "bootstrap_servers": "127.0.0.1:9092",
        "client_id": "fyralis-test",
        "security_protocol": "PLAINTEXT",
        "allow_insecure_plaintext": True,
        "publish_timeout_seconds": 1,
        "flush_timeout_seconds": 1,
        "poll_timeout_seconds": 1,
    }
    values.update(updates)
    return KafkaRuntimeConfig.model_validate(values, strict=True)


def _delivery_receipt(delivery: RawDeliveryV1) -> NormalizationDeliveryReceiptV1:
    output = NormalizationPublishReceiptV1(
        stream_name=NORMALIZED_TOPIC,
        partition=0,
        offset=0,
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=KEY,
        message_digest="b" * 64,
    )
    return NormalizationDeliveryReceiptV1(
        raw_stream_name=delivery.stream_name,
        raw_partition=delivery.partition,
        raw_offset=delivery.offset,
        raw_message_digest=hashlib.sha256(delivery.message).hexdigest(),
        outcome="normalized",
        publish_receipts=(output,),
    )


def _durable_receipt(delivery: RawDeliveryV1) -> DurableDeliveryReceiptV1:
    return DurableDeliveryReceiptV1(
        stream_name=delivery.stream_name,
        partition=delivery.partition,
        offset=delivery.offset,
        message_digest=hashlib.sha256(delivery.message).hexdigest(),
        outcome="EVIDENCE_STORED_PENDING_GROUNDING",
    )


def test_kafka_configuration_is_strict_and_security_is_fail_closed() -> None:
    with pytest.raises(ValidationError, match="PLAINTEXT"):
        _config(allow_insecure_plaintext=False)
    with pytest.raises(ValidationError):
        _config(unexpected=True)
    with pytest.raises(ValidationError, match="SASL"):
        _config(
            security_protocol="SASL_SSL",
            allow_insecure_plaintext=False,
            sasl_username=None,
        )
    with pytest.raises(ValidationError, match="loopback"):
        _config(bootstrap_servers="broker.example:9092")


def test_topic_catalog_is_exact_source_isolated_and_rejects_unknown_values() -> None:
    topics = all_ingestion_topics_v1()
    assert len(topics) == len(set(topics)) == 71
    assert RAW_TOPIC in topics
    assert ingestion_topic_v1("raw", "aws") == "fyralis.v1.raw.aws"
    assert ingestion_topic_v1("raw", "discord") == "fyralis.v1.raw.discord"
    assert ingestion_topic_v1("normalized", "discord") == "fyralis.v1.normalized.discord"
    assert ingestion_topic_v1("raw", "figma") == "fyralis.v1.raw.figma"
    assert ingestion_topic_v1("normalized", "github") == "fyralis.v1.normalized.github"
    assert ingestion_topic_v1("normalized", "grafana") == "fyralis.v1.normalized.grafana"
    assert ingestion_topic_v1("raw", "google_drive") == "fyralis.v1.raw.google_drive"
    assert ingestion_topic_v1("raw", "fireflies") == "fyralis.v1.raw.fireflies"
    assert ingestion_topic_v1("normalized", "fireflies") == "fyralis.v1.normalized.fireflies"
    assert ingestion_topic_v1("raw", "gmail") == "fyralis.v1.raw.gmail"
    assert ingestion_topic_v1("normalized", "gmail") == "fyralis.v1.normalized.gmail"
    assert ingestion_topic_v1("raw", "google_calendar") == "fyralis.v1.raw.google_calendar"
    assert ingestion_topic_v1("normalized", "google_calendar") == (
        "fyralis.v1.normalized.google_calendar"
    )
    assert ingestion_topic_v1("raw", "telegram") == "fyralis.v1.raw.telegram"
    assert ingestion_topic_v1("normalized", "telegram") == "fyralis.v1.normalized.telegram"
    assert ingestion_topic_v1("raw", "miro") == "fyralis.v1.raw.miro"
    assert ingestion_topic_v1("raw", "signal") == "fyralis.v1.raw.signal"
    assert ingestion_topic_v1("raw", "whatsapp") == "fyralis.v1.raw.whatsapp"
    with pytest.raises(ValueError, match="stage is not active"):
        ingestion_topic_v1("normalized", "whatsapp")
    assert ingestion_topic_v1("normalized", "signal") == "fyralis.v1.normalized.signal"
    assert ingestion_topic_v1("normalized", "aws") == "fyralis.v1.normalized.aws"
    assert ingestion_topic_v1("normalized", "ashby") == "fyralis.v1.normalized.ashby"
    assert ingestion_topic_v1("normalized", "figma") == "fyralis.v1.normalized.figma"
    assert ingestion_topic_v1("normalized", "hibob") == "fyralis.v1.normalized.hibob"
    assert ingestion_topic_v1("normalized", "miro") == "fyralis.v1.normalized.miro"
    with pytest.raises(ValueError, match="stage"):
        ingestion_topic_v1("embedding", "jira")
    with pytest.raises(ValueError, match="source"):
        ingestion_topic_v1("raw", "unknown")


def test_publish_returns_only_callback_confirmed_broker_metadata() -> None:
    client = FakeProducer()
    client.queue_full_attempts = 1
    publisher = KafkaConfirmedPublisher(_config(), producer=client)

    receipt = publisher.publish_confirmed(
        stream_name=RAW_TOPIC,
        message_key=KEY,
        message=MESSAGE,
    )

    assert receipt.stream_name == RAW_TOPIC
    assert receipt.partition == 2
    assert receipt.offset == 7
    assert receipt.message_key == KEY
    assert receipt.message_digest == hashlib.sha256(MESSAGE).hexdigest()
    assert client.requests[0]["value"] == MESSAGE
    assert client.requests[0]["key"] == KEY.encode()
    assert publisher.metrics().model_dump() == {
        "schema_version": "kafka-publisher-metrics-v1",
        "publish_attempts": 1,
        "confirmed_deliveries": 1,
        "failed_deliveries": 0,
        "queue_full_retries": 1,
    }


def test_raw_publish_can_pin_distinct_capture_keys_to_one_trusted_partition() -> None:
    client = FakeProducer()
    publisher = KafkaConfirmedPublisher(_config(topic_partitions=7), producer=client)

    first = publisher.publish_confirmed(
        stream_name=RAW_TOPIC,
        message_key="a" * 64,
        partition_key="c" * 64,
        message=MESSAGE,
    )
    second = publisher.publish_confirmed(
        stream_name=RAW_TOPIC,
        message_key="b" * 64,
        partition_key="c" * 64,
        message=MESSAGE,
    )

    expected_partition = int("c" * 64, 16) % 7
    assert first.message_key != second.message_key
    assert first.partition == second.partition == expected_partition
    assert client.requests[0]["partition"] == expected_partition
    assert client.requests[1]["partition"] == expected_partition
    with pytest.raises(KafkaAdapterError, match="partition key"):
        publisher.publish_confirmed(
            stream_name=RAW_TOPIC,
            message_key=KEY,
            partition_key="not-a-digest",
            message=MESSAGE,
        )


def test_kafka_readiness_checks_are_bounded_and_require_owned_topics() -> None:
    producer = FakeProducer()
    publisher = KafkaConfirmedPublisher(_config(), producer=producer)
    publisher.check_ready(topics=(NORMALIZED_TOPIC,))

    consumer_client = FakeConsumer()
    consumer = KafkaManualConsumer(
        _config(), topics=(RAW_TOPIC,), group_id="normalizer-jira", consumer=consumer_client
    )
    consumer.check_ready()

    producer.list_topics = lambda **_values: type("Metadata", (), {"topics": {}})()
    with pytest.raises(KafkaTopicDrift, match="required topic"):
        publisher.check_ready(topics=(NORMALIZED_TOPIC,))

    consumer_client.list_topics = lambda **_values: type("Metadata", (), {"topics": {}})()
    with pytest.raises(KafkaTopicDrift, match="required topic"):
        consumer.check_ready()

    producer.list_topics = lambda **_values: type(
        "Metadata",
        (),
        {"topics": {NORMALIZED_TOPIC: type("Topic", (), {"error": object()})()}},
    )()
    with pytest.raises(KafkaTopicDrift, match="required topic"):
        publisher.check_ready(topics=(NORMALIZED_TOPIC,))


def test_publish_failure_timeout_and_shutdown_are_typed_and_content_free() -> None:
    client = FakeProducer()
    publisher = KafkaConfirmedPublisher(_config(publish_timeout_seconds=0.01), producer=client)

    client.failure = RuntimeError("broker contained secret detail")
    with pytest.raises(KafkaAdapterError, match="delivery failed") as failed:
        publisher.publish_confirmed(stream_name=RAW_TOPIC, message_key=KEY, message=MESSAGE)
    assert "secret" not in str(failed.value)
    assert MESSAGE.decode() not in str(failed.value)

    client.failure = None
    client.never_deliver = True
    with pytest.raises(KafkaAdapterError, match="deadline"):
        publisher.publish_confirmed(stream_name=RAW_TOPIC, message_key=KEY, message=MESSAGE)
    assert publisher.metrics().failed_deliveries == 2

    client.flush_remaining = 1
    with pytest.raises(KafkaShutdownError, match="undelivered"):
        publisher.close()


@pytest.mark.parametrize(
    "code,retryable",
    [
        ("_TRANSPORT", True),
        ("_MSG_TIMED_OUT", True),
        ("_ALL_BROKERS_DOWN", True),
        ("_AUTHENTICATION", False),
        ("TOPIC_AUTHORIZATION_FAILED", False),
        ("SASL_AUTHENTICATION_FAILED", False),
        ("CLUSTER_AUTHORIZATION_FAILED", False),
    ],
)
def test_publisher_separates_transport_failure_from_authorization(
    code: str, retryable: bool
) -> None:
    from confluent_kafka import KafkaError

    from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable

    client = FakeProducer()
    client.failure = KafkaError(getattr(KafkaError, code), "private detail", retriable=True)
    publisher = KafkaConfirmedPublisher(_config(), producer=client)
    with pytest.raises(KafkaAdapterError) as failure:
        publisher.publish_confirmed(stream_name=RAW_TOPIC, message_key=KEY, message=MESSAGE)
    assert isinstance(failure.value, KafkaTransportUnavailable) is retryable
    assert "private detail" not in str(failure.value)


def test_publication_deadline_is_transient_but_invalid_request_is_not() -> None:
    from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable

    client = FakeProducer()
    client.never_deliver = True
    publisher = KafkaConfirmedPublisher(_config(publish_timeout_seconds=0.01), producer=client)
    with pytest.raises(KafkaTransportUnavailable):
        publisher.publish_confirmed(stream_name=RAW_TOPIC, message_key=KEY, message=MESSAGE)
    with pytest.raises(KafkaAdapterError) as failure:
        publisher.publish_confirmed(stream_name=RAW_TOPIC, message_key="bad", message=MESSAGE)
    assert not isinstance(failure.value, KafkaTransportUnavailable)


def test_global_authentication_callback_cannot_become_a_retryable_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import confluent_kafka

    from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable

    client = FakeProducer()
    callbacks = {}

    def create(values):  # type: ignore[no-untyped-def]
        callbacks.update(values)
        return client

    def fail_poll(_timeout):  # type: ignore[no-untyped-def]
        callbacks["error_cb"](
            confluent_kafka.KafkaError(confluent_kafka.KafkaError._AUTHENTICATION)
        )
        return 0

    monkeypatch.setattr(confluent_kafka, "Producer", create)
    client.poll = fail_poll
    publisher = KafkaConfirmedPublisher(_config())
    with pytest.raises(KafkaAdapterError) as failure:
        publisher.publish_confirmed(stream_name=RAW_TOPIC, message_key=KEY, message=MESSAGE)
    assert not isinstance(failure.value, KafkaTransportUnavailable)
    assert "operator action" in str(failure.value)


def test_same_key_different_content_is_not_falsely_deduplicated_by_adapter() -> None:
    client = FakeProducer()
    publisher = KafkaConfirmedPublisher(_config(), producer=client)
    first = publisher.publish_confirmed(stream_name=RAW_TOPIC, message_key=KEY, message=MESSAGE)
    changed = b"different message"
    second = publisher.publish_confirmed(stream_name=RAW_TOPIC, message_key=KEY, message=changed)

    assert first.message_key == second.message_key
    assert first.message_digest != second.message_digest
    assert len(client.requests) == 2


def test_normalization_broker_preserves_output_kind_and_confirmed_metadata() -> None:
    client = FakeProducer()
    broker = KafkaNormalizationBroker(KafkaConfirmedPublisher(_config(), producer=client))
    output = NormalizationOutputV1(
        stream_name=NORMALIZED_TOPIC,
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=KEY,
        payload=MESSAGE,
    )

    receipt = broker.publish_confirmed(output)

    assert receipt.kind == output.kind
    assert receipt.stream_name == NORMALIZED_TOPIC
    assert receipt.partition == 2
    assert receipt.offset == 7
    assert receipt.message_digest == hashlib.sha256(MESSAGE).hexdigest()


def test_manual_consumer_accepts_normalized_stage_and_commits_durable_outcome(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = FakeConsumer()
    consumer = KafkaManualConsumer(
        _config(),
        topics=(NORMALIZED_TOPIC,),
        group_id="evidence-coordinator",
        accepted_stages=("normalized", "control"),
        consumer=client,
    )
    partition = type("Partition", (), {"topic": NORMALIZED_TOPIC, "partition": 0})()
    client.on_assign(client, [partition])
    client.messages.append(FakeConsumedMessage(offset=4, topic=NORMALIZED_TOPIC))
    monkeypatch.setattr(
        "fyralis.connectors.runtime.kafka._topic_partition",
        lambda topic, partition_id, offset: type(
            "CommittedPartition",
            (),
            {
                "topic": topic,
                "partition": partition_id,
                "offset": offset,
                "error": None,
            },
        )(),
    )

    delivery = consumer.poll()
    assert delivery is not None
    consumer.commit_durable(_durable_receipt(delivery))

    assert client.commits == [(NORMALIZED_TOPIC, 0, 5)]


def test_manual_consumer_rejects_stage_outside_declared_boundary() -> None:
    with pytest.raises(KafkaAdapterError, match="declared stages"):
        KafkaManualConsumer(
            _config(),
            topics=(RAW_TOPIC,),
            group_id="evidence-coordinator",
            accepted_stages=("normalized", "control"),
            consumer=FakeConsumer(),
        )


def test_broker_ports_reject_cross_stage_topic_use() -> None:
    publisher = KafkaConfirmedPublisher(_config(), producer=FakeProducer())

    with pytest.raises(KafkaAdapterError, match="raw topic"):
        publisher.publish_confirmed(stream_name=NORMALIZED_TOPIC, message_key=KEY, message=MESSAGE)
    with pytest.raises(KafkaAdapterError, match="output kind"):
        publisher.publish_output_confirmed(
            NormalizationOutputV1(
                stream_name=NORMALIZED_TOPIC,
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=KEY,
                payload=MESSAGE,
            )
        )
    with pytest.raises(KafkaAdapterError, match="raw topics"):
        KafkaManualConsumer(
            _config(),
            topics=(NORMALIZED_TOPIC,),
            group_id="normalizer-jira",
            consumer=FakeConsumer(),
        )


def test_manual_consumer_commits_only_matching_contiguous_processed_delivery() -> None:
    client = FakeConsumer()
    consumer = KafkaManualConsumer(
        _config(), topics=(RAW_TOPIC,), group_id="normalizer-jira", consumer=client
    )
    partition = type("Partition", (), {"topic": RAW_TOPIC, "partition": 0})()
    client.on_assign(client, [partition])
    client.messages.extend([FakeConsumedMessage(offset=4), FakeConsumedMessage(offset=5)])

    first = consumer.poll()
    second = consumer.poll()
    assert first is not None and second is not None
    with pytest.raises(KafkaAdapterError, match="contiguous"):
        consumer.commit(_delivery_receipt(second))
    assert client.commits == []

    consumer.commit(_delivery_receipt(first))
    assert client.commits == [(RAW_TOPIC, 0, 5)]
    client.commit_failure = RuntimeError("broker unavailable")
    with pytest.raises(KafkaAdapterError, match="commit failed"):
        consumer.commit(_delivery_receipt(second))
    assert client.commits == [(RAW_TOPIC, 0, 5)]
    assert consumer.metrics().model_dump() == {
        "schema_version": "kafka-consumer-metrics-v1",
        "poll_attempts": 2,
        "deliveries": 2,
        "delivery_failures": 0,
        "commit_attempts": 3,
        "commits": 1,
        "commit_failures": 2,
        "assignment_events": 1,
        "revocation_events": 0,
        "pending_deliveries": 1,
    }


def test_rebalance_revocation_fences_old_delivery_and_close_is_idempotent() -> None:
    client = FakeConsumer()
    consumer = KafkaManualConsumer(
        _config(), topics=(RAW_TOPIC,), group_id="normalizer-jira", consumer=client
    )
    partition = type("Partition", (), {"topic": RAW_TOPIC, "partition": 0})()
    client.on_assign(client, [partition])
    client.messages.append(FakeConsumedMessage(offset=0))
    delivery = consumer.poll()
    assert delivery is not None
    client.on_revoke(client, [partition])

    with pytest.raises(KafkaAdapterError, match="revoked"):
        consumer.commit(_delivery_receipt(delivery))
    consumer.close()
    consumer.close()
    assert client.closed is True


def test_poison_delivery_does_not_advance_an_offset() -> None:
    client = FakeConsumer()
    consumer = KafkaManualConsumer(
        _config(), topics=(RAW_TOPIC,), group_id="normalizer-jira", consumer=client
    )
    partition = type("Partition", (), {"topic": RAW_TOPIC, "partition": 0})()
    client.on_assign(client, [partition])
    client.messages.append(FakeConsumedMessage(offset=0, error=object()))

    with pytest.raises(KafkaAdapterError, match="received an error"):
        consumer.poll()
    assert client.commits == []


def test_consumer_pending_delivery_limit_blocks_more_polling_until_commit() -> None:
    client = FakeConsumer()
    consumer = KafkaManualConsumer(
        _config(max_pending_deliveries=1),
        topics=(RAW_TOPIC,),
        group_id="normalizer-jira",
        consumer=client,
    )
    partition = type("Partition", (), {"topic": RAW_TOPIC, "partition": 0})()
    client.on_assign(client, [partition])
    client.messages.extend([FakeConsumedMessage(offset=0), FakeConsumedMessage(offset=1)])

    first = consumer.poll()
    assert first is not None
    with pytest.raises(KafkaAdapterError, match="pending-delivery limit"):
        consumer.poll()
    consumer.commit(_delivery_receipt(first))
    assert consumer.poll() is not None


class FakeAdmin:
    def __init__(
        self, existing: set[str], *, partition_count: int = 3, replica_count: int = 1
    ) -> None:
        self.existing = existing
        self.partition_count = partition_count
        self.replica_count = replica_count
        self.created: list[str] = []

    def list_topics(self, **_values: object) -> object:
        partition_metadata = type(
            "PartitionMetadata", (), {"replicas": list(range(self.replica_count))}
        )
        topic_metadata = type(
            "TopicMetadata",
            (),
            {
                "partitions": {
                    partition: partition_metadata() for partition in range(self.partition_count)
                }
            },
        )
        topics = {topic: topic_metadata() for topic in self.existing | set(self.created)}
        return type("Metadata", (), {"topics": topics})()

    def create_topics(self, topics: list[Any], **_values: object) -> dict[str, object]:
        self.created.extend(topic.topic for topic in topics)
        future = type("Future", (), {"result": lambda self, _timeout: None})
        return {topic.topic: future() for topic in topics}


def test_provisioner_creates_exact_manifest_and_rejects_fyralis_topic_drift() -> None:
    admin = FakeAdmin(set())
    assert provision_ingestion_topics_v1(_config(), admin=admin) == all_ingestion_topics_v1()
    assert set(admin.created) == set(all_ingestion_topics_v1())

    drifted = FakeAdmin({*all_ingestion_topics_v1(), "fyralis.v1.raw.unknown"})
    with pytest.raises(KafkaTopicDrift, match="drift"):
        provision_ingestion_topics_v1(_config(), admin=drifted)

    wrong_partitions = FakeAdmin(set(all_ingestion_topics_v1()), partition_count=1)
    with pytest.raises(KafkaTopicDrift, match="partition"):
        provision_ingestion_topics_v1(_config(), admin=wrong_partitions)

    wrong_replicas = FakeAdmin(set(all_ingestion_topics_v1()), replica_count=2)
    with pytest.raises(KafkaTopicDrift, match="replication"):
        provision_ingestion_topics_v1(_config(), admin=wrong_replicas)


@pytest.mark.skipif(
    os.environ.get("FYRALIS_KAFKA_INTEGRATION") != "1",
    reason="set FYRALIS_KAFKA_INTEGRATION=1 with the disposable local broker",
)
def test_disposable_kafka_partition_affinity_keeps_unique_records_ordered_together() -> None:
    configuration = _config(
        bootstrap_servers=os.environ.get("FYRALIS_KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092"),
        publish_timeout_seconds=10,
    )
    provision_ingestion_topics_v1(configuration)
    publisher = KafkaConfirmedPublisher(configuration)
    try:
        first = publisher.publish_confirmed(
            stream_name=RAW_TOPIC,
            message_key="1" * 64,
            partition_key="c" * 64,
            message=b'{"capture":1}',
        )
        second = publisher.publish_confirmed(
            stream_name=RAW_TOPIC,
            message_key="2" * 64,
            partition_key="c" * 64,
            message=b'{"capture":2}',
        )
        assert first.message_key != second.message_key
        assert first.partition == second.partition
        assert second.offset == first.offset + 1
    finally:
        publisher.close()


@pytest.mark.skipif(
    os.environ.get("FYRALIS_KAFKA_INTEGRATION") != "1",
    reason="set FYRALIS_KAFKA_INTEGRATION=1 with the disposable local broker",
)
def test_disposable_kafka_confirmed_publish_manual_consume_and_commit() -> None:
    configuration = _config(
        bootstrap_servers=os.environ.get("FYRALIS_KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092"),
        publish_timeout_seconds=10,
        poll_timeout_seconds=5,
    )
    provision_ingestion_topics_v1(configuration)
    publisher = KafkaConfirmedPublisher(configuration)
    consumer = KafkaManualConsumer(
        configuration,
        topics=(RAW_TOPIC,),
        group_id="fyralis-c3-integration",
    )
    try:
        publisher.check_ready(topics=(RAW_TOPIC, NORMALIZED_TOPIC))
        consumer.check_ready()
        published = publisher.publish_confirmed(
            stream_name=RAW_TOPIC,
            message_key=KEY,
            message=MESSAGE,
        )
        delivery = consumer.poll()
        while delivery is not None and (
            delivery.partition != published.partition or delivery.offset != published.offset
        ):
            consumer.commit(_delivery_receipt(delivery))
            delivery = consumer.poll()
        assert delivery is not None
        assert delivery.message == MESSAGE
        assert delivery.partition == published.partition
        assert delivery.offset == published.offset
        consumer.commit(_delivery_receipt(delivery))

        normalized = publisher.publish_output_confirmed(
            NormalizationOutputV1(
                stream_name=NORMALIZED_TOPIC,
                kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
                message_key=KEY,
                payload=MESSAGE,
            )
        )
        assert normalized.stream_name == NORMALIZED_TOPIC
        assert normalized.message_digest == hashlib.sha256(MESSAGE).hexdigest()
    finally:
        consumer.close()
        publisher.close()


@pytest.mark.skipif(
    os.environ.get("FYRALIS_KAFKA_INTEGRATION") != "1",
    reason="set FYRALIS_KAFKA_INTEGRATION=1 for the bounded broker-outage check",
)
def test_disposable_kafka_broker_outage_fails_within_the_publish_deadline() -> None:
    unavailable = _config(
        bootstrap_servers="127.0.0.1:19093",
        publish_timeout_seconds=0.5,
        flush_timeout_seconds=1,
    )
    publisher = KafkaConfirmedPublisher(unavailable)
    try:
        with pytest.raises(KafkaAdapterError, match="delivery") as failed:
            publisher.publish_confirmed(stream_name=RAW_TOPIC, message_key=KEY, message=MESSAGE)
        assert MESSAGE.decode() not in str(failed.value)
    finally:
        publisher.close()
