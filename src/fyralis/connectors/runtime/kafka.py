from __future__ import annotations

import hashlib
import time
from collections import deque
from collections.abc import Iterable
from typing import Any, Literal, cast

from pydantic import Field, model_validator

from fyralis.connectors.runtime.types import (
    DurableDeliveryReceiptV1,
    NormalizationDeliveryReceiptV1,
    NormalizationOutputV1,
    NormalizationPublishReceiptV1,
    RawBrokerReceiptV1,
    RawDeliveryV1,
)
from fyralis.foundation import Contract

_SOURCES = (
    "ashby",
    "aws",
    "discord",
    "erp_synthetic",
    "sap_b1",
    "figma",
    "fireflies",
    "grafana",
    "github",
    "gmail",
    "hibob",
    "google_calendar",
    "google_drive",
    "jira",
    "miro",
    "notion",
    "signal",
    "slack",
    "telegram",
    "whatsapp",
)
_STAGES = ("raw", "normalized", "control", "dlq")
_SOURCE_STAGES = {
    "ashby": frozenset(_STAGES),
    "aws": frozenset(_STAGES),
    "discord": frozenset(_STAGES),
    "erp_synthetic": frozenset(_STAGES),
    "sap_b1": frozenset(_STAGES),
    "figma": frozenset(_STAGES),
    "fireflies": frozenset(_STAGES),
    "grafana": frozenset(_STAGES),
    "gmail": frozenset(_STAGES),
    "hibob": frozenset(_STAGES),
    "github": frozenset(_STAGES),
    "google_calendar": frozenset(_STAGES),
    "google_drive": frozenset(_STAGES),
    "jira": frozenset(_STAGES),
    "miro": frozenset(_STAGES),
    "notion": frozenset(_STAGES),
    "signal": frozenset(_STAGES),
    "slack": frozenset(_STAGES),
    "telegram": frozenset(_STAGES),
    "whatsapp": frozenset({"raw", "control", "dlq"}),
}
_TOPIC_PREFIX = "fyralis.v1."


class KafkaAdapterError(Exception):
    """A content-free failure at the Kafka adapter boundary."""


class KafkaShutdownError(KafkaAdapterError):
    pass


class KafkaTransportUnavailable(KafkaAdapterError):
    """A bounded publication attempt failed because the broker transport is unavailable."""


def _retryable_kafka_error(error: object) -> bool:
    from confluent_kafka import KafkaError, KafkaException

    value = error.args[0] if isinstance(error, KafkaException) and error.args else error
    if not isinstance(value, KafkaError):
        return False
    if value.fatal() or value.code() in {
        KafkaError._AUTHENTICATION,
        KafkaError.SASL_AUTHENTICATION_FAILED,
        KafkaError.TOPIC_AUTHORIZATION_FAILED,
        KafkaError.GROUP_AUTHORIZATION_FAILED,
        KafkaError.CLUSTER_AUTHORIZATION_FAILED,
    }:
        return False
    return bool(value.retriable()) or value.code() in {
        KafkaError._TRANSPORT,
        KafkaError._ALL_BROKERS_DOWN,
        KafkaError._TIMED_OUT,
        KafkaError._MSG_TIMED_OUT,
        KafkaError._RESOLVE,
    }


class KafkaTopicDrift(KafkaAdapterError):
    pass


class KafkaPublisherMetricsV1(Contract):
    schema_version: Literal["kafka-publisher-metrics-v1"] = "kafka-publisher-metrics-v1"
    publish_attempts: int = Field(ge=0)
    confirmed_deliveries: int = Field(ge=0)
    failed_deliveries: int = Field(ge=0)
    queue_full_retries: int = Field(ge=0)


class KafkaConsumerMetricsV1(Contract):
    schema_version: Literal["kafka-consumer-metrics-v1"] = "kafka-consumer-metrics-v1"
    poll_attempts: int = Field(ge=0)
    deliveries: int = Field(ge=0)
    delivery_failures: int = Field(ge=0)
    commit_attempts: int = Field(ge=0)
    commits: int = Field(ge=0)
    commit_failures: int = Field(ge=0)
    assignment_events: int = Field(ge=0)
    revocation_events: int = Field(ge=0)
    pending_deliveries: int = Field(ge=0)


