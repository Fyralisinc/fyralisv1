from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest

from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.connectors.grafana import (
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaVerifiedWebhookV1,
    capture_grafana_raw_page_v1,
    capture_grafana_webhook_v1,
    grafana_authority_digest_v1,
    normalize_grafana_raw_capture_v1,
    trusted_grafana_authority_v1,
)
from fyralis.connectors.runtime import (
    DurableDeliveryReceiptV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationOutputKindV1,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    ProducerVersionsV1,
    TrustedGrafanaAuthorityV1,
    deserialize_normalized_envelope,
)
from tests.ingestion.test_grafana_adapter import NOW, _configuration, _descriptor

FIXTURES = Path(__file__).parent / "fixtures" / "grafana" / "normalization_v1"


def _versions() -> ProducerVersionsV1:
    return ProducerVersionsV1(
        connector_version="grafana-v1",
        parser_version="grafana-provider-v1",
        normalizer_version="grafana-normalizer-v1",
    )


def _delivery(configuration=None):
    current = configuration or _configuration()
    raw = (FIXTURES / "default_webhook.json").read_bytes()
    verified = GrafanaVerifiedWebhookV1(
        installation_generation=current.installation_generation,
        authority_digest=grafana_authority_digest_v1(current),
        ingress_request_id="request-governed",
        signature_timestamp=1_800_000_000,
        received_at_seconds=1_800_000_001,
        signed_payload_digest=hashlib.sha256(b"1800000000:" + raw).hexdigest(),
        delivery_identity_digest=hashlib.sha256(b"delivery:" + raw).hexdigest(),
        raw_body=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    receipt = capture_grafana_webhook_v1(
        current,
        verified,
        current_configuration=lambda: current,
        objects=objects,
        broker=broker,
    )
    delivery = RawDeliveryV1(
        stream_name=receipt.broker_receipt.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=broker.messages[0],
    )
    message = deserialize_raw_capture_message(delivery.message)
    return current, objects, delivery, message


def test_governed_webhook_normalizer_replays_exact_custody_into_stable_envelopes() -> None:
    configuration, objects, delivery, message = _delivery()
    raw_page = objects.read(message.object_key)

    first = normalize_grafana_raw_capture_v1(
        message,
        raw_page,
        delivery,
        configuration=configuration,
        producer_versions=_versions(),
        normalized_at=NOW,
    )
    restarted = normalize_grafana_raw_capture_v1(
        message,
        raw_page,
        delivery,
        configuration=configuration,
        producer_versions=_versions(),
        normalized_at=NOW,
    )

    assert restarted == first
    assert len(first) == 1
    assert first[0].kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE
    envelope = deserialize_normalized_envelope(first[0].payload)
    assert envelope.authority_assertion.source_type == "grafana"
    assert envelope.raw_lineage.raw_object_key == message.object_key
    assert envelope.raw_lineage.raw_content_digest == message.object_content_digest
    assert envelope.payload.source_item_key.startswith("grafana:alert:")


def test_governed_normalizer_rejects_authority_drift_before_projection() -> None:
    configuration, objects, delivery, message = _delivery()

    with pytest.raises(ValueError, match="authority"):
        normalize_grafana_raw_capture_v1(
            message,
            objects.read(message.object_key),
            delivery,
            configuration=configuration.model_copy(update={"installation_generation": 4}),
            producer_versions=_versions(),
            normalized_at=NOW,
        )


def test_configuration_capture_becomes_a_content_free_control_not_evidence(
    connection_factory,
) -> None:
    configuration = _configuration()
    raw = b'{"apiVersion":"folder.grafana.app/v1","items":[],"kind":"FolderList","metadata":{}}'
    page = GrafanaRawPageV1(
        installation_generation=configuration.installation_generation,
        authority_digest=grafana_authority_digest_v1(configuration),
        kind=GrafanaRawPageKindV1.FOLDERS,
        resource_id="folders",
        item_count=0,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    receipt = capture_grafana_raw_page_v1(
        configuration,
        page,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )
    delivery = RawDeliveryV1(
        stream_name=receipt.broker_receipt.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=broker.messages[0],
    )
    message = deserialize_raw_capture_message(delivery.message)

    outputs = normalize_grafana_raw_capture_v1(
        message,
        objects.read(message.object_key),
        delivery,
        configuration=configuration,
        producer_versions=_versions(),
        normalized_at=datetime(2026, 11, 3, 8, 0, tzinfo=UTC),
    )

    assert len(outputs) == 1
    assert outputs[0].kind is NormalizationOutputKindV1.CONTROL
    assert b"provider_response" not in outputs[0].payload
    assert b"grafana-configuration-custodied-v1" in outputs[0].payload
    assert message.object_key.encode() in outputs[0].payload
    consumer = _Consumer(
        [
            RawDeliveryV1(
                stream_name="fyralis.v1.control.grafana",
                partition=0,
                offset=0,
                message=outputs[0].payload,
            )
        ]
    )
    outcome = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=StaticEvidenceCapabilityRegistry(
            (_registration(connection_factory, configuration),)
        ),
        non_evidence_store=PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
        cluster_id="grafana-provider-free",
    ).process_one()
    assert outcome is not None and outcome.outcome == "CONTROL_COMPLETE"


class _Consumer:
    def __init__(self, deliveries: list[RawDeliveryV1]) -> None:
        self.deliveries = deliveries
        self.commits: list[DurableDeliveryReceiptV1] = []

    def poll(self) -> RawDeliveryV1 | None:
        return self.deliveries.pop(0) if self.deliveries else None

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
        self.commits.append(receipt)


def _registration(connection_factory, configuration) -> EvidenceCapabilityRegistrationV1:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        source_grounding_policy_version="grafana-occurrence-v1",
        accepted_normalizer_version="grafana-normalizer-v1",
    )

    def load_authority(_assertion: AuthorityAssertionV1) -> TrustedGrafanaAuthorityV1:
        return trusted_grafana_authority_v1(configuration)

    return EvidenceCapabilityRegistrationV1(
        source="grafana",
        accepted_normalizer_version="grafana-normalizer-v1",
        authority_loader=load_authority,
        descriptor_loader=lambda _authority: _descriptor(),
        coordinator=lambda delivery, authority, descriptor: coordinator.coordinate_grafana_v1(
            delivery,
            authority=cast(TrustedGrafanaAuthorityV1, authority),
            active_descriptor=descriptor,
        ),
    )


def test_shared_evidence_worker_accepts_grafana_and_restart_resumes_exact_receipt(
    connection_factory,
) -> None:
    configuration, objects, raw_delivery, message = _delivery()
    output = normalize_grafana_raw_capture_v1(
        message,
        objects.read(message.object_key),
        raw_delivery,
        configuration=configuration,
        producer_versions=_versions(),
        normalized_at=NOW,
    )[0]
    normalized = RawDeliveryV1(
        stream_name="fyralis.v1.normalized.grafana",
        partition=0,
        offset=0,
        message=output.payload,
    )
    registration = _registration(connection_factory, configuration)

    first_consumer = _Consumer([normalized])
    first = EvidenceCoordinatorWorker(
        consumer=first_consumer,
        registry=StaticEvidenceCapabilityRegistry((registration,)),
        non_evidence_store=PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
        cluster_id="grafana-provider-free",
    ).process_one()
    restarted_consumer = _Consumer([normalized])
    restarted = EvidenceCoordinatorWorker(
        consumer=restarted_consumer,
        registry=StaticEvidenceCapabilityRegistry((registration,)),
        non_evidence_store=PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
        cluster_id="grafana-provider-free",
    ).process_one()

    assert first is not None and first.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert restarted == first
    assert first_consumer.commits == restarted_consumer.commits
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == 1


@pytest.mark.parametrize("annotation", (False, True), ids=("signed_alert", "annotation_poll"))
def test_managed_v2_clock_replays_custody_while_v1_preserves_supplied_clock(annotation):
    from datetime import timedelta

    from fyralis.connectors.grafana import grafana_annotation_scope_resource_id_v1

    configuration, objects, delivery, message = _delivery()
    expected = datetime.fromtimestamp(1_800_000_001, tz=UTC)
    if annotation:
        raw = (FIXTURES / "annotations.json").read_bytes()
        page = GrafanaRawPageV1(
            installation_generation=configuration.installation_generation,
            authority_digest=grafana_authority_digest_v1(configuration),
            kind=GrafanaRawPageKindV1.ANNOTATIONS,
            resource_id=grafana_annotation_scope_resource_id_v1(configuration.annotation_scopes[0]),
            window_from_milliseconds=1_793_699_000_000,
            window_to_milliseconds=1_793_701_000_000,
            item_count=1,
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        )
        broker = InMemoryRawBroker()
        capture_grafana_raw_page_v1(
            configuration,
            page,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )
        message = deserialize_raw_capture_message(broker.messages[0])
        delivery = RawDeliveryV1(
            stream_name=message.stream_name, partition=0, offset=0, message=broker.messages[0]
        )
        expected = datetime.fromtimestamp(1_793_701_000, tz=UTC)
    outputs = {}
    for version in ("grafana-normalizer-v1", "grafana-normalizer-v2"):
        outputs[version] = []
        for supplied_clock in (NOW, NOW + timedelta(days=1)):
            output = normalize_grafana_raw_capture_v1(
                message,
                objects.read(message.object_key),
                delivery,
                configuration=configuration,
                producer_versions=_versions().model_copy(update={"normalizer_version": version}),
                normalized_at=supplied_clock,
            )
            envelope = deserialize_normalized_envelope(output[0].payload)
            assert envelope.root.normalized_at == (
                expected if version.endswith("v2") else supplied_clock
            )
            outputs[version].append(output)
    assert outputs["grafana-normalizer-v2"][0] == outputs["grafana-normalizer-v2"][1]
    assert outputs["grafana-normalizer-v1"][0] != outputs["grafana-normalizer-v1"][1]
