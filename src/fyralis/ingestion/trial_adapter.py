import hashlib
import json
from datetime import UTC, datetime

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
    FirefliesTranscriptObservationPayloadV1,
    JiraCommentObservationPayloadV2,
    JiraIssueObservationPayloadV2,
    NormalizedObservationV1,
    NormalizedObservationV2,
    NotionDocumentObservationPayloadV1,
    NotionDocumentObservationPayloadV2,
    SlackMessageObservationPayloadV1,
    WebDocumentObservationPayloadV1,
)

_TRIAL_ATTRIBUTE_PREFIX = "trial_"
_SOURCE_PRIMARY_ATTRIBUTE_PREFIX = "source_primary_"


def _assert_tenant_wide_access(value: NormalizedObservationV1, access: AccessLabel) -> None:
    if access.tenant_id != value.authority_assertion.tenant_id:
        raise ValueError("trial observation and access tenants do not match")
    if access.required_compartments:
        raise ValueError("expedited trial import permits only tenant-wide access")


def _attributes(value: NormalizedObservationV1) -> tuple[tuple[str, str], ...]:
    if any(
        key.startswith(_TRIAL_ATTRIBUTE_PREFIX) or key == "native_signal_type"
        for key, _ in value.attributes
    ):
        raise ValueError("observation attributes cannot use the reserved trial namespace")
    return tuple(
        sorted(
            (
                *value.attributes,
                (
                    "native_signal_type",
                    {
                        "slack": "slack.conversations.message.text",
                        "notion": "notion.page.blocks",
                        "fireflies": "fireflies.transcript.sentences",
                        "web": "web.public.document",
                    }[value.source_type],
                ),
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
        semantic_role={
            "slack": "company communication",
            "notion": "company knowledge document",
            "fireflies": "company meeting transcript",
            "web": "public company material",
        }[source_type],
        authority_notes="source-provided content captured by the expedited read-only trial lane",
        freshness_notes="one sealed immutable trial snapshot; continuous freshness is not claimed",
        revision_capability=(
            RevisionCapability.IMMUTABLE_EVENT
            if source_type == "slack"
            else RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
        ),
    )


def trial_source_descriptor_v2(value: NormalizedObservationV2) -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id=value.authority_assertion.tenant_id,
        source_instance_id=value.authority_assertion.source_instance_id,
        descriptor_version=2,
        source_type="jira",
        semantic_role="company issue tracking",
        authority_notes=(
            "source-provided Jira content captured by the expedited read-only trial lane"
        ),
        freshness_notes="one sealed immutable trial snapshot; continuous freshness is not claimed",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )


def _jira_revision_order(value: NormalizedObservationV2) -> int:
    instant = value.source_updated_at.astimezone(UTC)
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    delta = instant - epoch
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds


def adapt_trial_jira_evidence_v2(
    value: NormalizedObservationV2,
    access: AccessLabel,
) -> EvidenceCandidate:
    if type(value) is not NormalizedObservationV2:
        raise TypeError("Jira trial adapter requires NormalizedObservationV2")
    if access.tenant_id != value.authority_assertion.tenant_id:
        raise ValueError("trial observation and access tenants do not match")
    if access.required_compartments:
        raise ValueError("expedited trial import permits only tenant-wide access")
    if any(
        key.startswith((_TRIAL_ATTRIBUTE_PREFIX, _SOURCE_PRIMARY_ATTRIBUTE_PREFIX))
        or key == "native_signal_type"
        for key, _ in value.attributes
    ):
        raise ValueError("Jira observation attributes use a reserved namespace")
    payload = value.payload
    project = value.container_claim.display_name
    issue = value.subject_claim.display_name
    if isinstance(payload, JiraIssueObservationPayloadV2):
        actors = []
        if payload.reporter is not None:
            actors.append(
                f"Jira reporter: {payload.reporter.display_name} "
                f"[jira:user:{payload.reporter.account_id}]"
            )
        if payload.assignee is not None:
            actors.append(
                f"Jira assignee: {payload.assignee.display_name} "
                f"[jira:user:{payload.assignee.account_id}]"
            )
        issue_fields = [
            f"Jira issue type: {payload.issue_type}",
            f"Jira status: {payload.status}",
            f"Jira status category: {payload.status_category}",
        ]
        if payload.priority is not None:
            issue_fields.append(f"Jira priority: {payload.priority}")
        if payload.labels:
            issue_fields.append(f"Jira labels: {', '.join(payload.labels)}")
        body = "\n".join(
            (
                *issue_fields,
                "",
                payload.summary,
                *(() if payload.description is None else ("", payload.description)),
            )
        )
        kind = EvidenceKind.TICKET
    elif isinstance(payload, JiraCommentObservationPayloadV2):
        actors = (
            []
            if payload.author is None
            else [
                f"Jira commenter: {payload.author.display_name} "
                f"[jira:user:{payload.author.account_id}]"
            ]
        )
        body = payload.body
        kind = EvidenceKind.MESSAGE
    else:
        raise ValueError("Jira trial adapter received an unsupported payload")
    content = "\n".join((f"Jira project: {project}", f"Jira issue: {issue}", *actors, "", body))
    claim_attributes = (
        (
            "native_signal_type",
            "jira.issue.snapshot"
            if isinstance(payload, JiraIssueObservationPayloadV2)
            else "jira.comment.body",
        ),
        ("source_primary_claim_kind", "source_grounded_primary_object"),
        ("source_primary_object_kind", "project"),
        ("source_primary_reference_namespace", "jira.project.id"),
        ("source_primary_reference_value", value.container_claim.reference_value),
        ("source_primary_relationship", "issue_belongs_to_project"),
    )
    return EvidenceCandidate(
        tenant_id=value.authority_assertion.tenant_id,
        source_instance_id=value.authority_assertion.source_instance_id,
        source_item_key=value.provider_item_id,
        revision_key=value.provider_revision_id,
        revision_order=_jira_revision_order(value),
        kind=kind,
        content=content,
        source_created_at=value.source_created_at,
        source_updated_at=value.source_updated_at,
        author_locator=value.author_locator,
        source_locator=value.source_locator,
        access=access,
        attributes=tuple(sorted((*value.attributes, *claim_attributes))),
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
    return _adapt_trial_notion_document(value, access)


def _adapt_trial_notion_document(
    value: NormalizedObservationV1, access: AccessLabel
) -> DocumentOccurrence:
    assert isinstance(
        value.payload, (NotionDocumentObservationPayloadV1, NotionDocumentObservationPayloadV2)
    )
    _assert_tenant_wide_access(value, access)
    observed_at = value.source_updated_at or value.source_created_at
    if observed_at is None:
        raise ValueError("Notion trial observation requires a source timestamp")
    actor = "" if value.author_locator is None else f"\nNotion last editor: {value.author_locator}"
    blocks = (
        [
            DocumentBlock(
                kind=DocumentBlockKind.HEADING,
                text=f"{value.payload.title}{actor}",
                native_block_id=f"trial-title:{value.payload.page_id}",
                heading_level=1,
                source_locator=value.source_locator,
            )
        ]
        if not (
            isinstance(value.payload, NotionDocumentObservationPayloadV2)
            and value.payload.is_deleted
        )
        else []
    )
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
                source_locator=(
                    None
                    if isinstance(value.payload, NotionDocumentObservationPayloadV2)
                    else value.source_locator
                ),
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
        # Corrected normalization is a new local occurrence, not a source edit.
        # Preserve old immutable Evidence and its currently readable citations.
        document_key=(
            f"{value.immutable_event_id}:{value.normalizer_version}"
            if value.normalizer_version == "notion-offline-normalizer-v2"
            else value.immutable_event_id
        ),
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
        is_deleted=isinstance(value.payload, NotionDocumentObservationPayloadV2)
        and value.payload.is_deleted,
        attributes=_attributes(value),
    )


def adapt_trial_notion_document_v2(
    value: NormalizedObservationV1,
    access: AccessLabel,
) -> DocumentOccurrence:
    """Native page identity survives edits; historical v1 occurrences stay unchanged."""
    if (
        value.source_type != "notion"
        or not isinstance(value.payload, NotionDocumentObservationPayloadV2)
        or value.normalizer_version != "trial-notion-normalizer-v2"
    ):
        raise ValueError("Notion v2 adapter requires a current Notion page observation")
    _assert_tenant_wide_access(value, access)
    updated = value.source_updated_at
    if updated is None or value.provider_revision_id != updated.astimezone(UTC).isoformat(
        timespec="microseconds"
    ):
        raise ValueError("Notion v2 revision must be its exact UTC source update time")
    rendered = _adapt_trial_notion_document(value, access)
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    delta = updated.astimezone(UTC) - epoch
    order = (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds
    return rendered.model_copy(
        update={
            "document_key": f"notion:{value.payload.page_id}",
            "revision_order": order,
            "is_deleted": value.payload.is_deleted,
            "is_complete": not value.payload.truncated,
            "blocks": () if value.payload.is_deleted else rendered.blocks,
        }
    )


def adapt_trial_fireflies_transcript_v1(
    value: NormalizedObservationV1,
    access: AccessLabel,
) -> DocumentOccurrence:
    if value.source_type != "fireflies" or not isinstance(
        value.payload, FirefliesTranscriptObservationPayloadV1
    ):
        raise ValueError("Fireflies trial adapter requires a transcript observation")
    _assert_tenant_wide_access(value, access)
    observed_at = value.source_updated_at or value.source_created_at
    if observed_at is None:
        raise ValueError("Fireflies transcript requires a meeting timestamp")
    metadata = []
    if value.payload.host_email is not None:
        metadata.append(f"Host: {value.payload.host_email}")
    if value.payload.participants:
        metadata.append(f"Participants: {', '.join(value.payload.participants)}")
    title = value.payload.title
    heading = title if not metadata else f"{title}\n" + "\n".join(metadata)
    blocks = [
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=heading,
            native_block_id=f"fireflies-title:{value.payload.transcript_id}",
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
        title=title,
        source_locator=value.source_locator,
        mime_type="application/vnd.fireflies.transcript+json",
        source_created_at=value.source_created_at,
        source_updated_at=value.source_updated_at,
        author_locator=None,
        access=access,
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.COARSE_ORGANIZATION,
            tenant_visible=True,
            observed_at=observed_at,
            source_acl_version=(
                f"trial-capture-generation-{value.authority_assertion.installation_generation}"
            ),
        ),
        raw_content_digest=raw_digest,
        blocks=tuple(blocks),
        attributes=_attributes(value),
    )


def adapt_trial_web_document_v1(
    value: NormalizedObservationV1,
    access: AccessLabel,
) -> DocumentOccurrence:
    if value.source_type != "web" or not isinstance(value.payload, WebDocumentObservationPayloadV1):
        raise ValueError("Web trial adapter requires a web document observation")
    _assert_tenant_wide_access(value, access)
    observed_at = value.source_updated_at or value.source_created_at
    if observed_at is None:
        raise ValueError("Web document requires an observation timestamp")
    blocks = [
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=value.payload.title,
            native_block_id=f"web-title:{value.provider_item_id}",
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
        mime_type="text/html",
        source_created_at=value.source_created_at,
        source_updated_at=value.source_updated_at,
        author_locator=None,
        access=access,
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.COARSE_ORGANIZATION,
            tenant_visible=True,
            observed_at=observed_at,
            source_acl_version=(
                f"trial-capture-generation-{value.authority_assertion.installation_generation}"
            ),
        ),
        raw_content_digest=raw_digest,
        blocks=tuple(blocks),
        attributes=_attributes(value),
    )
