from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from fyralis.app.slack_authority import SlackAuthorizationProjector
from fyralis.connectors.runtime import RawCaptureMessageV2, RawDeliveryV1
from fyralis.connectors.slack import (
    SlackInstallationAuthorityV1,
    SlackTrustedChannelV1,
    normalize_slack_raw_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.ingestion import (
    IngestionCoordinator,
    NormalizedDeliveryV1,
    deserialize_normalized_envelope,
)
from tests.ingestion.test_slack_adapter import _authority, _descriptor

NOW = datetime(2026, 10, 1, 16, 0, tzinfo=UTC)
FIXTURES = Path(__file__).parent / "fixtures" / "slack" / "trial_v1"


def _connector_authority() -> SlackInstallationAuthorityV1:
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
                access=AccessLabel(
                    tenant_id="tenant-synthetic",
                    required_compartments=frozenset({"engineering"}),
                ),
            ),
        ),
    )


def _message(raw: bytes, *, ingress_kind: str, resource_kind: str, resource_id: str, key: str):
    return RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        capture_id=key * 32,
        ingress_kind=ingress_kind,
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.slack",
        object_key=f"raw/v2/{key * 64}",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )


def _overlapping_outputs():
    event_raw = (FIXTURES / "event_message_changed.json").read_bytes()
    event_value = json.loads(event_raw)
    poll_raw = json.dumps(
        {
            "ok": True,
            "messages": [event_value["event"]["message"]],
            "response_metadata": {"next_cursor": ""},
            "has_more": False,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    event_message = _message(
        event_raw,
        ingress_kind="slack_event",
        resource_kind="slack_message_event",
        resource_id="event/Ev-SYNTHETIC-CHANGE-1",
        key="e",
    )
    poll_message = _message(
        poll_raw,
        ingress_kind="slack_poll",
        resource_kind="slack_channel_history",
        resource_id="channel/C-ALLOWED/window/1790869600000000/1790870400000000",
        key="a",
    )
    authority = _connector_authority()
    event = normalize_slack_raw_v1(
        event_message,
        event_raw,
        RawDeliveryV1(stream_name="fyralis.v1.raw.slack", partition=0, offset=1, message=b"event"),
        authority=authority,
        normalized_at=NOW,
    )
    poll = normalize_slack_raw_v1(
        poll_message,
        poll_raw,
        RawDeliveryV1(stream_name="fyralis.v1.raw.slack", partition=0, offset=2, message=b"poll"),
        authority=authority,
        normalized_at=NOW,
    )
    return event[0], poll[0]


def test_poll_and_event_overlap_share_one_normalizer_and_candidate_identity() -> None:
    event, poll = _overlapping_outputs()
    event_envelope = deserialize_normalized_envelope(event.payload)
    poll_envelope = deserialize_normalized_envelope(poll.payload)

    assert event_envelope.producer_versions.normalizer_version == "slack-governed-v1"
    assert poll_envelope.producer_versions.normalizer_version == "slack-governed-v1"
    assert event_envelope.root.payload == poll_envelope.root.payload
    assert event_envelope.raw_lineage != poll_envelope.raw_lineage


def test_poll_and_event_overlap_creates_one_evidence_and_one_route(
    connection_factory,
) -> None:
    event, poll = _overlapping_outputs()
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        source_grounding_policy_version="slack-channel-v1",
        accepted_normalizer_version="slack-governed-v1",
    )
    outcomes = tuple(
        coordinator.coordinate_slack_v1(
            NormalizedDeliveryV1(
                cluster_id="synthetic-cluster",
                stream_name="fyralis.v1.normalized.slack",
                partition=0,
                offset=offset,
                envelope_bytes=output.payload,
            ),
            authority=_authority(),
            active_descriptor=_descriptor(),
        )
        for offset, output in enumerate((event, poll), start=1)
    )

    assert {outcome.outcome for outcome in outcomes} == {"EVIDENCE_STORED_PENDING_GROUNDING"}
    assert len({outcome.evidence_id for outcome in outcomes}) == 1
    assert len({outcome.route_event_id for outcome in outcomes}) == 1
    with connection_factory() as connection:
        counts = connection.execute(
            """SELECT
                 (SELECT count(*) FROM evidence.items WHERE tenant_id=%s),
                 (SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s),
                 (SELECT count(*) FROM ingestion.command_receipts WHERE tenant_id=%s),
                 (SELECT count(*) FROM ingestion.normalized_delivery_receipts WHERE tenant_id=%s)
            """,
            ("tenant-synthetic",) * 4,
        ).fetchone()
    assert counts == (1, 1, 1, 2)


def test_newer_delete_cannot_be_undone_by_stale_poll(connection_factory) -> None:
    event, poll = _overlapping_outputs()
    deletion_raw = (FIXTURES / "event_message_deleted.json").read_bytes()
    deletion_message = _message(
        deletion_raw,
        ingress_kind="slack_event",
        resource_kind="slack_message_event",
        resource_id="event/Ev-SYNTHETIC-DELETE-1",
        key="d",
    )
    deletion = normalize_slack_raw_v1(
        deletion_message,
        deletion_raw,
        RawDeliveryV1(stream_name="fyralis.v1.raw.slack", partition=0, offset=3, message=b"delete"),
        authority=_connector_authority(),
        normalized_at=NOW,
    )[0]
    projector = SlackAuthorizationProjector(connection_factory)
    projector.reconcile_authority(_authority(), authority_version=1790870500000000)

    projector.observe(deserialize_normalized_envelope(event.payload), _authority())
    projector.observe(deserialize_normalized_envelope(deletion.payload), _authority())
    projector.observe(deserialize_normalized_envelope(poll.payload), _authority())

    with connection_factory() as connection:
        item = connection.execute(
            """SELECT lifecycle_state, authority_version
               FROM ingestion.item_lifecycle_heads
               WHERE tenant_id=%s AND source_instance_id=%s AND source_item_key=%s""",
            (
                "tenant-synthetic",
                "slack:synthetic",
                "C-ALLOWED:1790869700.000000",
            ),
        ).fetchone()
    assert item == ("deleted", 1790869900100000)
