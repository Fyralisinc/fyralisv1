from __future__ import annotations

import hashlib
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import psycopg
import pytest

from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.connectors import (
    DurableDeliveryReceiptV1,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawDeliveryV1,
    ingestion_topic_v1,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaRuntimeConfig,
    provision_ingestion_topics_v1,
)
from fyralis.evidence import EvidenceLedger, SourceDescriptor
from fyralis.foundation import EvidenceId, FrozenClock
from fyralis.ingestion import (
    EvidenceStoredPendingGroundingV1,
    IngestionCoordinator,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    TrustedJiraAuthorityV1,
    deserialize_normalized_envelope,
)
from fyralis.ingestion.types import AuthorityAssertionV1
from tests.connectors.test_jira_normalization_delivery import _authority
from tests.ingestion.test_coordinator_postgres import _descriptor

ROOT = Path(__file__).parents[2]
NORMALIZED = (
    (
        ROOT
        / "tests"
        / "connectors"
        / "fixtures"
        / "jira"
        / "acquisition_v1"
        / "expected_normalized_page_1.json"
    )
    .read_bytes()
    .rstrip(b"\n")
)
NOW = datetime(2026, 9, 30, 12, 0, tzinfo=UTC)


class FakeConsumer:
    def __init__(self, deliveries: list[RawDeliveryV1]) -> None:
        self.deliveries = deliveries
        self.commits: list[DurableDeliveryReceiptV1] = []

    def poll(self) -> RawDeliveryV1 | None:
        return self.deliveries.pop(0) if self.deliveries else None

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
        self.commits.append(receipt)


def _delivery(
    payload: bytes = NORMALIZED,
    *,
    stage: str = "normalized",
    offset: int = 7,
) -> RawDeliveryV1:
    return RawDeliveryV1(
        stream_name=ingestion_topic_v1(stage, "jira"),
        partition=1,
        offset=offset,
        message=payload,
    )


def test_registry_reloads_authority_and_commits_only_durable_outcome() -> None:
    delivery = _delivery()
    consumer = FakeConsumer([delivery])
    loads: list[AuthorityAssertionV1] = []
    coordinates: list[tuple[TrustedJiraAuthorityV1, SourceDescriptor]] = []

    def load_authority(assertion: AuthorityAssertionV1) -> TrustedJiraAuthorityV1:
        loads.append(assertion)
        return _authority()

    def coordinate(
        _delivery_value: object,
        authority: object,
        descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        coordinates.append((cast(TrustedJiraAuthorityV1, authority), descriptor))
        return EvidenceStoredPendingGroundingV1(
            outcome="EVIDENCE_STORED_PENDING_GROUNDING",
            tenant_id=_authority().installation.tenant_id,
            command_id="evappend_v1_" + "a" * 64,
            evidence_id=EvidenceId("ev_01J00000000000000000000000"),
            candidate_digest="b" * 64,
            append_disposition="inserted_initial",
            semantic_route="assimilate",
            route_event_id="route-1",
            route_readiness_policy="source_ingestion_v1",
            grounding_work_id="ground-1",
            readiness_state="PENDING_GROUNDING",
            normalized_wire_digest=hashlib.sha256(NORMALIZED).hexdigest(),
            committed_at=NOW,
        )

    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=load_authority,
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=coordinate,
            ),
        )
    )
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=registry,
        non_evidence_store=cast(PostgresPipelineDeliveryStore, object()),
        cluster_id="cluster-a",
    )

    outcome = worker.process_one()

    assert outcome is not None
    assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert len(loads) == len(coordinates) == 1
    assert loads[0] == deserialize_normalized_envelope(NORMALIZED).authority_assertion
    assert consumer.commits == [
        DurableDeliveryReceiptV1(
            stream_name=delivery.stream_name,
            partition=delivery.partition,
            offset=delivery.offset,
            message_digest=hashlib.sha256(delivery.message).hexdigest(),
            outcome="EVIDENCE_STORED_PENDING_GROUNDING",
        )
    ]


def test_worker_does_not_commit_when_authority_reload_fails() -> None:
    consumer = FakeConsumer([_delivery()])

    def unavailable(_assertion: AuthorityAssertionV1) -> TrustedJiraAuthorityV1:
        raise RuntimeError("authority store unavailable")

    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=unavailable,
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=lambda *_args: pytest.fail("coordinator must not run"),
            ),
        )
    )
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=registry,
        non_evidence_store=cast(PostgresPipelineDeliveryStore, object()),
        cluster_id="cluster-a",
    )

    with pytest.raises(RuntimeError, match="authority store unavailable"):
        worker.process_one()

    assert consumer.commits == []


