from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.app.slack_authority import SlackAuthorizationProjector
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureMessageV2,
    RawDeliveryV1,
)
from fyralis.connectors.slack import (
    SlackAcquisitionError,
    SlackGovernedAcquisitionWorker,
    SlackInstallationAuthorityV1,
    SlackProviderFreeAcquisitionConfigV1,
    SlackResourceClientV1,
    SlackRuntimeCredentialV1,
    SlackTrustedChannelV1,
    normalize_slack_raw_v1,
    slack_acquisition_installation_v1,
    slack_restricted_resources_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext
from fyralis.ingestion import (
    IngestionCoordinator,
    NormalizedDeliveryV1,
    RejectedNormalizedEnvelopeV1,
    TrustedSlackAuthorityV1,
    TrustedSlackChannelAccessV1,
    adapt_slack_snapshot_v1,
    deserialize_normalized_envelope,
)
from fyralis.objects import (
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from tests.connectors.test_source_http import mock_source
from tests.ingestion.test_slack_adapter import _descriptor

NOW = datetime(2026, 10, 1, 16, 0, tzinfo=UTC)
RESTRICTED = "slack:dm:D-DIRECT"


def _authority() -> SlackInstallationAuthorityV1:
    return SlackInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        workspace_id="T-SYNTHETIC",
        authorized_user_id="U-CONSENTING",
        approved_history_start=datetime(2026, 1, 1, tzinfo=UTC),
        public_channels=(),
        restricted_conversations=(
            SlackTrustedChannelV1(
                channel_id="D-DIRECT",
                display_name="Direct message with U-OTHER",
                conversation_kind="direct_message",
                access=AccessLabel(
                    tenant_id="tenant-synthetic",
                    required_compartments=frozenset({RESTRICTED}),
                ),
            ),
        ),
    )


def _trusted_authority() -> TrustedSlackAuthorityV1:
    from fyralis.ingestion import TrustedSourceAuthorityV1

    return TrustedSlackAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id="tenant-synthetic",
            source_instance_id="slack:synthetic",
            connector_installation_id="slack-installation-synthetic",
            installation_generation=3,
            source_type="slack",
        ),
        workspace_id="T-SYNTHETIC",
        allowed_channel_ids=("D-DIRECT",),
        accepted_channel_access=(
            TrustedSlackChannelAccessV1(
                channel_id="D-DIRECT",
                conversation_kind="direct_message",
                access=AccessLabel(
                    tenant_id="tenant-synthetic",
                    required_compartments=frozenset({RESTRICTED}),
                ),
            ),
        ),
    )