class KafkaRuntimeConfig(Contract):
    bootstrap_servers: str = Field(min_length=1)
    client_id: str = Field(min_length=1)
    security_protocol: Literal["PLAINTEXT", "SSL", "SASL_PLAINTEXT", "SASL_SSL"] = "SSL"
    allow_insecure_plaintext: bool = False
    sasl_mechanism: str = Field(default="PLAIN", min_length=1)
    sasl_username: str | None = None
    ssl_ca_location: str | None = None
    ssl_certificate_location: str | None = None
    ssl_key_location: str | None = None
    publish_timeout_seconds: float = Field(default=30, ge=0.01, le=300)
    flush_timeout_seconds: float = Field(default=30, ge=0.01, le=300)
    poll_timeout_seconds: float = Field(default=5, ge=0.01, le=300)
    admin_timeout_seconds: float = Field(default=30, ge=0.01, le=300)
    max_message_bytes: int = Field(default=10_000_000, ge=1, le=100_000_000)
    max_pending_deliveries: int = Field(default=1_000, ge=1, le=100_000)
    topic_partitions: int = Field(default=3, ge=1, le=256)
    topic_replication_factor: int = Field(default=1, ge=1, le=16)

    @model_validator(mode="after")
    def security_is_explicit(self) -> KafkaRuntimeConfig:
        if (
            self.security_protocol in {"PLAINTEXT", "SASL_PLAINTEXT"}
            and not self.allow_insecure_plaintext
        ):
            raise ValueError("PLAINTEXT Kafka transport requires explicit local opt-in")
        if self.security_protocol in {"PLAINTEXT", "SASL_PLAINTEXT"} and any(
            not endpoint.strip().startswith(("localhost:", "127.0.0.1:", "[::1]:"))
            for endpoint in self.bootstrap_servers.split(",")
        ):
            raise ValueError("PLAINTEXT Kafka transport is restricted to loopback")
        if self.security_protocol.startswith("SASL") and not self.sasl_username:
            raise ValueError("SASL Kafka transport requires a username")
        return self


def ingestion_topic_v1(stage: str, source: str) -> str:
    if stage not in _STAGES:
        raise ValueError("unknown ingestion topic stage")
    if source not in _SOURCES:
        raise ValueError("unknown ingestion topic source")
    if stage not in _SOURCE_STAGES[source]:
        raise ValueError("ingestion topic stage is not active for source")
    return f"{_TOPIC_PREFIX}{stage}.{source}"


def all_ingestion_topics_v1() -> tuple[str, ...]:
    return tuple(
        ingestion_topic_v1(stage, source)
        for stage in _STAGES
        for source in _SOURCES
        if stage in _SOURCE_STAGES[source]
    )


def _topics_for_stage(stage: str) -> frozenset[str]:
    return frozenset(
        ingestion_topic_v1(stage, source) for source in _SOURCES if stage in _SOURCE_STAGES[source]
    )


def _common_client_config(
    configuration: KafkaRuntimeConfig, *, sasl_password: str | None
) -> dict[str, object]:
    result: dict[str, object] = {
        "bootstrap.servers": configuration.bootstrap_servers,
        "client.id": configuration.client_id,
        "security.protocol": configuration.security_protocol,
        "allow.auto.create.topics": False,
    }
    if configuration.security_protocol.startswith("SASL"):
        if sasl_password is None:
            raise KafkaAdapterError("Kafka SASL credential is unavailable")
        result.update(
            {
                "sasl.mechanism": configuration.sasl_mechanism,
                "sasl.username": configuration.sasl_username,
                "sasl.password": sasl_password,
            }
        )
    if configuration.ssl_ca_location is not None:
        result["ssl.ca.location"] = configuration.ssl_ca_location
    if configuration.ssl_certificate_location is not None:
        result["ssl.certificate.location"] = configuration.ssl_certificate_location
    if configuration.ssl_key_location is not None:
        result["ssl.key.location"] = configuration.ssl_key_location
    return result


