from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fyralis.app.grounding import ExactGroundingWorker
from fyralis.evidence import (
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
    stable_payload_digest,
)
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    FULL_SNAPSHOT_TOTAL_ORDER_V1,
    MESSAGE_EVIDENCE_KIND_V1,
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    EvidenceStoredPendingGroundingV1,
    IngestionCoordinator,
    NormalizedDeliveryV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    RejectedNormalizedEnvelopeV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedSlackAuthorityV1,
    TrustedSlackChannelAccessV1,
    TrustedSourceAuthorityV1,
    adapt_slack_snapshot_v1,
    derive_evidence_append_command_assertion_v1,
    serialize_normalized_envelope_v1,
)
from fyralis.objects import (
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)

NOW = datetime(2026, 10, 1, 16, 0, tzinfo=UTC)


def _authority() -> TrustedSlackAuthorityV1:
    installation = TrustedSourceAuthorityV1(
        active=True,
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        source_type="slack",
    )
    return TrustedSlackAuthorityV1(
        installation=installation,
        workspace_id="T-SYNTHETIC",
        allowed_channel_ids=("C-ALLOWED",),
        accepted_channel_access=(
            TrustedSlackChannelAccessV1(
                channel_id="C-ALLOWED",
                access=AccessLabel(
                    tenant_id="tenant-synthetic",
                    required_compartments=frozenset({"engineering"}),
                ),
            ),
        ),
    )


def _descriptor() -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        source_type="slack",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        descriptor_version=1,
        semantic_role="attributed Slack public-channel message",
        authority_notes="authoritative only for the selected public channel",
        freshness_notes="provider-free fixture; no live freshness claim",
    )


def _envelope() -> NormalizedEnvelopeV1:
    authority = _authority().installation
    source_item_key = "C-ALLOWED:1790870400.000000"
    revision_key = "1790870400.100000"
    command = derive_evidence_append_command_assertion_v1(
        authority, source_item_key=source_item_key, revision_key=revision_key
    )
    return NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                source_type="slack",
            ),
            raw_lineage=RawLineageV1(
                raw_object_key=f"raw/v2/{'a' * 64}",
                raw_content_digest_algorithm="sha256",
                raw_content_digest="b" * 64,
                raw_topic="fyralis.v1.raw.slack",
                partition=1,
                offset=2,
                ingress_kind="slack_event",
                delivery_id="fyralis.v1.raw.slack:1:2",
            ),
            producer_versions=ProducerVersionsV1(
                connector_version="slack-governed-v1",
                parser_version="slack-event-v1",
                normalizer_version="slack-event-v1",
            ),
            command_domain=APPEND_COMMAND_DOMAIN_V1,
            command_id_assertion=str(command.command_id),
            normalized_at=NOW,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=source_item_key,
                revision_key=revision_key,
                predecessor_revision_key=None,
                revision_order=1790870400100000,
                revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                kind=MESSAGE_EVIDENCE_KIND_V1,
                content="Slack channel: synthetic-release\nSlack actor: slack:user:U1\n\nApproved.",
                source_created_at=NOW,
                source_updated_at=NOW,
                author_locator="slack:user:U1",
                source_locator=("slack://T-SYNTHETIC/C-ALLOWED/1790870400.000000"),
                access_assertion=AccessAssertionV1(
                    tenant_id="tenant-synthetic",
                    required_compartments=frozenset({"engineering"}),
                ),
                attributes=(
                    ("slack_channel_id", "C-ALLOWED"),
                    ("slack_thread_timestamp", "1790870400.000000"),
                ),
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship="message_belongs_to_channel",
                    object_kind="other",
                    reference_namespace="slack.channel.id",
                    reference_value="C-ALLOWED",
                ),
            ),
        )
    )


def test_slack_adapter_uses_trusted_channel_access_and_reserves_primary_namespace() -> None:
    result = adapt_slack_snapshot_v1(
        _envelope(), authority=_authority(), active_descriptor=_descriptor()
    )

    assert not isinstance(result, RejectedNormalizedEnvelopeV1)
    assert result.candidate.kind is EvidenceKind.MESSAGE
    assert result.candidate.access.required_compartments == frozenset({"engineering"})
    attributes = dict(result.candidate.attributes)
    assert attributes["native_signal_type"] == "slack.message.authored_content"
    assert attributes["source_primary_reference_value"] == "C-ALLOWED"
    assert result.candidate_digest == stable_payload_digest(result.candidate)


