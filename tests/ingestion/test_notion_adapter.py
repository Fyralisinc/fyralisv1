from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
    SourceDescriptor,
    canonical_evidence_candidate_bytes,
)
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    DOCUMENT_EVIDENCE_KIND_V1,
    FULL_SNAPSHOT_TOTAL_ORDER_V1,
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    RejectedNormalizedEnvelopeV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedNotionAuthorityV1,
    TrustedNotionResourceAccessV1,
    TrustedSourceAuthorityV1,
    adapt_notion_document_section_v1,
    derive_evidence_append_command_assertion_v1,
)

NOW = datetime(2026, 11, 3, 14, 0, tzinfo=UTC)
CONTENT = "# Atlas\n\nAuthorization dependency is approved."
CONTENT_DIGEST = hashlib.sha256(CONTENT.encode()).hexdigest()


def _authority(*, kind: str = "pages") -> TrustedNotionAuthorityV1:
    resource_id = "page-atlas" if kind == "pages" else "data-source-atlas"
    return TrustedNotionAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id="tenant-notion",
            source_instance_id=f"notion:{kind}",
            connector_installation_id=f"notion-{kind}-installation",
            installation_generation=2,
            source_type="notion",
        ),
        workspace_id="workspace-atlas",
        authority_kind=kind,
        allowed_resource_ids=(resource_id,),
        accepted_resource_access=(
            TrustedNotionResourceAccessV1(
                resource_id=resource_id,
                access=AccessLabel(
                    tenant_id="tenant-notion",
                    required_compartments=frozenset({"notion:atlas"}),
                ),
            ),
        ),
    )


def _descriptor(authority: TrustedNotionAuthorityV1) -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id=authority.installation.tenant_id,
        source_instance_id=authority.installation.source_instance_id,
        descriptor_version=1,
        source_type="notion",
        semantic_role="company knowledge document section",
        authority_notes="selected Notion resource authority",
        freshness_notes="provider-free complete revision fixture",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )


def _envelope(*, kind: str = "pages") -> NormalizedEnvelopeV1:
    authority = _authority(kind=kind).installation
    page_id = "page-atlas-row" if kind == "data_sources" else "page-atlas"
    section_key = "sec_atlas"
    source_item_key = f"notion:page:{page_id}/section/{section_key}"
    revision_key = f"2026-11-03T14:00:00.000000+00:00/{CONTENT_DIGEST[:16]}"
    command = derive_evidence_append_command_assertion_v1(
        authority, source_item_key=source_item_key, revision_key=revision_key
    )
    attributes = (
        ("content_digest", CONTENT_DIGEST),
        ("document_key", f"notion:page:{page_id}"),
        ("normalizer_policy_id", "notion-native-stable-v1"),
        ("section_key", section_key),
    )
    if kind == "data_sources":
        attributes = (*attributes, ("notion_data_source_id", "data-source-atlas"))
    return NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                source_type="notion",
            ),
            raw_lineage=RawLineageV1(
                raw_object_key=f"raw/v3/{'a' * 64}",
                raw_content_digest_algorithm="sha256",
                raw_content_digest="a" * 64,
                raw_topic="fyralis.v1.raw.notion",
                partition=0,
                offset=8,
                ingress_kind="notion_document_inventory",
                delivery_id="fyralis.v1.raw.notion:0:8",
            ),
            producer_versions=ProducerVersionsV1(
                connector_version="notion-governed-v1",
                parser_version="notion-document-v1",
                normalizer_version="notion-document-section-v1",
            ),
            command_domain=APPEND_COMMAND_DOMAIN_V1,
            command_id_assertion=str(command.command_id),
            normalized_at=NOW,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=source_item_key,
                revision_key=revision_key,
                predecessor_revision_key=None,
                revision_order=1_793_714_400_000_000,
                revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                kind=DOCUMENT_EVIDENCE_KIND_V1,
                content=CONTENT,
                source_created_at=datetime(2026, 1, 1, tzinfo=UTC),
                source_updated_at=NOW,
                author_locator="notion:user:user-atlas",
                source_locator=f"https://notion.invalid/{page_id}#block=atlas",
                access_assertion=AccessAssertionV1(
                    tenant_id="tenant-notion",
                    required_compartments=frozenset({"notion:atlas"}),
                ),
                attributes=attributes,
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship="document_is_notion_page",
                    object_kind="document",
                    reference_namespace="notion.page.id",
                    reference_value=page_id,
                ),
            ),
        )
    )


