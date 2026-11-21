from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.native_chat_authority import NativeChatAuthorityObserverV1
from fyralis.evidence import EvidenceKind, EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    AccessAssertionV1,
    AdaptedEvidenceCommandV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    IngestionCoordinator,
    NormalizedDeliveryV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    RejectedNormalizedEnvelopeV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedNativeChatAuthorityV1,
    TrustedNativeChatReferenceV1,
    TrustedSourceAuthorityV1,
    adapt_native_chat_snapshot_v1,
    derive_evidence_append_command_assertion_v1,
    serialize_normalized_envelope_v1,
)
from fyralis.ingestion.api import AdapterRejectionReasonV1

NOW = datetime(2026, 11, 6, 8, 0, tzinfo=UTC)
CASES = (
    (
        "telegram",
        "telegram.dialog.identity.v1",
        "message_belongs_to_telegram_dialog",
        "[4,7,11]",
        "telegram_authority_digest",
    ),
    (
        "discord",
        "discord.channel.identity.v1",
        "message_belongs_to_discord_channel",
        '["guild-7","channel-11"]',
        "discord_authority_digest",
    ),
    (
        "signal",
        "signal.conversation.identity.v1",
        "message_belongs_to_signal_conversation",
        '["account-7","conversation-11"]',
        "signal_authority_digest",
    ),
)


def _authority(source: str, namespace: str, reference: str) -> TrustedNativeChatAuthorityV1:
    access = AccessLabel(
        tenant_id="tenant-chat", required_compartments=frozenset({f"{source}:scope:11"})
    )
    return TrustedNativeChatAuthorityV1.model_validate(
        {
            "installation": TrustedSourceAuthorityV1(
                active=True,
                tenant_id="tenant-chat",
                source_instance_id=f"{source}:chat",
                connector_installation_id=f"{source}-installation",
                installation_generation=3,
                source_type=source,
            ),
            "authority_digest": "d" * 64,
            "accepted_references": (
                TrustedNativeChatReferenceV1.model_validate(
                    {
                        "reference_namespace": namespace,
                        "reference_value": reference,
                        "access": access,
                    },
                    strict=True,
                ),
            ),
        },
        strict=True,
    )


def _descriptor(source: str) -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id="tenant-chat",
        source_instance_id=f"{source}:chat",
        source_type=source,
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        descriptor_version=1,
        semantic_role=f"selected {source} conversation message",
        authority_notes="selected native chat scope",
        freshness_notes="provider-free fixture",
    )


def _envelope(
    source: str,
    namespace: str,
    relationship: str,
    reference: str,
    digest_key: str,
    authority: TrustedNativeChatAuthorityV1,
) -> NormalizedEnvelopeV1:
    installation = authority.installation
    source_item_key = f"{source}:message:11"
    revision_key = "revision-11"
    command = derive_evidence_append_command_assertion_v1(
        installation, source_item_key=source_item_key, revision_key=revision_key
    )
    access = authority.accepted_references[0].access
    return NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=AuthorityAssertionV1(
                **installation.model_dump(exclude={"active"})
            ),
            raw_lineage=RawLineageV1(
                raw_object_key=f"raw/v3/{'a' * 64}",
                raw_content_digest_algorithm="sha256",
                raw_content_digest="b" * 64,
                raw_topic=f"fyralis.v1.raw.{source}",
                partition=0,
                offset=11,
                ingress_kind=f"{source}_native",
                delivery_id=f"fyralis.v1.raw.{source}:0:11",
            ),
            producer_versions=ProducerVersionsV1(
                connector_version=f"{source}-native-v1",
                parser_version=f"{source}-native-v1",
                normalizer_version=f"{source}-evidence-v1",
            ),
            command_domain=APPEND_COMMAND_DOMAIN_V1,
            command_id_assertion=str(command.command_id),
            normalized_at=NOW,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=source_item_key,
                revision_key=revision_key,
                predecessor_revision_key=None,
                revision_order=11,
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                kind=EvidenceKind.MESSAGE,
                content=f"Trusted {source} message",
                source_created_at=NOW,
                source_updated_at=NOW,
                author_locator=f"{source}:actor:7",
                source_locator=f"{source}://message/11",
                access_assertion=AccessAssertionV1(
                    tenant_id=access.tenant_id,
                    required_compartments=access.required_compartments,
                ),
                attributes=((digest_key, "d" * 64),),
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship=relationship,
                    object_kind="other",
                    reference_namespace=namespace,
                    reference_value=reference,
                ),
            ),
        )
    )


