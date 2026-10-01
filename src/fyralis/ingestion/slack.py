import re
import unicodedata

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    SourceDescriptor,
    stable_payload_digest,
)
from fyralis.ingestion.api import (
    AdapterRejectionReasonV1,
    RejectedNormalizedEnvelopeV1,
    SlackAdapterResultV1,
)
from fyralis.ingestion.commands import (
    CommandAssertionVerificationV1,
    derive_evidence_append_command_v1,
    verify_evidence_append_command_assertion_v1,
)
from fyralis.ingestion.types import (
    AdaptedEvidenceCommandV1,
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedSlackAuthorityV1,
)

SOURCE_PRIMARY_ATTRIBUTE_PREFIX_V1 = "source_primary_"
_TIMESTAMP = re.compile(r"^[0-9]{1,20}\.[0-9]{1,10}$")
_FILE_SOURCE_ITEM = re.compile(r"^([^:]+):([0-9]{1,20}\.[0-9]{1,10}):file:([A-Za-z0-9_-]{1,255})$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")


def adapt_slack_snapshot_v1(
    envelope: NormalizedEnvelopeV1,
    *,
    authority: TrustedSlackAuthorityV1,
    active_descriptor: SourceDescriptor,
) -> SlackAdapterResultV1:
    if type(envelope) is not NormalizedEnvelopeV1:
        raise TypeError("Slack adapter requires NormalizedEnvelopeV1")
    if type(authority) is not TrustedSlackAuthorityV1:
        raise TypeError("Slack adapter requires TrustedSlackAuthorityV1")
    if type(active_descriptor) is not SourceDescriptor:
        raise TypeError("Slack adapter requires SourceDescriptor")
    normalized = NormalizedEnvelopeV1.model_validate(
        envelope.model_dump(mode="python"), strict=True
    )
    trusted = TrustedSlackAuthorityV1.model_validate(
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
        or asserted.source_type != "slack"
    ):
        return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    if (
        descriptor.tenant_id != installation.tenant_id
        or descriptor.source_instance_id != installation.source_instance_id
        or descriptor.source_type != "slack"
        or descriptor.revision_capability != payload.revision_capability
    ):
        return _rejected(AdapterRejectionReasonV1.SOURCE_DESCRIPTOR_MISMATCH)
    claim = payload.primary_object_claim
    parts = payload.source_item_key.split(":", 1)
    attributes = dict(payload.attributes)
    file_match = _FILE_SOURCE_ITEM.fullmatch(payload.source_item_key)
    message_snapshot = (
        payload.kind is EvidenceKind.MESSAGE
        and len(parts) == 2
        and parts[0] == claim.reference_value
        and _TIMESTAMP.fullmatch(parts[1]) is not None
        and _TIMESTAMP.fullmatch(payload.revision_key) is not None
        and payload.source_locator
        == f"slack://{trusted.workspace_id}/{claim.reference_value}/{parts[1]}"
        and _TIMESTAMP.fullmatch(attributes.get("slack_thread_timestamp", "")) is not None
    )
    file_snapshot = (
        payload.kind is EvidenceKind.DOCUMENT
        and file_match is not None
        and file_match.group(1) == claim.reference_value
        and _SHA256.fullmatch(payload.revision_key) is not None
        and payload.author_locator is None
        and attributes.get("slack_file_id") == file_match.group(3)
        and attributes.get("slack_parent_message_timestamp") == file_match.group(2)
        and payload.source_locator
        == (
            f"slack://{trusted.workspace_id}/{claim.reference_value}/{file_match.group(2)}/file/"
            f"{file_match.group(3)}"
        )
    )
    if (
        claim.relationship
        != ("file_shared_in_channel" if file_snapshot else "message_belongs_to_channel")
        or claim.object_kind != "other"
        or claim.reference_namespace != "slack.channel.id"
        or not (message_snapshot or file_snapshot)
        or (
            payload.author_locator is not None
            and (
                not payload.author_locator.startswith("slack:user:")
                or not payload.author_locator.removeprefix("slack:user:")
            )
        )
        or attributes.get("slack_channel_id") != claim.reference_value
    ):
        return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    if claim.reference_value not in trusted.allowed_channel_ids:
        return _rejected(AdapterRejectionReasonV1.PRIMARY_CHANNEL_NOT_ALLOWLISTED)
    accepted = next(
        (
            item
            for item in trusted.accepted_channel_access
            if item.channel_id == claim.reference_value
        ),
        None,
    )
    if accepted is None:
        return _rejected(AdapterRejectionReasonV1.PRIMARY_CHANNEL_ACCESS_NOT_ACCEPTED)
    asserted_kind = attributes.get("slack_conversation_kind")
    if (
        payload.access_assertion.tenant_id != accepted.access.tenant_id
        or payload.access_assertion.required_compartments != accepted.access.required_compartments
        or (
            accepted.conversation_kind == "public_channel"
            and asserted_kind not in {None, "public_channel"}
        )
        or (
            accepted.conversation_kind != "public_channel"
            and asserted_kind != accepted.conversation_kind
        )
    ):
        return _rejected(AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH)
    source_attributes = tuple(
        (unicodedata.normalize("NFC", key), unicodedata.normalize("NFC", value))
        for key, value in payload.attributes
    )
    if any(
        key.casefold().startswith(SOURCE_PRIMARY_ATTRIBUTE_PREFIX_V1) or key == "native_signal_type"
        for key, _ in source_attributes
    ):
        return _rejected(AdapterRejectionReasonV1.RESERVED_ATTRIBUTE_NAMESPACE_COLLISION)
    signal_attributes = (
        ()
        if payload.author_locator is None
        else (("native_signal_type", "slack.message.authored_content"),)
    )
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
        attributes=tuple(sorted((*source_attributes, *signal_attributes, *primary_attributes))),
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
