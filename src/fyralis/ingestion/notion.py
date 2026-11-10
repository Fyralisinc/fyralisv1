from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import UTC, datetime

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    SourceDescriptor,
    stable_payload_digest,
)
from fyralis.ingestion.api import (
    AdapterRejectionReasonV1,
    NotionAdapterResultV1,
    RejectedNormalizedEnvelopeV1,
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
    TrustedNotionAuthorityV1,
)

_SECTION_ITEM = re.compile(r"^notion:page:([^/]+)/section/([^/]+)$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_CANDIDATE_ATTRIBUTE_KEYS = frozenset(
    {"content_digest", "document_key", "normalizer_policy_id", "section_key"}
)
_DATA_SOURCE_SCOPE_KEY = "notion_data_source_id"


def adapt_notion_document_section_v1(
    envelope: NormalizedEnvelopeV1,
    *,
    authority: TrustedNotionAuthorityV1,
    active_descriptor: SourceDescriptor,
) -> NotionAdapterResultV1:
    """Verify one Notion section while preserving existing document Evidence bytes."""

    if type(envelope) is not NormalizedEnvelopeV1:
        raise TypeError("Notion adapter requires NormalizedEnvelopeV1")
    if type(authority) is not TrustedNotionAuthorityV1:
        raise TypeError("Notion adapter requires TrustedNotionAuthorityV1")
    if type(active_descriptor) is not SourceDescriptor:
        raise TypeError("Notion adapter requires SourceDescriptor")
    normalized = NormalizedEnvelopeV1.model_validate(
        envelope.model_dump(mode="python"), strict=True
    )
    trusted = TrustedNotionAuthorityV1.model_validate(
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
        or asserted.source_type != "notion"
    ):
        return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    if (
        descriptor.tenant_id != installation.tenant_id
        or descriptor.source_instance_id != installation.source_instance_id
        or descriptor.source_type != "notion"
        or descriptor.revision_capability != payload.revision_capability
    ):
        return _rejected(AdapterRejectionReasonV1.SOURCE_DESCRIPTOR_MISMATCH)
    if payload.kind is not EvidenceKind.DOCUMENT:
        return _rejected(AdapterRejectionReasonV1.UNSUPPORTED_EVIDENCE_KIND)

    source_attributes = tuple(
        (unicodedata.normalize("NFC", key), unicodedata.normalize("NFC", value))
        for key, value in payload.attributes
    )
    if any(
        key.casefold().startswith("source_primary_") or key == "native_signal_type"
        for key, _ in source_attributes
    ):
        return _rejected(AdapterRejectionReasonV1.RESERVED_ATTRIBUTE_NAMESPACE_COLLISION)
    attributes = dict(source_attributes)
    allowed_attribute_keys = set(_CANDIDATE_ATTRIBUTE_KEYS)
    if trusted.authority_kind == "data_sources":
        allowed_attribute_keys.add(_DATA_SOURCE_SCOPE_KEY)
    if set(attributes) != allowed_attribute_keys:
        return _rejected(AdapterRejectionReasonV1.NATIVE_SIGNAL_SEMANTICS_MISMATCH)

    claim = payload.primary_object_claim
    match = _SECTION_ITEM.fullmatch(payload.source_item_key)
    page_id = None if match is None else match.group(1)
    section_key = None if match is None else match.group(2)
    content_digest = hashlib.sha256(payload.content.encode("utf-8")).hexdigest()
    revision_parts = payload.revision_key.rsplit("/", 1)
    source_updated_at = payload.source_updated_at
    canonical_revision = (
        None
        if source_updated_at is None
        else source_updated_at.astimezone(UTC).isoformat(timespec="microseconds")
    )
    revision_order = (
        None
        if source_updated_at is None
        else _microseconds(source_updated_at)
    )
    if (
        claim.relationship != "document_is_notion_page"
        or claim.object_kind != "document"
        or claim.reference_namespace != "notion.page.id"
        or page_id != claim.reference_value
        or attributes.get("document_key") != f"notion:page:{page_id}"
        or attributes.get("section_key") != section_key
        or _SHA256.fullmatch(attributes.get("content_digest", "")) is None
        or attributes.get("content_digest") != content_digest
        or len(revision_parts) != 2
        or revision_parts[0] != canonical_revision
        or revision_parts[1] != content_digest[:16]
        or payload.revision_order != revision_order
        or not attributes.get("normalizer_policy_id", "").strip()
        or (
            payload.author_locator is not None
            and (
                not payload.author_locator.startswith("notion:user:")
                or not payload.author_locator.removeprefix("notion:user:")
            )
        )
    ):
        return _rejected(AdapterRejectionReasonV1.NATIVE_SIGNAL_SEMANTICS_MISMATCH)

    resource_id = (
        claim.reference_value
        if trusted.authority_kind == "pages"
        else attributes[_DATA_SOURCE_SCOPE_KEY]
    )
    if resource_id not in trusted.allowed_resource_ids:
        return _rejected(AdapterRejectionReasonV1.PRIMARY_NOTION_RESOURCE_NOT_ALLOWLISTED)
    accepted_access = next(
        (
            item.access
            for item in trusted.accepted_resource_access
            if item.resource_id == resource_id
        ),
        None,
    )
    if accepted_access is None:
        return _rejected(AdapterRejectionReasonV1.PRIMARY_NOTION_RESOURCE_ACCESS_NOT_ACCEPTED)
    if (
        payload.access_assertion.tenant_id != accepted_access.tenant_id
        or payload.access_assertion.required_compartments
        != accepted_access.required_compartments
    ):
        return _rejected(AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH)

    candidate_attributes = tuple(
        sorted(
            (key, value)
            for key, value in source_attributes
            if key in _CANDIDATE_ATTRIBUTE_KEYS
        )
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
        access=accepted_access,
        attributes=candidate_attributes,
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


def _microseconds(value: datetime) -> int:
    instant = value.astimezone(UTC)
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    delta = instant - epoch
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds
