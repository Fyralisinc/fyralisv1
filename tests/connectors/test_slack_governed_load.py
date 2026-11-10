import hashlib
import json
import os
from datetime import UTC, datetime, timedelta

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.app.slack_authority import SlackAuthorizationProjector
from fyralis.connectors.runtime import RawCaptureMessageV2, RawDeliveryV1
from fyralis.connectors.slack import normalize_slack_raw_v1
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext
from fyralis.ingestion import (
    IngestionCoordinator,
    NormalizedDeliveryV1,
    TrustedSlackChannelAccessV1,
    deserialize_normalized_envelope,
)
from fyralis.objects import (
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from tests.connectors.test_slack_governed_acquisition import _authority
from tests.ingestion.test_slack_adapter import _authority as _ingestion_authority
from tests.ingestion.test_slack_adapter import _descriptor

NOW = datetime(2026, 10, 1, 16, 0, tzinfo=UTC)


def _replay_representative_messages() -> tuple[int, str]:
    count = 0
    digest = hashlib.sha256()
    authority = _authority(channels=("C-ONE", "C-TWO"))
    for page_number, start in enumerate(range(0, 11_301, 200)):
        channel_id = authority.public_channels[page_number % 2].channel_id
        messages = []
        for ordinal in range(start, min(start + 200, 11_301)):
            timestamp = f"{1790000000 + ordinal}.{ordinal % 1_000_000:06d}"
            item: dict[str, object] = {
                "type": "message",
                "ts": timestamp,
                "text": (
                    f"Synthetic Slack decision {ordinal} for deterministic load — café."
                    + (" L" * 50_000 if ordinal == 0 else "")
                ),
                "user": f"U-{ordinal % 64:03d}",
            }
            if ordinal % 7 == 0:
                item["edited"] = {"ts": f"{1790000001 + ordinal}.000001"}
            messages.append(item)
        raw = json.dumps(
            {
                "ok": True,
                "messages": messages,
                "has_more": False,
                "response_metadata": {"next_cursor": ""},
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        raw_message = RawCaptureMessageV2(
            schema_version="raw-capture-message-v2",
            tenant_id="tenant-synthetic",
            source_instance_id="slack:synthetic",
            connector_installation_id="slack-installation-synthetic",
            installation_generation=3,
            capture_id=f"{page_number:032x}",
            ingress_kind="slack_poll",
            resource_kind="slack_channel_history",
            resource_id=f"channel/{channel_id}/window/1789000000000000/1800000000000000",
            stream_name="fyralis.v1.raw.slack",
            object_key=f"raw/v2/{page_number:064x}",
            object_content_digest=hashlib.sha256(raw).hexdigest(),
            object_content_length=len(raw),
        )
        outputs = normalize_slack_raw_v1(
            raw_message,
            raw,
            RawDeliveryV1(
                stream_name="fyralis.v1.raw.slack",
                partition=page_number % 4,
                offset=page_number,
                message=b"synthetic-raw-delivery",
            ),
            authority=authority,
            normalized_at=NOW,
        )
        count += len(outputs)
        for output in outputs:
            digest.update(output.payload)
    return count, digest.hexdigest()


def test_representative_11301_message_shape_replays_deterministically() -> None:
    first = _replay_representative_messages()
    second = _replay_representative_messages()

    assert first == second
    assert first[0] == 11_301


@pytest.mark.skipif(
    os.environ.get("FYRALIS_SLACK_LOAD") != "1",
    reason="set FYRALIS_SLACK_LOAD=1 for the three-minute durable Slack load proof",
)
def test_bounded_512_message_sample_reaches_current_authorization(connection_factory) -> None:
    connector_authority = _authority(channels=("C-ONE", "C-TWO"))
    base = _ingestion_authority()
    trusted = base.model_copy(
        update={
            "allowed_channel_ids": ("C-ONE", "C-TWO"),
            "accepted_channel_access": tuple(
                TrustedSlackChannelAccessV1(channel_id=item.channel_id, access=item.access)
                for item in connector_authority.public_channels
            ),
        }
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        source_grounding_policy_version="slack-channel-v1",
        accepted_normalizer_version="slack-governed-v1",
    )
    projector = SlackAuthorizationProjector(connection_factory)
    projector.reconcile_authority(trusted, authority_version=1790870500000000)
    work_ids = []
    offset = 0
    for page_number, start in enumerate(range(0, 512, 128)):
        channel_id = connector_authority.public_channels[page_number % 2].channel_id
        messages = [
            {
                "type": "message",
                "ts": f"{1790000000 + ordinal}.{ordinal:06d}",
                "text": f"Synthetic persisted Slack decision {ordinal}.",
                "user": f"U-{ordinal % 64:03d}",
            }
            for ordinal in range(start, start + 128)
        ]
        raw = json.dumps(
            {
                "ok": True,
                "messages": messages,
                "has_more": False,
                "response_metadata": {"next_cursor": ""},
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        message = RawCaptureMessageV2(
            schema_version="raw-capture-message-v2",
            tenant_id="tenant-synthetic",
            source_instance_id="slack:synthetic",
            connector_installation_id="slack-installation-synthetic",
            installation_generation=3,
            capture_id=f"{page_number:032x}",
            ingress_kind="slack_poll",
            resource_kind="slack_channel_history",
            resource_id=f"channel/{channel_id}/window/1789000000000000/1800000000000000",
            stream_name="fyralis.v1.raw.slack",
            object_key=f"raw/v2/{page_number:064x}",
            object_content_digest=hashlib.sha256(raw).hexdigest(),
            object_content_length=len(raw),
        )
        outputs = normalize_slack_raw_v1(
            message,
            raw,
            RawDeliveryV1(
                stream_name="fyralis.v1.raw.slack",
                partition=page_number,
                offset=page_number,
                message=b"synthetic-raw-delivery",
            ),
            authority=connector_authority,
            normalized_at=NOW,
        )
        for output in outputs:
            outcome = coordinator.coordinate_slack_v1(
                NormalizedDeliveryV1(
                    cluster_id="synthetic-load-cluster",
                    stream_name=output.stream_name,
                    partition=page_number,
                    offset=offset,
                    envelope_bytes=output.payload,
                ),
                authority=trusted,
                active_descriptor=_descriptor(),
            )
            work_ids.append(outcome.grounding_work_id)
            projector.observe(deserialize_normalized_envelope(output.payload), trusted)
            offset += 1
    objects = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(NOW))
    for channel_id in ("C-ONE", "C-TWO"):
        objects.register(
            RegisterObjectRequest(
                tenant_id="tenant-synthetic",
                kind=ObjectKind.OTHER,
                canonical_name=f"Synthetic {channel_id}",
                source_reference=SourceReferenceInput(
                    source_instance_id="slack:synthetic",
                    namespace="slack.channel.id",
                    value=channel_id,
                ),
            ),
            f"slack-load-channel-{channel_id}",
        )
    for actor in range(64):
        objects.register(
            RegisterObjectRequest(
                tenant_id="tenant-synthetic",
                kind=ObjectKind.PERSON,
                canonical_name=f"Synthetic actor {actor}",
                source_reference=SourceReferenceInput(
                    source_instance_id="slack:synthetic",
                    namespace="slack.user.id",
                    value=f"U-{actor:03d}",
                ),
            ),
            f"slack-load-actor-{actor}",
        )
    grounded = ExactGroundingWorker(connection_factory, ledger, clock=FrozenClock(NOW)).run_batch(
        worker_id="slack-load-grounder", limit=512, lease_until=NOW + timedelta(minutes=5)
    )
    principal = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id="semantic-worker",
        compartments=frozenset(),
        policy_version=1,
    )
    authorization = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    ready = sum(
        authorization.evaluate(
            tenant_id="tenant-synthetic", grounding_work_id=work_id, principal=principal
        ).decision
        == "READY_FOR_THINK"
        for work_id in work_ids
    )

    assert grounded.completed_pending_authorization == 512
    assert ready == 512