class KafkaConfirmedPublisher:
    def __init__(
        self,
        configuration: KafkaRuntimeConfig,
        *,
        sasl_password: str | None = None,
        producer: Any | None = None,
    ) -> None:
        self._configuration = configuration
        self._closed = False
        self._client_failed = False
        self._publish_attempts = 0
        self._confirmed_deliveries = 0
        self._failed_deliveries = 0
        self._queue_full_retries = 0
        if producer is None:
            try:
                from confluent_kafka import Producer
            except ImportError as error:  # pragma: no cover - packaging boundary
                raise KafkaAdapterError("Kafka runtime dependency is unavailable") from error
            values = _common_client_config(configuration, sasl_password=sasl_password)
            values.update(
                {
                    "acks": "all",
                    "compression.type": "zstd",
                    "enable.idempotence": True,
                    "max.in.flight.requests.per.connection": 5,
                    "delivery.timeout.ms": int(configuration.publish_timeout_seconds * 1_000),
                    "message.timeout.ms": int(configuration.publish_timeout_seconds * 1_000),
                    "error_cb": self._client_error,
                }
            )
            producer = Producer(values)
        self._producer = producer

    def _client_error(self, error: object) -> None:
        # Global authentication errors may arrive before the message's timeout callback.
        # Never turn those into transient publication deadlines.
        if not _retryable_kafka_error(error):
            self._client_failed = True

    def _check_client_failure(self) -> None:
        if self._client_failed:
            raise KafkaAdapterError("Kafka client requires operator action")

    def check_ready(self, *, topics: tuple[str, ...]) -> None:
        _check_topics_ready(self._producer, self._configuration, topics)

    def publish_confirmed(
        self,
        *,
        stream_name: str,
        message_key: str,
        message: bytes,
        partition_key: str | None = None,
    ) -> RawBrokerReceiptV1:
        if stream_name not in _topics_for_stage("raw"):
            raise KafkaAdapterError("Kafka raw broker requires a raw topic")
        topic, partition, offset, digest = self._publish(
            stream_name=stream_name,
            message_key=message_key,
            message=message,
            partition_key=partition_key,
        )
        return RawBrokerReceiptV1(
            stream_name=topic,
            partition=partition,
            offset=offset,
            message_key=message_key,
            message_digest=digest,
        )

    def publish_output_confirmed(
        self,
        output: NormalizationOutputV1,
        *,
        partition_key: str | None = None,
    ) -> NormalizationPublishReceiptV1:
        required_stage = {
            "normalized_envelope": "normalized",
            "control": "control",
            "dlq": "dlq",
        }[output.kind.value]
        if output.stream_name not in _topics_for_stage(required_stage):
            raise KafkaAdapterError("Kafka topic does not match normalization output kind")
        topic, partition, offset, digest = self._publish(
            stream_name=output.stream_name,
            message_key=output.message_key,
            message=output.payload,
            partition_key=partition_key,
        )
        return NormalizationPublishReceiptV1(
            stream_name=topic,
            partition=partition,
            offset=offset,
            kind=output.kind,
            message_key=output.message_key,
            message_digest=digest,
        )

    def _publish(
        self,
        *,
        stream_name: str,
        message_key: str,
        message: bytes,
        partition_key: str | None = None,
    ) -> tuple[str, int, int, str]:
        self._publish_attempts += 1
        try:
            result = self._publish_once(
                stream_name=stream_name,
                message_key=message_key,
                message=message,
                partition_key=partition_key,
            )
        except KafkaAdapterError:
            self._failed_deliveries += 1
            raise
        self._confirmed_deliveries += 1
        return result

    def _publish_once(
        self,
        *,
        stream_name: str,
        message_key: str,
        message: bytes,
        partition_key: str | None = None,
    ) -> tuple[str, int, int, str]:
        if self._closed:
            raise KafkaAdapterError("Kafka publisher is closed")
        self._check_client_failure()
        if stream_name not in all_ingestion_topics_v1():
            raise KafkaAdapterError("Kafka topic is outside the ingestion manifest")
        if len(message_key) != 64 or any(
            character not in "0123456789abcdef" for character in message_key
        ):
            raise KafkaAdapterError("Kafka message key is invalid")
        if partition_key is not None and (
            len(partition_key) != 64
            or any(character not in "0123456789abcdef" for character in partition_key)
        ):
            raise KafkaAdapterError("Kafka partition key is invalid")
        if not isinstance(message, bytes) or len(message) > self._configuration.max_message_bytes:
            raise KafkaAdapterError("Kafka message exceeds the configured boundary")

        outcome: list[tuple[object | None, Any]] = []

        def delivered(error: object | None, broker_message: Any) -> None:
            outcome.append((error, broker_message))

        deadline = time.monotonic() + self._configuration.publish_timeout_seconds
        while True:
            try:
                if partition_key is None:
                    self._producer.produce(
                        topic=stream_name,
                        key=message_key.encode("ascii"),
                        value=message,
                        on_delivery=delivered,
                    )
                else:
                    self._producer.produce(
                        topic=stream_name,
                        key=message_key.encode("ascii"),
                        value=message,
                        partition=(int(partition_key, 16) % self._configuration.topic_partitions),
                        on_delivery=delivered,
                    )
                break
            except BufferError:
                self._queue_full_retries += 1
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise KafkaTransportUnavailable("Kafka delivery deadline elapsed") from None
                self._producer.poll(min(0.1, remaining))
                self._check_client_failure()
            except Exception as error:
                if _retryable_kafka_error(error):
                    raise KafkaTransportUnavailable("Kafka publish is unavailable") from error
                raise KafkaAdapterError("Kafka publish was rejected") from error

        while not outcome:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise KafkaTransportUnavailable("Kafka delivery deadline elapsed")
            try:
                self._producer.poll(min(0.1, remaining))
            except Exception as error:
                if _retryable_kafka_error(error):
                    raise KafkaTransportUnavailable(
                        "Kafka delivery polling is unavailable"
                    ) from error
                raise KafkaAdapterError("Kafka delivery polling failed") from error
            self._check_client_failure()

        delivery_error, broker_message = outcome[0]
        if delivery_error is not None:
            if _retryable_kafka_error(delivery_error):
                raise KafkaTransportUnavailable("Kafka delivery is unavailable")
            raise KafkaAdapterError("Kafka delivery failed")
        try:
            topic = broker_message.topic()
            key = broker_message.key()
            partition = broker_message.partition()
            offset = broker_message.offset()
        except Exception as error:
            raise KafkaAdapterError("Kafka delivery metadata is invalid") from error
        if (
            topic != stream_name
            or key != message_key.encode("ascii")
            or not isinstance(partition, int)
            or partition < 0
            or not isinstance(offset, int)
            or offset < 0
        ):
            raise KafkaAdapterError(
                "Kafka delivery metadata does not match the request "
                f"(topic_matches={topic == stream_name}, "
                f"key_matches={key == message_key.encode('ascii')}, "
                f"key_is_bytes={isinstance(key, bytes)}, "
                f"partition_is_int={isinstance(partition, int)}, "
                f"partition_negative={isinstance(partition, int) and partition < 0}, "
                f"offset_is_int={isinstance(offset, int)}, "
                f"offset_negative={isinstance(offset, int) and offset < 0})"
            )
        return topic, partition, offset, hashlib.sha256(message).hexdigest()

    def metrics(self) -> KafkaPublisherMetricsV1:
        return KafkaPublisherMetricsV1(
            publish_attempts=self._publish_attempts,
            confirmed_deliveries=self._confirmed_deliveries,
            failed_deliveries=self._failed_deliveries,
            queue_full_retries=self._queue_full_retries,
        )

    def close(self) -> None:
        if self._closed:
            return
        try:
            remaining = self._producer.flush(self._configuration.flush_timeout_seconds)
        except Exception as error:
            raise KafkaShutdownError("Kafka publisher shutdown failed") from error
        if remaining:
            raise KafkaShutdownError("Kafka publisher has undelivered messages")
        self._closed = True


