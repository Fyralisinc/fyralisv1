"""Opt-in concurrent all-source shared-backbone qualification.

This gate composes with the source-specific semantic suites.  It deliberately
uses a real parked redrive for every source so all seventeen sources exercise
the same object-store, raw Kafka, DLQ/control Kafka and PostgreSQL durability
paths concurrently without inventing a second source normalizer or canonical
writer.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaNormalizationBroker,
    KafkaRuntimeConfig,
    NormalizationDlqReasonV1,
    NormalizationDlqV1,
    RawCaptureCommandV1,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    capture_raw_page_v1,
    deserialize_raw_capture_message_v1,
    ingestion_topic_v1,
    provision_ingestion_topics_v1,
    redrive_raw_message_v1,
)
from fyralis.connectors.runtime.normalization import NormalizationRejected, deliver_raw_message_v1
from fyralis.evidence import SourceDescriptor
from fyralis.foundation import TenantId
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    TrustedJiraAuthorityV1,
)
from tests.connectors.test_jira_normalization_delivery import _authority
from tests.ingestion.test_coordinator_postgres import _descriptor

pytestmark = pytest.mark.skipif(
    os.environ.get("FYRALIS_MIXED_BACKBONE_INTEGRATION") != "1",
    reason="set FYRALIS_MIXED_BACKBONE_INTEGRATION=1 with disposable Kafka/RustFS/Postgres",
)

SOURCES = (
    "ashby",
    "aws",
    "discord",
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
)


class InjectedCrash(RuntimeError):
    pass


class CrashOnCommit:
    def __init__(self, consumer, *, durable: bool) -> None:  # type: ignore[no-untyped-def]
        self.consumer = consumer
        self.durable = durable

    def poll(self):  # type: ignore[no-untyped-def]
        return self.consumer.poll()

    def commit(self, _receipt) -> None:  # type: ignore[no-untyped-def]
        if self.durable:
            self.consumer.commit(_receipt)
            return
        raise InjectedCrash("normalization output published before raw offset commit")

    def commit_durable(self, _receipt) -> None:  # type: ignore[no-untyped-def]
        if not self.durable:
            self.consumer.commit_durable(_receipt)
            return
        raise InjectedCrash("PostgreSQL receipt stored before control offset commit")


def _until(operation):  # type: ignore[no-untyped-def]
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        value = operation()
        if value is not None:
            return value
    raise AssertionError("mixed-source delivery exceeded the bounded 60-second wait")


def _configuration() -> KafkaRuntimeConfig:
    return KafkaRuntimeConfig(
        bootstrap_servers=os.environ.get("FYRALIS_KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092"),
        client_id="fyralis-mixed-source-proof",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        poll_timeout_seconds=0.25,
        max_pending_deliveries=32,
    )


def _objects() -> S3RawObjectStore:
    return S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=os.environ.get("FYRALIS_LOCAL_RAW_BUCKET", "fyralis-v1-raw"),
            endpoint_url=os.environ.get("FYRALIS_BACKBONE_S3_ENDPOINT", "http://127.0.0.1:9000"),
            allow_insecure_http=True,
            region="us-east-1",
            retention_class="synthetic-mixed-backbone",
        )
    )


def _capture(source: str, index: int, run_id: str):
    raw = json.dumps(
        {"index": index, "qualification_run": run_id, "source": source},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    command = RawCaptureCommandV1(
        tenant_id=TenantId("tenant-mixed-source"),
        source_instance_id=f"{source}:provider-free",
        connector_installation_id=f"{source}-provider-free",
        installation_generation=1,
        capture_id=hashlib.sha256(f"{run_id}:{source}:{index}".encode()).hexdigest()[:32],
        ingress_kind="provider_free_mixed_qualification",
        stream_name=ingestion_topic_v1("raw", source),
    )
    objects = _objects()
    publisher = KafkaConfirmedPublisher(_configuration())
    try:
        receipt = capture_raw_page_v1(
            command,
            SimpleNamespace(
                installation_generation=1,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            ),
            objects=objects,
            broker=publisher,
        )
        assert objects.read(receipt.object_receipt.object_key) == raw
        return receipt
    finally:
        publisher.close()
        objects.close()


def _reject(_message, _raw_page, _delivery):  # type: ignore[no-untyped-def]
    raise NormalizationRejected(NormalizationDlqReasonV1.UNSUPPORTED_RESOURCE)


def _dummy_registry() -> StaticEvidenceCapabilityRegistry:
    def no_authority(_assertion: AuthorityAssertionV1) -> TrustedJiraAuthorityV1:
        return _authority()

    def no_coordinate(
        _delivery: NormalizedDeliveryV1,
        _authority_value: object,
        _descriptor_value: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        raise AssertionError("mixed redrive controls cannot invoke an Evidence adapter")

    return StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=no_authority,
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=no_coordinate,  # type: ignore[arg-type]
            ),
        )
    )


def test_concurrent_all_source_transport_restart_and_exact_durable_counts(
    connection_factory, tmp_path: Path
) -> None:
    per_source = int(os.environ.get("FYRALIS_MIXED_RECORDS_PER_SOURCE", "4"))
    assert 1 <= per_source <= 100
    total = len(SOURCES) * per_source
    run_id = uuid.uuid4().hex
    configuration = _configuration()
    provision_ingestion_topics_v1(configuration)

    # Concurrent native-side custody/publication is the contention boundary.
    with ThreadPoolExecutor(max_workers=8) as pool:
        captures = tuple(
            pool.map(
                lambda item: _capture(item[0], item[1], run_id),
                ((source, index) for source in SOURCES for index in range(per_source)),
            )
        )
    assert len(captures) == total
    assert len({item.object_receipt.object_key for item in captures}) == total

    group = f"mixed-{run_id}"
    raw_topics = tuple(ingestion_topic_v1("raw", source) for source in SOURCES)
    control_topics = tuple(ingestion_topic_v1("control", source) for source in SOURCES)
    objects = _objects()
    publisher = KafkaConfirmedPublisher(configuration)
    broker = KafkaNormalizationBroker(publisher)
    raw_consumer = KafkaManualConsumer(
        configuration,
        topics=raw_topics,
        group_id=group + "-raw",
        accepted_stages=("raw",),
    )
    try:
        # First publication is made durable, then its offset commit crashes.
        first = _until(raw_consumer.poll)
        with pytest.raises(InjectedCrash, match="raw offset"):
            deliver_raw_message_v1(
                first,
                objects=objects,
                broker=broker,
                offsets=CrashOnCommit(raw_consumer, durable=False),
                normalizer=_reject,
            )
        raw_consumer.close()
        raw_consumer = KafkaManualConsumer(
            configuration,
            topics=raw_topics,
            group_id=group + "-raw",
            accepted_stages=("raw",),
        )

        deliveries = []
        for _ in range(total):
            delivery = _until(raw_consumer.poll)
            message = deserialize_raw_capture_message_v1(delivery.message)
            receipt = deliver_raw_message_v1(
                delivery,
                objects=objects,
                broker=broker,
                offsets=raw_consumer,
                normalizer=_reject,
            )
            assert receipt.outcome == "dlq"
            prior = NormalizationDlqV1(
                raw_stream_name=delivery.stream_name,
                raw_partition=delivery.partition,
                raw_offset=delivery.offset,
                raw_message_digest=hashlib.sha256(delivery.message).hexdigest(),
                object_key=message.object_key,
                object_content_digest=message.object_content_digest,
                reason=NormalizationDlqReasonV1.UNSUPPORTED_RESOURCE,
                attempt_generation=1,
            )
            redrive = redrive_raw_message_v1(
                delivery,
                prior=prior,
                expected_attempt_generation=1,
                operator_id="provider-free-qualification",
                operator_reason="prove mixed-source parked redrive and control durability",
                max_attempt_generations=3,
                objects=objects,
                broker=broker,
                normalizer=_reject,
            )
            assert redrive.outcome == "parked"
            deliveries.append(delivery)
        assert len(deliveries) == total
        raw_metrics = raw_consumer.metrics()
        assert raw_metrics.commits == total and raw_metrics.pending_deliveries == 0

        cluster_id = "provider-free-mixed-" + run_id
        control_consumer = KafkaManualConsumer(
            configuration,
            topics=control_topics,
            group_id=group + "-control",
            accepted_stages=("control",),
        )

        def worker(consumer):  # type: ignore[no-untyped-def]
            return EvidenceCoordinatorWorker(
                consumer=consumer,
                registry=_dummy_registry(),
                non_evidence_store=PostgresPipelineDeliveryStore(
                    connection_factory, clock=lambda: datetime(2026, 11, 6, 12, tzinfo=UTC)
                ),
                cluster_id=cluster_id,
            )

        try:
            with pytest.raises(InjectedCrash, match="control offset"):
                _until(worker(CrashOnCommit(control_consumer, durable=True)).process_one)
            control_consumer.close()
            control_consumer = KafkaManualConsumer(
                configuration,
                topics=control_topics,
                group_id=group + "-control",
                accepted_stages=("control",),
            )
            outcomes = [_until(worker(control_consumer).process_one) for _ in range(total)]
            assert all(item.outcome == "CONTROL_COMPLETE" for item in outcomes)
            control_metrics = control_consumer.metrics()
            assert control_metrics.commits == total and control_metrics.pending_deliveries == 0
        finally:
            control_consumer.close()

        with connection_factory() as connection:
            rows = connection.execute(
                """
                SELECT stream_name, count(*)
                FROM ingestion.pipeline_delivery_receipts
                WHERE cluster_id = %s AND stage = 'control'
                GROUP BY stream_name ORDER BY stream_name
                """,
                (cluster_id,),
            ).fetchall()
        assert rows == [
            (ingestion_topic_v1("control", source), per_source) for source in sorted(SOURCES)
        ]

        receipt = {
            "canonical_semantics_proven_by": "individual_source_provider_free_gates",
            "cluster_id": cluster_id,
            "concurrent_publish_workers": 8,
            "control_receipts_by_source": {row[0].rsplit(".", 1)[1]: row[1] for row in rows},
            "mixed_shared_backbone_status": "passed",
            "object_custody_records": total,
            "raw_offset_restart_passed": True,
            "canonical_receipt_restart_passed": True,
            "records_per_source": per_source,
            "schema_version": "provider-free-mixed-source-backbone-v1",
            "source_count": len(SOURCES),
            "total_records": total,
            "telemetry": {
                "control_consumer": control_metrics.model_dump(mode="json"),
                "publisher": publisher.metrics().model_dump(mode="json"),
                "raw_consumer": raw_metrics.model_dump(mode="json"),
            },
        }
        output = os.environ.get("FYRALIS_MIXED_RECEIPT_PATH")
        if output:
            Path(output).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        else:
            (tmp_path / "mixed-source-backbone.json").write_text(
                json.dumps(receipt, indent=2, sort_keys=True) + "\n"
            )
    finally:
        raw_consumer.close()
        publisher.close()
        objects.close()
