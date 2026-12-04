"""Authenticated Slack lifecycle signals in raw custody, never a grant-revocation assertion.

Slack tokens_revoked identifies users, not token/grant generations, and uninstall/revocation events
may arrive out of order. Only ordinary guarded polling/refresh determines current grant usability.
https://docs.slack.dev/reference/events/tokens_revoked/
https://docs.slack.dev/reference/events/app_uninstalled/

The healthy native runner defaults to five-minute polling windows. These signals do not accelerate
that schedule: current-grant failure detection waits for ordinary eligible work and its existing
backfill, rate-limit and retry policy. This is not an immediate revocation or fixed latency promise.
Only public-channel message events are currently supported; private/DM edit/delete and file
lifecycle events are not subscribed or claimed. Restricted history/thread/file polling is separate.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Literal

from pydantic import SecretStr

from fyralis.connectors import RawCustodyConflict, RawObjectReceiptV3, RawObjectStore
from fyralis.connectors import SlackAcquisitionError, SlackInstallationConfigV1
from fyralis.connectors import (
    slack_event_object as _closed_object,
    verify_slack_request_signature_v1,
)

_KINDS = {"app_uninstalled", "tokens_revoked"}
_IDENTIFIER = re.compile(r"^[A-Za-z0-9_-]{1,255}$")


@dataclass(frozen=True)
class SlackSourceControlSignalV1:
    event_id: str
    event_kind: Literal["app_uninstalled", "tokens_revoked"]
    event_time: int
    workspace_id: str
    provider_reported_app_id: str
    authorizing_user_mentioned: bool | None
    classification: Literal["grant_generation_ambiguous"] = "grant_generation_ambiguous"


def slack_source_control_kind_v1(body: bytes) -> str | None:
    event = _closed_object(body).get("event")
    kind = event.get("type") if type(event) is dict else None
    return kind if type(kind) is str and kind in _KINDS else None


def custody_slack_source_control_v1(
    configuration: SlackInstallationConfigV1,
    *,
    headers: Mapping[str, str],
    body: bytes,
    signing_secret: SecretStr,
    now: datetime,
    current_configuration: Callable[[], SlackInstallationConfigV1],
    objects: RawObjectStore,
) -> tuple[SlackSourceControlSignalV1, RawObjectReceiptV3]:
    """Verify exact bytes/workspace, then store a recoverable generation-bound audit envelope.

    There is no Kafka publication, canonical message, forced refresh, lifecycle mutation or wake.
    Current polling retains its existing bounded cadence; this signal cannot assert which grant
    was revoked. The app ID is a signed provider fact, not a separately configured app-ID match.
    """
    if not configuration.enabled or current_configuration() != configuration:
        raise SlackAcquisitionError("Slack source-control authority changed")
    verify_slack_request_signature_v1(
        headers=headers,
        body=body,
        signing_secret=signing_secret,
        now=now,
    )
    payload = _closed_object(body)
    event = payload.get("event")
    event_id, event_time, app_id = (
        payload.get("event_id"),
        payload.get("event_time"),
        payload.get("api_app_id"),
    )
    if (
        payload.get("type") != "event_callback"
        or payload.get("team_id") != configuration.expected_workspace_id
        or type(event) is not dict
        or type(event.get("type")) is not str
        or event.get("type") not in _KINDS
        or type(event_id) is not str
        or _IDENTIFIER.fullmatch(event_id) is None
        or type(app_id) is not str
        or _IDENTIFIER.fullmatch(app_id) is None
        or type(event_time) is not int
        or event_time < 1
    ):
        raise SlackAcquisitionError("Slack source-control identity or workspace is invalid")
    mentioned = None
    if event["type"] == "tokens_revoked":
        tokens = event.get("tokens")
        if type(tokens) is not dict or not tokens or set(tokens) - {"oauth", "bot"}:
            raise SlackAcquisitionError("Slack source-control revoked users are malformed")
        for users in tokens.values():
            if type(users) is not list or any(
                type(user) is not str or _IDENTIFIER.fullmatch(user) is None for user in users
            ):
                raise SlackAcquisitionError("Slack source-control revoked users are malformed")
        if configuration.authorized_user_id is not None:
            mentioned = configuration.authorized_user_id in tokens.get("oauth", [])
    signal = SlackSourceControlSignalV1(
        event_id, event["type"], event_time, configuration.expected_workspace_id, app_id, mentioned
    )
    envelope = json.dumps(
        {
            "schema_version": "slack-source-control-custody-v1",
            "tenant_id": configuration.tenant_id,
            "source_instance_id": configuration.source_instance_id,
            "connector_installation_id": configuration.connector_installation_id,
            "installation_generation": configuration.installation_generation,
            "signal": asdict(signal),
            "payload_digest": hashlib.sha256(body).hexdigest(),
            "body_base64": base64.b64encode(body).decode("ascii"),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    digest = hashlib.sha256(envelope).hexdigest()
    key = "raw/v3/" + digest
    if current_configuration() != configuration:
        raise SlackAcquisitionError("Slack source-control authority changed before custody")
    try:
        receipt = RawObjectReceiptV3.model_validate(
            objects.put_if_absent(key, envelope, digest).model_dump(mode="python"), strict=True
        )
    except ValueError as error:
        raise RawCustodyConflict("Slack source-control custody receipt is invalid") from error
    if (
        receipt.object_key != key
        or receipt.content_digest != digest
        or receipt.content_length != len(envelope)
    ):
        raise RawCustodyConflict("Slack source-control custody receipt differs from exact bytes")
    if current_configuration() != configuration:
        raise SlackAcquisitionError("Slack source-control authority changed after custody")
    return signal, receipt


__all__ = [
    "SlackSourceControlSignalV1",
    "custody_slack_source_control_v1",
    "slack_source_control_kind_v1",
]
