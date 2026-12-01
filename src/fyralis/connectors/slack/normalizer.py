import json
import re
import unicodedata
from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation

from fyralis.connectors.runtime import TrialFileCustody, TrialObservationSpool, TrialRawReceiptV1
from fyralis.ingestion import (
    NormalizedObservationV1,
    RawObjectLineageV1,
    SlackMessageObservationPayloadV1,
    SourceContainerClaimV1,
    TrialSourceAuthorityAssertionV1,
)

from .client import (
    SlackAcquisitionError,
    _conversation_display_name,
    _conversation_kind,
    slack_configuration_digest_v1,
)
from .export import slack_export_selection_digest_v1
from .types import (
    PUBLIC_SLACK_CONVERSATION_KINDS,
    SlackConversationKind,
    SlackExportSelectionV1,
    SlackInstallationConfigV1,
    SlackNormalizationSummaryV1,
)

NORMALIZER_VERSION = "trial-slack-normalizer-v1"
_SLACK_TIMESTAMP = re.compile(r"^[0-9]{1,20}\.[0-9]{1,10}$")


def _json(raw: bytes) -> object:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        return json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise SlackAcquisitionError("captured Slack page is malformed") from error


def _timestamp(value: object) -> tuple[str, datetime]:
    if type(value) is not str or _SLACK_TIMESTAMP.fullmatch(value) is None:
        raise SlackAcquisitionError("captured Slack message has malformed timestamp")
    try:
        decimal = Decimal(value)
        microseconds = int(decimal * 1_000_000)
        instant = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=microseconds)
    except (InvalidOperation, OverflowError) as error:
        raise SlackAcquisitionError("captured Slack message has malformed timestamp") from error
    return value, instant


def _lineage(receipt: TrialRawReceiptV1) -> RawObjectLineageV1:
    return RawObjectLineageV1(
        object_key=receipt.raw_object_key,
        content_digest=receipt.raw_digest,
        content_length=receipt.raw_length,
    )


def _reason_counts(reasons: Counter[str]) -> tuple[str, ...]:
    return tuple(f"{reason}:{reasons[reason]}" for reason in sorted(reasons))


