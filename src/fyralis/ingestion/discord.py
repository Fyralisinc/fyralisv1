from __future__ import annotations

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    SourceDescriptor,
    stable_payload_digest,
)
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
    TrustedDiscordAuthorityV1,
)


def adapt_discord_snapshot_v1(
    envelope: NormalizedEnvelopeV1,
    *,
    authority: TrustedDiscordAuthorityV1,
    active_descriptor: SourceDescriptor,
) -> AdaptedEvidenceCommandV1 | RejectedNormalizedEnvelopeV1:
    if type(envelope) is not NormalizedEnvelopeV1:
        raise TypeError("Discord adapter requires NormalizedEnvelopeV1")
    if type(authority) is not TrustedDiscordAuthorityV1:
        raise TypeError("Discord adapter requires TrustedDiscordAuthorityV1")
    if type(active_descriptor) is not SourceDescriptor:
        raise TypeError("Discord adapter requires SourceDescriptor")
    normalized = NormalizedEnvelopeV1.model_validate(
        envelope.model_dump(mode="python"), strict=True
    )
    trusted = TrustedDiscordAuthorityV1.model_validate(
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
        or asserted.source_type != "discord"
    ):
        return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    if (
        descriptor.tenant_id != installation.tenant_id
        or descriptor.source_instance_id != installation.source_instance_id
        or descriptor.source_type != "discord"
        or descriptor.revision_capability != payload.revision_capability
    ):
        return _rejected(AdapterRejectionReasonV1.SOURCE_DESCRIPTOR_MISMATCH)

    claim = payload.primary_object_claim
    attributes = dict(payload.attributes)
    channel_id = attributes.get("discord_channel_id")
    source_prefix = f"guild:{trusted.guild_id}:channel:{channel_id}:message:"
    if (
        payload.kind is not EvidenceKind.MESSAGE
        or not isinstance(channel_id, str)
        or not payload.source_item_key.startswith(source_prefix)
        or not payload.source_item_key.removeprefix(source_prefix)
        or claim.relationship != "message_belongs_to_discord_channel"
        or claim.object_kind != "other"
        or claim.reference_namespace != "discord.channel.id"
        or claim.reference_value != channel_id
        or attributes.get("discord_application_id") != trusted.application_id
        or attributes.get("discord_guild_id") != trusted.guild_id
    ):
        return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    if channel_id not in trusted.allowed_channel_ids:
        return _rejected(AdapterRejectionReasonV1.PRIMARY_CHANNEL_NOT_ALLOWLISTED)
    accepted = next(
        (item for item in trusted.accepted_channel_access if item.channel_id == channel_id),
        None,
    )
    if accepted is None:
        return _rejected(AdapterRejectionReasonV1.PRIMARY_CHANNEL_ACCESS_NOT_ACCEPTED)
    if (
        payload.access_assertion.tenant_id != accepted.access.tenant_id
        or payload.access_assertion.required_compartments != accepted.access.required_compartments
    ):
        return _rejected(AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH)
    if any(key.casefold().startswith("source_primary_") for key in attributes):
        return _rejected(AdapterRejectionReasonV1.RESERVED_ATTRIBUTE_NAMESPACE_COLLISION)

    primary_attributes = (
        ("source_primary_claim_kind", claim.claim_kind),
        ("source_primary_object_kind", claim.object_kind),
        ("source_primary_reference_namespace", claim.reference_namespace),
        ("source_primary_reference_value", claim.reference_value),
        ("source_primary_relationship", claim.relationship),
    )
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
        access=accepted.access,
        attributes=tuple(sorted((*payload.attributes, *primary_attributes))),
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