def _existing_document_candidate(*, kind: str = "pages") -> EvidenceCandidate:
    envelope = _envelope(kind=kind)
    payload = envelope.root.payload
    return EvidenceCandidate(
        tenant_id="tenant-notion",
        source_instance_id=f"notion:{kind}",
        source_item_key=payload.source_item_key,
        revision_key=payload.revision_key,
        predecessor_revision_key=None,
        revision_order=payload.revision_order,
        kind=EvidenceKind.DOCUMENT,
        content=CONTENT,
        source_created_at=payload.source_created_at,
        source_updated_at=payload.source_updated_at,
        author_locator=payload.author_locator,
        source_locator=payload.source_locator,
        access=AccessLabel(
            tenant_id="tenant-notion",
            required_compartments=frozenset({"notion:atlas"}),
        ),
        attributes=(
            ("content_digest", CONTENT_DIGEST),
            ("document_key", dict(payload.attributes)["document_key"]),
            ("normalizer_policy_id", "notion-native-stable-v1"),
            ("section_key", "sec_atlas"),
        ),
    )


def test_page_section_adapter_preserves_existing_document_candidate_bytes() -> None:
    authority = _authority()
    result = adapt_notion_document_section_v1(
        _envelope(), authority=authority, active_descriptor=_descriptor(authority)
    )

    assert not isinstance(result, RejectedNormalizedEnvelopeV1)
    expected = _existing_document_candidate()
    assert result.candidate == expected
    assert canonical_evidence_candidate_bytes(result.candidate) == (
        canonical_evidence_candidate_bytes(expected)
    )
    assert result.primary_object_claim.reference_value == "page-atlas"


def test_data_source_section_uses_trusted_data_source_access_but_preserves_candidate() -> None:
    authority = _authority(kind="data_sources")
    result = adapt_notion_document_section_v1(
        _envelope(kind="data_sources"),
        authority=authority,
        active_descriptor=_descriptor(authority),
    )

    assert not isinstance(result, RejectedNormalizedEnvelopeV1)
    assert result.candidate == _existing_document_candidate(kind="data_sources")
    assert "notion_data_source_id" not in dict(result.candidate.attributes)


def test_adapter_rejects_untrusted_scope_access_and_reserved_attributes() -> None:
    authority = _authority()
    envelope = _envelope()
    payload = envelope.root.payload
    other_source_item = "notion:page:page-other/section/sec_atlas"
    wrong_page = NormalizedEnvelopeV1(
        envelope.root.model_copy(
            update={
                "payload": payload.model_copy(
                    update={
                        "source_item_key": other_source_item,
                        "attributes": tuple(
                            (key, "notion:page:page-other" if key == "document_key" else value)
                            for key, value in payload.attributes
                        ),
                        "primary_object_claim": payload.primary_object_claim.model_copy(
                            update={"reference_value": "page-other"}
                        ),
                    }
                )
            }
        )
    )
    wrong_access = NormalizedEnvelopeV1(
        envelope.root.model_copy(
            update={
                "payload": payload.model_copy(
                    update={
                        "access_assertion": AccessAssertionV1(
                            tenant_id="tenant-notion", required_compartments=frozenset()
                        )
                    }
                )
            }
        )
    )
    reserved = NormalizedEnvelopeV1(
        envelope.root.model_copy(
            update={
                "payload": payload.model_copy(
                    update={
                        "attributes": (
                            *payload.attributes,
                            ("source_primary_reference_value", "forged"),
                        )
                    }
                )
            }
        )
    )

    results = tuple(
        adapt_notion_document_section_v1(
            value, authority=authority, active_descriptor=_descriptor(authority)
        )
        for value in (wrong_page, wrong_access, reserved)
    )

    reasons = [
        result.reason.value
        for result in results
        if isinstance(result, RejectedNormalizedEnvelopeV1)
    ]
    assert reasons == [
        "primary_notion_resource_not_allowlisted",
        "access_assertion_mismatch",
        "reserved_attribute_namespace_collision",
    ]


def test_adapter_rejects_content_and_section_identity_conflicts() -> None:
    authority = _authority()
    envelope = _envelope()
    payload = envelope.root.payload
    bad_digest = NormalizedEnvelopeV1(
        envelope.root.model_copy(
            update={
                "payload": payload.model_copy(
                    update={
                        "attributes": tuple(
                            (key, "0" * 64 if key == "content_digest" else value)
                            for key, value in payload.attributes
                        )
                    }
                )
            }
        )
    )
    bad_section = NormalizedEnvelopeV1(
        envelope.root.model_copy(
            update={
                "payload": payload.model_copy(
                    update={"source_item_key": "notion:page:page-atlas/section/sec_other"}
                )
            }
        )
    )

    for value in (bad_digest, bad_section):
        result = adapt_notion_document_section_v1(
            value, authority=authority, active_descriptor=_descriptor(authority)
        )
        assert isinstance(result, RejectedNormalizedEnvelopeV1)
        assert result.reason.value == "native_signal_semantics_mismatch"
