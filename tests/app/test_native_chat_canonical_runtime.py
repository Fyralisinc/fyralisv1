from __future__ import annotations

import hashlib

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.app.native_chat_authority import NativeChatAuthorityObserverV1
from fyralis.connectors.discord.normalization import DiscordRawNormalizerV1
from fyralis.connectors.runtime import (
    DurableDeliveryReceiptV1,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.connectors.signal.normalization import SignalRawNormalizerV1
from fyralis.connectors.telegram.transport import TelegramRawNormalizerV1
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    IngestionCoordinator,
    TrustedNativeChatAuthorityV1,
    TrustedNativeChatReferenceV1,
    TrustedSourceAuthorityV1,
    deserialize_normalized_envelope,
)
from tests.connectors.test_chat_native_transport import NOW, VERSIONS, captured
from tests.connectors.test_discord_native_ingestion import FIXTURES as DISCORD_FIXTURES
from tests.connectors.test_signal_native_ingestion import raw as signal_raw
from tests.connectors.test_telegram_normalization import _bundle


def _semantic_output(source: str):  # type: ignore[no-untyped-def]
    if source == "signal":
        raw = signal_raw("incoming_message.json")
        native, _objects, delivery = captured(
            source,
            raw,
            ingress="signal_linked_device_event",
            resource_kind="signal_cli_receive_notification",
            resource_id=hashlib.sha256(raw).hexdigest(),
        )
        normalizer = SignalRawNormalizerV1(native, producer_versions=VERSIONS)
    elif source == "discord":
        raw = b"[" + (DISCORD_FIXTURES / "native_message.json").read_bytes() + b"]"
        native, _objects, delivery = captured(
            source,
            raw,
            ingress="discord_rest",
            resource_kind="channel_messages",
            resource_id="300000000000000003/start",
        )
        normalizer = DiscordRawNormalizerV1(native, producer_versions=VERSIONS)
    else:
        raw = _bundle()
        native, _objects, delivery = captured(
            source,
            raw,
            ingress="telegram_process",
            resource_kind="telegram_history_page",
            resource_id="account:900000001:chat:-100103:history",
        )
        normalizer = TelegramRawNormalizerV1(
            native,
            producer_versions=VERSIONS,
            normalized_at=NOW,
            collection_version=31,
        )
    outputs = normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)
    return native, next(item for item in outputs if item.stream_name.endswith(source))


@pytest.mark.parametrize("source", ["telegram", "discord", "signal"])
def test_actual_native_chat_snapshot_reaches_governed_postgres_canonical_state(
    source: str, connection_factory
) -> None:
    native, output = _semantic_output(source)
    envelope = deserialize_normalized_envelope(output.payload)
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    payload = envelope.root.payload
    claim = payload.primary_object_claim
    attributes = dict(payload.attributes)
    digest = attributes[f"{source}_authority_digest"]
    trusted = TrustedNativeChatAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=native.tenant_id,
            source_instance_id=native.source_instance_id,
            connector_installation_id=native.connector_installation_id,
            installation_generation=native.installation_generation,
            source_type=source,
        ),
        authority_digest=digest,
        accepted_references=(
            TrustedNativeChatReferenceV1(
                reference_namespace=claim.reference_namespace,
                reference_value=claim.reference_value,
                access=AccessLabel(
                    tenant_id=payload.access_assertion.tenant_id,
                    required_compartments=payload.access_assertion.required_compartments,
                ),
            ),
        ),
    )
    descriptor = SourceDescriptor(
        tenant_id=native.tenant_id,
        source_instance_id=native.source_instance_id,
        source_type=source,
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        descriptor_version=1,
        semantic_role=f"selected {source} conversation message",
        authority_notes="provider-free actual native snapshot",
        freshness_notes="provider-free fixture",
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(descriptor)
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        accepted_normalizer_version=VERSIONS.normalizer_version,
    )
    authorization = AuthorizationCoordinator(connection_factory)
    observer = NativeChatAuthorityObserverV1(authorization)
    commits: list[DurableDeliveryReceiptV1] = []
    normalized_delivery = RawDeliveryV1(
        stream_name=f"fyralis.v1.normalized.{source}",
        partition=0,
        offset=7,
        message=output.payload,
    )

    class Consumer:
        def __init__(self) -> None:
            self.remaining = [normalized_delivery]

        def poll(self):  # type: ignore[no-untyped-def]
            return self.remaining.pop() if self.remaining else None

        def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
            commits.append(receipt)

    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source=source,
                accepted_normalizer_version=VERSIONS.normalizer_version,
                authority_loader=lambda _assertion: trusted,
                descriptor_loader=lambda _authority: descriptor,
                coordinator=lambda delivery, authority, active_descriptor: (
                    coordinator.coordinate_native_chat_v1(
                        delivery,
                        authority=authority,  # type: ignore[arg-type]
                        active_descriptor=active_descriptor,
                    )
                ),
                authority_observer=lambda value, authority: observer(
                    value, authority  # type: ignore[arg-type]
                ),
            ),
        )
    )
    outcome = EvidenceCoordinatorWorker(
        consumer=Consumer(),
        registry=registry,
        non_evidence_store=PostgresPipelineDeliveryStore(
            connection_factory, clock=lambda: NOW
        ),
        cluster_id="native-chat-canonical-runtime",
    ).process_one()

    assert outcome is not None and outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert commits[0].outcome == outcome.outcome
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == 1
        assert connection.execute(
            "SELECT lifecycle_state FROM ingestion.item_lifecycle_heads"
        ).fetchone() == ("active",)
