"""Opt-in, disposable infrastructure proof; no provider credentials or model calls.

Run with FYRALIS_BACKBONE_INTEGRATION=1 and the local Kafka/MinIO/Postgres
environment documented in deploy/local/ingestion/README.md. Kafka Jira topics
must be empty: this gate deliberately refuses to consume another run's data.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1, StaticRawNormalizerRegistry
from fyralis.connectors.jira import normalize_jira_raw_page_v1
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaNormalizationBroker,
    KafkaRuntimeConfig,
    RawCaptureCommandV1,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    capture_raw_page_v1,
    deliver_raw_message_v1,
    deserialize_raw_capture_message_v1,
    ingestion_topic_v1,
    provision_ingestion_topics_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.connectors.test_jira_normalization_delivery import NOW, _authority, _versions
from tests.ingestion.test_coordinator_postgres import _descriptor

pytestmark = pytest.mark.skipif(
    os.environ.get("FYRALIS_BACKBONE_INTEGRATION") != "1",
    reason="set FYRALIS_BACKBONE_INTEGRATION=1 with disposable Kafka/MinIO/Postgres",
)


class InjectedCrash(RuntimeError):
    pass


class CrashBeforeOffsetCommit:
    """Fail after the durable side effect, at the real consumer's commit boundary."""

    def __init__(self, consumer):
        self.consumer = consumer

    def poll(self):
        return self.consumer.poll()

    def commit(self, _receipt):
        raise InjectedCrash("normalization published; raw offset not committed")

    def commit_durable(self, _receipt):
        raise InjectedCrash("PostgreSQL committed; normalized offset not committed")


def _until_delivery(operation):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        result = operation()
        if result is not None:
            return result
    raise AssertionError("backbone delivery exceeded the bounded 45-second wait")


def _require_empty_topics(configuration, topics):
    from confluent_kafka import Consumer, TopicPartition

    probe = Consumer(
        {
            "bootstrap.servers": configuration.bootstrap_servers,
            "group.id": "backbone-empty-probe-" + uuid.uuid4().hex,
            "enable.auto.commit": False,
        }
    )
    try:
        metadata = probe.list_topics(timeout=10)
        for topic in topics:
            for partition in metadata.topics[topic].partitions:
                low, high = probe.get_watermark_offsets(
                    TopicPartition(topic, partition), timeout=10
                )
                assert low == high == 0, (
                    "Backbone proof requires empty disposable Jira topics; preserve old receipts "
                    "and explicitly recreate the disposable Kafka volume before rerunning."
                )
    finally:
        probe.close()


