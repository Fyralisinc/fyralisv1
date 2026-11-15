from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.app.slack_ingestion_capability import slack_v3_ingestion_capability
from fyralis.app.slack_installation_authority import (
    PostgresSlackInstallationAuthorityStore,
    slack_authority_digest_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    DurableDeliveryReceiptV1,
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureCommandV3,
    RawCaptureMessageV2,
    RawDeliveryV1,
    capture_raw_page_v3,
    deserialize_raw_capture_message,
    ingestion_topic_v1,
)
from fyralis.connectors.slack import SlackInstallationAuthorityV1, SlackTrustedChannelV1
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.ingestion import (
    IngestionCoordinator,
    ItemLifecycleTransitionEnvelopeV1,
    ItemLifecycleTransitionKindV1,
    ItemLifecycleTransitionPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    deserialize_normalized_envelope,
    serialize_normalized_envelope_v1,
)

ROOT = Path(__file__).parents[2]
CAPTURED_AT = datetime(2026, 11, 3, 5, 6, 7, tzinfo=UTC)
FIXTURE = (ROOT / "tests/connectors/fixtures/slack/trial_v1/history_page_2.json").read_bytes()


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


def _authority() -> SlackInstallationAuthorityV1:
    return SlackInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-slack-v3",
        source_instance_id="slack:synthetic-v3",
        connector_installation_id="slack-v3-installation",
        installation_generation=3,
        workspace_id="T-SYNTHETIC",
        approved_history_start=datetime(2024, 1, 1, tzinfo=UTC),
        public_channels=(
            SlackTrustedChannelV1(
                channel_id="C-ALLOWED",
                display_name="synthetic-release",
                access=AccessLabel(
                    tenant_id="tenant-slack-v3",
                    required_compartments=frozenset({"slack.channel:C-ALLOWED"}),
                ),
            ),
        ),
    )


def _descriptor() -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id="tenant-slack-v3",
        source_instance_id="slack:synthetic-v3",
        source_type="slack",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        descriptor_version=1,
        semantic_role="attributed Slack message",
        authority_notes="authoritative only for the selected conversation",
        freshness_notes="provider-free fixture; no live freshness claim",
    )


