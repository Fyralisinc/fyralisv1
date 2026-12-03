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
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    DOCUMENT_EVIDENCE_KIND_V1,
    FULL_SNAPSHOT_TOTAL_ORDER_V1,
    MESSAGE_EVIDENCE_KIND_V1,
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    ItemLifecycleTransitionEnvelopeV1,
    ItemLifecycleTransitionKindV1,
    ItemLifecycleTransitionPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedSourceAuthorityV1,
    derive_evidence_append_command_assertion_v1,
    serialize_normalized_envelope_v1,
)

from .types import SlackInstallationAuthorityV1, SlackTrustedChannelV1

_TIMESTAMP = re.compile(r"^[0-9]{1,20}\.[0-9]{1,10}$")
_FILE_ID = re.compile(r"^[A-Za-z0-9_-]{1,255}$")
SlackResourceCaptureMessage = RawCaptureMessageV2 | RawCaptureMessageV3


def normalize_slack_raw_v1(
    message: RawCaptureMessage,
    raw: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: SlackInstallationAuthorityV1,
    normalized_at: datetime,
) -> tuple[NormalizationOutputV1, ...]:
    """Dispatch governed Slack inputs under one accepted normalizer version."""

    if not isinstance(message, (RawCaptureMessageV2, RawCaptureMessageV3)):
        raise ValueError("governed Slack normalization requires resource-bound raw custody")
    parser_version = {
        "slack_poll": "slack-json-v1",
        "slack_event": "slack-event-v1",
        "slack_file": "slack-file-v1",
    }.get(message.ingress_kind)
    if parser_version is None:
        raise ValueError("unsupported governed Slack ingress kind")
    versions = ProducerVersionsV1(
        connector_version="slack-governed-v1",
        parser_version=parser_version,
        normalizer_version="slack-governed-v1",
    )
    if message.ingress_kind == "slack_poll":
        if message.resource_kind == "slack_message_file_inaccessible":
            return normalize_slack_inaccessible_file_v1(
                message,
                raw,
                delivery,
                authority=authority,
                normalized_at=normalized_at,
            )
        return normalize_slack_resource_page_v1(
            message,
            raw,
            delivery,
            authority=authority,
            producer_versions=versions,
            normalized_at=normalized_at,
        )
    if message.ingress_kind == "slack_file":
        return normalize_slack_file_v1(
            message,
            raw,
            delivery,
            authority=authority,
            producer_versions=versions,
            normalized_at=normalized_at,
        )
    if message.resource_kind == "slack_file_event":
        payload = _closed_object(raw)
        event = payload.get("event", {})
        if (
            message.tenant_id != authority.tenant_id
            or message.source_instance_id != authority.source_instance_id
            or message.connector_installation_id != authority.connector_installation_id
            or message.installation_generation != authority.installation_generation
            or not authority.enabled
            or hashlib.sha256(raw).hexdigest() != message.object_content_digest
            or len(raw) != message.object_content_length
            or delivery.stream_name != message.stream_name
            or message.stream_name != "fyralis.v1.raw.slack"
            or payload.get("type") != "event_callback"
            or payload.get("team_id") != authority.workspace_id
            or message.resource_id != "event/" + str(payload.get("event_id"))
            or not isinstance(event, dict)
            or event.get("type")
            not in {"file_change", "file_deleted", "file_unshared", "file_shared"}
        ):
            raise ValueError("Slack file event does not match captured authority")
        return (_control(message, message.resource_id, "media_file_lifecycle_captured"),)
    return (
        normalize_slack_message_event_v1(
            message,
            raw,
            delivery,
            authority=authority,
            producer_versions=versions,
            normalized_at=normalized_at,
        ),
    )


def normalize_slack_raw_v3(
    message: RawCaptureMessage,
    raw: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: SlackInstallationAuthorityV1,
) -> tuple[NormalizationOutputV1, ...]:
    """Normalize current Slack custody using its immutable acquisition time."""

    if not isinstance(message, RawCaptureMessageV3):
        raise ValueError("current Slack normalization requires raw capture V3")
    return normalize_slack_raw_v1(
        message,
        raw,
        delivery,
        authority=authority,
        normalized_at=message.captured_at,
    )


