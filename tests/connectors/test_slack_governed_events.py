from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCustodyConflict,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from fyralis.connectors.slack import (
    SlackAcquisitionError,
    SlackInstallationAuthorityV1,
    SlackTrustedChannelV1,
    capture_verified_slack_event_v1,
    normalize_slack_message_event_v1,
    slack_request_type_v1,
    verify_slack_event_v1,
    verify_slack_url_challenge_v1,
)
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    ItemLifecycleTransitionEnvelopeV1,
    ItemLifecycleTransitionKindV1,
    ProducerVersionsV1,
    deserialize_normalized_envelope,
)

NOW = datetime(2026, 10, 1, 15, 50, 30, tzinfo=UTC)
FIXTURES = Path(__file__).parent / "fixtures" / "slack" / "trial_v1"
SECRET = SecretStr("synthetic-slack-signing-secret")


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _authority() -> SlackInstallationAuthorityV1:
    return SlackInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        workspace_id="T-SYNTHETIC",
        approved_history_start=datetime(2024, 1, 1, tzinfo=UTC),
        public_channels=(
            SlackTrustedChannelV1(
                channel_id="C-ALLOWED",
                display_name="synthetic-release",
                access=AccessLabel(tenant_id="tenant-synthetic"),
            ),
        ),
    )


def _headers(body: bytes, *, requested_at: datetime = NOW) -> dict[str, str]:
    timestamp = str(int(requested_at.timestamp()))
    basis = b"v0:" + timestamp.encode() + b":" + body
    signature = (
        "v0=" + hmac.new(SECRET.get_secret_value().encode(), basis, hashlib.sha256).hexdigest()
    )
    return {
        "X-Slack-Request-Timestamp": timestamp,
        "X-Slack-Signature": signature,
    }


