from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.jira_ingestion_capability import jira_v3_ingestion_capability
from fyralis.app.jira_installation_authority import (
    PostgresJiraInstallationAuthorityStore,
    jira_authority_digest_v1,
)
from fyralis.app.raw_normalizer import RawNormalizerWorker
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
    deserialize_raw_capture_message,
    ingestion_topic_v1,
)
from fyralis.evidence import EvidenceLedger, SourceDescriptor
from fyralis.foundation import AccessLabel, FrozenClock, SourceInstanceId, TenantId
from fyralis.ingestion import (
    IngestionCoordinator,
    ProducerVersionsV1,
    TrustedJiraAuthorityV1,
    TrustedJiraProjectAccessV1,
    TrustedSourceAuthorityV1,
    deserialize_normalized_envelope,
)

ROOT = Path(__file__).parents[2]
CAPTURED_AT = datetime(2026, 11, 3, 4, 5, 6, tzinfo=UTC)
FIXTURE = (
    (ROOT / "tests/connectors/fixtures/jira/trial_v2/issues_page_1.json").read_bytes().rstrip(b"\n")
)


class _RawConsumer:
    def __init__(self, delivery: RawDeliveryV1) -> None:
        self._delivery: RawDeliveryV1 | None = delivery
        self.commits: list[object] = []

    def poll(self) -> RawDeliveryV1 | None:
        delivery, self._delivery = self._delivery, None
        return delivery

    def commit(self, receipt: object) -> None:
        self.commits.append(receipt)


class _EvidenceConsumer:
    def __init__(self, delivery: RawDeliveryV1) -> None:
        self._delivery: RawDeliveryV1 | None = delivery
        self.commits: list[DurableDeliveryReceiptV1] = []

    def poll(self) -> RawDeliveryV1 | None:
        delivery, self._delivery = self._delivery, None
        return delivery

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
        self.commits.append(receipt)


def _authority() -> TrustedJiraAuthorityV1:
    tenant = TenantId("tenant-jira-v3")
    return TrustedJiraAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("jira:synthetic-v3"),
            connector_installation_id="jira-v3-installation",
            installation_generation=3,
            source_type="jira",
        ),
        allowed_project_ids=frozenset({"10001"}),
        accepted_project_access=(
            TrustedJiraProjectAccessV1(
                project_id="10001",
                access=AccessLabel(
                    tenant_id=tenant,
                    required_compartments=frozenset({"jira.project:10001"}),
                ),
            ),
        ),
        native_signal_type=None,
    )


def _descriptor() -> SourceDescriptor:
    value = SourceDescriptor.model_validate_json(
        (ROOT / "tests/ingestion/fixtures/jira/adapter_v1/source_descriptor.json").read_bytes(),
        strict=True,
    )
    return value.model_copy(
        update={
            "tenant_id": _authority().installation.tenant_id,
            "source_instance_id": _authority().installation.source_instance_id,
        }
    )


