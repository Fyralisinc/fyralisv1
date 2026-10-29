from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta

import pytest

from fyralis.connectors.gmail import (
    GmailAcquisitionError,
    coalesce_gmail_push_notifications_v1,
    gmail_acquisition_installation_v1,
    gmail_mailbox_resource_v1,
    parse_gmail_push_notification_v1,
    wake_gmail_mailbox_v1,
)
from fyralis.connectors.runtime import PostgresAcquisitionState
from tests.connectors.test_gmail_custody import _configuration


def _push(
    *,
    mailbox: str = "operator@example.invalid",
    history_id: str = "987654350",
    message_id: str = "pubsub-001",
) -> bytes:
    data = json.dumps(
        {"emailAddress": mailbox, "historyId": history_id},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return json.dumps(
        {
            "message": {
                "data": base64.urlsafe_b64encode(data).decode().rstrip("="),
                "messageId": message_id,
                "publishTime": "2026-10-29T15:00:00Z",
            },
            "subscription": "projects/synthetic/subscriptions/gmail",
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def test_push_parser_extracts_only_a_mailbox_wakeup_marker() -> None:
    notification = parse_gmail_push_notification_v1(_push())

    assert notification.email_address == "operator@example.invalid"
    assert notification.history_id == "987654350"
    assert notification.pubsub_message_id == "pubsub-001"
    assert notification.published_at == datetime(2026, 10, 29, 15, 0, tzinfo=UTC)
    assert "credential" not in notification.model_dump_json()


def test_push_parser_rejects_unknown_or_malformed_payloads() -> None:
    unknown = json.loads(_push())
    unknown["message"]["unexpected"] = True
    with pytest.raises(GmailAcquisitionError, match="fields"):
        parse_gmail_push_notification_v1(json.dumps(unknown).encode())

    malformed = json.loads(_push())
    malformed["message"]["data"] = "not-base64!"
    with pytest.raises(GmailAcquisitionError, match="data"):
        parse_gmail_push_notification_v1(json.dumps(malformed).encode())


def test_push_coalescing_keeps_latest_marker_per_mailbox_and_detects_collision() -> None:
    values = (
        parse_gmail_push_notification_v1(_push(history_id="9", message_id="pubsub-001")),
        parse_gmail_push_notification_v1(_push(history_id="100", message_id="pubsub-002")),
        parse_gmail_push_notification_v1(
            _push(
                mailbox="finance@example.invalid",
                history_id="50",
                message_id="pubsub-003",
            )
        ),
    )

    coalesced = coalesce_gmail_push_notifications_v1(values)

    assert [(item.email_address, item.history_id) for item in coalesced] == [
        ("finance@example.invalid", "50"),
        ("operator@example.invalid", "100"),
    ]
    collision = values[0].model_copy(update={"history_id": "10"})
    with pytest.raises(GmailAcquisitionError, match="message ID collision"):
        coalesce_gmail_push_notifications_v1((values[0], collision))


def test_push_only_wakes_durable_polling_and_never_replaces_its_cursor(
    connection_factory,
) -> None:
    configuration = _configuration("http://127.0.0.1:43123")
    installation = gmail_acquisition_installation_v1(configuration)
    resource = gmail_mailbox_resource_v1(installation, mailbox_address="operator@example.invalid")
    state = PostgresAcquisitionState(connection_factory)
    state.register_installation(installation, now=datetime(2026, 10, 29, 14, 0, tzinfo=UTC))
    state.register_resource(resource, now=datetime(2026, 10, 29, 14, 0, tzinfo=UTC))
    lease = state.acquire_next_lease(
        installation,
        owner_id="gmail-poll-worker",
        now=datetime(2026, 10, 29, 14, 0, tzinfo=UTC),
        ttl=timedelta(minutes=1),
        resource_id=resource.resource_id,
    )
    state.defer_leased_resource(
        installation,
        lease,
        next_eligible_at=datetime(2026, 10, 29, 16, 0, tzinfo=UTC),
        now=datetime(2026, 10, 29, 14, 0, tzinfo=UTC),
    )
    state.release_lease(installation, lease, now=datetime(2026, 10, 29, 14, 0, tzinfo=UTC))
    before = state.cursor(installation, resource)

    changed = wake_gmail_mailbox_v1(
        state,
        installation,
        configuration,
        parse_gmail_push_notification_v1(_push()),
        now=datetime(2026, 10, 29, 15, 0, tzinfo=UTC),
    )

    after = state.cursor(installation, resource)
    assert changed is True
    assert after.cursor_value == before.cursor_value
    assert after.cursor_version == before.cursor_version
    assert after.next_eligible_at == datetime(2026, 10, 29, 15, 0, tzinfo=UTC)