def test_control_and_malformed_normalized_are_durable_without_evidence(
    postgres_database_url: str, connection_factory
) -> None:
    control = (
        b'{"capture_id":"abc","reason":"empty_description","revision_key":"r1",'
        b'"schema_version":"jira-normalization-control-v1","source_item_key":"10001"}'
    )
    consumer = FakeConsumer(
        [
            _delivery(control, stage="control", offset=8),
            _delivery(b"not-json", offset=9),
        ]
    )
    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=lambda _assertion: _authority(),
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=lambda *_args: pytest.fail("coordinator must not run"),
            ),
        )
    )
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=registry,
        non_evidence_store=PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
        cluster_id="cluster-a",
    )

    control_outcome = worker.process_one()
    malformed_outcome = worker.process_one()

    assert control_outcome is not None and control_outcome.outcome == "CONTROL_COMPLETE"
    assert malformed_outcome is not None and malformed_outcome.outcome == "QUARANTINED"
    assert malformed_outcome.reason == "invalid_normalized_envelope"
    assert [receipt.outcome for receipt in consumer.commits] == [
        "CONTROL_COMPLETE",
        "QUARANTINED",
    ]
    with psycopg.connect(postgres_database_url) as connection:
        rows = connection.execute(
            """
            SELECT stage, outcome, reason FROM ingestion.pipeline_delivery_receipts
            ORDER BY offset_id
            """
        ).fetchall()
        evidence_count = connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0]
    assert rows == [
        ("control", "CONTROL_COMPLETE", None),
        ("normalized", "QUARANTINED", "invalid_normalized_envelope"),
    ]
    assert evidence_count == 0


def test_non_evidence_delivery_position_conflict_fails_closed(connection_factory) -> None:
    store = PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW)
    delivery = _delivery(b"not-json", offset=11)
    store.quarantine(delivery, cluster_id="cluster-a", reason="invalid_normalized_envelope")

    with pytest.raises(ValueError, match="different payload or outcome"):
        store.quarantine(
            delivery.model_copy(update={"message": b"different"}),
            cluster_id="cluster-a",
            reason="invalid_normalized_envelope",
        )


@pytest.mark.skipif(
    os.environ.get("FYRALIS_KAFKA_INTEGRATION") != "1",
    reason="set FYRALIS_KAFKA_INTEGRATION=1 with the disposable local broker",
)
def test_real_kafka_offset_follows_durable_evidence_custody(connection_factory) -> None:
    configuration = KafkaRuntimeConfig(
        bootstrap_servers=os.environ["FYRALIS_KAFKA_BOOTSTRAP_SERVERS"],
        client_id="fyralis-c6-integration",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        poll_timeout_seconds=1,
    )
    provision_ingestion_topics_v1(configuration)
    publisher = KafkaConfirmedPublisher(configuration)
    consumer = KafkaManualConsumer(
        configuration,
        topics=(ingestion_topic_v1("normalized", "jira"),),
        group_id=f"fyralis-c6-{uuid.uuid4().hex}",
        accepted_stages=("normalized", "control"),
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)

    def coordinate(
        delivery: object,
        authority: object,
        descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        return coordinator.coordinate_jira_v1(
            cast("NormalizedDeliveryV1", delivery),
            authority=cast(TrustedJiraAuthorityV1, authority),
            active_descriptor=descriptor,
        )

    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=lambda _assertion: _authority(),
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=coordinate,
            ),
        )
    )
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=registry,
        non_evidence_store=PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
        cluster_id="c6-disposable-kafka",
    )
    try:
        published = publisher.publish_output_confirmed(
            NormalizationOutputV1(
                stream_name=ingestion_topic_v1("normalized", "jira"),
                kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
                message_key="a" * 64,
                payload=NORMALIZED,
            )
        )
        result = None
        for _attempt in range(10):
            result = worker.process_one()
            if result is not None:
                break
        assert result is not None
        assert result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert consumer.metrics().commits == 1
        assert published.message_digest == hashlib.sha256(NORMALIZED).hexdigest()
    finally:
        consumer.close()
        publisher.close()
