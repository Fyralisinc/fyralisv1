"""Actual encrypted provider-free corpus and both receipt-before-offset crash boundaries."""

import hashlib
import json
import os
import uuid
from collections import Counter
from pathlib import Path

import pytest

from fyralis.connectors.erp_synthetic import (
    ErpCloudExecutorV1,
    SyntheticCorpus,
    SyntheticErpService,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    PostgresAcquisitionState,
    S3RawObjectStore,
    provision_ingestion_topics_v1,
)
from tests.support.erp_synthetic import (
    NOW,
    ROOT,
    await_result,
    canonical_digest,
    canonical_rows,
    kafka_config,
    native_workers,
    register,
    s3_config,
)

pytestmark = pytest.mark.skipif(
    not os.environ.get("FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"),
    reason="isolated encrypted ERP infrastructure required; not qualification",
)


class InjectedCrash(RuntimeError):
    pass


class BeforeOffsetCommit:
    def __init__(self, consumer):
        self.consumer = consumer

    def poll(self):
        return self.consumer.poll()

    def commit(self, _):
        raise InjectedCrash("normalized confirmed; raw uncommitted")

    def commit_durable(self, _):
        raise InjectedCrash("canonical committed; normalized uncommitted")


def test_cloud_complete_corpus_and_both_native_offset_restarts(connection_factory):
    config = kafka_config()
    provision_ingestion_topics_v1(config)
    installations = register(connection_factory)
    corpus = SyntheticCorpus(ROOT / "semantic.manifest.json")
    by_company = {str(i.tenant_id): i for i in installations}
    state = PostgresAcquisitionState(connection_factory)
    group = "erp-phase2-" + uuid.uuid4().hex
    normalization = []
    durable = []
    wire_digests = []
    with S3RawObjectStore(s3_config()) as objects, SyntheticErpService(corpus) as service:
        publisher = KafkaConfirmedPublisher(config)
        try:
            # Each process starts fresh consumers over the same durable group positions.
            first = corpus.entries[0]
            current = by_company[first["company_id"]]
            executor = ErpCloudExecutorV1(
                state,
                current,
                first["company_id"],
                first["resource_kind"],
                service.endpoint,
                corpus,
                lambda: "fabricated-" + first["company_id"],
                objects,
                objects,
                publisher,
                lambda: NOW,
            )
            first_capture = executor.process_one()
            assert first_capture.cursor.cursor_version == 1
            with native_workers(
                connection_factory, installations, objects, publisher, group_prefix=group
            ) as pipeline:
                pipeline.raw_worker.consumer = BeforeOffsetCommit(pipeline.raw_consumer)
                with pytest.raises(InjectedCrash, match="raw uncommitted"):
                    await_result(pipeline.raw_worker.process_one)
            with native_workers(
                connection_factory, installations, objects, publisher, group_prefix=group
            ) as pipeline:
                recovered = await_result(pipeline.raw_worker.process_one)
                normalization.append(recovered)
                assert recovered.raw_offset == first_capture.receipt.broker_receipt.offset
                pipeline.canonical_worker.consumer = BeforeOffsetCommit(pipeline.canonical_consumer)
                with pytest.raises(InjectedCrash, match="normalized uncommitted"):
                    await_result(pipeline.canonical_worker.process_one)
                with connection_factory() as connection:
                    assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (
                        1,
                    )
            with native_workers(
                connection_factory, installations, objects, publisher, group_prefix=group
            ) as pipeline:
                # The first output was physically published twice; both durable deliveries converge.
                durable.extend(
                    await_result(pipeline.canonical_worker.process_one) for _ in range(2)
                )
                for entry in corpus.entries[1:]:
                    current = by_company[entry["company_id"]]
                    executor = ErpCloudExecutorV1(
                        state,
                        current,
                        entry["company_id"],
                        entry["resource_kind"],
                        service.endpoint,
                        corpus,
                        lambda company=entry["company_id"]: "fabricated-" + company,
                        objects,
                        objects,
                        publisher,
                        lambda: NOW,
                    )
                    captured = executor.process_one()
                    assert captured.receipt.page_digest == entry["raw_sha256"]
                    raw_receipt = await_result(pipeline.raw_worker.process_one)
                    normalization.append(raw_receipt)
                    assert len(raw_receipt.publish_receipts) == 1
                    if raw_receipt.outcome != "dlq":
                        durable.append(await_result(pipeline.canonical_worker.process_one))
                assert pipeline.raw_consumer.metrics().commits == 27
                from confluent_kafka import TopicPartition

                final_positions = []
                for consumer, topics in (
                    (pipeline.raw_consumer, ("fyralis.v1.raw.erp_synthetic",)),
                    (
                        pipeline.canonical_consumer,
                        ("fyralis.v1.normalized.erp_synthetic", "fyralis.v1.control.erp_synthetic"),
                    ),
                ):
                    for topic in topics:
                        for partition in range(config.topic_partitions):
                            position = TopicPartition(topic, partition)
                            low, high = consumer._consumer.get_watermark_offsets(
                                position, timeout=5
                            )
                            committed = consumer._consumer.committed([position], timeout=5)[
                                0
                            ].offset
                            assert low == 0
                            assert committed == high if high else committed in {-1001, 0}
                            final_positions.append(
                                {
                                    "topic": topic,
                                    "partition": partition,
                                    "high": high,
                                    "committed": committed,
                                }
                            )
            assert service.reads == 28
            with connection_factory() as connection:
                assert connection.execute(
                    "SELECT count(*) FROM evidence.source_items"
                ).fetchone() == (16,)
                assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (18,)
                assert connection.execute(
                    "SELECT count(*) FROM ingestion.normalized_delivery_receipts"
                ).fetchone() == (19,)
                assert connection.execute(
                    "SELECT count(*) FROM ingestion.pipeline_delivery_receipts"
                ).fetchone() == (8,)
            assert Counter(r.outcome for r in normalization) == {
                "normalized": 24,
                "control": 2,
                "dlq": 2,
            }
            assert Counter(o.outcome for o in durable) == {
                "EVIDENCE_STORED_PENDING_GROUNDING": 19,
                "AUTHORITY_TRANSITION_COMPLETE": 6,
                "CONTROL_COMPLETE": 2,
            }
            # Replay every exact retained raw coordinate without provider credentials or reads.
            from fyralis.connectors.erp_synthetic.normalization import (
                normalize_erp_synthetic_raw_page_v1,
            )
            from fyralis.connectors.runtime import (
                InMemoryNormalizationBroker,
                RawDeliveryV1,
                deliver_raw_message_v1,
            )
            from fyralis.connectors.runtime.types import raw_broker_message_bytes_v3
            from tests.support.erp_synthetic import QueueConsumer

            # Acquisition receipts retain the authoritative exact raw coordinates.
            for current in installations:
                for entry in (
                    e for e in corpus.entries if e["company_id"] == str(current.tenant_id)
                ):
                    attempt = state.capture_attempt(current, entry["capture_id"])
                    receipt = attempt.receipt
                    raw = raw_broker_message_bytes_v3(receipt)
                    delivery = RawDeliveryV1(
                        stream_name=receipt.stream_name,
                        partition=receipt.broker_receipt.partition,
                        offset=receipt.broker_receipt.offset,
                        message=raw,
                    )
                    results = []
                    for _ in range(2):
                        broker = InMemoryNormalizationBroker()
                        deliver_raw_message_v1(
                            delivery,
                            objects=objects,
                            broker=broker,
                            offsets=QueueConsumer([]),
                            normalizer=normalize_erp_synthetic_raw_page_v1,
                        )
                        results.append(broker.messages)
                    assert results[0] == results[1]
                    expected = next(
                        r
                        for r in normalization
                        if (r.raw_partition, r.raw_offset) == (delivery.partition, delivery.offset)
                    )
                    assert (
                        hashlib.sha256(results[0][0].payload).hexdigest()
                        == expected.publish_receipts[0].message_digest
                    )
                    wire_digests.append(
                        {
                            "capture_id": entry["capture_id"],
                            "raw_partition": delivery.partition,
                            "raw_offset": delivery.offset,
                            "output_sha256": expected.publish_receipts[0].message_digest,
                        }
                    )
            receipt_path = os.environ.get("FYRALIS_ERP_PHASE2_PROOF_RECEIPT")
            if receipt_path:
                proof = {
                    "schema_version": "erp-phase2-native-v1",
                    "semantic_manifest_sha256": hashlib.sha256(
                        (ROOT / "semantic.manifest.json").read_bytes()
                    ).hexdigest(),
                    "raw_pages": 28,
                    "provider_reads": service.reads,
                    "snapshot_items": 16,
                    "snapshot_revisions": 18,
                    "normalized_outputs": 24,
                    "controls": 2,
                    "dlqs": 2,
                    "raw_publish_before_offset_recovered": True,
                    "canonical_commit_before_offset_recovered": True,
                    "full_lineage_replay": wire_digests,
                    "final_broker_group_positions": final_positions,
                    "canonical_material_digest": canonical_digest(connection_factory),
                    "canonical_material_rows": canonical_rows(connection_factory),
                    "models_called": 0,
                    "qualification_boundary": "durable canonical custody pending grounding; release tested separately with completed-grounding fixture",
                }
                Path(receipt_path).write_text(json.dumps(proof, sort_keys=True, indent=2) + "\n")
        finally:
            publisher.close()
