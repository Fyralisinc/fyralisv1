from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from fyralis.app.document_projection_worker import (
    DocumentProjectionWorkerV1,
    StaticDocumentProjectionRegistryV1,
)
from fyralis.app.fireflies_documents import (
    FirefliesMeetingAnalysisProjectionService,
    FirefliesMeetingProjectionService,
)
from fyralis.app.fireflies_ingestion_capability import (
    FirefliesDocumentProjectorV1,
    fireflies_document_ingestion_capability_v1,
)
from fyralis.connectors.runtime import DurableDeliveryReceiptV1, RawCaptureMessageV3, RawDeliveryV1
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock
from fyralis.ingestion import (
    ProducerVersionsV1,
    deserialize_normalized_envelope,
)
from fyralis.objects import ObjectRegistry
from tests.connectors.test_document_source_replay import _case

NOW = datetime(2026, 11, 7, 12, tzinfo=UTC)
VERSIONS = ProducerVersionsV1(
    connector_version="fireflies-native-v1",
    parser_version="fireflies-document-v1",
    normalizer_version="fireflies-document-v1",
)


def test_fireflies_v3_raw_record_reaches_document_projection_worker(
    connection_factory,
) -> None:  # type: ignore[no-untyped-def]
    configuration, raw, legacy, _replay = _case("fireflies")
    message = RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id=legacy.tenant_id,
        source_instance_id=legacy.source_instance_id,
        connector_installation_id=legacy.connector_installation_id,
        installation_generation=legacy.installation_generation,
        capture_id=legacy.capture_id,
        captured_at=NOW,
        ingress_kind=legacy.ingress_kind,
        resource_kind=legacy.resource_kind,
        resource_id=legacy.resource_id,
        stream_name=legacy.stream_name,
        object_key=f"raw/v3/{'b' * 64}",
        object_content_digest=legacy.object_content_digest,
        object_content_length=legacy.object_content_length,
    )

    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(
        SourceDescriptor(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            descriptor_version=1,
            source_type="fireflies",
            semantic_role="source-grounded meeting transcript",
            authority_notes="enabled native Fireflies installation",
            freshness_notes="V3 captured transcript revision",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    objects = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(NOW))
    projector = FirefliesDocumentProjectorV1(
        FirefliesMeetingProjectionService(ledger, objects),
        FirefliesMeetingAnalysisProjectionService(ledger, objects),
    )

    capability = fireflies_document_ingestion_capability_v1(
        configuration=configuration,
        producer_versions=VERSIONS,
        legacy_normalized_at=lambda: (_ for _ in ()).throw(
            AssertionError("V3 normalization must use immutable capture time")
        ),
        projector=projector,
        current_configuration=lambda: configuration,
    )
    raw_delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.fireflies",
        partition=2,
        offset=41,
        message=message.model_dump_json().encode(),
    )
    outputs = capability.raw_normalizer.normalizer(message, raw, raw_delivery)
    assert len(outputs) == 2
    assert all(
        deserialize_normalized_envelope(output.payload).normalized_at == NOW
        for output in outputs
    )

    commits: list[DurableDeliveryReceiptV1] = []

    class Consumer:
        def __init__(self) -> None:
            self.remaining = [
                RawDeliveryV1(
                    stream_name="fyralis.v1.normalized.fireflies",
                    partition=2,
                    offset=index,
                    message=output.payload,
                )
                for index, output in enumerate(outputs)
            ]

        def poll(self) -> RawDeliveryV1 | None:
            return self.remaining.pop(0) if self.remaining else None

        def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
            commits.append(receipt)

    outcomes = DocumentProjectionWorkerV1(
        consumer=Consumer(),
        registry=StaticDocumentProjectionRegistryV1((capability.document_projection,)),
    ).run_bounded(max_messages=2)

    assert len(outcomes) == 2
    assert all(outcome.retrieval_ready for outcome in outcomes)
    assert sum(outcome.evidence_count for outcome in outcomes) > 0
    assert [receipt.outcome for receipt in commits] == ["DOCUMENT_PROJECTED"] * 2
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0] > 0


def test_fireflies_non_document_raw_records_complete_as_controls() -> None:
    configuration, raw, legacy, _replay = _case("fireflies")
    message = RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id=legacy.tenant_id,
        source_instance_id=legacy.source_instance_id,
        connector_installation_id=legacy.connector_installation_id,
        installation_generation=legacy.installation_generation,
        capture_id=legacy.capture_id,
        captured_at=NOW,
        ingress_kind="fireflies_poll",
        resource_kind="fireflies_transcript_index",
        resource_id="transcripts",
        stream_name=legacy.stream_name,
        object_key=f"raw/v3/{'c' * 64}",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )
    capability = fireflies_document_ingestion_capability_v1(
        configuration=configuration,
        producer_versions=VERSIONS,
        legacy_normalized_at=lambda: NOW,
        projector=lambda _envelope: (_ for _ in ()).throw(AssertionError("not a document")),
        current_configuration=lambda: configuration,
    )
    (output,) = capability.raw_normalizer.normalizer(
        message,
        raw,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.fireflies",
            partition=0,
            offset=0,
            message=message.model_dump_json().encode(),
        ),
    )

    assert output.stream_name == "fyralis.v1.control.fireflies"
