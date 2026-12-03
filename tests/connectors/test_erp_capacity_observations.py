"""Exact coordinator-startup observation recovery never retries authorization errors."""

from types import SimpleNamespace

import pytest
from confluent_kafka import KafkaError, KafkaException, TopicPartition

from tests.support.erp_capacity import positions


class OffsetObserver:
    def __init__(self, code, failures=1):
        self.code = code
        self.failures = failures
        self.calls = 0

    def get_watermark_offsets(self, _position, timeout):
        return 0, 0

    def committed(self, positions, timeout):
        self.calls += 1
        if self.calls <= self.failures:
            raise KafkaException(KafkaError(self.code))
        return [TopicPartition(positions[0].topic, positions[0].partition, 0)]


def test_coordinator_startup_observation_records_bounded_retry():
    native = OffsetObserver(KafkaError.NOT_COORDINATOR)
    rows = positions(SimpleNamespace(_consumer=native), ("synthetic-topic",))
    assert rows[0]["coordinator_observation_retries"] == 1
    assert rows[0]["coordinator_observation_error_codes"] == [16]
    assert native.calls == 4 and all(row["committed"] == 0 for row in rows)


def test_offset_observation_does_not_retry_authorization_failure():
    native = OffsetObserver(KafkaError.TOPIC_AUTHORIZATION_FAILED)
    with pytest.raises(KafkaException):
        positions(SimpleNamespace(_consumer=native), ("synthetic-topic",))
    assert native.calls == 1


def test_persistent_coordinator_observation_stops_after_three_attempts():
    native = OffsetObserver(KafkaError.NOT_COORDINATOR, failures=100)
    with pytest.raises(KafkaException):
        positions(SimpleNamespace(_consumer=native), ("synthetic-topic",))
    assert native.calls == 3


