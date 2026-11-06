from __future__ import annotations

import hashlib
import json
from collections.abc import Callable

from fyralis.connectors.runtime import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.evidence import EvidenceCandidate, RevisionCapability
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedSourceAuthorityV1,
    derive_evidence_append_command_assertion_v1,
    serialize_normalized_envelope_v1,
)

from .evidence import discord_evidence_candidate_v1
from .parsing import parse_json_array_v1, parse_message_v1
from .types import DiscordNativeAuthorityV1

_NORMALIZER_VERSION = "discord-native-evidence-v1"


class DiscordRawNormalizerV1:
    def __init__(
        self,
        authority: DiscordNativeAuthorityV1,
        *,
        current_authority: Callable[[], DiscordNativeAuthorityV1],
    ) -> None:
        self._authority = authority
        self._current = current_authority

    def __call__(
        self,
        message: RawCaptureMessage,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[NormalizationOutputV1, ...]:
        authority = self._current()
        if authority != self._authority or not authority.enabled:
            raise ValueError("Discord authority changed before normalization")
        if (
            not isinstance(message, RawCaptureMessageV3)
            or message.tenant_id != authority.tenant_id
            or message.source_instance_id != authority.source_instance_id
            or message.connector_installation_id != authority.connector_installation_id
            or message.installation_generation != authority.installation_generation
            or message.ingress_kind != "discord_rest"
            or message.stream_name != "fyralis.v1.raw.discord"
            or delivery.stream_name != message.stream_name
        ):
            raise ValueError("Discord raw delivery escaped current authority")

        if message.resource_kind != "channel_messages":
            return (_control(message, reason="non_semantic_resource", semantic_count=0),)
        channel_id, separator, _cursor = message.resource_id.partition("/")
        if not separator or not channel_id:
            raise ValueError("Discord message resource identity is malformed")
        access = AccessLabel(
            tenant_id=authority.tenant_id,
            required_compartments=frozenset(
                {f"discord:guild:{authority.guild_id}:channel:{channel_id}"}
            ),
        )
        outputs: list[NormalizationOutputV1] = []
        non_semantic = 0
        for value in parse_json_array_v1(raw_page):
            if not isinstance(value, dict):
                raise ValueError("Discord message page item is malformed")
            item = dict(value)
            item.setdefault("guild_id", authority.guild_id)
            item.setdefault("channel_id", channel_id)
            record = parse_message_v1(
                item,
                authority,
                expected_channel_id=channel_id,
            )
            if not record.content.strip() and not record.attachments:
                non_semantic += 1
                continue
            candidate = discord_evidence_candidate_v1(authority, record, access)
            outputs.append(
                _evidence_output(authority, candidate, message=message, delivery=delivery)
            )
        outputs.append(
            _control(
                message,
                reason="message_page_accounted",
                semantic_count=len(outputs),
                non_semantic_count=non_semantic,
            )
        )
        return tuple(outputs)


def _evidence_output(
    authority: DiscordNativeAuthorityV1,
    candidate: EvidenceCandidate,
    *,
    message: RawCaptureMessageV3,
    delivery: RawDeliveryV1,
) -> NormalizationOutputV1:
    installation = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="discord",
    )
    command = derive_evidence_append_command_assertion_v1(
        installation,
        source_item_key=candidate.source_item_key,
        revision_key=candidate.revision_key,
    )
    channel_id = dict(candidate.attributes)["discord_channel_id"]
    envelope = NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                source_type="discord",
            ),
            raw_lineage=RawLineageV1(
                raw_object_key=message.object_key,
                raw_content_digest_algorithm="sha256",
                raw_content_digest=message.object_content_digest,
                raw_topic=message.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                ingress_kind=message.ingress_kind,
                delivery_id=None,
            ),
            producer_versions=ProducerVersionsV1(
                connector_version="discord-native-v1",
                parser_version="discord-rest-v1",
                normalizer_version=_NORMALIZER_VERSION,
            ),
            command_domain=APPEND_COMMAND_DOMAIN_V1,
            command_id_assertion=str(command.command_id),
            normalized_at=message.captured_at,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=candidate.source_item_key,
                revision_key=candidate.revision_key,
                predecessor_revision_key=candidate.predecessor_revision_key,
                revision_order=candidate.revision_order,
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                kind=candidate.kind,
                content=candidate.content,
                source_created_at=candidate.source_created_at,
                source_updated_at=candidate.source_updated_at,
                author_locator=candidate.author_locator,
                source_locator=candidate.source_locator,
                access_assertion=AccessAssertionV1(
                    tenant_id=candidate.access.tenant_id,
                    required_compartments=candidate.access.required_compartments,
                ),
                attributes=candidate.attributes,
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship="message_belongs_to_discord_channel",
                    object_kind="other",
                    reference_namespace="discord.channel.id",
                    reference_value=channel_id,
                ),
            ),
        )
    )
    payload = serialize_normalized_envelope_v1(envelope)
    return NormalizationOutputV1(
        stream_name="fyralis.v1.normalized.discord",
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=hashlib.sha256(payload).hexdigest(),
        payload=payload,
    )


def _control(
    message: RawCaptureMessageV3,
    *,
    reason: str,
    semantic_count: int,
    non_semantic_count: int = 0,
) -> NormalizationOutputV1:
    payload = json.dumps(
        {
            "capture_id": message.capture_id,
            "non_semantic_count": non_semantic_count,
            "reason": reason,
            "resource_id": message.resource_id,
            "resource_kind": message.resource_kind,
            "schema_version": "discord-native-control-v1",
            "semantic_count": semantic_count,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return NormalizationOutputV1(
        stream_name="fyralis.v1.control.discord",
        kind=NormalizationOutputKindV1.CONTROL,
        message_key=hashlib.sha256(payload).hexdigest(),
        payload=payload,
    )


DISCORD_NORMALIZER_VERSION_V1 = _NORMALIZER_VERSION
