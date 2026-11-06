from __future__ import annotations

from fyralis.evidence import EvidenceCandidate, SourceDescriptor, stable_payload_digest
from fyralis.foundation import AccessLabel
from fyralis.ingestion.api import AdapterRejectionReasonV1, RejectedNormalizedEnvelopeV1
from fyralis.ingestion.commands import (
    CommandAssertionVerificationV1,
    derive_evidence_append_command_v1,
    verify_evidence_append_command_assertion_v1,
)
from fyralis.ingestion.types import (
    AdaptedEvidenceCommandV1,
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedNativeChatAuthorityV1,
)

_DIGEST_ATTRIBUTE = {
    "telegram": "telegram_authority_digest",
    "discord": "discord_authority_digest",
    "signal": "signal_authority_digest",
}


def adapt_native_chat_snapshot_v1(
    envelope: NormalizedEnvelopeV1,
    *,
    authority: TrustedNativeChatAuthorityV1,
    active_descriptor: SourceDescriptor,
) -> AdaptedEvidenceCommandV1 | RejectedNormalizedEnvelopeV1:
    """Re-authorize a chat snapshot against selected, trusted conversation access."""

    normalized = NormalizedEnvelopeV1.model_validate(
        envelope.model_dump(mode="python"), strict=True
    )
    trusted = TrustedNativeChatAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    descriptor = SourceDescriptor.model_validate(
        active_descriptor.model_dump(mode="python"), strict=True
    )
    if not isinstance(normalized.root, EvidenceSnapshotEnvelopeV1):
        return _rejected(AdapterRejectionReasonV1.UNSUPPORTED_RECORD_KIND)
    snapshot = normalized.root
    payload = snapshot.payload
    installation = trusted.installation
    asserted = snapshot.authority_assertion
    if not installation.active:
        return _rejected(AdapterRejectionReasonV1.INACTIVE_INSTALLATION)
    if asserted.installation_generation != installation.installation_generation:
        return _rejected(AdapterRejectionReasonV1.STALE_INSTALLATION_GENERATION)
    if (
        asserted.tenant_id != installation.tenant_id
        or asserted.source_instance_id != installation.source_instance_id
        or asserted.connector_installation_id != installation.connector_installation_id
        or asserted.source_type != installation.source_type
    ):
        return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    if (
        descriptor.tenant_id != installation.tenant_id
        or descriptor.source_instance_id != installation.source_instance_id
        or descriptor.source_type != installation.source_type
        or descriptor.revision_capability != payload.revision_capability
    ):
        return _rejected(AdapterRejectionReasonV1.SOURCE_DESCRIPTOR_MISMATCH)

    claim = payload.primary_object_claim
    accepted: dict[tuple[str, str], AccessLabel] = {
        (item.reference_namespace, item.reference_value): item.access
        for item in trusted.accepted_references
    }
    expected_access = accepted.get((claim.reference_namespace, claim.reference_value))
    if expected_access is None:
        return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    if (
        payload.access_assertion.tenant_id != expected_access.tenant_id
        or payload.access_assertion.required_compartments
        != expected_access.required_compartments
    ):
        return _rejected(AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH)

    attributes = dict(payload.attributes)
    if len(attributes) != len(payload.attributes):
        return _rejected(AdapterRejectionReasonV1.RESERVED_ATTRIBUTE_NAMESPACE_COLLISION)
    digest_key = _DIGEST_ATTRIBUTE[installation.source_type]
    if attributes.get(digest_key) != trusted.authority_digest:
        return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    primary_attributes = {
        "source_primary_claim_kind": claim.claim_kind,
        "source_primary_object_kind": claim.object_kind,
        "source_primary_reference_namespace": claim.reference_namespace,
        "source_primary_reference_value": claim.reference_value,
        "source_primary_relationship": claim.relationship,
    }
    for key, value in primary_attributes.items():
        if key in attributes and attributes[key] != value:
            return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
        attributes[key] = value

    candidate = EvidenceCandidate(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        source_item_key=payload.source_item_key,
        revision_key=payload.revision_key,
        predecessor_revision_key=payload.predecessor_revision_key,
        revision_order=payload.revision_order,
        kind=payload.kind,
        content=payload.content,
        source_created_at=payload.source_created_at,
        source_updated_at=payload.source_updated_at,
        author_locator=payload.author_locator,
        source_locator=payload.source_locator,
        access=expected_access,
        attributes=tuple(sorted(attributes.items())),
    )
    command = derive_evidence_append_command_v1(installation, candidate)
    verification = verify_evidence_append_command_assertion_v1(
        command,
        authority=installation,
        candidate=candidate,
        asserted_domain=snapshot.command_domain,
        asserted_command_id=snapshot.command_id_assertion,
    )
    if verification is CommandAssertionVerificationV1.DOMAIN_MISMATCH:
        return _rejected(AdapterRejectionReasonV1.COMMAND_DOMAIN_MISMATCH)
    if verification is CommandAssertionVerificationV1.COMMAND_ID_MISMATCH:
        return _rejected(AdapterRejectionReasonV1.COMMAND_ASSERTION_MISMATCH)
    return AdaptedEvidenceCommandV1(
        candidate=candidate,
        candidate_digest=stable_payload_digest(candidate),
        primary_object_claim=claim,
        command_id=str(command.command_id),
        command_basis_digest=command.command_basis_digest,
    )


def _rejected(reason: AdapterRejectionReasonV1) -> RejectedNormalizedEnvelopeV1:
    return RejectedNormalizedEnvelopeV1(reason=reason)