class KafkaNormalizationBroker:
    def __init__(
        self, publisher: KafkaConfirmedPublisher, *, partition_key: str | None = None
    ) -> None:
        self._publisher = publisher
        self._partition_key = partition_key

    def publish_confirmed(self, output: NormalizationOutputV1) -> NormalizationPublishReceiptV1:
        if self._partition_key is not None:
            return self._publisher.publish_output_confirmed(
                output, partition_key=self._partition_key
            )
        return self._publisher.publish_output_confirmed(output)


class KafkaManualConsumer:
    def __init__(
        self,
        configuration: KafkaRuntimeConfig,
        *,
        topics: tuple[str, ...],
        group_id: str,
        accepted_stages: tuple[Literal["raw", "normalized", "control"], ...] = ("raw",),
        sasl_password: str | None = None,
        consumer: Any | None = None,
    ) -> None:
        if not accepted_stages or len(accepted_stages) != len(set(accepted_stages)):
            raise KafkaAdapterError("Kafka consumer declared stages are invalid")
        accepted_topics = set().union(*(_topics_for_stage(stage) for stage in accepted_stages))
        if not topics or any(topic not in accepted_topics for topic in topics):
            label = "raw topics" if accepted_stages == ("raw",) else "declared stages"
            raise KafkaAdapterError(f"Kafka consumer requires manifest {label}")
        if not group_id.strip():
            raise KafkaAdapterError("Kafka consumer group is invalid")
        self._configuration = configuration
        self._topics = frozenset(topics)
        self._assigned: set[tuple[str, int]] = set()
        self._revoked: set[tuple[str, int]] = set()
        self._pending: dict[tuple[str, int], deque[tuple[int, str]]] = {}
        self._closed = False
        self._poll_attempts = 0
        self._deliveries = 0
        self._delivery_failures = 0
        self._commit_attempts = 0
        self._commits = 0
        self._commit_failures = 0
        self._assignment_events = 0
        self._revocation_events = 0
        if consumer is None:
            try:
                from confluent_kafka import Consumer
            except ImportError as error:  # pragma: no cover - packaging boundary
                raise KafkaAdapterError("Kafka runtime dependency is unavailable") from error
            values = _common_client_config(configuration, sasl_password=sasl_password)
            values.update(
                {
                    "group.id": group_id,
                    "enable.auto.commit": False,
                    "enable.auto.offset.store": False,
                    "auto.offset.reset": "earliest",
                    "partition.assignment.strategy": "cooperative-sticky",
                }
            )
            consumer = Consumer(values)
        self._consumer = consumer
        self._consumer.subscribe(list(topics), on_assign=self._on_assign, on_revoke=self._on_revoke)

    def check_ready(self) -> None:
        _check_topics_ready(self._consumer, self._configuration, tuple(sorted(self._topics)))

    def _on_assign(self, consumer: Any, partitions: Iterable[Any]) -> None:
        assigned = list(partitions)
        keys = {(item.topic, item.partition) for item in assigned}
        if hasattr(consumer, "incremental_assign"):
            consumer.incremental_assign(assigned)
        else:
            consumer.assign(assigned)
        self._assigned.update(keys)
        self._revoked.difference_update(keys)
        self._assignment_events += 1

    def _on_revoke(self, consumer: Any, partitions: Iterable[Any]) -> None:
        revoked = list(partitions)
        keys = {(item.topic, item.partition) for item in revoked}
        self._assigned.difference_update(keys)
        self._revoked.update(keys)
        for key in keys:
            self._pending.pop(key, None)
        if hasattr(consumer, "incremental_unassign"):
            consumer.incremental_unassign(revoked)
        else:
            consumer.unassign()
        self._revocation_events += 1

    def poll(self) -> RawDeliveryV1 | None:
        self._poll_attempts += 1
        try:
            delivery = self._poll_once()
        except KafkaAdapterError:
            self._delivery_failures += 1
            raise
        if delivery is not None:
            self._deliveries += 1
        return delivery

    def _poll_once(self) -> RawDeliveryV1 | None:
        if self._closed:
            raise KafkaAdapterError("Kafka consumer is closed")
        if sum(len(pending) for pending in self._pending.values()) >= (
            self._configuration.max_pending_deliveries
        ):
            raise KafkaAdapterError("Kafka consumer pending-delivery limit reached")
        try:
            message = self._consumer.poll(self._configuration.poll_timeout_seconds)
        except Exception as error:
            raise KafkaAdapterError("Kafka consumer poll failed") from error
        if message is None:
            return None
        if message.error() is not None:
            raise KafkaAdapterError("Kafka consumer received an error")
        try:
            topic = message.topic()
            partition = message.partition()
            offset = message.offset()
            payload = message.value()
        except Exception as error:
            raise KafkaAdapterError("Kafka delivery metadata is invalid") from error
        if (
            not isinstance(topic, str)
            or not isinstance(partition, int)
            or not isinstance(offset, int)
        ):
            raise KafkaAdapterError("Kafka delivery metadata is invalid")
        key = (topic, partition)
        if topic not in self._topics or key not in self._assigned:
            raise KafkaAdapterError("Kafka delivery is outside the current assignment")
        if not isinstance(payload, bytes) or len(payload) > self._configuration.max_message_bytes:
            raise KafkaAdapterError("Kafka delivery exceeds the configured boundary")
        digest = hashlib.sha256(payload).hexdigest()
        pending = self._pending.setdefault(key, deque())
        if pending and offset <= pending[-1][0]:
            if any(
                item_offset == offset and item_digest != digest
                for item_offset, item_digest in pending
            ):
                raise KafkaAdapterError("Kafka offset content conflict")
            raise KafkaAdapterError("Kafka delivery offset is not increasing")
        pending.append((offset, digest))
        return RawDeliveryV1(stream_name=topic, partition=partition, offset=offset, message=payload)

    def retry_uncommitted(self, delivery: RawDeliveryV1) -> None:
        """Re-read one pending delivery without changing its committed group offset."""
        key = (delivery.stream_name, delivery.partition)
        digest = hashlib.sha256(delivery.message).hexdigest()

        def checked_pending() -> deque[tuple[int, str]]:
            if self._closed:
                raise KafkaAdapterError("Kafka consumer is closed")
            if key in self._revoked or key not in self._assigned:
                raise KafkaAdapterError("Kafka retry partition is not currently assigned")
            pending = self._pending.get(key)
            if (
                sum(len(values) for values in self._pending.values()) != 1
                or pending is None
                or len(pending) != 1
                or pending[0] != (delivery.offset, digest)
            ):
                raise KafkaAdapterError("Kafka retry requires the sole exact pending delivery")
            return pending

        pending = checked_pending()
        try:
            self._consumer.seek(_topic_partition(*key, delivery.offset))
        except Exception as error:
            raise KafkaAdapterError("Kafka retry seek failed") from error
        if checked_pending() is not pending:
            raise KafkaAdapterError("Kafka retry ownership changed during seek")
        pending.popleft()

    def commit(self, receipt: NormalizationDeliveryReceiptV1) -> None:
        self._commit_attempts += 1
        try:
            self._commit_once(receipt)
        except KafkaAdapterError:
            self._commit_failures += 1
            raise
        self._commits += 1

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
        self._commit_attempts += 1
        try:
            self._commit_position(
                stream_name=receipt.stream_name,
                partition=receipt.partition,
                offset=receipt.offset,
                message_digest=receipt.message_digest,
            )
        except KafkaAdapterError:
            self._commit_failures += 1
            raise
        self._commits += 1

    def _commit_once(self, receipt: NormalizationDeliveryReceiptV1) -> None:
        self._commit_position(
            stream_name=receipt.raw_stream_name,
            partition=receipt.raw_partition,
            offset=receipt.raw_offset,
            message_digest=receipt.raw_message_digest,
        )

    def _commit_position(
        self,
        *,
        stream_name: str,
        partition: int,
        offset: int,
        message_digest: str,
    ) -> None:
        key = (stream_name, partition)
        if key in self._revoked:
            raise KafkaAdapterError("Kafka partition was revoked")
        if key not in self._assigned:
            raise KafkaAdapterError("Kafka partition is not assigned")
        pending = self._pending.get(key)
        if not pending or pending[0][0] != offset:
            raise KafkaAdapterError("Kafka commit is not contiguous")
        if pending[0][1] != message_digest:
            raise KafkaAdapterError("Kafka commit receipt does not match delivery")
        topic_partition = _topic_partition(*key, offset + 1)
        try:
            results = self._consumer.commit(offsets=[topic_partition], asynchronous=False)
        except Exception as error:
            raise KafkaAdapterError("Kafka commit failed") from error
        if results is not None:
            for result in results:
                result_value = cast(Any, result)
                broker_error = result_value.error
                if callable(broker_error):
                    broker_error = broker_error()
                if broker_error is not None:
                    raise KafkaAdapterError("Kafka commit failed")
        pending.popleft()

    def metrics(self) -> KafkaConsumerMetricsV1:
        return KafkaConsumerMetricsV1(
            poll_attempts=self._poll_attempts,
            deliveries=self._deliveries,
            delivery_failures=self._delivery_failures,
            commit_attempts=self._commit_attempts,
            commits=self._commits,
            commit_failures=self._commit_failures,
            assignment_events=self._assignment_events,
            revocation_events=self._revocation_events,
            pending_deliveries=sum(len(pending) for pending in self._pending.values()),
        )

    def close(self) -> None:
        if self._closed:
            return
        try:
            self._consumer.close()
        except Exception as error:
            raise KafkaShutdownError("Kafka consumer shutdown failed") from error
        self._closed = True