def normalize_slack_inaccessible_file_v1(
    message: RawCaptureMessage,
    raw_response: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: SlackInstallationAuthorityV1,
    normalized_at: datetime,
) -> tuple[NormalizationOutputV1, ...]:
    if not isinstance(message, (RawCaptureMessageV2, RawCaptureMessageV3)):
        raise ValueError("Slack inaccessible-file control requires resource-bound raw custody")
    if (
        not authority.enabled
        or normalized_at.tzinfo is None
        or message.tenant_id != authority.tenant_id
        or message.source_instance_id != authority.source_instance_id
        or message.connector_installation_id != authority.connector_installation_id
        or message.installation_generation != authority.installation_generation
        or message.ingress_kind != "slack_poll"
        or message.resource_kind != "slack_message_file_inaccessible"
        or message.stream_name != "fyralis.v1.raw.slack"
        or delivery.stream_name != message.stream_name
        or hashlib.sha256(raw_response).hexdigest() != message.object_content_digest
        or len(raw_response) != message.object_content_length
    ):
        raise ValueError("Slack inaccessible-file delivery context does not match authority")
    channel_id, _message_timestamp, _file_id = _file_resource(message.resource_id)
    if _trusted_conversation(authority, channel_id) is None:
        raise ValueError("Slack inaccessible file is outside trusted channel authority")
    payload = _closed_object(raw_response)
    if payload.get("ok") is not False or payload.get("error") != "missing_scope":
        raise ValueError("Slack inaccessible-file response is not an exact scope denial")
    return (_control(message, message.resource_id, "file_read_scope_unavailable"),)


def normalize_slack_file_v1(
    message: RawCaptureMessage,
    raw_file: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: SlackInstallationAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> tuple[NormalizationOutputV1, ...]:
    if not isinstance(message, (RawCaptureMessageV2, RawCaptureMessageV3)):
        raise ValueError("Slack file normalization requires resource-bound raw custody")
    if not authority.enabled or normalized_at.tzinfo is None:
        raise ValueError("Slack file normalization requires active authority and aware time")
    if (
        message.tenant_id != authority.tenant_id
        or message.source_instance_id != authority.source_instance_id
        or message.connector_installation_id != authority.connector_installation_id
        or message.installation_generation != authority.installation_generation
        or message.ingress_kind != "slack_file"
        or message.resource_kind != "slack_message_file"
        or message.stream_name != "fyralis.v1.raw.slack"
        or delivery.stream_name != message.stream_name
        or hashlib.sha256(raw_file).hexdigest() != message.object_content_digest
        or len(raw_file) != message.object_content_length
    ):
        raise ValueError("Slack file delivery context does not match trusted authority")
    channel_id, message_timestamp, file_id = _file_resource(message.resource_id)
    channel = _trusted_conversation(authority, channel_id)
    if channel is None:
        raise ValueError("Slack file is outside trusted channel authority")
    from fyralis.connectors.media import inspect_media

    try:
        inspect_media(raw_file)
    except ValueError:
        pass
    else:
        return (_control(message, message.resource_id, "media_captured_pending_interpretation"),)
    if len(raw_file) > 1_000_000:
        return (_control(message, message.resource_id, "file_too_large_for_text"),)
    try:
        raw_text = raw_file.decode("utf-8")
    except UnicodeDecodeError:
        return (_control(message, message.resource_id, "unsupported_binary_file"),)
    text = unicodedata.normalize("NFC", raw_text.replace("\r\n", "\n")).strip()
    if not text:
        return (_control(message, message.resource_id, "empty_file"),)
    _timestamp_value, created_at = _timestamp(message_timestamp)
    source_item_key = f"{channel_id}:{message_timestamp}:file:{file_id}"
    label = (
        "Slack channel" if channel.conversation_kind == "public_channel" else "Slack conversation"
    )
    installation = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="slack",
    )
    command = derive_evidence_append_command_assertion_v1(
        installation,
        source_item_key=source_item_key,
        revision_key=message.object_content_digest,
    )
    envelope = NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=_authority_assertion(authority),
            raw_lineage=_raw_lineage(message, delivery),
            producer_versions=producer_versions,
            command_domain=APPEND_COMMAND_DOMAIN_V1,
            command_id_assertion=str(command.command_id),
            normalized_at=normalized_at,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=source_item_key,
                revision_key=message.object_content_digest,
                predecessor_revision_key=None,
                revision_order=_micros(created_at),
                revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                kind=DOCUMENT_EVIDENCE_KIND_V1,
                content=f"{label}: {channel.display_name}\nSlack file: {file_id}\n\n{text}",
                source_created_at=created_at,
                source_updated_at=created_at,
                author_locator=None,
                source_locator=(
                    f"slack://{authority.workspace_id}/{channel_id}/{message_timestamp}/file/"
                    f"{file_id}"
                ),
                access_assertion=AccessAssertionV1(
                    tenant_id=channel.access.tenant_id,
                    required_compartments=channel.access.required_compartments,
                ),
                attributes=(
                    ("slack_channel_id", channel_id),
                    ("slack_file_id", file_id),
                    ("slack_parent_message_timestamp", message_timestamp),
                    *_conversation_kind_attribute(channel),
                ),
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship="file_shared_in_channel",
                    object_kind="other",
                    reference_namespace="slack.channel.id",
                    reference_value=channel_id,
                ),
            ),
        )
    )
    return (_normalized_output(envelope),)


