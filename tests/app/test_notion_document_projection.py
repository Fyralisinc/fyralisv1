from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime

import psycopg
import pytest
from psycopg import Connection

from fyralis.app.notion_documents import NotionDocumentProjectionService
from fyralis.connectors import NotionDocumentAdaptationV1
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1
from fyralis.objects import ObjectRegistry, ResolutionKind, SourceReferenceInput


def _adaptation(tenant: str) -> NotionDocumentAdaptationV1:
    entitlement = DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        allowed_principal_ids=("notion-reader",),
        source_acl_version="acl-v1",
        observed_at=datetime(2026, 9, 1, 0, 0, 1, tzinfo=UTC),
    )
    return NotionDocumentAdaptationV1(
        occurrence=DocumentOccurrence(
            tenant_id=tenant,
            source_instance_id="notion:synthetic",
            document_key="notion:page:page-root",
            revision_key="2026-09-01T00:00:00.000000+00:00",
            revision_order=1_788_220_800_000_000,
            title="Synthetic root",
            source_locator="https://notion.invalid/page-root",
            mime_type="application/vnd.notion.document",
            source_created_at=datetime(2024, 1, 1, tzinfo=UTC),
            source_updated_at=datetime(2026, 9, 1, tzinfo=UTC),
            access=AccessLabel(
                tenant_id=tenant,
                required_compartments=frozenset({"notion-page-root"}),
            ),
            entitlement=entitlement,
            raw_content_digest=hashlib.sha256(b"capture").hexdigest(),
            blocks=(
                DocumentBlock(
                    kind=DocumentBlockKind.HEADING,
                    text="Synthetic root",
                    native_block_id="notion-title:page-root",
                    heading_level=1,
                ),
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    text="The authorization dependency is approved.",
                    native_block_id="block-a",
                ),
            ),
        ),
        primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
            claim_kind="source_grounded_primary_object",
            relationship="document_is_notion_page",
            object_kind="document",
            reference_namespace="notion.page.id",
            reference_value="page-root",
        ),
        capture_inventory_digest=hashlib.sha256(b"inventory").hexdigest(),
    )


def test_notion_projection_stores_sections_and_exactly_grounds_page_identity(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tenant: str,
) -> None:
    clock = FrozenClock(instant)
    evidence = EvidenceLedger(connection_factory, clock=clock)
    objects = ObjectRegistry(connection_factory, evidence, clock=clock)
    evidence.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id="notion:synthetic",
            descriptor_version=1,
            source_type="notion",
            semantic_role="company knowledge document",
            authority_notes="provider-free governed Notion capture",
            freshness_notes="complete revision-consistent page inventory",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("notion-reader"),
        compartments=frozenset({"notion-page-root"}),
        policy_version=1,
    )
    service = NotionDocumentProjectionService(evidence, objects)

    first = service.project(
        _adaptation(tenant),
        principal=principal,
        command_id="notion-document-page-root-r1",
    )
    replay = service.project(
        _adaptation(tenant),
        principal=principal,
        command_id="notion-document-page-root-r1",
    )

    assert replay == first
    assert first.document.section_count == 1
    assert len(first.binding_ids) == 1
    assert first.capture_inventory_digest == _adaptation(tenant).capture_inventory_digest
    assert first.attachment_inventory_digest is None
    reference = SourceReferenceInput(
        source_instance_id="notion:synthetic",
        namespace="notion.page.id",
        value="page-root",
    )
    resolved = objects.resolve_source_reference(tenant, reference, principal)
    assert resolved is not None
    assert str(resolved.object_id) == str(first.document_object_id)
    binding = objects.get_binding(tenant, first.binding_ids[0], principal)
    assert binding is not None
    assert binding.resolution_kind is ResolutionKind.RESOLVED
    assert binding.object_ids == (first.document_object_id,)
    manifest = evidence.document_manifest(
        tenant, "notion:synthetic", "notion:page:page-root", principal
    )
    assert manifest is not None
    assert manifest.sections[0].evidence_id == first.document.inserted_evidence[0].evidence_id
    with psycopg.connect(postgres_database_url) as connection:
        status = connection.execute(
            "SELECT status FROM evidence.document_route_outbox WHERE tenant_id = %s",
            (tenant,),
        ).fetchone()
    assert status == ("pending",)


def test_notion_document_entitlement_revocation_hides_already_stored_sections(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: str,
) -> None:
    clock = FrozenClock(instant)
    evidence = EvidenceLedger(connection_factory, clock=clock)
    objects = ObjectRegistry(connection_factory, evidence, clock=clock)
    evidence.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id="notion:synthetic",
            descriptor_version=1,
            source_type="notion",
            semantic_role="company knowledge document",
            authority_notes="provider-free governed Notion capture",
            freshness_notes="complete revision-consistent page inventory",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("notion-reader"),
        compartments=frozenset({"notion-page-root"}),
        policy_version=1,
    )
    service = NotionDocumentProjectionService(evidence, objects)
    projected = service.project(
        _adaptation(tenant),
        principal=principal,
        command_id="notion-document-page-root-r1",
    )
    evidence.append_document_entitlement(
        tenant,
        "notion:synthetic",
        "notion:page:page-root",
        DocumentEntitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            source_acl_version="acl-revoked-v2",
            observed_at=datetime(2026, 9, 2, tzinfo=UTC),
        ),
        "notion-page-root-revoke",
    )

    assert (
        evidence.document_manifest(tenant, "notion:synthetic", "notion:page:page-root", principal)
        is None
    )
    assert (
        evidence.visible_evidence_ids(
            tenant,
            frozenset(item.evidence_id for item in projected.document.inserted_evidence),
            principal,
        )
        == frozenset()
    )


def test_notion_projection_rejects_an_unauthorized_projector_before_writes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: str,
) -> None:
    clock = FrozenClock(instant)
    evidence = EvidenceLedger(connection_factory, clock=clock)
    objects = ObjectRegistry(connection_factory, evidence, clock=clock)
    evidence.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id="notion:synthetic",
            descriptor_version=1,
            source_type="notion",
            semantic_role="company knowledge document",
            authority_notes="provider-free governed Notion capture",
            freshness_notes="complete revision-consistent page inventory",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    outsider = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("outsider"),
        compartments=frozenset(),
        policy_version=1,
    )

    with pytest.raises(ValueError, match="lacks current document authorization"):
        NotionDocumentProjectionService(evidence, objects).project(
            _adaptation(tenant),
            principal=outsider,
            command_id="notion-document-page-root-r1",
        )
    assert (
        evidence.document_manifest(tenant, "notion:synthetic", "notion:page:page-root", outsider)
        is None
    )
