"""Replay REST history and Gateway observations without a provider credential."""

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field

from fyralis.connectors.runtime import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.evidence import RevisionCapability
from fyralis.foundation import AccessLabel, Contract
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
from .parsing import (
    DiscordNativeIngestionError,
    parse_gateway_dispatch_v1,
    parse_json_array_v1,
    parse_json_object_v1,
    parse_message_v1,
)
from .types import DiscordLifecycleRecordV1, DiscordMessageRecordV1, DiscordNativeAuthorityV1


class DiscordNativeControlV1(Contract):
    schema_version: Literal["discord-native-control-v1"] = "discord-native-control-v1"
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    resource_kind: str
    resource_id: str
    lifecycle: DiscordLifecycleRecordV1 | None = None
    canonical_eligible: Literal[False] = False


def discord_authority_digest_v1(authority: DiscordNativeAuthorityV1) -> str:
    return hashlib.sha256(
        json.dumps(
            authority.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


class DiscordRawNormalizerV1:
    def __init__(
        self, authority: DiscordNativeAuthorityV1, *, producer_versions: ProducerVersionsV1
    ) -> None:
        self.authority = authority
        self.producer_versions = producer_versions

    def __call__(
        self, message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        authority = self.authority
        if not isinstance(message, RawCaptureMessageV3) or not authority.enabled:
            raise ValueError("Discord normalization requires enabled V3 custody")
        digest = hashlib.sha256(raw_page).hexdigest()
        if (
            any(
                getattr(message, name) != getattr(authority, name)
                for name in (
                    "tenant_id",
                    "source_instance_id",
                    "connector_installation_id",
                    "installation_generation",
                )
            )
            or message.stream_name != "fyralis.v1.raw.discord"
            or delivery.stream_name != message.stream_name
            or message.object_content_digest != digest
            or message.object_content_length != len(raw_page)
        ):
            raise ValueError("Discord raw custody authority mismatch")
        lifecycle = None
        records: list[DiscordMessageRecordV1] = []
        try:
            if message.ingress_kind == "discord_gateway":
                _, _, record, _ = parse_gateway_dispatch_v1(
                    raw_page, authority, observed_at=message.captured_at
                )
                if isinstance(record, DiscordMessageRecordV1):
                    records.append(record)
                else:
                    lifecycle = record
            elif (
                message.ingress_kind == "discord_rest"
                and message.resource_kind == "channel_messages"
            ):
                channel = message.resource_id.split("/", 1)[0]
                if channel in authority.excluded_channel_ids:
                    raise ValueError("Discord history channel is excluded")
                for value in parse_json_array_v1(raw_page):
                    if type(value) is not dict:
                        raise ValueError("Discord history item must be an object")
                    value.setdefault("guild_id", authority.guild_id)
                    value.setdefault("channel_id", channel)
                    records.append(parse_message_v1(value, authority, expected_channel_id=channel))
            elif message.ingress_kind == "discord_rest":
                # Metadata inventories remain controls; malformed JSON must still reach the DLQ.
                if raw_page.lstrip().startswith(b"["):
                    parse_json_array_v1(raw_page)
                else:
                    parse_json_object_v1(raw_page)
            else:
                raise ValueError("unsupported Discord custody ingress")
        except DiscordNativeIngestionError as error:
            raise ValueError("Discord raw replay rejected") from error
        outputs = tuple(
            self._snapshot(record, message, delivery)
            for record in records
            if record.content.strip() or record.attachments
        )
        if outputs:
            return outputs
        payload = (
            DiscordNativeControlV1(
                authority_digest=discord_authority_digest_v1(authority),
                raw_digest=digest,
                resource_kind=message.resource_kind,
                resource_id=message.resource_id,
                lifecycle=lifecycle,
            )
            .model_dump_json()
            .encode()
        )
        return (
            NormalizationOutputV1(
                stream_name="fyralis.v1.control.discord",
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=hashlib.sha256(payload).hexdigest(),
                payload=payload,
            ),
        )

    def _snapshot(
        self, record: DiscordMessageRecordV1, message: RawCaptureMessageV3, delivery: RawDeliveryV1
    ) -> NormalizationOutputV1:
        authority = self.authority
        candidate = discord_evidence_candidate_v1(
            authority,
            record,
            AccessLabel(
                tenant_id=authority.tenant_id,
                required_compartments=frozenset(
                    {f"discord:guild:{record.guild_id}:channel:{record.channel_id}"}
                ),
            ),
        )
        trusted = TrustedSourceAuthorityV1(
            active=True,
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="discord",
        )
        command = derive_evidence_append_command_assertion_v1(
            trusted, source_item_key=candidate.source_item_key, revision_key=candidate.revision_key
        )
        envelope = NormalizedEnvelopeV1(
            EvidenceSnapshotEnvelopeV1(
                schema_version=1,
                record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
                authority_assertion=AuthorityAssertionV1(**trusted.model_dump(exclude={"active"})),
                raw_lineage=RawLineageV1(
                    raw_object_key=message.object_key,
                    raw_content_digest_algorithm="sha256",
                    raw_content_digest=message.object_content_digest,
                    raw_topic=delivery.stream_name,
                    partition=delivery.partition,
                    offset=delivery.offset,
                    ingress_kind=message.ingress_kind,
                    delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
                ),
                producer_versions=self.producer_versions,
                command_domain=APPEND_COMMAND_DOMAIN_V1,
                command_id_assertion=str(command.command_id),
                normalized_at=message.captured_at,
                payload=EvidenceSnapshotPayloadV1(
                    operation="upsert_snapshot",
                    source_item_key=candidate.source_item_key,
                    revision_key=candidate.revision_key,
                    predecessor_revision_key=None,
                    revision_order=int(
                        (record.edited_at or record.created_at).timestamp() * 1_000_000
                    ),
                    revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                    kind=candidate.kind,
                    content=candidate.content,
                    source_created_at=candidate.source_created_at,
                    source_updated_at=candidate.source_updated_at,
                    author_locator=candidate.author_locator,
                    source_locator=candidate.source_locator,
                    access_assertion=AccessAssertionV1(
                        tenant_id=candidate.tenant_id,
                        required_compartments=candidate.access.required_compartments,
                    ),
                    attributes=tuple(
                        sorted(
                            (
                                *candidate.attributes,
                                (
                                    "discord_authority_digest",
                                    discord_authority_digest_v1(authority),
                                ),
                            )
                        )
                    ),
                    primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                        claim_kind="source_grounded_primary_object",
                        relationship="message_belongs_to_discord_channel",
                        object_kind="other",
                        reference_namespace="discord.channel.identity.v1",
                        reference_value=json.dumps(
                            [record.guild_id, record.channel_id], separators=(",", ":")
                        ),
                    ),
                ),
            )
        )
        return NormalizationOutputV1(
            stream_name="fyralis.v1.normalized.discord",
            kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
            message_key=command.command_basis_digest,
            payload=serialize_normalized_envelope_v1(envelope),
        )