@pytest.mark.parametrize("source,namespace,relationship,reference,digest_key", CASES)
def test_native_chat_adapter_reauthorizes_selected_conversation(
    source: str, namespace: str, relationship: str, reference: str, digest_key: str
) -> None:
    authority = _authority(source, namespace, reference)
    envelope = _envelope(
        source, namespace, relationship, reference, digest_key, authority
    )

    adapted = adapt_native_chat_snapshot_v1(
        envelope, authority=authority, active_descriptor=_descriptor(source)
    )

    assert isinstance(adapted, AdaptedEvidenceCommandV1)
    assert adapted.candidate.access == authority.accepted_references[0].access
    assert dict(adapted.candidate.attributes)["source_primary_reference_value"] == reference


@pytest.mark.parametrize("source,namespace,relationship,reference,digest_key", CASES)
def test_native_chat_adapter_rejects_unselected_or_wrong_digest(
    source: str, namespace: str, relationship: str, reference: str, digest_key: str
) -> None:
    authority = _authority(source, namespace, reference)
    envelope = _envelope(
        source, namespace, relationship, reference, digest_key, authority
    )
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    changed_payload = envelope.root.payload.model_copy(
        update={"attributes": ((digest_key, "e" * 64),)}
    )
    changed = NormalizedEnvelopeV1(
        root=envelope.root.model_copy(update={"payload": changed_payload})
    )

    rejected = adapt_native_chat_snapshot_v1(
        changed, authority=authority, active_descriptor=_descriptor(source)
    )

    assert isinstance(rejected, RejectedNormalizedEnvelopeV1)
    assert rejected.reason is AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH


@pytest.mark.parametrize("source,namespace,relationship,reference,digest_key", CASES)
def test_native_chat_coordinator_persists_retrieval_candidate_once(
    source: str,
    namespace: str,
    relationship: str,
    reference: str,
    digest_key: str,
    connection_factory,
) -> None:
    authority = _authority(source, namespace, reference)
    descriptor = _descriptor(source)
    envelope = _envelope(
        source, namespace, relationship, reference, digest_key, authority
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(descriptor)
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        accepted_normalizer_version=f"{source}-evidence-v1",
    )
    delivery = NormalizedDeliveryV1(
        cluster_id="native-chat-provider-free",
        stream_name=f"fyralis.v1.normalized.{source}",
        partition=0,
        offset=11,
        envelope_bytes=serialize_normalized_envelope_v1(envelope),
    )

    first = coordinator.coordinate_native_chat_v1(
        delivery, authority=authority, active_descriptor=descriptor
    )
    NativeChatAuthorityObserverV1(AuthorizationCoordinator(connection_factory))(
        envelope, authority
    )
    replay = coordinator.coordinate_native_chat_v1(
        delivery, authority=authority, active_descriptor=descriptor
    )

    assert first.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert replay == first
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == 1
        assert connection.execute(
            "SELECT source_grounding_policy_version FROM ingestion.grounding_readiness_work"
        ).fetchone() == (f"{source}-unconfigured-v1",)
        assert (
            connection.execute(
                "SELECT count(*) FROM ingestion.normalized_delivery_receipts"
            ).fetchone()[0]
            == 1
        )
        assert connection.execute(
            "SELECT lifecycle_state FROM ingestion.item_lifecycle_heads"
        ).fetchone() == ("active",)
