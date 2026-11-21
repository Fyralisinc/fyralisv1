from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from pydantic import SecretStr

from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV3,
    RawCustodyReceiptV3,
    RawObjectStore,
    capture_raw_page_v3,
)

from .client import SlackAcquisitionError
from .types import SlackInstallationAuthorityV1

_EVENT_ID = re.compile(r"^[A-Za-z0-9_-]{1,255}$")
_EVENT_KINDS = frozenset({"message_created", "message_changed", "message_deleted"})
_FILE_EVENTS = frozenset({"file_change", "file_deleted", "file_unshared", "file_shared"})


@dataclass(frozen=True)
class SlackVerifiedEventV1:
    event_id: str
    event_kind: str
    channel_id: str
    event_time: int
    captured_at: datetime
    payload_digest: str


@dataclass
class _SlackEventPage:
    installation_generation: int
    raw_response: bytes
    raw_digest: str


def verify_slack_event_v1(
    authority: SlackInstallationAuthorityV1,
    *,
    headers: Mapping[str, str],
    body: bytes,
    signing_secret: SecretStr,
    now: datetime,
    tolerance: timedelta = timedelta(minutes=5),
) -> SlackVerifiedEventV1:
    if not authority.enabled:
        raise SlackAcquisitionError("Slack connector is disabled")
    requested_at = verify_slack_request_signature_v1(
        headers=headers,
        body=body,
        signing_secret=signing_secret,
        now=now,
        tolerance=tolerance,
    )
    payload = _closed_object(body)
    if payload.get("type") != "event_callback" or payload.get("team_id") != authority.workspace_id:
        raise SlackAcquisitionError("Slack event workspace is not trusted")
    event_id = payload.get("event_id")
    event_time = payload.get("event_time")
    event = payload.get("event")
    if (
        type(event_id) is not str
        or _EVENT_ID.fullmatch(event_id) is None
        or type(event_time) is not int
        or event_time < 1
        or type(event) is not dict
        or event.get("type") not in {"message", *_FILE_EVENTS}
    ):
        raise SlackAcquisitionError("Slack event identity is malformed")
    if event.get("type") in _FILE_EVENTS:
        file_id = event.get("file_id") or (
            event.get("file", {}).get("id")
            if isinstance(event.get("file"), dict)
            else event.get("file")
        )
        channel_id = event.get("channel_id") or event.get("channel")
        if not isinstance(file_id, str) or re.fullmatch(r"[A-Za-z0-9_-]{1,255}", file_id) is None:
            raise SlackAcquisitionError("Slack file event identity is malformed")
        channels = {
            c.channel_id for c in (*authority.public_channels, *authority.restricted_conversations)
        }
        if channel_id is not None and channel_id not in channels:
            raise SlackAcquisitionError("Slack file event channel is outside trusted scope")
        return SlackVerifiedEventV1(
            event_id=event_id,
            event_kind=event["type"],
            channel_id=channel_id or "",
            event_time=event_time,
            captured_at=requested_at,
            payload_digest=hashlib.sha256(body).hexdigest(),
        )
    subtype = event.get("subtype")
    event_kind = "message_created" if subtype is None else subtype
    channel_id = event.get("channel")
    if event_kind not in _EVENT_KINDS:
        raise SlackAcquisitionError("Slack event kind is unsupported")
    if event.get("channel_type") != "channel":
        raise SlackAcquisitionError("Slack event is outside public-channel scope")
    if type(channel_id) is not str or channel_id not in {
        channel.channel_id for channel in authority.public_channels
    }:
        raise SlackAcquisitionError("Slack event channel is outside trusted scope")
    return SlackVerifiedEventV1(
        event_id=event_id,
        event_kind=event_kind,
        channel_id=channel_id,
        event_time=event_time,
        captured_at=requested_at,
        payload_digest=hashlib.sha256(body).hexdigest(),
    )