def normalize_slack_capture_v1(
    custody: TrialFileCustody,
    configuration: SlackInstallationConfigV1 | SlackExportSelectionV1,
    spool: TrialObservationSpool,
    *,
    export_workspace_id: str | None = None,
) -> SlackNormalizationSummaryV1:
    manifest = custody.verify_sealed()
    if manifest.source_type != "slack":
        raise SlackAcquisitionError("sealed capture is not Slack")
    spool.assert_capture(manifest)
    sealed_resources = set(manifest.resource_ids)
    authority = custody.authority()
    if isinstance(configuration, SlackInstallationConfigV1):
        configuration_digest = slack_configuration_digest_v1(configuration)
        workspace_id = configuration.expected_workspace_id
    else:
        configuration_digest = slack_export_selection_digest_v1(configuration)
        if export_workspace_id is None or not export_workspace_id.strip():
            raise SlackAcquisitionError("Slack export normalization requires workspace identity")
        workspace_id = export_workspace_id
    if (
        authority.tenant_id != configuration.tenant_id
        or authority.source_instance_id != configuration.source_instance_id
        or authority.connector_installation_id != configuration.connector_installation_id
        or authority.installation_generation != configuration.installation_generation
        or authority.configuration_digest != configuration_digest
    ):
        raise SlackAcquisitionError("Slack normalization configuration does not match capture")

    conversations: dict[str, tuple[str, SlackConversationKind]] = {}
    for receipt, raw in custody.iter_all_pages("slack"):
        if receipt.resource_id not in sealed_resources:
            raise SlackAcquisitionError("captured Slack page is outside the sealed manifest")
        payload = _json(raw)
        if receipt.resource_id in {"channel-inventory", "export-channel-inventory"}:
            values = payload.get("channels") if type(payload) is dict else payload
        elif receipt.resource_id.startswith("conversation:"):
            values = [payload.get("channel")] if type(payload) is dict else None
        else:
            continue
        if type(values) is not list:
            raise SlackAcquisitionError("captured Slack channel inventory is malformed")
        for item in values:
            if type(item) is not dict or type(item.get("id")) is not str:
                raise SlackAcquisitionError("captured Slack channel is malformed")
            channel_id = item["id"]
            if channel_id in configuration.allowed_channel_ids:
                kind = _conversation_kind(item)
                name = _conversation_display_name(item, kind)
                conversations[channel_id] = (unicodedata.normalize("NFC", name), kind)
    if set(conversations) != configuration.allowed_channel_ids:
        raise SlackAcquisitionError("captured Slack inventory is missing an allowlisted channel")

    skipped: Counter[str] = Counter()
    truncations: Counter[str] = Counter()
    staged = 0
    duplicates = 0
    for receipt, raw in custody.iter_all_pages("slack"):
        if receipt.resource_id not in sealed_resources:
            raise SlackAcquisitionError("captured Slack page is outside the sealed manifest")
        resource = receipt.resource_id
        if not resource.startswith(("history:", "thread:", "export:")):
            continue
        parts = resource.split(":", 2)
        channel_id = parts[1]
        if channel_id not in configuration.allowed_channel_ids:
            raise SlackAcquisitionError("captured Slack page is outside the channel allowlist")
        parent_timestamp = parts[2] if parts[0] == "thread" else None
        payload = _json(raw)
        messages = payload.get("messages") if type(payload) is dict else payload
        if type(messages) is not list:
            raise SlackAcquisitionError("captured Slack message page is malformed")
        for message in messages:
            if type(message) is not dict:
                raise SlackAcquisitionError("captured Slack message is malformed")
            if parent_timestamp is not None and message.get("ts") == parent_timestamp:
                skipped["thread_parent_duplicate"] += 1
                continue
            if message.get("files"):
                skipped["attachments_require_governed_ingestion"] += len(message["files"])
            if message.get("type", "message") != "message" or message.get("subtype") not in (
                None,
                "file_share",
            ):
                skipped["unsupported_message"] += 1
                continue
            if message.get("bot_id") is not None:
                skipped["bot_message"] += 1
                continue
            raw_text = message.get("text")
            if type(raw_text) is not str or not raw_text.strip():
                skipped["empty_message"] += 1
                continue
            message_timestamp, created_at = _timestamp(message.get("ts"))
            edited = message.get("edited")
            revision_timestamp = message_timestamp
            updated_at = created_at
            if edited is not None:
                if type(edited) is not dict:
                    raise SlackAcquisitionError("captured Slack edit metadata is malformed")
                revision_timestamp, updated_at = _timestamp(edited.get("ts"))
            text = unicodedata.normalize("NFC", raw_text.replace("\r\n", "\n")).strip()
            truncated = len(text) > configuration.limits.max_message_characters
            if truncated:
                text = text[: configuration.limits.max_message_characters].rstrip()
                truncations["message_character_bound"] += 1
            thread_timestamp = message.get("thread_ts")
            if thread_timestamp is not None and type(thread_timestamp) is not str:
                raise SlackAcquisitionError("captured Slack thread timestamp is malformed")
            user = message.get("user")
            author = f"slack:user:{user}" if type(user) is str and user else None
            display_name, conversation_kind = conversations[channel_id]
            attributes: tuple[tuple[str, str], ...] = (
                ("slack_channel_id", channel_id),
                ("slack_thread_timestamp", thread_timestamp or message_timestamp),
            )
            if (
                isinstance(configuration, SlackInstallationConfigV1)
                and configuration.conversation_kinds != PUBLIC_SLACK_CONVERSATION_KINDS
            ):
                attributes += (("slack_conversation_kind", conversation_kind),)
            value = NormalizedObservationV1(
                source_type="slack",
                authority_assertion=TrialSourceAuthorityAssertionV1(
                    tenant_id=configuration.tenant_id,
                    source_instance_id=configuration.source_instance_id,
                    connector_installation_id=configuration.connector_installation_id,
                    installation_generation=configuration.installation_generation,
                ),
                provider_item_id=f"{channel_id}:{message_timestamp}",
                provider_revision_id=revision_timestamp,
                immutable_event_id=(f"slack:{channel_id}:{message_timestamp}:{revision_timestamp}"),
                payload=SlackMessageObservationPayloadV1(
                    channel_id=channel_id,
                    message_timestamp=message_timestamp,
                    thread_timestamp=thread_timestamp,
                    text=text,
                    truncated=truncated,
                ),
                source_created_at=created_at,
                source_updated_at=updated_at,
                author_locator=author,
                source_locator=(f"slack://{workspace_id}/{channel_id}/{message_timestamp}"),
                container_claim=SourceContainerClaimV1(
                    reference_namespace="slack.channel.id",
                    reference_value=channel_id,
                    display_name=display_name,
                    object_kind="other",
                ),
                attributes=attributes,
                raw_objects=(_lineage(receipt),),
                normalizer_version=NORMALIZER_VERSION,
            )
            if spool.stage(value):
                staged += 1
            else:
                duplicates += 1
    return SlackNormalizationSummaryV1(
        staged=staged,
        duplicates=duplicates,
        skip_reasons=_reason_counts(skipped),
        truncation_reasons=_reason_counts(truncations),
    )
