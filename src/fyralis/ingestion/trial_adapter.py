import hashlib
import json

from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel

from .observation import (
    NormalizedObservationV1,
    NotionDocumentObservationPayloadV1,
    SlackMessageObservationPayloadV1,
)

_TRIAL_ATTRIBUTE_PREFIX = "trial_"


def _assert_tenant_wide_access(value: NormalizedObservationV1, access: AccessLabel) -> None:
    if access.tenant_id != value.authority_assertion.tenant_id:
        raise ValueError("trial observation and access tenants do not match")
    if access.required_compartments:
        raise ValueError("expedited trial import permits only tenant-wide access")


def _attributes(value: NormalizedObservationV1) -> tuple[tuple[str, str], ...]:
    if any(key.startswith(_TRIAL_ATTRIBUTE_PREFIX) for key, _ in value.attributes):
        raise ValueError("observation attributes cannot use the reserved trial namespace")
    return tuple(
        sorted(
            (
                *value.attributes,
                ("trial_container_namespace", value.container_claim.reference_namespace),
                ("trial_container_reference", value.container_claim.reference_value),
                ("trial_immutable_event_id", value.immutable_event_id),
                ("trial_normalizer_version", value.normalizer_version),
                ("trial_provider_item_id", value.provider_item_id),
            )
        )
    )


def trial_source_descriptor_v1(value: NormalizedObservationV1) -> SourceDescriptor:
    source_type = value.source_type
    return SourceDescriptor(
        tenant_id=value.authority_assertion.tenant_id,
        source_instance_id=value.authority_assertion.source_instance_id,
        descriptor_version=1,
        source_type=source_type,
        semantic_role=(
            "company communication" if source_type == "slack" else "company knowledge document"
        ),
        authority_notes="source-provided content captured by the expedited read-only trial lane",
        freshness_notes="one sealed immutable trial snapshot; continuous freshness is not claimed",
        revision_capability=(
            RevisionCapability.IMMUTABLE_EVENT
            if source_type == "slack"
            else RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
        ),
    )


def adapt_trial_slack_evidence_v1(
    value: NormalizedObservationV1,
    access: AccessLabel,
) -> EvidenceCandidate:
    if value.source_type != "slack" or not isinstance(
        value.payload, SlackMessageObservationPayloadV1
    ):
        raise ValueError("Slack trial adapter requires a Slack observation")
    _assert_tenant_wide_access(value, access)
    actor = "" if value.author_locator is None else f"\nSlack actor: {value.author_locator}"
    content = f"Slack channel: {value.container_claim.display_name}{actor}\n\n{value.payload.text}"
    return EvidenceCandidate(
        tenant_id=value.authority_assertion.tenant_id,
        source_instance_id=value.authority_assertion.source_instance_id,
        source_item_key=value.immutable_event_id,
        revision_key=value.provider_revision_id,
        kind=EvidenceKind.MESSAGE,
        content=content,
        source_created_at=value.source_created_at,
        source_updated_at=value.source_updated_at,
        author_locator=value.author_locator,
        source_locator=value.source_locator,
        access=access,
        attributes=_attributes(value),
    )


def adapt_trial_notion_document_v1(
    value: NormalizedObservationV1,
    access: AccessLabel,
) -> DocumentOccurrence:
    if value.source_type != "notion" or not isinstance(
        value.payload, NotionDocumentObservationPayloadV1
    ):
        raise ValueError("Notion trial adapter requires a Notion observation")
    _assert_tenant_wide_access(value, access)
    observed_at = value.source_updated_at or value.source_created_at
    if observed_at is None:
        raise ValueError("Notion trial observation requires a source timestamp")
    actor = "" if value.author_locator is None else f"\nNotion last editor: {value.author_locator}"
    blocks = [
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=f"{value.payload.title}{actor}",
            native_block_id=f"trial-title:{value.payload.page_id}",
            heading_level=1,
            source_locator=value.source_locator,
        )
    ]
    for block in value.payload.blocks:
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind(block.kind),
                text=block.text,
                native_block_id=block.block_id,
                parent_native_block_id=block.parent_block_id,
                heading_level=(
                    None if block.heading_level is None else min(block.heading_level + 1, 6)
                ),
                source_locator=value.source_locator,
            )
        )
    raw_basis = [
        [item.content_digest, item.content_length]
        for item in sorted(value.raw_objects, key=lambda item: item.object_key)
    ]
    raw_digest = hashlib.sha256(
        json.dumps(raw_basis, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
    return DocumentOccurrence(
        tenant_id=value.authority_assertion.tenant_id,
        source_instance_id=value.authority_assertion.source_instance_id,
        document_key=value.immutable_event_id,
        revision_key=value.provider_revision_id,
        revision_order=1,
        title=value.payload.title,
        source_locator=value.source_locator,
        mime_type="application/vnd.notion.document",
        source_created_at=value.source_created_at,
        source_updated_at=value.source_updated_at,
        author_locator=value.author_locator,
        access=access,
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.COARSE_ORGANIZATION,
            tenant_visible=True,
            observed_at=observed_at,
            source_acl_version=f"trial-capture-generation-{value.authority_assertion.installation_generation}",
        ),
        raw_content_digest=raw_digest,
        blocks=tuple(blocks),
        attributes=_attributes(value),
    )