def verify_slack_request_signature_v1(
    *,
    headers: Mapping[str, str],
    body: bytes,
    signing_secret: SecretStr,
    now: datetime,
    tolerance: timedelta = timedelta(minutes=5),
) -> datetime:
    """Verify Slack's exact signed request bytes before parsing any request kind."""

    if now.tzinfo is None or tolerance <= timedelta(0):
        raise ValueError("Slack request verification requires aware time and positive tolerance")
    normalized_headers: dict[str, str] = {}
    for key, value in headers.items():
        normalized = key.casefold()
        if normalized in normalized_headers:
            raise SlackAcquisitionError("Slack request headers are ambiguous")
        normalized_headers[normalized] = value
    raw_timestamp = normalized_headers.get("x-slack-request-timestamp", "")
    if not raw_timestamp.isdigit() or str(int(raw_timestamp)) != raw_timestamp:
        raise SlackAcquisitionError("Slack request timestamp is malformed")
    requested_at = datetime.fromtimestamp(int(raw_timestamp), tz=UTC)
    if abs(now - requested_at) > tolerance:
        raise SlackAcquisitionError("Slack request timestamp is outside the replay window")
    supplied = normalized_headers.get("x-slack-signature", "")
    basis = b"v0:" + raw_timestamp.encode() + b":" + body
    expected = (
        "v0="
        + hmac.new(signing_secret.get_secret_value().encode(), basis, hashlib.sha256).hexdigest()
    )
    if not hmac.compare_digest(supplied, expected):
        raise SlackAcquisitionError("Slack request signature is invalid")
    return requested_at


def verify_slack_url_challenge_v1(
    *,
    headers: Mapping[str, str],
    body: bytes,
    signing_secret: SecretStr,
    now: datetime,
) -> str:
    """Return a bounded URL-verification challenge only after signature verification."""

    verify_slack_request_signature_v1(
        headers=headers,
        body=body,
        signing_secret=signing_secret,
        now=now,
    )
    payload = _closed_object(body)
    challenge = payload.get("challenge")
    if (
        set(payload) != {"token", "challenge", "type"}
        or payload.get("type") != "url_verification"
        or type(payload.get("token")) is not str
        or type(challenge) is not str
        or not challenge
        or len(challenge) > 512
    ):
        raise SlackAcquisitionError("Slack URL verification body is malformed")
    return challenge


def slack_request_type_v1(body: bytes) -> str:
    request_type = _closed_object(body).get("type")
    if request_type not in {"url_verification", "event_callback"}:
        raise SlackAcquisitionError("Slack request kind is unsupported")
    return request_type


def capture_verified_slack_event_v1(
    authority: SlackInstallationAuthorityV1,
    *,
    headers: Mapping[str, str],
    body: bytes,
    signing_secret: SecretStr,
    now: datetime,
    current_authority: Callable[[], SlackInstallationAuthorityV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV3:
    if current_authority() != authority:
        raise SlackAcquisitionError("Slack installation authority changed before event custody")
    verified = verify_slack_event_v1(
        authority,
        headers=headers,
        body=body,
        signing_secret=signing_secret,
        now=now,
    )
    if current_authority() != authority:
        raise SlackAcquisitionError("Slack installation authority changed during event custody")
    identity = json.dumps(
        {
            "event_id": verified.event_id,
            "installation_generation": authority.installation_generation,
            "source_instance_id": str(authority.source_instance_id),
            "tenant_id": str(authority.tenant_id),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    command = RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(identity).hexdigest()[:32],
        captured_at=verified.captured_at,
        ingress_kind="slack_event",
        resource_kind="slack_file_event"
        if verified.event_kind in _FILE_EVENTS
        else "slack_message_event",
        resource_id=f"event/{verified.event_id}",
        stream_name="fyralis.v1.raw.slack",
    )
    return capture_raw_page_v3(
        command,
        _SlackEventPage(
            installation_generation=authority.installation_generation,
            raw_response=body,
            raw_digest=verified.payload_digest,
        ),
        objects=objects,
        broker=broker,
    )


def _closed_object(body: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        value = json.loads(body, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise SlackAcquisitionError("Slack event body is malformed") from error
    if type(value) is not dict:
        raise SlackAcquisitionError("Slack event body is malformed")
    return value
