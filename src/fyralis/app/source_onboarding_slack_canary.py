"""Bounded disabled Slack work custody and local current-parser preview.

No broker, typed-authority store or Evidence writer is involved. Parser envelopes are discarded;
its required native stream label and temporary enabled authority do not establish transport proof.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from fyralis.app.source_activation_slack import slack_installation_authority_v1
from fyralis.connectors import (
    NormalizationOutputKindV1,
    RawCaptureMessageV3,
    RawDeliveryV1,
    SlackAcquisitionError,
    SlackClientV1,
    SlackInstallationConfigV1,
    SourceRuntimeCredentialV1,
    TrialCaptureAuthorityV1,
    TrialFileCustody,
    normalize_slack_raw_v3,
)
from fyralis.connectors import (
    parse_slack_snapshot_json as _json,
)
from fyralis.connectors import (
    slack_conversation_kind as _conversation_kind,
)
from fyralis.connectors import (
    slack_list as _list,
)
from fyralis.connectors import (
    slack_next_cursor as _next_cursor,
)
from fyralis.connectors import (
    slack_object as _object,
)
from fyralis.connectors import (
    slack_snapshot_timestamp as _timestamp,
)
from fyralis.connectors import (
    validate_slack_response as _validate_slack,
)
from fyralis.ingestion import EvidenceSnapshotEnvelopeV1, deserialize_normalized_envelope


def capture_slack_onboarding_canary_v1(
    *,
    configuration: SlackInstallationConfigV1,
    credential: SourceRuntimeCredentialV1,
    root: Path,
    current_configuration: Callable[[], SlackInstallationConfigV1],
    item_limit: int,
    credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
) -> int:
    """Read identity, selected metadata and one history sample under unchanged HTTP limits.

    Caller supplies a fresh review root for every explicit attempt. A same-review restart verifies
    sealed hashes and exact configuration before reusing raw custody. This is not history coverage.
    """
    if type(item_limit) is not int or not 1 <= item_limit <= 200:
        raise SlackAcquisitionError("Slack onboarding canary item bound is invalid")

    def check_current() -> None:
        if configuration.enabled or current_configuration() != configuration:
            raise SlackAcquisitionError(
                "Slack canary disabled authority changed; review scope again"
            )

    check_current()
    # Only a local parser authority: this copy is neither persisted nor returned for activation.
    authority = slack_installation_authority_v1(configuration.model_copy(update={"enabled": True}))
    selected_id = min(configuration.allowed_channel_ids)
    selected = next(
        item for item in configuration.selected_conversations if item.channel_id == selected_id
    )
    client = SlackClientV1(configuration, credential, credential_refresh=credential_refresh)
    custody = TrialFileCustody(root)
    digest = hashlib.sha256(
        json.dumps(
            {
                "configuration": configuration.model_dump(mode="json"),
                "item_limit": item_limit,
                "review_root": str(root.resolve()),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    custody.bind_authority(
        TrialCaptureAuthorityV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            configuration_digest=digest,
        )
    )
    resource = f"history:{selected_id}"
    resources = ("identity", f"conversation:{selected_id}", resource)
    if custody.is_sealed():
        manifest = custody.verify_sealed()
        if manifest.source_type != "slack" or set(manifest.resource_ids) != set(resources):
            raise SlackAcquisitionError("Slack canary custody scope changed")
    history_raw = b""
    history_receipt = None
    for resource_id in resources:
        pages = custody.read_resource_pages("slack", resource_id)
        if len(pages) > 1:
            raise SlackAcquisitionError("Slack canary has unexpected pages")
        check_current()
        if not pages:
            if resource_id == "identity":
                response = client._get("/api/auth.test")
            elif resource_id.startswith("conversation:"):
                response = client._get("/api/conversations.info", {"channel": selected_id})
            else:
                response = client._get(
                    "/api/conversations.history",
                    {
                        "channel": selected_id,
                        "inclusive": "true",
                        "limit": item_limit,
                        "oldest": configuration.oldest_timestamp,
                    },
                )
            check_current()
            custody.commit_page(
                source_type="slack",
                resource_id=resource_id,
                cursor_before=None,
                cursor_after=None,
                complete=True,  # Only this bounded review sample is complete.
                raw_response=response.raw,
            )
            pages = custody.read_resource_pages("slack", resource_id)
        receipt, raw = pages[0]
        if (
            len(raw) != receipt.raw_length
            or len(raw) > configuration.http_limits.max_response_bytes
        ):
            raise SlackAcquisitionError("Slack canary exceeded its HTTP response bound")
        payload = _validate_slack(_object(_json(raw), "canary response"))
        if resource_id == "identity":
            if payload.get("team_id") != configuration.expected_workspace_id:
                raise SlackAcquisitionError("Slack workspace identity does not match authority")
            if configuration.authorized_user_id is not None and (
                payload.get("bot_id") is not None
                or payload.get("user_id") != configuration.authorized_user_id
            ):
                raise SlackAcquisitionError("Slack authorizing user does not match authority")
            if authority.restricted_conversations and configuration.authorized_user_id is None:
                raise SlackAcquisitionError("Slack restricted canary requires its authorizing user")
        elif resource_id.startswith("conversation:"):
            conversation = _object(payload.get("channel"), "conversation")
            if (
                conversation.get("id") != selected_id
                or _conversation_kind(conversation) != selected.conversation_kind
            ):
                raise SlackAcquisitionError(
                    "Slack conversation scope or kind does not match authority"
                )
            if (
                selected.conversation_kind == "private_channel"
                and conversation.get("is_member") is not True
            ):
                raise SlackAcquisitionError(
                    "Slack authorizing user is not a private channel member"
                )
        else:
            messages = _list(payload.get("messages"), "messages")
            if len(messages) > item_limit:
                raise SlackAcquisitionError("Slack canary exceeded its item bound")
            _next_cursor(payload)
            for value in messages:
                item = _object(value, "message")
                timestamp, _ = _timestamp(item.get("ts"))
                if Decimal(timestamp) < Decimal(configuration.oldest_timestamp):
                    raise SlackAcquisitionError("Slack message predates approved history")
                text = item.get("text")
                if (
                    isinstance(text, str)
                    and len(text) > configuration.limits.max_message_characters
                ):
                    raise SlackAcquisitionError("Slack canary exceeded its message character bound")
            history_raw, history_receipt = raw, receipt
    assert history_receipt is not None
    # Native stream spelling is required by the parser. These synthetic local delivery coordinates
    # never leave this preview and cannot certify Kafka receipt or canonical publication.
    message = RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        capture_id=history_receipt.raw_digest[:32],
        captured_at=datetime.now(UTC),
        ingress_kind="slack_poll",
        resource_kind="slack_channel_history",
        resource_id=f"channel/{selected_id}/history",
        stream_name="fyralis.v1.raw.slack",
        object_key=f"raw/v3/{history_receipt.raw_digest}",
        object_content_digest=history_receipt.raw_digest,
        object_content_length=history_receipt.raw_length,
    )
    outputs = normalize_slack_raw_v3(
        message,
        history_raw,
        RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=0,
            message=message.model_dump_json().encode(),
        ),
        authority=authority,
    )
    snapshots = [
        deserialize_normalized_envelope(item.payload)
        for item in outputs
        if item.kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE
    ]
    if any(not isinstance(item.root, EvidenceSnapshotEnvelopeV1) for item in snapshots):
        raise SlackAcquisitionError("Slack canary did not produce message snapshots")
    check_current()
    custody.seal("slack", resources)
    custody.verify_sealed()
    check_current()
    return len(snapshots)


__all__ = ["capture_slack_onboarding_canary_v1"]