def test_event_signature_exact_bytes_timestamp_and_authority_are_required() -> None:
    body = _fixture("event_message_changed.json")
    verified = verify_slack_event_v1(
        _authority(), headers=_headers(body), body=body, signing_secret=SECRET, now=NOW
    )

    assert verified.event_id == "Ev-SYNTHETIC-CHANGE-1"
    assert verified.channel_id == "C-ALLOWED"
    assert verified.event_kind == "message_changed"
    assert verified.payload_digest == hashlib.sha256(body).hexdigest()

    with pytest.raises(SlackAcquisitionError, match="signature"):
        verify_slack_event_v1(
            _authority(), headers=_headers(body), body=body + b" ", signing_secret=SECRET, now=NOW
        )
    with pytest.raises(SlackAcquisitionError, match="timestamp"):
        verify_slack_event_v1(
            _authority(),
            headers=_headers(body, requested_at=NOW - timedelta(minutes=6)),
            body=body,
            signing_secret=SECRET,
            now=NOW,
        )
    outside = json.dumps(
        {**json.loads(body), "event": {**json.loads(body)["event"], "channel": "C-OTHER"}},
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    with pytest.raises(SlackAcquisitionError, match="outside trusted scope"):
        verify_slack_event_v1(
            _authority(),
            headers=_headers(outside),
            body=outside,
            signing_secret=SECRET,
            now=NOW,
        )


def test_signed_url_verification_is_bounded_and_does_not_need_workspace_authority() -> None:
    body = json.dumps(
        {
            "token": "deprecated-but-present",
            "challenge": "challenge-123",
            "type": "url_verification",
        },
        separators=(",", ":"),
    ).encode()

    assert slack_request_type_v1(body) == "url_verification"
    assert (
        verify_slack_url_challenge_v1(
            headers=_headers(body), body=body, signing_secret=SECRET, now=NOW
        )
        == "challenge-123"
    )
    with pytest.raises(SlackAcquisitionError, match="signature"):
        verify_slack_url_challenge_v1(
            headers=_headers(body),
            body=body + b" ",
            signing_secret=SECRET,
            now=NOW,
        )
    widened = json.dumps(
        {
            "token": "deprecated-but-present",
            "challenge": "challenge-123",
            "type": "url_verification",
            "extra": True,
        },
        separators=(",", ":"),
    ).encode()
    with pytest.raises(SlackAcquisitionError, match="body"):
        verify_slack_url_challenge_v1(
            headers=_headers(widened), body=widened, signing_secret=SECRET, now=NOW
        )


def test_verified_event_enters_raw_custody_with_stable_delivery_identity() -> None:
    body = _fixture("event_message_changed.json")
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    first = capture_verified_slack_event_v1(
        _authority(),
        headers=_headers(body),
        body=body,
        signing_secret=SECRET,
        now=NOW,
        current_authority=_authority,
        objects=objects,
        broker=broker,
    )
    second = capture_verified_slack_event_v1(
        _authority(),
        headers=_headers(body),
        body=body,
        signing_secret=SECRET,
        now=NOW + timedelta(minutes=1),
        current_authority=_authority,
        objects=objects,
        broker=broker,
    )

    assert first == second
    assert first.object_receipt.content_digest == hashlib.sha256(body).hexdigest()
    message = deserialize_raw_capture_message_v3(broker.messages[0])
    assert message.captured_at == NOW
    assert message.ingress_kind == "slack_event"
    assert message.resource_kind == "slack_message_event"
    assert message.resource_id == "event/Ev-SYNTHETIC-CHANGE-1"

    changed = body.replace(b"Updated synthetic", b"Revised synthetic")
    with pytest.raises(RawCustodyConflict, match="different bytes"):
        capture_verified_slack_event_v1(
            _authority(),
            headers=_headers(changed),
            body=changed,
            signing_secret=SECRET,
            now=NOW,
            current_authority=_authority,
            objects=objects,
            broker=broker,
        )


def test_event_custody_rejects_installation_generation_change() -> None:
    body = _fixture("event_message_changed.json")
    changed = _authority().model_copy(update={"installation_generation": 4})

    with pytest.raises(SlackAcquisitionError, match="authority changed"):
        capture_verified_slack_event_v1(
            _authority(),
            headers=_headers(body),
            body=body,
            signing_secret=SECRET,
            now=NOW,
            current_authority=lambda: changed,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )


def test_edit_event_normalizes_snapshot_and_delete_event_normalizes_transition() -> None:
    authority = _authority()
    versions = ProducerVersionsV1(
        connector_version="slack-governed-v1",
        parser_version="slack-event-v1",
        normalizer_version="slack-event-v1",
    )
    envelopes = []
    for offset, name in enumerate(
        ("event_message_changed.json", "event_message_deleted.json"), start=20
    ):
        body = _fixture(name)
        broker = InMemoryRawBroker()
        capture_verified_slack_event_v1(
            authority,
            headers=_headers(body),
            body=body,
            signing_secret=SECRET,
            now=NOW,
            current_authority=lambda: authority,
            objects=InMemoryRawObjectStore(),
            broker=broker,
        )
        message = deserialize_raw_capture_message_v3(broker.messages[0])
        output = normalize_slack_message_event_v1(
            message,
            body,
            RawDeliveryV1(
                stream_name="fyralis.v1.raw.slack",
                partition=1,
                offset=offset,
                message=broker.messages[0],
            ),
            authority=authority,
            producer_versions=versions,
            normalized_at=NOW,
        )
        envelopes.append(deserialize_normalized_envelope(output.payload).root)

    edit, deletion = envelopes
    assert isinstance(edit, EvidenceSnapshotEnvelopeV1)
    assert edit.payload.source_item_key == "C-ALLOWED:1790869700.000000"
    assert edit.payload.revision_key == "1790869800.090000"
    assert edit.payload.content.endswith("Updated synthetic release decision.")
    assert isinstance(deletion, ItemLifecycleTransitionEnvelopeV1)
    assert deletion.payload.source_item_key == "C-ALLOWED:1790869700.000000"
    assert deletion.payload.transition_kind is ItemLifecycleTransitionKindV1.DELETED
    assert deletion.payload.authority_version == 1790869900100000


def test_created_message_event_enters_custody_and_normalizes_without_waiting_for_poll() -> None:
    authority = _authority()
    body = _fixture("event_message_created.json")
    broker = InMemoryRawBroker()
    capture_verified_slack_event_v1(
        authority,
        headers=_headers(body),
        body=body,
        signing_secret=SECRET,
        now=NOW,
        current_authority=lambda: authority,
        objects=InMemoryRawObjectStore(),
        broker=broker,
    )
    message = deserialize_raw_capture_message_v3(broker.messages[0])
    output = normalize_slack_message_event_v1(
        message,
        body,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.slack",
            partition=1,
            offset=19,
            message=broker.messages[0],
        ),
        authority=authority,
        producer_versions=ProducerVersionsV1(
            connector_version="slack-governed-v1",
            parser_version="slack-event-v1",
            normalizer_version="slack-event-v1",
        ),
        normalized_at=NOW,
    )
    envelope = deserialize_normalized_envelope(output.payload).root

    assert isinstance(envelope, EvidenceSnapshotEnvelopeV1)
    assert envelope.payload.source_item_key == "C-ALLOWED:1790869600.000000"
    assert envelope.payload.revision_key == "1790869600.000000"
    assert envelope.payload.content.endswith("New synthetic release decision.")


def test_event_fixtures_are_immutable_and_sanitized() -> None:
    manifest = json.loads(_fixture("manifest.json"))
    for name in ("event_message_changed.json", "event_message_deleted.json"):
        assert hashlib.sha256(_fixture(name)).hexdigest() == manifest["files"][name]
    joined = _fixture("event_message_changed.json") + _fixture("event_message_deleted.json")
    assert b"xox" not in joined
    assert b"slack.com" not in joined