@pytest.mark.skipif(
    not __import__("os").environ.get("FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"),
    reason="owned native topology required",
)
def test_native_group_readiness_retains_first_delivery_until_original_worker_commit(tmp_path):
    import hashlib
    import json
    import os
    import uuid
    from datetime import datetime

    from fyralis.app.erp_synthetic_ingestion_capability import (
        erp_synthetic_broker_for_delivery_v1,
        erp_synthetic_raw_registration_v1,
    )
    from fyralis.app.raw_normalizer import RawNormalizerWorker, StaticRawNormalizerRegistry
    from fyralis.connectors.erp_synthetic.acquisition import erp_resource_partition_key_v1
    from fyralis.connectors.erp_synthetic.types import ErpBoundsV1, decode_page
    from fyralis.connectors.runtime import (
        AcquisitionLaneV1,
        DurableDeliveryReceiptV1,
        KafkaAdapterError,
        KafkaConfirmedPublisher,
        KafkaManualConsumer,
        KafkaNormalizationBroker,
        RawCaptureCommandV3,
        S3RawObjectStore,
        capture_raw_page_v3,
        provision_ingestion_topics_v1,
    )
    from tests.support.erp_capacity import prime_recorded_consumer
    from tests.support.erp_synthetic import ROOT, kafka_config, s3_config

    configuration = kafka_config()
    provision_ingestion_topics_v1(configuration)
    manifest = json.loads((ROOT / "semantic.manifest.json").read_bytes())
    entry = next(
        item
        for item in manifest["entries"]
        if item["company_id"] == "synthetic_company_a" and item["resource_kind"] == "parties"
    )
    page = decode_page(
        (ROOT / entry["path"]).read_bytes(),
        company_id=entry["company_id"],
        resource_kind="parties",
        cursor_before=entry["cursor_before"],
        installation_generation=1,
        bounds=ErpBoundsV1(),
    )
    publisher = KafkaConfirmedPublisher(configuration)
    consumer = None
    try:
        with S3RawObjectStore(s3_config()) as objects:
            command = RawCaptureCommandV3(
                tenant_id=entry["company_id"],
                source_instance_id="erp_synthetic:" + entry["company_id"],
                connector_installation_id="fabricated-observation",
                installation_generation=1,
                capture_id=entry["capture_id"],
                captured_at=datetime.fromisoformat(entry["captured_at"].replace("Z", "+00:00")),
                ingress_kind="erp_synthetic_poll",
                resource_kind="parties",
                resource_id="parties",
                stream_name="fyralis.v1.raw.erp_synthetic",
            )
            custody = capture_raw_page_v3(
                command,
                page,
                objects=objects,
                broker=publisher,
                partition_key=erp_resource_partition_key_v1(command, lane=AcquisitionLaneV1.LIVE),
            )
            consumer = KafkaManualConsumer(
                configuration,
                topics=("fyralis.v1.raw.erp_synthetic",),
                group_id="erp-readiness-" + uuid.uuid4().hex,
            )
            retained, startup_seconds = prime_recorded_consumer(consumer)
            first = retained.initial[0]
            assert (
                first.offset == custody.broker_receipt.offset
                and first.partition == custody.broker_receipt.partition
            )
            before = positions(consumer, ("fyralis.v1.raw.erp_synthetic",))
            assert sum(row["high"] for row in before) == 1
            assert all(row["committed"] in {-1001, 0} for row in before)
            with pytest.raises(KafkaAdapterError, match="does not match"):
                consumer.commit_durable(
                    DurableDeliveryReceiptV1(
                        stream_name=first.stream_name,
                        partition=first.partition,
                        offset=first.offset,
                        message_digest="0" * 64,
                        outcome="NO_ROUTE_COMPLETE",
                    )
                )
            worker = RawNormalizerWorker(
                retained,
                objects,
                KafkaNormalizationBroker(publisher),
                StaticRawNormalizerRegistry((erp_synthetic_raw_registration_v1(),)),
                broker_for_delivery=lambda delivery: erp_synthetic_broker_for_delivery_v1(
                    publisher, delivery, topic_partitions=configuration.topic_partitions
                ),
            )
            receipt = worker.process_one()
            assert receipt.raw_message_digest == hashlib.sha256(first.message).hexdigest()
            assert len(retained.commits) == 1 and not retained.initial
            after = positions(consumer, ("fyralis.v1.raw.erp_synthetic",))
            assert (
                next(row for row in after if row["partition"] == first.partition)["committed"]
                == first.offset + 1
            )
            proof = {
                "native_startup_seconds": startup_seconds,
                "first_delivery_processed_once": True,
                "premature_mismatched_commit_rejected": True,
                "confirmed_normalization_outputs": len(receipt.publish_receipts),
                "before": before,
                "after": after,
            }
            target = os.environ.get("FYRALIS_ERP_NATIVE_OBSERVATION_RECEIPT")
            if target:
                from pathlib import Path

                assert not Path(target).exists()
                Path(target).write_text(json.dumps(proof, sort_keys=True, indent=2) + "\n")
    finally:
        if consumer is not None:
            consumer.close()
        publisher.close()


def test_provider_snapshot_catches_up_without_synthesizing_count(monkeypatch):
    from tests.support.erp_private_topology import PrivateErpTopology

    topology = PrivateErpTopology.__new__(PrivateErpTopology)
    snapshots = iter(({"provider_reads": 3}, {"provider_reads": 4}))
    monkeypatch.setattr(topology, "provider_health", lambda: next(snapshots))
    observed = topology.wait_provider_reads(4)
    assert observed["provider_reads"] == 4 and observed["snapshot_catchup_seconds"] >= 0


def test_provider_snapshot_overcount_fails(monkeypatch):
    from tests.support.erp_private_topology import PrivateErpTopology

    topology = PrivateErpTopology.__new__(PrivateErpTopology)
    monkeypatch.setattr(topology, "provider_health", lambda: {"provider_reads": 5})
    with pytest.raises(AssertionError):
        topology.wait_provider_reads(4)


def test_provider_snapshot_timeout_fails(monkeypatch):
    from tests.support.erp_private_topology import PrivateErpTopology

    topology = PrivateErpTopology.__new__(PrivateErpTopology)
    monkeypatch.setattr(topology, "provider_health", lambda: {"provider_reads": 3})
    with pytest.raises(AssertionError, match="did not reach actual read count"):
        topology.wait_provider_reads(4)