def _json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def test_restricted_dm_reaches_ready_only_for_entitled_principal(connection_factory) -> None:
    authority = _authority()
    auth = _json(
        {
            "ok": True,
            "team_id": "T-SYNTHETIC",
            "user_id": "U-CONSENTING",
        }
    )
    metadata = _json({"channel": {"id": "D-DIRECT", "is_im": True, "user": "U-OTHER"}, "ok": True})
    history = _json(
        {
            "has_more": False,
            "messages": [
                {
                    "text": "Restricted launch decision.",
                    "ts": "1790869900.000000",
                    "type": "message",
                    "user": "U-AUTHOR",
                }
            ],
            "ok": True,
            "response_metadata": {"next_cursor": ""},
        }
    )
    with mock_source([(200, {}, auth), (200, {}, metadata), (200, {}, history)]) as (
        base_url,
        requests,
    ):
        configuration = SlackProviderFreeAcquisitionConfigV1(
            authority=authority,
            base_url=base_url,
            http_limits=SourceHttpLimitsV1(),
        )
        installation = slack_acquisition_installation_v1(
            authority,
            authority_digest="a" * 64,
            credential_reference="secret://synthetic/slack/user-token",
        )
        resource = slack_restricted_resources_v1(
            installation,
            authority=authority,
            range_start=NOW - timedelta(minutes=10),
            range_end=NOW,
        )[0]
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        worker = SlackGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=SlackResourceClientV1(
                configuration,
                SlackRuntimeCredentialV1(secret=SecretStr("xoxp-synthetic")),
                current_authority=lambda: authority,
            ),
            objects=objects,
            broker=broker,
            owner_id="slack-restricted",
        )
        assert worker.process_one(now=NOW) is not None

    assert [item[0].split("?", 1)[0] for item in requests] == [
        "/api/auth.test",
        "/api/conversations.info",
        "/api/conversations.history",
    ]
    raw_message = RawCaptureMessageV2.model_validate_json(broker.messages[0], strict=True)
    output = normalize_slack_raw_v1(
        raw_message,
        objects.read(raw_message.object_key),
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.slack",
            partition=0,
            offset=1,
            message=broker.messages[0],
        ),
        authority=authority,
        normalized_at=NOW,
    )[0]
    envelope = deserialize_normalized_envelope(output.payload)
    assert dict(envelope.root.payload.attributes)["slack_conversation_kind"] == "direct_message"
    assert envelope.root.payload.access_assertion.required_compartments == frozenset({RESTRICTED})
    trusted = _trusted_authority()
    adapted = adapt_slack_snapshot_v1(
        envelope,
        authority=trusted,
        active_descriptor=_descriptor(),
    )
    assert adapted.candidate.access.required_compartments == frozenset({RESTRICTED})
    root = envelope.root
    forged = envelope.model_copy(
        update={
            "root": root.model_copy(
                update={
                    "payload": root.payload.model_copy(
                        update={
                            "attributes": tuple(
                                (key, "private_channel")
                                if key == "slack_conversation_kind"
                                else (key, value)
                                for key, value in root.payload.attributes
                            )
                        }
                    )
                }
            )
        }
    )
    rejected = adapt_slack_snapshot_v1(
        forged,
        authority=trusted,
        active_descriptor=_descriptor(),
    )
    assert isinstance(rejected, RejectedNormalizedEnvelopeV1)
    assert rejected.reason.value == "access_assertion_mismatch"

    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    outcome = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        source_grounding_policy_version="slack-channel-v1",
        accepted_normalizer_version="slack-governed-v1",
    ).coordinate_slack_v1(
        NormalizedDeliveryV1(
            cluster_id="synthetic-cluster",
            stream_name=output.stream_name,
            partition=0,
            offset=1,
            envelope_bytes=output.payload,
        ),
        authority=trusted,
        active_descriptor=_descriptor(),
    )
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(NOW))
    registry.register(
        RegisterObjectRequest(
            tenant_id="tenant-synthetic",
            kind=ObjectKind.OTHER,
            canonical_name="Synthetic restricted conversation",
            source_reference=SourceReferenceInput(
                source_instance_id="slack:synthetic",
                namespace="slack.channel.id",
                value="D-DIRECT",
            ),
        ),
        "restricted-conversation",
    )
    registry.register(
        RegisterObjectRequest(
            tenant_id="tenant-synthetic",
            kind=ObjectKind.PERSON,
            canonical_name="Synthetic author",
            source_reference=SourceReferenceInput(
                source_instance_id="slack:synthetic",
                namespace="slack.user.id",
                value="U-AUTHOR",
            ),
        ),
        "restricted-author",
    )
    grounded = ExactGroundingWorker(connection_factory, ledger, clock=FrozenClock(NOW)).run_batch(
        worker_id="restricted-grounder", limit=1, lease_until=NOW + timedelta(minutes=1)
    )
    assert grounded.completed_pending_authorization == 1
    projector = SlackAuthorizationProjector(connection_factory)
    projector.reconcile_authority(trusted, authority_version=1790870500000000)
    projector.observe(envelope, trusted)
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    denied = coordinator.evaluate(
        tenant_id="tenant-synthetic",
        grounding_work_id=outcome.grounding_work_id,
        principal=PrincipalContext(
            tenant_id="tenant-synthetic",
            principal_id="unentitled-worker",
            compartments=frozenset(),
            policy_version=1,
        ),
    )
    allowed = coordinator.evaluate(
        tenant_id="tenant-synthetic",
        grounding_work_id=outcome.grounding_work_id,
        principal=PrincipalContext(
            tenant_id="tenant-synthetic",
            principal_id="entitled-worker",
            compartments=frozenset({RESTRICTED}),
            policy_version=1,
        ),
    )
    assert denied.decision == "ACCESS_PARKED"
    assert allowed.decision == "READY_FOR_THINK"
    restricted_access = trusted.accepted_channel_access[0]
    narrowed = trusted.model_copy(
        update={
            "accepted_channel_access": (
                restricted_access.model_copy(
                    update={
                        "access": AccessLabel(
                            tenant_id="tenant-synthetic",
                            required_compartments=frozenset({RESTRICTED, "slack:security"}),
                        )
                    }
                ),
            )
        }
    )
    projector.reconcile_authority(narrowed, authority_version=1790870600000000)
    assert not coordinator.route_is_currently_authorized(
        tenant_id="tenant-synthetic",
        route_event_id=allowed.route_event_id,
        principal=PrincipalContext(
            tenant_id="tenant-synthetic",
            principal_id="entitled-worker",
            compartments=frozenset({RESTRICTED}),
            policy_version=1,
        ),
    )


