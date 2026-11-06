from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from psycopg import Connection

from fyralis.app.discord_ingestion_capability import discord_v3_ingestion_capability
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.connectors.discord import (
    DISCORD_NATIVE_INTENTS,
    DiscordNativeAuthorityV1,
    DiscordRawNormalizerV1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.runtime import (
    DurableDeliveryReceiptV1,
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, FrozenClock, SourceInstanceId, TenantId
from fyralis.ingestion import (
    IngestionCoordinator,
    TrustedDiscordAuthorityV1,
    TrustedDiscordChannelAccessV1,
    TrustedSourceAuthorityV1,
)

ROOT = Path(__file__).parents[2]
CAPTURED_AT = datetime(2026, 11, 4, 4, tzinfo=UTC)
GUILD_ID = "200000000000000002"
CHANNEL_ID = "300000000000000003"
TENANT_ID = TenantId("tenant-discord-v3")
SOURCE_INSTANCE_ID = SourceInstanceId(f"discord:guild:{GUILD_ID}")
FIXTURE = json.dumps(
    [json.loads((ROOT / "tests/ingestion/fixtures/discord/native_message.json").read_bytes())],
    sort_keys=True,
    separators=(",", ":"),
).encode()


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


def _native_authority() -> DiscordNativeAuthorityV1:
    return DiscordNativeAuthorityV1(
        enabled=True,
        tenant_id=TENANT_ID,
        source_instance_id=SOURCE_INSTANCE_ID,
        connector_installation_id="discord-v3-installation",
        installation_generation=3,
        application_id="100000000000000001",
        bot_user_id="110000000000000001",
        guild_id=GUILD_ID,
        bot_token_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_DISCORD_BOT_TOKEN"),
        granted_intents=DISCORD_NATIVE_INTENTS,
    )


def _trusted_authority() -> TrustedDiscordAuthorityV1:
    installation = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=TENANT_ID,
        source_instance_id=SOURCE_INSTANCE_ID,
        connector_installation_id="discord-v3-installation",
        installation_generation=3,
        source_type="discord",
    )
    return TrustedDiscordAuthorityV1(
        installation=installation,
        application_id="100000000000000001",
        guild_id=GUILD_ID,
        allowed_channel_ids=(CHANNEL_ID,),
        accepted_channel_access=(
            TrustedDiscordChannelAccessV1(
                channel_id=CHANNEL_ID,
                access=AccessLabel(
                    tenant_id=installation.tenant_id,
                    required_compartments=frozenset(
                        {f"discord:guild:{GUILD_ID}:channel:{CHANNEL_ID}"}
                    ),
                ),
            ),
        ),
    )


def _descriptor() -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id=TENANT_ID,
        source_instance_id=SOURCE_INSTANCE_ID,
        source_type="discord",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        descriptor_version=1,
        semantic_role="attributed Discord guild message",
        authority_notes="authoritative only for accepted guild channels",
        freshness_notes="provider-free fixture; no live freshness claim",
    )


def test_discord_v3_capability_reaches_durable_coordinator_and_restarts(
    connection_factory: Callable[[], Connection[Any]],
) -> None:
    native = _native_authority()
    trusted = _trusted_authority()
    descriptor = _descriptor()
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(CAPTURED_AT))
    ledger.register_source(descriptor)
    capability = discord_v3_ingestion_capability(
        normalizer=DiscordRawNormalizerV1(native, current_authority=lambda: native),
        authority_loader=lambda _assertion: trusted,
        descriptor_loader=lambda _authority: descriptor,
        coordinator=IngestionCoordinator(
            connection_factory,
            ledger,
            clock=lambda: CAPTURED_AT,
            source_grounding_policy_version="discord-channel-v1",
            accepted_normalizer_version="discord-native-evidence-v1",
        ),
    )
    capabilities = StaticIngestionCapabilitiesV1((capability,))

    objects = InMemoryRawObjectStore()
    raw_broker = InMemoryRawBroker()
    custody = capture_raw_page_v3(
        RawCaptureCommandV3(
            tenant_id=native.tenant_id,
            source_instance_id=native.source_instance_id,
            connector_installation_id=native.connector_installation_id,
            installation_generation=native.installation_generation,
            capture_id="1234567890abcdef1234567890abcdef",
            captured_at=CAPTURED_AT,
            ingress_kind="discord_rest",
            resource_kind="channel_messages",
            resource_id=f"{CHANNEL_ID}/start",
            stream_name="fyralis.v1.raw.discord",
        ),
        type(
            "Page",
            (),
            {
                "installation_generation": 3,
                "resource_kind": "channel_messages",
                "resource_id": f"{CHANNEL_ID}/start",
                "raw_response": FIXTURE,
                "raw_digest": hashlib.sha256(FIXTURE).hexdigest(),
            },
        )(),
        objects=objects,
        broker=raw_broker,
    )
    raw_delivery = RawDeliveryV1(
        stream_name=custody.broker_receipt.stream_name,
        partition=custody.broker_receipt.partition,
        offset=custody.broker_receipt.offset,
        message=raw_broker.messages[custody.broker_receipt.offset],
    )
    raw_consumer = _RawConsumer(raw_delivery)
    normalized = InMemoryNormalizationBroker()
    raw_worker = RawNormalizerWorker(
        consumer=raw_consumer,
        objects=objects,
        broker=normalized,
        registry=capabilities.raw_normalizers(),
    )

    assert raw_worker.process_one() is not None
    assert len(raw_consumer.commits) == 1
    assert [message.stream_name for message in normalized.messages] == [
        "fyralis.v1.normalized.discord",
        "fyralis.v1.control.discord",
    ]

    delivery = RawDeliveryV1(
        stream_name=normalized.messages[0].stream_name,
        partition=0,
        offset=12,
        message=normalized.messages[0].payload,
    )
    consumer = _EvidenceConsumer(delivery)
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=capabilities.evidence_capabilities(),
        non_evidence_store=PostgresPipelineDeliveryStore(
            connection_factory, clock=lambda: CAPTURED_AT
        ),
        cluster_id="discord-v3-provider-free",
    )

    outcome = worker.process_one()

    assert outcome is not None
    assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    restarted_consumer = _EvidenceConsumer(delivery)
    restarted = EvidenceCoordinatorWorker(
        consumer=restarted_consumer,
        registry=capabilities.evidence_capabilities(),
        non_evidence_store=PostgresPipelineDeliveryStore(
            connection_factory, clock=lambda: CAPTURED_AT
        ),
        cluster_id="discord-v3-provider-free",
    )
    assert restarted.process_one() == outcome
    assert restarted_consumer.commits == consumer.commits

    control_delivery = RawDeliveryV1(
        stream_name=normalized.messages[1].stream_name,
        partition=0,
        offset=13,
        message=normalized.messages[1].payload,
    )
    control_consumer = _EvidenceConsumer(control_delivery)
    control_worker = EvidenceCoordinatorWorker(
        consumer=control_consumer,
        registry=capabilities.evidence_capabilities(),
        non_evidence_store=PostgresPipelineDeliveryStore(
            connection_factory, clock=lambda: CAPTURED_AT
        ),
        cluster_id="discord-v3-provider-free",
    )
    control = control_worker.process_one()
    assert control is not None
    assert control.outcome == "CONTROL_COMPLETE"