def normalize_slack_resource_page_v1(
    message: RawCaptureMessage,
    raw_page: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: SlackInstallationAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> tuple[NormalizationOutputV1, ...]:
    if not isinstance(message, (RawCaptureMessageV2, RawCaptureMessageV3)):
        raise ValueError("Slack resource normalization requires resource-bound raw custody")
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
    channel = _trusted_conversation(authority, channel_id)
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
        if item.get("type", "message") != "message" or item.get("subtype") not in (
            None,
            "file_share",
        ):
            outputs.append(_control(message, message_timestamp, "unsupported_message"))
            continue
        raw_text = item.get("text")
        if type(raw_text) is not str or not raw_text.strip():
            outputs.append(
                _control(
                    message,
                    message_timestamp,
                    "attachment_only_message" if item.get("files") else "empty_message",
                )
            )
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
        outputs.append(
            _message_output(
                message,
                delivery,
                authority,
                producer_versions,
                normalized_at,
                channel,
                item,
                message_timestamp=message_timestamp,
                created_at=created_at,
                revision_key=revision_key,
                updated_at=updated_at,
                raw_text=raw_text,
                thread_timestamp=thread_timestamp,
            )
        )
    if not outputs:
        outputs.append(_control(message, message.resource_id, "empty_page"))
    return tuple(outputs)


def normalize_slack_message_event_v1(
    message: RawCaptureMessage,
    raw_event: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: SlackInstallationAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> NormalizationOutputV1:
    if not isinstance(message, (RawCaptureMessageV2, RawCaptureMessageV3)):
        raise ValueError("Slack event normalization requires resource-bound raw custody")
    if not authority.enabled or normalized_at.tzinfo is None:
        raise ValueError("Slack event normalization requires active authority and aware time")
    if (
        message.tenant_id != authority.tenant_id
        or message.source_instance_id != authority.source_instance_id
        or message.connector_installation_id != authority.connector_installation_id
        or message.installation_generation != authority.installation_generation
        or message.ingress_kind != "slack_event"
        or message.resource_kind != "slack_message_event"
        or message.stream_name != "fyralis.v1.raw.slack"
        or delivery.stream_name != message.stream_name
        or hashlib.sha256(raw_event).hexdigest() != message.object_content_digest
        or len(raw_event) != message.object_content_length
    ):
        raise ValueError("Slack event delivery context does not match trusted authority")
    payload = _closed_object(raw_event)
    event_id = payload.get("event_id")
    event = payload.get("event")
    if (
        payload.get("type") != "event_callback"
        or payload.get("team_id") != authority.workspace_id
        or type(event_id) is not str
        or message.resource_id != f"event/{event_id}"
        or type(event) is not dict
        or event.get("type") != "message"
        or event.get("channel_type") != "channel"
    ):
        raise ValueError("malformed or untrusted Slack message event")
    channel_id = event.get("channel")
    channel = _trusted_conversation(authority, channel_id)
    if channel is None or channel.conversation_kind != "public_channel":
        raise ValueError("Slack event is outside trusted channel authority")
    event_timestamp, event_at = _timestamp(event.get("event_ts"))
    subtype = event.get("subtype")
    if subtype is None:
        message_timestamp, created_at = _timestamp(event.get("ts"))
        raw_text = event.get("text")
        if type(raw_text) is not str or not raw_text.strip() or event_at != created_at:
            raise ValueError("malformed Slack created message")
        thread_timestamp = event.get("thread_ts")
        if thread_timestamp is not None and (
            type(thread_timestamp) is not str or _TIMESTAMP.fullmatch(thread_timestamp) is None
        ):
            raise ValueError("malformed Slack thread timestamp")
        return _message_output(
            message,
            delivery,
            authority,
            producer_versions,
            normalized_at,
            channel,
            event,
            message_timestamp=message_timestamp,
            created_at=created_at,
            revision_key=message_timestamp,
            updated_at=created_at,
            raw_text=raw_text,
            thread_timestamp=thread_timestamp,
        )
    if subtype == "message_changed":
        item = event.get("message")
        if type(item) is not dict or item.get("type") != "message":
            raise ValueError("malformed Slack changed message")
        message_timestamp, created_at = _timestamp(item.get("ts"))
        raw_text = item.get("text")
        edited = item.get("edited")
        if (
            type(raw_text) is not str
            or (not raw_text.strip() and not item.get("files"))
            or type(edited) is not dict
        ):
            raise ValueError("malformed Slack changed message")
        revision_key, updated_at = _timestamp(edited.get("ts"))
        if updated_at < created_at or updated_at > event_at:
            raise ValueError("Slack changed-message times are inconsistent")
        if not raw_text.strip():
            return _control(message, message_timestamp, "attachment_only_message")
        thread_timestamp = item.get("thread_ts")
        if thread_timestamp is not None and (
            type(thread_timestamp) is not str or _TIMESTAMP.fullmatch(thread_timestamp) is None
        ):
            raise ValueError("malformed Slack thread timestamp")
        return _message_output(
            message,
            delivery,
            authority,
            producer_versions,
            normalized_at,
            channel,
            item,
            message_timestamp=message_timestamp,
            created_at=created_at,
            revision_key=revision_key,
            updated_at=updated_at,
            raw_text=raw_text,
            thread_timestamp=thread_timestamp,
        )
    if subtype == "message_deleted":
        source_timestamp, _ = _timestamp(event.get("deleted_ts"))
        lifecycle_payload = ItemLifecycleTransitionPayloadV1(
            source_item_key=f"{channel.channel_id}:{source_timestamp}",
            transition_kind=ItemLifecycleTransitionKindV1.DELETED,
            authority_version=_micros(event_at),
            destination_primary_object_claim=None,
        )
        domain = "fyralis.evidence.lifecycle.v1"
        encoded = json.dumps(
            lifecycle_payload.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        envelope = NormalizedEnvelopeV1(
            ItemLifecycleTransitionEnvelopeV1(
                schema_version=1,
                record_kind=NormalizedRecordKindV1.ITEM_LIFECYCLE_TRANSITION,
                authority_assertion=_authority_assertion(authority),
                raw_lineage=_raw_lineage(message, delivery),
                producer_versions=producer_versions,
                command_domain=domain,
                command_id_assertion=(
                    "slack_control_v1_" + hashlib.sha256(f"{domain}:{encoded}".encode()).hexdigest()
                ),
                normalized_at=normalized_at,
                payload=lifecycle_payload,
            )
        )
        return _normalized_output(envelope)
    raise ValueError(f"unsupported Slack message event at {event_timestamp}")


def _message_output(
    message: SlackResourceCaptureMessage,
    delivery: RawDeliveryV1,
    authority: SlackInstallationAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
    channel: SlackTrustedChannelV1,
    item: dict[str, object],
    *,
    message_timestamp: str,
    created_at: datetime,
    revision_key: str,
    updated_at: datetime,
    raw_text: str,
    thread_timestamp: object,
) -> NormalizationOutputV1:
    user = item.get("user")
    author = f"slack:user:{user}" if type(user) is str and user else None
    text = unicodedata.normalize("NFC", raw_text.replace("\r\n", "\n")).strip()
    label = (
        "Slack channel" if channel.conversation_kind == "public_channel" else "Slack conversation"
    )
    content = f"{label}: {channel.display_name}"
    if author is not None:
        content += f"\nSlack actor: {author}"
    content += f"\n\n{text}"
    source_item_key = f"{channel.channel_id}:{message_timestamp}"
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
            authority_assertion=_authority_assertion(authority),
            raw_lineage=_raw_lineage(message, delivery),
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
                    f"slack://{authority.workspace_id}/{channel.channel_id}/{message_timestamp}"
                ),
                access_assertion=AccessAssertionV1(
                    tenant_id=channel.access.tenant_id,
                    required_compartments=channel.access.required_compartments,
                ),
                attributes=(
                    ("slack_channel_id", channel.channel_id),
                    ("slack_thread_timestamp", str(thread_timestamp or message_timestamp)),
                    *_conversation_kind_attribute(channel),
                ),
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship="message_belongs_to_channel",
                    object_kind="other",
                    reference_namespace="slack.channel.id",
                    reference_value=channel.channel_id,
                ),
            ),
        )
    )
    return NormalizationOutputV1(
        stream_name="fyralis.v1.normalized.slack",
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=command.command_basis_digest,
        payload=serialize_normalized_envelope_v1(envelope),
    )