def seed_slack_v3_capability(
    connection_factory,
    *,
    file_capture: bool = False,
    installation_generation: int = 3,
    authority_connect=None,
):
    """Persist a V3 snapshot and replay, before any lifecycle-control mutation."""
    fixture = b"Synthetic selected-channel document." if file_capture else FIXTURE
    resource_kind = "slack_message_file" if file_capture else "slack_channel_history"
    resource_id = (
        "file/C-ALLOWED/1790869700.000000/F-SYNTHETIC/window/1790869800000000/1790870400000000"
        if file_capture
        else "channel/C-ALLOWED/history"
    )
    ingress_kind = "slack_file" if file_capture else "slack_poll"
    authority = _authority().model_copy(update={"installation_generation": installation_generation})
    installation = AcquisitionInstallationV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="slack",
        authority_digest=slack_authority_digest_v1(authority),
        credential_reference="secret://synthetic/slack-v3",
        enabled=True,
    )
    PostgresAcquisitionState(connection_factory).register_installation(
        installation, now=CAPTURED_AT
    )
    authority_store = PostgresSlackInstallationAuthorityStore(connection_factory)
    authority_store.record(authority, recorded_at=CAPTURED_AT)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(CAPTURED_AT))
    descriptor = _descriptor()
    ledger.register_source(descriptor)
    capability = slack_v3_ingestion_capability(
        authority_connect=authority_connect,
        authority_store=authority_store,
        descriptor_loader=lambda _authority: descriptor,
        coordinator=IngestionCoordinator(
            connection_factory,
            ledger,
            clock=lambda: CAPTURED_AT,
            accepted_normalizer_version="slack-governed-v1",
        ),
    )
    capabilities = StaticIngestionCapabilitiesV1((capability,))
    assert capabilities.sources == ("slack",)

    legacy = RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id="0" * 32,
        ingress_kind=ingress_kind,
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name=ingestion_topic_v1("raw", "slack"),
        object_key=f"raw/v2/{'0' * 64}",
        object_content_digest=hashlib.sha256(fixture).hexdigest(),
        object_content_length=len(fixture),
    )
    with pytest.raises(ValueError, match="requires raw capture V3"):
        capability.raw_normalizer.normalizer(
            legacy,
            fixture,
            RawDeliveryV1(
                stream_name=legacy.stream_name,
                partition=0,
                offset=0,
                message=legacy.model_dump_json().encode(),
            ),
        )

    objects = InMemoryRawObjectStore()
    raw_broker = InMemoryRawBroker()
    command = RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id="1234567890abcdef1234567890abcdef",
        captured_at=CAPTURED_AT,
        ingress_kind=ingress_kind,
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name=ingestion_topic_v1("raw", "slack"),
    )
    receipt = capture_raw_page_v3(
        command,
        SimpleNamespace(
            installation_generation=installation_generation,
            resource_kind=resource_kind,
            resource_id=resource_id,
            raw_response=fixture,
            raw_digest=hashlib.sha256(fixture).hexdigest(),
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
    raw_consumer = _RawConsumer(delivery)
    normalized_broker = InMemoryNormalizationBroker()
    raw_worker = RawNormalizerWorker(
        consumer=raw_consumer,
        objects=objects,
        broker=normalized_broker,
        registry=capabilities.raw_normalizers(),
    )

    assert raw_worker.process_one() is not None
    assert len(raw_consumer.commits) == 1
    assert len(normalized_broker.messages) == 1
    envelope = deserialize_normalized_envelope(normalized_broker.messages[0].payload)
    assert envelope.normalized_at == CAPTURED_AT
    assert envelope.producer_versions.normalizer_version == "slack-governed-v1"
    assert envelope.raw_lineage.raw_object_key.startswith("raw/v3/")
    assert deserialize_raw_capture_message(delivery.message).captured_at == CAPTURED_AT

    normalized_delivery = RawDeliveryV1(
        stream_name=normalized_broker.messages[0].stream_name,
        partition=0,
        offset=12 + installation_generation - 3,
        message=normalized_broker.messages[0].payload,
    )
    evidence_consumer = _EvidenceConsumer(normalized_delivery)
    evidence_worker = EvidenceCoordinatorWorker(
        consumer=evidence_consumer,
        registry=capabilities.evidence_capabilities(),
        non_evidence_store=PostgresPipelineDeliveryStore(
            connection_factory, clock=lambda: CAPTURED_AT
        ),
        cluster_id="slack-v3-provider-free",
    )

    outcome = evidence_worker.process_one()

    assert outcome is not None
    assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING", outcome
    assert evidence_consumer.commits[0].outcome == "EVIDENCE_STORED_PENDING_GROUNDING"

    restarted_consumer = _EvidenceConsumer(normalized_delivery)
    restarted = EvidenceCoordinatorWorker(
        consumer=restarted_consumer,
        registry=capabilities.evidence_capabilities(),
        non_evidence_store=PostgresPipelineDeliveryStore(
            connection_factory, clock=lambda: CAPTURED_AT
        ),
        cluster_id="slack-v3-provider-free",
    )
    assert restarted.process_one() == outcome
    assert restarted_consumer.commits == evidence_consumer.commits

    with connection_factory() as connection:
        scopes = connection.execute(
            "SELECT scope_kind, reference_value, required_compartments "
            "FROM ingestion.scope_authorization_heads WHERE tenant_id=%s",
            ("tenant-slack-v3",),
        ).fetchall()
    assert {row[0] for row in scopes} == {"installation", "primary", "item"}
    item_scope = next(row for row in scopes if row[0] == "item")
    assert item_scope[1] == envelope.root.payload.source_item_key
    assert set(item_scope[2]) == {"slack.channel:C-ALLOWED"}

    return capabilities, envelope, normalized_delivery


@pytest.mark.parametrize("file_capture", [False, True])
def test_slack_v3_capability_uses_captured_time_and_durable_authority(
    connection_factory, file_capture: bool
) -> None:
    capabilities, envelope, normalized_delivery = seed_slack_v3_capability(
        connection_factory, file_capture=file_capture
    )
    snapshot = envelope.root
    deletion = NormalizedEnvelopeV1(
        ItemLifecycleTransitionEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.ITEM_LIFECYCLE_TRANSITION,
            authority_assertion=snapshot.authority_assertion,
            raw_lineage=snapshot.raw_lineage,
            producer_versions=snapshot.producer_versions,
            command_domain="fyralis.evidence.lifecycle.v1",
            command_id_assertion="slack_control_v1_" + "c" * 64,
            normalized_at=CAPTURED_AT,
            payload=ItemLifecycleTransitionPayloadV1(
                source_item_key=snapshot.payload.source_item_key,
                transition_kind=ItemLifecycleTransitionKindV1.DELETED,
                authority_version=snapshot.payload.revision_order + 2,
                destination_primary_object_claim=None,
            ),
        )
    )
    control_consumer = _EvidenceConsumer(
        normalized_delivery.model_copy(
            update={
                "offset": 13,
                "message": serialize_normalized_envelope_v1(deletion),
            }
        )
    )
    control_worker = EvidenceCoordinatorWorker(
        consumer=control_consumer,
        registry=capabilities.evidence_capabilities(),
        non_evidence_store=PostgresPipelineDeliveryStore(
            connection_factory, clock=lambda: CAPTURED_AT
        ),
        cluster_id="slack-v3-provider-free",
    )
    assert control_worker.process_one().outcome == "AUTHORITY_TRANSITION_COMPLETE"
    with connection_factory() as connection:
        lifecycle = connection.execute(
            "SELECT lifecycle_state FROM ingestion.item_lifecycle_heads "
            "WHERE tenant_id=%s AND source_item_key=%s",
            ("tenant-slack-v3", snapshot.payload.source_item_key),
        ).fetchone()
    assert lifecycle == ("deleted",)
