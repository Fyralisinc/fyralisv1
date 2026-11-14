from __future__ import annotations

import hashlib
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.app.commands import RuntimeRole
from fyralis.app.github_ingestion_capability import github_v3_ingestion_capability
from fyralis.app.github_installation_authority import (
    PostgresGitHubInstallationAuthorityStore,
    github_authority_digest_v1,
    trusted_github_authority_v1,
)
from fyralis.app.ingestion_composition import (
    StaticIngestionCapabilitiesV1,
    compose_evidence_coordinator_role_process,
    compose_raw_normalizer_role_process,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    DurableDeliveryReceiptV1,
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
    ingestion_topic_v1,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock
from fyralis.ingestion import (
    IngestionCoordinator,
    ProducerVersionsV1,
    deserialize_normalized_envelope,
)
from tests.connectors.test_github_acquisition_runtime import authority

ROOT = Path(__file__).parents[2]
CAPTURED_AT = datetime(2026, 11, 3, 15, 30, tzinfo=UTC)
FIXTURE = (ROOT / "tests/connectors/fixtures/github/normalization_v1/work_items.json").read_bytes()


class _RawConsumer:
    def __init__(self, delivery: RawDeliveryV1, *, fail_commit: bool = False) -> None:
        self.delivery: RawDeliveryV1 | None = delivery
        self.commits: list[object] = []
        self.fail_commit = fail_commit

    def poll(self) -> RawDeliveryV1 | None:
        delivery, self.delivery = self.delivery, None
        return delivery

    def commit(self, receipt: object) -> None:
        if self.fail_commit:
            raise RuntimeError("synthetic raw offset commit failed")
        self.commits.append(receipt)


class _EvidenceConsumer:
    def __init__(self, delivery: RawDeliveryV1, *, fail_commit: bool = False) -> None:
        self.delivery: RawDeliveryV1 | None = delivery
        self.commits: list[DurableDeliveryReceiptV1] = []
        self.fail_commit = fail_commit

    def poll(self) -> RawDeliveryV1 | None:
        delivery, self.delivery = self.delivery, None
        return delivery

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
        if self.fail_commit:
            raise RuntimeError("synthetic normalized offset commit failed")
        self.commits.append(receipt)


def _environment(role: RuntimeRole, *, database_connections: int) -> dict[str, str]:
    return {
        "FYRALIS_ROLE": role.value,
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": "true",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": str(database_connections),
    }


@pytest.mark.parametrize(
    "real_transports",
    [
        False,
        pytest.param(
            True,
            marks=pytest.mark.skipif(
                os.environ.get("FYRALIS_GITHUB_TRANSPORT_QUALIFICATION") != "1",
                reason="opt in to disposable GitHub transport qualification",
            ),
        ),
    ],
)
def test_github_v3_capability_restarts_both_composed_roles_without_duplicate_state(
    connection_factory,
    request,
    real_transports,
) -> None:
    source = authority()
    installation = AcquisitionInstallationV1(
        tenant_id=source.tenant_id,
        source_instance_id=source.source_instance_id,
        connector_installation_id=source.connector_installation_id,
        installation_generation=source.installation_generation,
        source_type="github",
        authority_digest=github_authority_digest_v1(source),
        credential_reference="secret://synthetic/github/installation-token",
        enabled=True,
    )
    PostgresAcquisitionState(connection_factory).register_installation(
        installation, now=CAPTURED_AT
    )
    store = PostgresGitHubInstallationAuthorityStore(connection_factory)
    store.record(source, recorded_at=CAPTURED_AT)
    trusted = trusted_github_authority_v1(source)
    descriptor = SourceDescriptor(
        tenant_id=source.tenant_id,
        source_instance_id=source.source_instance_id,
        descriptor_version=1,
        source_type="github",
        semantic_role="attributed GitHub work record",
        authority_notes="authoritative only for normalized GitHub work projections",
        freshness_notes="provider-free fixture; no live freshness claim",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(CAPTURED_AT))
    ledger.register_source(descriptor)
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: CAPTURED_AT,
        accepted_normalizer_version="github-normalizer-v1",
    )
    versions = ProducerVersionsV1(
        connector_version="github-governed-v3",
        parser_version="github-work-v1",
        normalizer_version="github-normalizer-v1",
    )
    capability = github_v3_ingestion_capability(
        authority_store=store,
        producer_versions=versions,
        descriptor_loader=lambda _authority: descriptor,
        coordinator=coordinator,
    )
    capabilities = StaticIngestionCapabilitiesV1((capability,))
    assert capabilities.sources == ("github",)

    objects = InMemoryRawObjectStore()
    raw_broker = InMemoryRawBroker()
    transport = None
    if real_transports:
        transport = _real_github_transports(request)
        objects, raw_broker = transport[0], transport[1]
    receipt = capture_raw_page_v3(
        RawCaptureCommandV3(
            tenant_id=source.tenant_id,
            source_instance_id=source.source_instance_id,
            connector_installation_id=source.connector_installation_id,
            installation_generation=source.installation_generation,
            capture_id="0123456789abcdef0123456789abcdef",
            captured_at=CAPTURED_AT,
            ingress_kind="github_poll",
            resource_kind="github_work_items",
            resource_id="repository/501/work_items/none",
            stream_name=ingestion_topic_v1("raw", "github"),
        ),
        SimpleNamespace(
            installation_generation=source.installation_generation,
            resource_kind="github_work_items",
            resource_id="repository/501/work_items/none",
            raw_response=FIXTURE,
            raw_digest=hashlib.sha256(FIXTURE).hexdigest(),
        ),
        objects=objects,
        broker=raw_broker,
    )
    assert objects.read(receipt.object_receipt.object_key) == FIXTURE
    delivery = RawDeliveryV1(
        stream_name=receipt.broker_receipt.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=raw_broker.messages[receipt.broker_receipt.offset],
    )
    normalized = InMemoryNormalizationBroker()
    if transport is not None:
        normalized = transport[2]
    raw_close_count = 0

    def close_raw() -> None:
        nonlocal raw_close_count
        raw_close_count += 1

    failed_raw_consumer = _RawConsumer(delivery, fail_commit=True)
    failed_raw_process = compose_raw_normalizer_role_process(
        _environment(RuntimeRole.RAW_NORMALIZER, database_connections=1),
        capabilities=capabilities,
        consumer=failed_raw_consumer,
        objects=objects,
        broker=normalized,
        shutdown_requested=lambda: False,
        idle_wait=lambda: None,
        readiness=lambda: True,
        close=close_raw,
    )

    with pytest.raises(RuntimeError, match="synthetic raw offset commit failed"):
        failed_raw_process.run()

    assert failed_raw_consumer.commits == []
    assert len(normalized.messages) == 4
    assert raw_close_count == 1

    raw_consumer = _RawConsumer(delivery)
    restarted_raw_process = compose_raw_normalizer_role_process(
        _environment(RuntimeRole.RAW_NORMALIZER, database_connections=1),
        capabilities=capabilities,
        consumer=raw_consumer,
        objects=objects,
        broker=normalized,
        shutdown_requested=lambda: bool(raw_consumer.commits),
        idle_wait=lambda: None,
        readiness=lambda: True,
        close=close_raw,
    )

    restarted_raw_process.run()

    assert len(raw_consumer.commits) == 1
    assert len(normalized.messages) == (8 if real_transports else 4)
    assert normalized.publish_count == (8 if real_transports else 4)
    if real_transports:
        assert normalized.messages[:4] == normalized.messages[4:]
    assert raw_close_count == 2
    envelope = deserialize_normalized_envelope(normalized.messages[0].payload)
    assert envelope.normalized_at == CAPTURED_AT
    assert envelope.root.payload.access_assertion.required_compartments == frozenset(
        {"github.repository:501"}
    )

    normalized_delivery = RawDeliveryV1(
        stream_name=normalized.messages[0].stream_name,
        partition=0,
        offset=17,
        message=normalized.messages[0].payload,
    )
    if transport is not None:
        normalized_delivery = transport[2].deliveries[0]
    evidence_close_count = 0

    def close_evidence() -> None:
        nonlocal evidence_close_count
        evidence_close_count += 1

    failed_evidence_consumer = _EvidenceConsumer(normalized_delivery, fail_commit=True)
    failed_evidence_process = compose_evidence_coordinator_role_process(
        _environment(RuntimeRole.EVIDENCE_COORDINATOR, database_connections=1),
        capabilities=capabilities,
        consumer=failed_evidence_consumer,
        connect=connection_factory,
        clock=lambda: CAPTURED_AT,
        cluster_id="github-v3-provider-free",
        shutdown_requested=lambda: False,
        idle_wait=lambda: None,
        readiness=lambda: True,
        close=close_evidence,
    )

    with pytest.raises(RuntimeError, match="synthetic normalized offset commit failed"):
        failed_evidence_process.run()

    assert failed_evidence_consumer.commits == []
    assert evidence_close_count == 1
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM evidence.append_receipts").fetchone() == (
            1,
        )

    replay_delivery = normalized_delivery if transport is None else transport[2].deliveries[4]
    evidence_consumer = _EvidenceConsumer(replay_delivery)
    restarted_evidence_process = compose_evidence_coordinator_role_process(
        _environment(RuntimeRole.EVIDENCE_COORDINATOR, database_connections=1),
        capabilities=capabilities,
        consumer=evidence_consumer,
        connect=connection_factory,
        clock=lambda: CAPTURED_AT,
        cluster_id="github-v3-provider-free",
        shutdown_requested=lambda: bool(evidence_consumer.commits),
        idle_wait=lambda: None,
        readiness=lambda: True,
        close=close_evidence,
    )

    restarted_evidence_process.run()

    assert evidence_consumer.commits[0].outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert trusted.installation.active is True
    assert evidence_close_count == 2
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM evidence.append_receipts").fetchone() == (
            1,
        )


