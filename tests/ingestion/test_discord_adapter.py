from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from fyralis.connectors.discord import (
    DISCORD_NATIVE_INTENTS,
    DiscordNativeAuthorityV1,
    DiscordRawNormalizerV1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.runtime import RawCaptureMessageV3, RawDeliveryV1
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId
from fyralis.ingestion import (
    AccessAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    RejectedNormalizedEnvelopeV1,
    TrustedDiscordAuthorityV1,
    TrustedDiscordChannelAccessV1,
    TrustedSourceAuthorityV1,
    adapt_discord_snapshot_v1,
    deserialize_normalized_envelope,
)

ROOT = Path(__file__).parents[2]
NOW = datetime(2026, 11, 4, 4, tzinfo=UTC)
GUILD_ID = "200000000000000002"
CHANNEL_ID = "300000000000000003"
TENANT_ID = TenantId("tenant-discord-adapter")
SOURCE_INSTANCE_ID = SourceInstanceId(f"discord:guild:{GUILD_ID}")


def _native_authority() -> DiscordNativeAuthorityV1:
    return DiscordNativeAuthorityV1(
        enabled=True,
        tenant_id=TENANT_ID,
        source_instance_id=SOURCE_INSTANCE_ID,
        connector_installation_id="discord-adapter-installation",
        installation_generation=2,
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
        connector_installation_id="discord-adapter-installation",
        installation_generation=2,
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


def _envelope() -> NormalizedEnvelopeV1:
    native = _native_authority()
    raw = json.dumps(
        [json.loads((ROOT / "tests/ingestion/fixtures/discord/native_message.json").read_bytes())],
        separators=(",", ":"),
    ).encode()
    message = RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id=native.tenant_id,
        source_instance_id=native.source_instance_id,
        connector_installation_id=native.connector_installation_id,
        installation_generation=native.installation_generation,
        capture_id="abcdef1234567890abcdef1234567890",
        captured_at=NOW,
        ingress_kind="discord_rest",
        resource_kind="channel_messages",
        resource_id=f"{CHANNEL_ID}/start",
        stream_name="fyralis.v1.raw.discord",
        object_key=f"raw/v3/{'a' * 64}",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )
    delivery = RawDeliveryV1(
        stream_name=message.stream_name,
        partition=1,
        offset=2,
        message=message.model_dump_json().encode(),
    )
    output = DiscordRawNormalizerV1(native, current_authority=lambda: native)(
        message, raw, delivery
    )[0]
    return deserialize_normalized_envelope(output.payload)


def test_discord_adapter_uses_exact_channel_access() -> None:
    result = adapt_discord_snapshot_v1(
        _envelope(), authority=_trusted_authority(), active_descriptor=_descriptor()
    )

    assert not isinstance(result, RejectedNormalizedEnvelopeV1)
    assert result.candidate.access.required_compartments == frozenset(
        {f"discord:guild:{GUILD_ID}:channel:{CHANNEL_ID}"}
    )
    assert dict(result.candidate.attributes)["source_primary_reference_value"] == CHANNEL_ID


def test_discord_adapter_rejects_forged_access_and_reserved_attributes() -> None:
    envelope = _envelope()
    snapshot = envelope.root
    assert isinstance(snapshot, EvidenceSnapshotEnvelopeV1)
    wrong_access = NormalizedEnvelopeV1(
        snapshot.model_copy(
            update={
                "payload": snapshot.payload.model_copy(
                    update={
                        "access_assertion": AccessAssertionV1(
                            tenant_id=TENANT_ID,
                            required_compartments=frozenset(),
                        )
                    }
                )
            }
        )
    )
    reserved = NormalizedEnvelopeV1(
        snapshot.model_copy(
            update={
                "payload": snapshot.payload.model_copy(
                    update={
                        "attributes": (
                            *snapshot.payload.attributes,
                            ("source_primary_reference_value", "forged"),
                        )
                    }
                )
            }
        )
    )

    first = adapt_discord_snapshot_v1(
        wrong_access, authority=_trusted_authority(), active_descriptor=_descriptor()
    )
    second = adapt_discord_snapshot_v1(
        reserved, authority=_trusted_authority(), active_descriptor=_descriptor()
    )

    assert isinstance(first, RejectedNormalizedEnvelopeV1)
    assert first.reason.value == "access_assertion_mismatch"
    assert isinstance(second, RejectedNormalizedEnvelopeV1)
    assert second.reason.value == "reserved_attribute_namespace_collision"