def seed_jira_v3_capability(connection_factory) -> None:
    """Persist and replay the fixture through the complete V3 canonical pipeline."""
    authority = _authority()
    trusted = authority.installation
    PostgresAcquisitionState(connection_factory).register_installation(
        AcquisitionInstallationV1(
            tenant_id=trusted.tenant_id,
            source_instance_id=trusted.source_instance_id,
            connector_installation_id=trusted.connector_installation_id,
            installation_generation=trusted.installation_generation,
            source_type="jira",
            authority_digest=jira_authority_digest_v1(authority),
            credential_reference="secret://synthetic/jira-v3",
            enabled=True,
        ),
        now=CAPTURED_AT,
    )
    authority_store = PostgresJiraInstallationAuthorityStore(connection_factory)
    authority_store.record(authority, recorded_at=CAPTURED_AT)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(CAPTURED_AT))
    descriptor = _descriptor()
    ledger.register_source(descriptor)
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: CAPTURED_AT)
    versions = ProducerVersionsV1(
        connector_version="jira-governed-v3",
        parser_version="jira-adf-v1",
        normalizer_version="jira-normalizer-v1",
    )
    capability = jira_v3_ingestion_capability(
        authority_store=authority_store,
        producer_versions=versions,
        descriptor_loader=lambda _authority: descriptor,
        coordinator=coordinator,
    )
    capabilities = StaticIngestionCapabilitiesV1((capability,))
    assert capabilities.sources == ("jira",)

    objects = InMemoryRawObjectStore()
    raw_broker = InMemoryRawBroker()
    command = RawCaptureCommandV3(
        tenant_id=trusted.tenant_id,
        source_instance_id=trusted.source_instance_id,
        connector_installation_id=trusted.connector_installation_id,
        installation_generation=trusted.installation_generation,
        capture_id="0123456789abcdef0123456789abcdef",
        captured_at=CAPTURED_AT,
        ingress_kind="jira_poll",
        resource_kind="jira_project_issues",
        resource_id="project/10001",
        stream_name=ingestion_topic_v1("raw", "jira"),
    )
    receipt = capture_raw_page_v3(
        command,
        SimpleNamespace(
            installation_generation=3,
            resource_kind="jira_project_issues",
            resource_id="project/10001",
            raw_response=FIXTURE,
            raw_digest=hashlib.sha256(FIXTURE).hexdigest(),
        ),
        objects=objects,
        broker=raw_broker,
    )
    delivery = RawDeliveryV1(
        stream_name=receipt.broker_receipt.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=raw_broker.messages[receipt.broker_receipt.offset],
    )
    consumer = _RawConsumer(delivery)
    normalized_broker = InMemoryNormalizationBroker()
    worker = RawNormalizerWorker(
        consumer=consumer,
        objects=objects,
        broker=normalized_broker,
        registry=capabilities.raw_normalizers(),
    )

    normalization_receipt = worker.process_one()

    assert normalization_receipt is not None
    assert len(consumer.commits) == 1
    assert len(normalized_broker.messages) == 1
    envelope = deserialize_normalized_envelope(normalized_broker.messages[0].payload)
    assert envelope.normalized_at == CAPTURED_AT
    assert envelope.raw_lineage.raw_object_key.startswith("raw/v3/")
    assert deserialize_raw_capture_message(delivery.message).captured_at == CAPTURED_AT

    normalized_delivery = RawDeliveryV1(
        stream_name=normalized_broker.messages[0].stream_name,
        partition=0,
        offset=11,
        message=normalized_broker.messages[0].payload,
    )
    evidence_consumer = _EvidenceConsumer(normalized_delivery)
    evidence_worker = EvidenceCoordinatorWorker(
        consumer=evidence_consumer,
        registry=capabilities.evidence_capabilities(),
        non_evidence_store=PostgresPipelineDeliveryStore(
            connection_factory, clock=lambda: CAPTURED_AT
        ),
        cluster_id="jira-v3-provider-free",
    )

    outcome = evidence_worker.process_one()

    assert outcome is not None
    assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert len(evidence_consumer.commits) == 1
    assert evidence_consumer.commits[0].outcome == "EVIDENCE_STORED_PENDING_GROUNDING"

    def heads():
        with connection_factory() as connection:
            installation = connection.execute(
                "SELECT connector_installation_id,installation_generation,active "
                "FROM ingestion.installation_authorization_heads"
            ).fetchall()
            scopes = connection.execute(
                "SELECT scope_kind,reference_namespace,reference_value,access_state,"
                "required_compartments FROM ingestion.scope_authorization_heads "
                "ORDER BY scope_kind,reference_value"
            ).fetchall()
            items = connection.execute(
                "SELECT source_item_key,lifecycle_state FROM ingestion.item_lifecycle_heads"
            ).fetchall()
            projects = connection.execute(
                "SELECT reference_namespace,reference_value,lifecycle_state "
                "FROM ingestion.primary_lifecycle_heads"
            ).fetchall()
        return installation, scopes, items, projects

    installed_heads = heads()
    item_key = envelope.root.payload.source_item_key
    assert installed_heads == (
        [(trusted.connector_installation_id, trusted.installation_generation, True)],
        [
            (
                "installation",
                "connector.installation.id",
                trusted.connector_installation_id,
                "allowed",
                [],
            ),
            ("item", "source.item.key", item_key, "allowed", ["jira.project:10001"]),
            ("primary", "jira.project.id", "10001", "allowed", ["jira.project:10001"]),
        ],
        [(item_key, "active")],
        [("jira.project.id", "10001", "active")],
    )

    restarted_consumer = _EvidenceConsumer(normalized_delivery)
    restarted = EvidenceCoordinatorWorker(
        consumer=restarted_consumer,
        registry=capabilities.evidence_capabilities(),
        non_evidence_store=PostgresPipelineDeliveryStore(
            connection_factory, clock=lambda: CAPTURED_AT
        ),
        cluster_id="jira-v3-provider-free",
    )
    assert restarted.process_one() == outcome
    assert restarted_consumer.commits == evidence_consumer.commits
    assert heads() == installed_heads


def test_jira_v3_capability_uses_captured_time_and_durable_authority(connection_factory) -> None:
    seed_jira_v3_capability(connection_factory)
