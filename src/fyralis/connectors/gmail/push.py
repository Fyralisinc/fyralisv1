from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime
from typing import Annotated, cast

from pydantic import Field, field_validator

from fyralis.connectors.runtime import AcquisitionInstallationV1, PostgresAcquisitionState
from fyralis.foundation import Contract, PrincipalId

from .errors import GmailAcquisitionError
from .governed import gmail_mailbox_resource_v1
from .lifecycle import gmail_acquisition_installation_v1
from .types import GmailInstallationConfigV1, GmailMailboxV1

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]


class GmailPushNotificationV1(Contract):
    email_address: Annotated[str, Field(min_length=3, max_length=320)]
    history_id: NonBlank
    pubsub_message_id: NonBlank
    published_at: datetime
    subscription: NonBlank

    @field_validator("email_address")
    @classmethod
    def normalize_email_address(cls, value: str) -> str:
        return GmailMailboxV1(
            email_address=value,
            owner_principal_id=PrincipalId("push-validation-only"),
        ).email_address

    @field_validator("history_id")
    @classmethod
    def history_is_decimal(cls, value: str) -> str:
        if not value.isascii() or not value.isdigit():
            raise ValueError("Gmail push history ID must be decimal")
        return value

    @field_validator("published_at")
    @classmethod
    def publication_is_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Gmail push publication time must be timezone-aware")
        return value


def parse_gmail_push_notification_v1(raw_body: bytes) -> GmailPushNotificationV1:
    """Parse one already-authenticated wrapped Pub/Sub request without treating it as content."""

    outer = _closed_json(raw_body, label="Gmail Pub/Sub envelope")
    if set(outer) != {"message", "subscription"}:
        raise GmailAcquisitionError("Gmail Pub/Sub envelope has invalid fields")
    message = outer["message"]
    if type(message) is not dict or set(message) != {"data", "messageId", "publishTime"}:
        raise GmailAcquisitionError("Gmail Pub/Sub message has invalid fields")
    subscription = outer["subscription"]
    if type(subscription) is not str:
        raise GmailAcquisitionError("Gmail Pub/Sub subscription is malformed")
    decoded = _base64url(message["data"])
    payload = _closed_json(decoded, label="Gmail push data")
    if set(payload) != {"emailAddress", "historyId"}:
        raise GmailAcquisitionError("Gmail push data has invalid fields")
    try:
        publish_time = message["publishTime"]
        if type(publish_time) is not str:
            raise ValueError
        return GmailPushNotificationV1(
            email_address=_string(payload["emailAddress"]),
            history_id=_string(payload["historyId"]),
            pubsub_message_id=_string(message["messageId"]),
            published_at=datetime.fromisoformat(publish_time),
            subscription=subscription,
        )
    except (TypeError, ValueError) as error:
        raise GmailAcquisitionError("Gmail push notification is malformed") from error


def coalesce_gmail_push_notifications_v1(
    notifications: tuple[GmailPushNotificationV1, ...],
) -> tuple[GmailPushNotificationV1, ...]:
    """Retain the greatest wake marker per mailbox; polling remains authoritative."""

    latest: dict[str, GmailPushNotificationV1] = {}
    by_message: dict[str, GmailPushNotificationV1] = {}
    for raw in notifications:
        if type(raw) is not GmailPushNotificationV1:
            raise TypeError("Gmail push coalescing requires exact notification contracts")
        value = GmailPushNotificationV1.model_validate(raw.model_dump(mode="python"), strict=True)
        prior_message = by_message.get(value.pubsub_message_id)
        if prior_message is not None and prior_message != value:
            raise GmailAcquisitionError("Gmail Pub/Sub message ID collision")
        by_message[value.pubsub_message_id] = value
        prior = latest.get(value.email_address)
        if prior is None or _history_key(value.history_id) > _history_key(prior.history_id):
            latest[value.email_address] = value
    return tuple(latest[key] for key in sorted(latest))


def wake_gmail_mailbox_v1(
    state: PostgresAcquisitionState,
    installation: AcquisitionInstallationV1,
    configuration: GmailInstallationConfigV1,
    notification: GmailPushNotificationV1,
    *,
    now: datetime,
) -> bool:
    """Schedule periodic history recovery sooner; never trust push as a cursor."""

    if type(configuration) is not GmailInstallationConfigV1:
        raise TypeError("Gmail push wake requires an exact installation configuration")
    if type(notification) is not GmailPushNotificationV1:
        raise TypeError("Gmail push wake requires an exact notification")
    authority = GmailInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    wake = GmailPushNotificationV1.model_validate(
        notification.model_dump(mode="python"), strict=True
    )
    if gmail_acquisition_installation_v1(authority) != installation:
        raise GmailAcquisitionError("Gmail push authority does not match installation")
    if wake.email_address not in {item.email_address for item in authority.selected_mailboxes}:
        raise GmailAcquisitionError("Gmail push mailbox is not selected")
    resource = gmail_mailbox_resource_v1(installation, mailbox_address=wake.email_address)
    return state.wake_resource(installation, resource, now=now)


def _closed_json(raw: bytes, *, label: str) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError
            value[key] = item
        return value

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise GmailAcquisitionError(f"{label} is malformed") from error
    if type(value) is not dict:
        raise GmailAcquisitionError(f"{label} is malformed")
    return cast(dict[str, object], value)


def _base64url(value: object) -> bytes:
    if type(value) is not str or not value or len(value) > 16_384:
        raise GmailAcquisitionError("Gmail push data is malformed")
    try:
        return base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    except (ValueError, binascii.Error) as error:
        raise GmailAcquisitionError("Gmail push data is malformed") from error


def _string(value: object) -> str:
    if type(value) is not str:
        raise ValueError
    return value


def _history_key(value: str) -> tuple[int, str]:
    normalized = value.lstrip("0") or "0"
    return len(normalized), normalized