def _authority_assertion(authority: SlackInstallationAuthorityV1) -> AuthorityAssertionV1:
    return AuthorityAssertionV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="slack",
    )


def _raw_lineage(message: SlackResourceCaptureMessage, delivery: RawDeliveryV1) -> RawLineageV1:
    return RawLineageV1(
        raw_object_key=message.object_key,
        raw_content_digest_algorithm="sha256",
        raw_content_digest=message.object_content_digest,
        raw_topic=delivery.stream_name,
        partition=delivery.partition,
        offset=delivery.offset,
        ingress_kind=message.ingress_kind,
        delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
    )


def _normalized_output(envelope: NormalizedEnvelopeV1) -> NormalizationOutputV1:
    serialized = serialize_normalized_envelope_v1(envelope)
    return NormalizationOutputV1(
        stream_name="fyralis.v1.normalized.slack",
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=hashlib.sha256(serialized).hexdigest(),
        payload=serialized,
    )


def _resource(message: SlackResourceCaptureMessage) -> tuple[str, str | None]:
    parts = message.resource_id.split("/")
    if (
        message.resource_kind == "slack_channel_history"
        and len(parts) == 3
        and parts[0] == "channel"
        and parts[2] == "history"
    ):
        return parts[1], None
    if (
        message.resource_kind == "slack_channel_history"
        and len(parts) == 5
        and parts[0] == "channel"
        and parts[2] == "window"
        and parts[3].isdigit()
        and parts[4].isdigit()
        and int(parts[4]) > int(parts[3])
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
    if (
        message.resource_kind == "slack_thread_replies"
        and len(parts) == 7
        and parts[0] == "channel"
        and parts[2] == "thread"
        and _TIMESTAMP.fullmatch(parts[3]) is not None
        and parts[4] == "window"
        and parts[5].isdigit()
        and parts[6].isdigit()
        and int(parts[6]) > int(parts[5])
    ):
        return parts[1], parts[3]
    raise ValueError("malformed Slack resource context")


def _file_resource(resource_id: str) -> tuple[str, str, str]:
    parts = resource_id.split("/")
    if (
        len(parts) not in {4, 7}
        or parts[0] != "file"
        or not parts[1]
        or _TIMESTAMP.fullmatch(parts[2]) is None
        or _FILE_ID.fullmatch(parts[3]) is None
    ):
        raise ValueError("malformed Slack file resource context")
    if len(parts) == 7 and (
        parts[4] != "window"
        or not parts[5].isdigit()
        or not parts[6].isdigit()
        or int(parts[6]) <= int(parts[5])
    ):
        raise ValueError("malformed Slack file resource context")
    return parts[1], parts[2], parts[3]


def _trusted_conversation(
    authority: SlackInstallationAuthorityV1, channel_id: object
) -> SlackTrustedChannelV1 | None:
    return next(
        (
            item
            for item in (*authority.public_channels, *authority.restricted_conversations)
            if item.channel_id == channel_id
        ),
        None,
    )


def _conversation_kind_attribute(
    channel: SlackTrustedChannelV1,
) -> tuple[tuple[str, str], ...]:
    if channel.conversation_kind == "public_channel":
        return ()
    return (("slack_conversation_kind", channel.conversation_kind),)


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
    message: SlackResourceCaptureMessage, source_item_key: str, reason: str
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