def _topic_partition(topic: str, partition: int, offset: int) -> Any:
    try:
        from confluent_kafka import TopicPartition
    except ImportError as error:  # pragma: no cover - packaging boundary
        raise KafkaAdapterError("Kafka runtime dependency is unavailable") from error
    return TopicPartition(topic, partition, offset)


def _check_topics_ready(
    client: Any,
    configuration: KafkaRuntimeConfig,
    topics: tuple[str, ...],
) -> None:
    allowed = set(all_ingestion_topics_v1())
    if (
        not topics
        or len(topics) != len(set(topics))
        or any(topic not in allowed for topic in topics)
    ):
        raise KafkaAdapterError("Kafka readiness topics are invalid")
    try:
        metadata = client.list_topics(timeout=configuration.admin_timeout_seconds)
        available = set(metadata.topics)
    except Exception as error:
        raise KafkaAdapterError("Kafka readiness check failed") from error
    if set(topics) - available:
        raise KafkaTopicDrift("Kafka required topic is unavailable")
    for topic in topics:
        topic_error = getattr(metadata.topics[topic], "error", None)
        if callable(topic_error):
            topic_error = topic_error()
        if topic_error is not None:
            raise KafkaTopicDrift("Kafka required topic is unavailable")


def provision_ingestion_topics_v1(
    configuration: KafkaRuntimeConfig,
    *,
    sasl_password: str | None = None,
    admin: Any | None = None,
) -> tuple[str, ...]:
    # Inventory, creation and usable-leader verification share the existing budget.
    deadline = time.monotonic() + configuration.admin_timeout_seconds

    def remaining() -> float:
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise KafkaAdapterError("Kafka topic readiness deadline elapsed") from None
        return seconds

    try:
        from confluent_kafka import KafkaError, KafkaException, TopicPartition
        from confluent_kafka.admin import (  # type: ignore[attr-defined]
            AdminClient,
            NewTopic,
            OffsetSpec,
        )
    except ImportError as error:  # pragma: no cover - packaging boundary
        raise KafkaAdapterError("Kafka runtime dependency is unavailable") from error
    if admin is None:
        admin = AdminClient(
            cast(dict[str, Any], _common_client_config(configuration, sasl_password=sasl_password))
        )
    expected = all_ingestion_topics_v1()
    try:
        metadata = admin.list_topics(timeout=remaining())
    except Exception as error:
        raise KafkaAdapterError("Kafka topic inventory failed") from error
    existing = set(metadata.topics)
    unexpected = {topic for topic in existing if topic.startswith(_TOPIC_PREFIX)} - set(expected)
    if unexpected:
        raise KafkaTopicDrift("Kafka ingestion topic manifest drift")
    missing = [topic for topic in expected if topic not in existing]
    if missing:
        specifications = [
            NewTopic(
                topic,
                num_partitions=configuration.topic_partitions,
                replication_factor=configuration.topic_replication_factor,
            )
            for topic in missing
        ]
        try:
            futures = admin.create_topics(
                specifications, operation_timeout=remaining(), request_timeout=remaining()
            )
            for topic in missing:
                futures[topic].result(remaining())
        except Exception as error:
            raise KafkaAdapterError("Kafka topic provisioning failed") from error
    try:
        final_metadata = admin.list_topics(timeout=remaining())
    except Exception as error:
        raise KafkaAdapterError("Kafka topic verification failed") from error
    final = set(final_metadata.topics)
    unexpected_final = {topic for topic in final if topic.startswith(_TOPIC_PREFIX)} - set(expected)
    if set(expected) - final or unexpected_final:
        raise KafkaTopicDrift("Kafka ingestion topic manifest drift")
    for topic in expected:
        topic_metadata = final_metadata.topics[topic]
        if getattr(topic_metadata, "error", None) is not None:
            raise KafkaTopicDrift("Kafka ingestion topic metadata is unavailable")
        partitions = getattr(topic_metadata, "partitions", None)
        if partitions is not None and set(partitions) != set(range(configuration.topic_partitions)):
            raise KafkaTopicDrift("Kafka ingestion topic partition drift")
        if partitions is not None:
            if any(
                getattr(partition, "error", None) is not None for partition in partitions.values()
            ):
                raise KafkaTopicDrift("Kafka ingestion partition metadata is unavailable")
            replica_counts = {
                len(partition.replicas)
                for partition in partitions.values()
                if getattr(partition, "replicas", None) is not None
            }
            if replica_counts and replica_counts != {configuration.topic_replication_factor}:
                raise KafkaTopicDrift("Kafka ingestion topic replication drift")
    pending = {
        TopicPartition(topic, partition): cast(Any, OffsetSpec).latest()
        for topic in expected
        for partition in range(configuration.topic_partitions)
    }
    while pending:
        timeout = remaining()
        try:
            futures = admin.list_offsets(pending, request_timeout=timeout)
        except Exception:
            raise KafkaAdapterError("Kafka topic usable-offset verification failed") from None
        if set(futures) != set(pending):
            raise KafkaAdapterError("Kafka topic usable-offset partition mismatch") from None
        retry = {}
        for partition, future in futures.items():
            timeout = remaining()
            try:
                result = future.result(timeout)
            except KafkaException as error:
                value = error.args[0] if error.args else None
                if isinstance(value, KafkaError) and value.code() in {
                    KafkaError.NOT_LEADER_FOR_PARTITION,
                    KafkaError.UNKNOWN_LEADER_EPOCH,
                }:
                    retry[partition] = pending[partition]
                    continue
                code = value.code() if isinstance(value, KafkaError) else None
                raise KafkaAdapterError(
                    f"Kafka topic usable-offset verification failed (error_code={code})"
                ) from None
            except Exception:
                raise KafkaAdapterError("Kafka topic usable-offset verification failed") from None
            offset = getattr(result, "offset", None)
            if not isinstance(offset, int) or offset < 0:
                raise KafkaAdapterError("Kafka topic usable-offset metadata is invalid") from None
        pending = retry
        if pending:
            time.sleep(min(0.05, remaining()))
    remaining()
    return expected
