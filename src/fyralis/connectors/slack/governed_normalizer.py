from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import cast

from fyralis.connectors.runtime import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV2,
    RawDeliveryV1,
)
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    FULL_SNAPSHOT_TOTAL_ORDER_V1,
    MESSAGE_EVIDENCE_KIND_V1,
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

from .types import SlackInstallationAuthorityV1

_TIMESTAMP = re.compile(r"^[0-9]{1,20}\.[0-9]{1,10}$")


def normalize_slack_resource_page_v1(
    message: RawCaptureMessage,
    raw_page: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: SlackInstallationAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> tuple[NormalizationOutputV1, ...]:
    if not isinstance(message, RawCaptureMessageV2):
        raise ValueError("Slack resource normalization requires raw capture V2")
    if not authority.enabled:
        raise ValueError("Slack installation is inactive")
    if normalized_at.tzinfo is None:
        raise ValueError("normalized_at must be timezone-aware")
    if (
        message.tenant_id != authority.tenant_id
        or message.source_instance_id != authority.source_instance_id
        or message.connector_installation_id != authority.connector_installation_id
        or message.installation_generation != authority.installation_generation
        or message.ingress_kind != "slack_poll"
        or message.stream_name != "fyralis.v1.raw.slack"
        or delivery.stream_name != message.stream_name
        or hashlib.sha256(raw_page).hexdigest() != message.object_content_digest
        or len(raw_page) != message.object_content_length
    ):
        raise ValueError("Slack raw delivery context does not match trusted authority")
    channel_id, thread_parent = _resource(message)
    channel = next(
        (item for item in authority.public_channels if item.channel_id == channel_id), None
    )
    if channel is None:
        raise ValueError("Slack resource is outside trusted channel authority")
    payload = _closed_object(raw_page)
    if payload.get("ok") is not True or type(payload.get("messages")) is not list:
        raise ValueError("malformed Slack message page")
    outputs: list[NormalizationOutputV1] = []
    seen_revisions: dict[tuple[str, str], bytes] = {}
    for item in cast(list[object], payload["messages"]):
        if type(item) is not dict:
            raise ValueError("malformed Slack message")
        message_timestamp, created_at = _timestamp(item.get("ts"))
        if thread_parent is not None and message_timestamp == thread_parent:
            continue
        if item.get("type", "message") != "message" or item.get("subtype") is not None:
            outputs.append(_control(message, message_timestamp, "unsupported_message"))
            continue
        raw_text = item.get("text")
        if type(raw_text) is not str or not raw_text.strip():
            outputs.append(_control(message, message_timestamp, "empty_message"))
            continue
        revision_key = message_timestamp
        updated_at = created_at
        edited = item.get("edited")
        if edited is not None:
            if type(edited) is not dict:
                raise ValueError("malformed Slack edit metadata")
            revision_key, updated_at = _timestamp(edited.get("ts"))
            if updated_at < created_at:
                raise ValueError("Slack edit predates message creation")
        identity = (message_timestamp, revision_key)
        canonical_item = json.dumps(
            item, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
        previous = seen_revisions.get(identity)
        if previous is not None:
            if previous != canonical_item:
                raise ValueError("same Slack message revision contains conflicting content")
            continue
        seen_revisions[identity] = canonical_item
        thread_timestamp = item.get("thread_ts")
        if thread_timestamp is not None and (
            type(thread_timestamp) is not str or _TIMESTAMP.fullmatch(thread_timestamp) is None
        ):
            raise ValueError("malformed Slack thread timestamp")
        if thread_parent is not None and thread_timestamp != thread_parent:
            raise ValueError("Slack reply escaped its thread resource")
        user = item.get("user")
        author = f"slack:user:{user}" if type(user) is str and user else None
        text = unicodedata.normalize("NFC", raw_text.replace("\r\n", "\n")).strip()
        content = f"Slack channel: {channel.display_name}"
        if author is not None:
            content += f"\nSlack actor: {author}"
        content += f"\n\n{text}"
        source_item_key = f"{channel_id}:{message_timestamp}"
        installation = TrustedSourceAuthorityV1(
            active=True,
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="slack",
        )
        command = derive_evidence_append_command_assertion_v1(
            installation, source_item_key=source_item_key, revision_key=revision_key
        )
        envelope = NormalizedEnvelopeV1(
            EvidenceSnapshotEnvelopeV1(
                schema_version=1,
                record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
                authority_assertion=AuthorityAssertionV1(
                    tenant_id=authority.tenant_id,
                    source_instance_id=authority.source_instance_id,
                    connector_installation_id=authority.connector_installation_id,
                    installation_generation=authority.installation_generation,
                    source_type="slack",
                ),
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
                producer_versions=producer_versions,
                command_domain=APPEND_COMMAND_DOMAIN_V1,
                command_id_assertion=str(command.command_id),
                normalized_at=normalized_at,
                payload=EvidenceSnapshotPayloadV1(
                    operation="upsert_snapshot",
                    source_item_key=source_item_key,
                    revision_key=revision_key,
                    predecessor_revision_key=None,
                    revision_order=_micros(updated_at),
                    revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                    kind=MESSAGE_EVIDENCE_KIND_V1,
                    content=content,
                    source_created_at=created_at,
                    source_updated_at=updated_at,
                    author_locator=author,
                    source_locator=(
                        f"slack://{authority.workspace_id}/{channel_id}/{message_timestamp}"
                    ),
                    access_assertion=AccessAssertionV1(
                        tenant_id=channel.access.tenant_id,
                        required_compartments=channel.access.required_compartments,
                    ),
                    attributes=(
                        ("slack_channel_id", channel_id),
                        ("slack_thread_timestamp", thread_timestamp or message_timestamp),
                    ),
                    primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                        claim_kind="source_grounded_primary_object",
                        relationship="message_belongs_to_channel",
                        object_kind="other",
                        reference_namespace="slack.channel.id",
                        reference_value=channel_id,
                    ),
                ),
            )
        )
        outputs.append(
            NormalizationOutputV1(
                stream_name="fyralis.v1.normalized.slack",
                kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
                message_key=command.command_basis_digest,
                payload=serialize_normalized_envelope_v1(envelope),
            )
        )
    if not outputs:
        outputs.append(_control(message, message.resource_id, "empty_page"))
    return tuple(outputs)


def _resource(message: RawCaptureMessageV2) -> tuple[str, str | None]:
    parts = message.resource_id.split("/")
    if (
        message.resource_kind == "slack_channel_history"
        and len(parts) == 3
        and parts[0] == "channel"
        and parts[2] == "history"
    ):
        return parts[1], None
    if (
        message.resource_kind == "slack_thread_replies"
        and len(parts) == 4
        and parts[0] == "channel"
        and parts[2] == "thread"
        and _TIMESTAMP.fullmatch(parts[3]) is not None
    ):
        return parts[1], parts[3]
    raise ValueError("malformed Slack resource context")


def _timestamp(value: object) -> tuple[str, datetime]:
    if type(value) is not str or _TIMESTAMP.fullmatch(value) is None:
        raise ValueError("malformed Slack timestamp")
    try:
        instant = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(
            microseconds=int(Decimal(value) * 1_000_000)
        )
    except (InvalidOperation, OverflowError) as error:
        raise ValueError("malformed Slack timestamp") from error
    return value, instant


def _micros(value: datetime) -> int:
    return int(value.astimezone(UTC).timestamp() * 1_000_000)


def _control(
    message: RawCaptureMessageV2, source_item_key: str, reason: str
) -> NormalizationOutputV1:
    body = {
        "capture_id": message.capture_id,
        "reason": reason,
        "resource_id": message.resource_id,
        "schema_version": "slack-resource-normalization-control-v1",
        "source_item_key": source_item_key,
    }
    payload = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return NormalizationOutputV1(
        stream_name="fyralis.v1.control.slack",
        kind=NormalizationOutputKindV1.CONTROL,
        message_key=hashlib.sha256(payload).hexdigest(),
        payload=payload,
    )


def _closed_object(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate Slack field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("malformed Slack message page") from error
    if type(value) is not dict:
        raise ValueError("malformed Slack message page")
    return value