def _real_github_transports(request):  # type: ignore[no-untyped-def]
    """Read actual broker bytes back at acknowledged offsets; never use a publisher echo."""
    from confluent_kafka import Consumer, TopicPartition

    from fyralis.connectors.runtime import (
        KafkaConfirmedPublisher,
        KafkaNormalizationBroker,
        KafkaRuntimeConfig,
        S3RawObjectStore,
        S3RawObjectStoreConfig,
        provision_ingestion_topics_v1,
    )

    config = KafkaRuntimeConfig(
        bootstrap_servers="127.0.0.1:9092",
        client_id="github-qualification",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
    )
    provision_ingestion_topics_v1(config)
    publisher = KafkaConfirmedPublisher(config)
    request.addfinalizer(publisher.close)
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket="fyralis-v1-raw",
            endpoint_url="http://127.0.0.1:9000",
            allow_insecure_http=True,
            region="us-east-1",
            retention_class="raw-30d",
        )
    )
    request.addfinalizer(objects.close)

    def read_at(receipt):  # type: ignore[no-untyped-def]
        consumer = Consumer(
            {
                "bootstrap.servers": "127.0.0.1:9092",
                "group.id": "github-qualification-" + uuid.uuid4().hex,
                "enable.auto.commit": False,
            }
        )
        try:
            consumer.assign(
                [TopicPartition(receipt.stream_name, receipt.partition, receipt.offset)]
            )
            message = consumer.poll(15)
            assert message is not None and message.error() is None
            assert message.offset() == receipt.offset
            return RawDeliveryV1(
                stream_name=receipt.stream_name,
                partition=receipt.partition,
                offset=receipt.offset,
                message=message.value(),
            )
        finally:
            consumer.close()

    class Raw:
        def __init__(self):  # type: ignore[no-untyped-def]
            self.messages = {}

        def publish_confirmed(self, **values):  # type: ignore[no-untyped-def]
            receipt = publisher.publish_confirmed(**values)
            self.messages[receipt.offset] = read_at(receipt).message
            return receipt

    class Normalized:
        def __init__(self):  # type: ignore[no-untyped-def]
            self.messages = []
            self.deliveries = []
            self.publish_count = 0
            self.broker = KafkaNormalizationBroker(publisher)

        def publish_confirmed(self, output):  # type: ignore[no-untyped-def]
            receipt = self.broker.publish_confirmed(output)
            self.messages.append(output)
            self.deliveries.append(read_at(receipt))
            self.publish_count += 1
            return receipt

    return objects, Raw(), Normalized()