def test_slack_adapter_rejects_untrusted_channel_access_and_reserved_attributes() -> None:
    envelope = _envelope()
    root = envelope.root
    wrong_access = NormalizedEnvelopeV1(
        root.model_copy(
            update={
                "payload": root.payload.model_copy(
                    update={
                        "access_assertion": AccessAssertionV1(
                            tenant_id="tenant-synthetic", required_compartments=frozenset()
                        )
                    }
                )
            }
        )
    )
    reserved = NormalizedEnvelopeV1(
        root.model_copy(
            update={
                "payload": root.payload.model_copy(
                    update={
                        "attributes": (
                            ("slack_channel_id", "C-ALLOWED"),
                            ("slack_thread_timestamp", "1790870400.000000"),
                            ("source_primary_reference_value", "forged"),
                        )
                    }
                )
            }
        )
    )

    first = adapt_slack_snapshot_v1(
        wrong_access, authority=_authority(), active_descriptor=_descriptor()
    )
    second = adapt_slack_snapshot_v1(
        reserved, authority=_authority(), active_descriptor=_descriptor()
    )

    assert isinstance(first, RejectedNormalizedEnvelopeV1)
    assert first.reason.value == "access_assertion_mismatch"
    assert isinstance(second, RejectedNormalizedEnvelopeV1)
    assert second.reason.value == "reserved_attribute_namespace_collision"


def test_slack_coordinator_stores_pending_grounding_without_releasing_route(
    connection_factory,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        source_grounding_policy_version="slack-channel-v1",
        accepted_normalizer_version="slack-event-v1",
    )

    outcome = coordinator.coordinate_slack_v1(
        NormalizedDeliveryV1(
            cluster_id="synthetic-cluster",
            stream_name="fyralis.v1.normalized.slack",
            partition=1,
            offset=2,
            envelope_bytes=serialize_normalized_envelope_v1(_envelope()),
        ),
        authority=_authority(),
        active_descriptor=_descriptor(),
    )

    assert isinstance(outcome, EvidenceStoredPendingGroundingV1)
    assert outcome.readiness_state == "PENDING_GROUNDING"
    with connection_factory() as connection:
        row = connection.execute(
            """SELECT source_grounding_policy_version, current_state, primary_object_claim
               FROM ingestion.grounding_readiness_work"""
        ).fetchone()
        claimable = connection.execute(
            "SELECT count(*) FROM evidence.route_readiness WHERE current_decision IS NOT NULL"
        ).fetchone()[0]
    assert row[:2] == ("slack-channel-v1", "PENDING_GROUNDING")
    assert row[2]["reference_value"] == "C-ALLOWED"
    assert claimable == 0


def test_slack_channel_and_actor_ground_exact_source_references(connection_factory) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        source_grounding_policy_version="slack-channel-v1",
        accepted_normalizer_version="slack-event-v1",
    )
    coordinator.coordinate_slack_v1(
        NormalizedDeliveryV1(
            cluster_id="synthetic-cluster",
            stream_name="fyralis.v1.normalized.slack",
            partition=1,
            offset=2,
            envelope_bytes=serialize_normalized_envelope_v1(_envelope()),
        ),
        authority=_authority(),
        active_descriptor=_descriptor(),
    )
    objects = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(NOW))
    for kind, name, namespace, value, command in (
        (ObjectKind.OTHER, "Synthetic release", "slack.channel.id", "C-ALLOWED", "channel"),
        (ObjectKind.PERSON, "Synthetic actor", "slack.user.id", "U1", "actor"),
    ):
        objects.register(
            RegisterObjectRequest(
                tenant_id="tenant-synthetic",
                kind=kind,
                canonical_name=name,
                source_reference=SourceReferenceInput(
                    source_instance_id="slack:synthetic", namespace=namespace, value=value
                ),
            ),
            f"slack-grounding-{command}",
        )

    result = ExactGroundingWorker(connection_factory, ledger, clock=FrozenClock(NOW)).run_batch(
        worker_id="slack-grounder", limit=1, lease_until=NOW + timedelta(minutes=1)
    )

    assert result.completed_pending_authorization == 1
    with connection_factory() as connection:
        roles = connection.execute(
            "SELECT reference_role, resolution_kind "
            "FROM ingestion.grounding_reference_decisions ORDER BY reference_role"
        ).fetchall()
    assert roles == [("actor", "resolved"), ("primary", "resolved")]