def test_real_ingestion_backbone_load_restart_duplicate_and_replay(
    connection_factory, tmp_path: Path
) -> None:
    count = int(os.environ.get("FYRALIS_BACKBONE_RECORDS", "100"))
    assert 2 <= count <= 10000
    configuration = KafkaRuntimeConfig(
        bootstrap_servers=os.environ.get("FYRALIS_KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092"),
        client_id="fyralis-backbone-proof",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        poll_timeout_seconds=0.25,
    )
    provision_ingestion_topics_v1(configuration)
    raw_topic = ingestion_topic_v1("raw", "jira")
    normalized_topic = ingestion_topic_v1("normalized", "jira")
    control_topic = ingestion_topic_v1("control", "jira")
    _require_empty_topics(configuration, (raw_topic, normalized_topic, control_topic))
    group = "backbone-" + uuid.uuid4().hex
    fixture_path = Path(__file__).parents[1] / "connectors/fixtures/jira/acquisition_v1/page_1.json"
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    from fyralis.ingestion import IngestionCoordinator

    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=lambda _assertion: _authority(),
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=lambda delivery, authority, descriptor: coordinator.coordinate_jira_v1(
                    delivery, authority=authority, active_descriptor=descriptor
                ),
            ),
        )
    )

    def worker(consumer):
        return EvidenceCoordinatorWorker(
            consumer=consumer,
            registry=registry,
            non_evidence_store=PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
            cluster_id="disposable-backbone-v1",
        )

    def native_normalize(message, page, delivery):
        return normalize_jira_raw_page_v1(
            message,
            raw_page=page,
            delivery=delivery,
            authority=_authority(),
            producer_versions=_versions(),
            normalized_at=NOW,
        )

    raw_registry = StaticRawNormalizerRegistry(
        (
            RawNormalizerRegistrationV1(
                source="jira", ingress_kinds=frozenset({"jira_poll"}), normalizer=native_normalize
            ),
        )
    )

    def normalize(message, page, delivery):
        return raw_registry.resolve(delivery).normalizer(message, page, delivery)

    def open_consumer(stack, topic, suffix, stages):
        consumer = KafkaManualConsumer(
            configuration,
            topics=(topic,),
            group_id=group + suffix,
            accepted_stages=stages,
        )
        stack.callback(consumer.close)
        return consumer

    with ExitStack() as stack:
        objects = S3RawObjectStore(
            S3RawObjectStoreConfig(
                bucket=os.environ.get("FYRALIS_LOCAL_RAW_BUCKET", "fyralis-v1-raw"),
                endpoint_url=os.environ.get(
                    "FYRALIS_BACKBONE_S3_ENDPOINT", "http://127.0.0.1:9000"
                ),
                allow_insecure_http=True,
                region="us-east-1",
                retention_class="synthetic-backbone",
            )
        )
        stack.callback(objects.close)
        objects.check_ready()
        publisher = KafkaConfirmedPublisher(configuration)
        stack.callback(publisher.close)
        broker = KafkaNormalizationBroker(publisher)
        raw_consumer = open_consumer(stack, raw_topic, "-raw", ("raw",))
        canonical_consumer = open_consumer(stack, normalized_topic, "-canonical", ("normalized",))

        # Each native provider-shaped page has one distinct source record. A repeat
        # capture below deliberately publishes duplicate raw input with identical custody.
        custody = []
        for index in range(count):
            payload = json.loads(fixture_path.read_bytes())
            payload["issues"][0]["id"] = str(20001 + index)
            payload["issues"][0]["key"] = f"SAFE-{index + 1}"
            raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
            command = RawCaptureCommandV1(
                tenant_id="tenant-synthetic",
                source_instance_id="jira:synthetic",
                connector_installation_id="installation-synthetic",
                installation_generation=7,
                capture_id=uuid.uuid4().hex,
                ingress_kind="jira_poll",
                stream_name=raw_topic,
            )
            page = SimpleNamespace(
                installation_generation=7,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            )
            receipt = capture_raw_page_v1(command, page, objects=objects, broker=publisher)
            assert objects.read(receipt.object_receipt.object_key) == raw
            custody.append(receipt)
            if index == 0:
                duplicate = capture_raw_page_v1(command, page, objects=objects, broker=publisher)
                assert duplicate.object_receipt == receipt.object_receipt
                assert duplicate.raw_message_digest == receipt.raw_message_digest

        first_raw = _until_delivery(raw_consumer.poll)
        raw_message = deserialize_raw_capture_message_v1(first_raw.message)
        original_outputs = normalize(raw_message, objects.read(raw_message.object_key), first_raw)
        with pytest.raises(InjectedCrash, match="raw offset"):
            deliver_raw_message_v1(
                first_raw,
                objects=objects,
                broker=broker,
                offsets=CrashBeforeOffsetCommit(raw_consumer),
                normalizer=normalize,
            )
        assert raw_consumer.metrics().commits == 0
        raw_consumer.close()
        raw_consumer = open_consumer(stack, raw_topic, "-raw", ("raw",))
        delivered_positions = set()
        replayed_first = False
        for _index in range(count + 1):
            delivery = _until_delivery(raw_consumer.poll)
            delivered_positions.add((delivery.partition, delivery.offset))
            if (delivery.partition, delivery.offset) == (first_raw.partition, first_raw.offset):
                assert delivery.message == first_raw.message
                # Provider-free replay uses only custody and fixed producer versions.
                message = deserialize_raw_capture_message_v1(delivery.message)
                assert (
                    normalize(message, objects.read(message.object_key), delivery)
                    == original_outputs
                )
                replayed_first = True
            receipt = deliver_raw_message_v1(
                delivery, objects=objects, broker=broker, offsets=raw_consumer, normalizer=normalize
            )
            assert receipt.outcome == "normalized"
        assert replayed_first and len(delivered_positions) == count + 1

        with pytest.raises(InjectedCrash, match="normalized offset"):
            _until_delivery(worker(CrashBeforeOffsetCommit(canonical_consumer)).process_one)
        assert canonical_consumer.metrics().commits == 0
        with connection_factory() as connection:
            assert connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == 1
        canonical_consumer.close()
        canonical_consumer = open_consumer(stack, normalized_topic, "-canonical", ("normalized",))
        canonical_worker = worker(canonical_consumer)
        # Original raw input + explicit duplicate + crash-induced normalization replay.
        for _index in range(count + 2):
            outcome = _until_delivery(canonical_worker.process_one)
            assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert canonical_consumer.metrics().commits == count + 2
        with connection_factory() as connection:
            counts = {
                table: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in (
                    "evidence.items",
                    "ingestion.command_receipts",
                    "ingestion.normalized_delivery_receipts",
                    "ingestion.grounding_readiness_work",
                    "evidence.route_outbox",
                )
            }
            semantic_rows = connection.execute(
                "SELECT source_item_key, revision_key, stable_payload_digest "
                "FROM evidence.items ORDER BY source_item_key, revision_key"
            ).fetchall()
            assert connection.execute(
                "SELECT DISTINCT current_state FROM ingestion.grounding_readiness_work"
            ).fetchall() == [("PENDING_GROUNDING",)]
        assert counts == {
            "evidence.items": count,
            "ingestion.command_receipts": count,
            "ingestion.normalized_delivery_receipts": count + 2,
            "ingestion.grounding_readiness_work": count,
            "evidence.route_outbox": count,
        }

        # Exercise native non-semantic output and malformed-input DLQ ordering
        # through the same raw consumer, without authorizing another Evidence item.
        control_raw = fixture_path.with_name("page_2.json").read_bytes()
        control_command = command.model_copy(update={"capture_id": uuid.uuid4().hex})
        capture_raw_page_v1(
            control_command,
            SimpleNamespace(
                installation_generation=7,
                raw_response=control_raw,
                raw_digest=hashlib.sha256(control_raw).hexdigest(),
            ),
            objects=objects,
            broker=publisher,
        )
        control_delivery = _until_delivery(raw_consumer.poll)
        control_receipt = deliver_raw_message_v1(
            control_delivery,
            objects=objects,
            broker=broker,
            offsets=raw_consumer,
            normalizer=normalize,
        )
        assert control_receipt.outcome == "control"
        control_consumer = open_consumer(stack, control_topic, "-control", ("control",))
        assert _until_delivery(worker(control_consumer).process_one).outcome == "CONTROL_COMPLETE"
        publisher.publish_confirmed(
            stream_name=raw_topic, message_key="f" * 64, message=b"malformed-synthetic-input"
        )
        malformed = _until_delivery(raw_consumer.poll)
        dlq = deliver_raw_message_v1(
            malformed, objects=objects, broker=broker, offsets=raw_consumer, normalizer=normalize
        )
        assert dlq.outcome == "dlq"
        assert dlq.publish_receipts[0].stream_name == ingestion_topic_v1("dlq", "jira")
        assert raw_consumer.metrics().commits == count + 3
        with connection_factory() as connection:
            assert connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == count
            assert connection.execute(
                "SELECT stage, outcome FROM ingestion.pipeline_delivery_receipts"
            ).fetchall() == [("control", "CONTROL_COMPLETE")]
        receipt = {
            "schema_version": "provider-free-ingestion-backbone-proof-v1",
            "source": "jira-native-synthetic-fixture",
            "records": count,
            "raw_deliveries": count + 3,
            "raw_semantic_deliveries": count + 1,
            "normalized_deliveries": count + 2,
            "counts": counts,
            "semantic_digest": hashlib.sha256(
                json.dumps(semantic_rows, separators=(",", ":")).encode()
            ).hexdigest(),
            "raw_restart_recovered": True,
            "canonical_restart_recovered": True,
            "credential_free_replay": True,
            "native_control_complete": True,
            "malformed_raw_dlq_confirmed": True,
            "model_calls": 0,
            "think_calls": 0,
        }
        output = Path(os.environ.get("FYRALIS_BACKBONE_RECEIPT", str(tmp_path / "receipt.json")))
        output.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf-8")