def test_restricted_capture_rejects_bot_or_wrong_user_before_history() -> None:
    authority = _authority()
    for identity in (
        {"ok": True, "team_id": "T-SYNTHETIC", "user_id": "U-BOT", "bot_id": "B-1"},
        {"ok": True, "team_id": "T-SYNTHETIC", "user_id": "U-OTHER"},
    ):
        with mock_source([(200, {}, _json(identity))]) as (base_url, requests):
            configuration = SlackProviderFreeAcquisitionConfigV1(
                authority=authority,
                base_url=base_url,
                http_limits=SourceHttpLimitsV1(),
            )
            installation = slack_acquisition_installation_v1(
                authority,
                authority_digest="b" * 64,
                credential_reference="secret://synthetic/slack/user-token",
            )
            resource = slack_restricted_resources_v1(
                installation,
                authority=authority,
                range_start=NOW - timedelta(minutes=10),
                range_end=NOW,
            )[0]
            with pytest.raises(SlackAcquisitionError, match="user identity"):
                SlackResourceClientV1(
                    configuration,
                    SlackRuntimeCredentialV1(secret=SecretStr("xoxp-synthetic")),
                    current_authority=lambda: authority,
                ).fetch(resource, cursor=None)
        assert [item[0].split("?", 1)[0] for item in requests] == ["/api/auth.test"]


def test_restricted_capture_rejects_provider_kind_mismatch_before_history() -> None:
    authority = _authority()
    responses = [
        (
            200,
            {},
            _json({"ok": True, "team_id": "T-SYNTHETIC", "user_id": "U-CONSENTING"}),
        ),
        (
            200,
            {},
            _json(
                {
                    "channel": {
                        "id": "D-DIRECT",
                        "is_member": True,
                        "is_private": True,
                    },
                    "ok": True,
                }
            ),
        ),
    ]
    with mock_source(responses) as (base_url, requests):
        configuration = SlackProviderFreeAcquisitionConfigV1(
            authority=authority,
            base_url=base_url,
            http_limits=SourceHttpLimitsV1(),
        )
        installation = slack_acquisition_installation_v1(
            authority,
            authority_digest="d" * 64,
            credential_reference="secret://synthetic/slack/user-token",
        )
        resource = slack_restricted_resources_v1(
            installation,
            authority=authority,
            range_start=NOW - timedelta(minutes=10),
            range_end=NOW,
        )[0]
        with pytest.raises(SlackAcquisitionError, match="kind does not match"):
            SlackResourceClientV1(
                configuration,
                SlackRuntimeCredentialV1(secret=SecretStr("xoxp-synthetic")),
                current_authority=lambda: authority,
            ).fetch(resource, cursor=None)
    assert [item[0].split("?", 1)[0] for item in requests] == [
        "/api/auth.test",
        "/api/conversations.info",
    ]


def test_private_dm_and_group_dm_resources_remain_separate_and_restricted() -> None:
    base = _authority()
    conversations = tuple(
        SlackTrustedChannelV1(
            channel_id=channel_id,
            display_name=channel_id,
            conversation_kind=kind,
            access=AccessLabel(
                tenant_id="tenant-synthetic",
                required_compartments=frozenset({f"slack:restricted:{channel_id}"}),
            ),
        )
        for channel_id, kind in (
            ("G-PRIVATE", "private_channel"),
            ("D-DIRECT", "direct_message"),
            ("M-GROUP", "group_direct_message"),
        )
    )
    authority = SlackInstallationAuthorityV1.model_validate(
        {**base.model_dump(mode="python"), "restricted_conversations": conversations},
        strict=True,
    )
    installation = slack_acquisition_installation_v1(
        authority,
        authority_digest="c" * 64,
        credential_reference="secret://synthetic/slack/user-token",
    )

    resources = slack_restricted_resources_v1(
        installation,
        authority=authority,
        range_start=NOW - timedelta(minutes=10),
        range_end=NOW,
    )

    assert [item.resource_id.split("/")[1] for item in resources] == [
        "D-DIRECT",
        "G-PRIVATE",
        "M-GROUP",
    ]
    assert all(item.lane.value == "backfill" for item in resources)


def test_restricted_authority_requires_human_binding_and_nonempty_compartments() -> None:
    base = _authority()
    unrestricted = base.restricted_conversations[0].model_copy(
        update={"access": AccessLabel(tenant_id="tenant-synthetic")}
    )
    with pytest.raises(ValidationError, match="restricted Slack access must be non-empty"):
        SlackInstallationAuthorityV1.model_validate(
            {
                **base.model_dump(mode="python"),
                "restricted_conversations": (unrestricted,),
            },
            strict=True,
        )
    with pytest.raises(ValidationError, match="authorized user"):
        SlackInstallationAuthorityV1.model_validate(
            {**base.model_dump(mode="python"), "authorized_user_id": None},
            strict=True,
        )
