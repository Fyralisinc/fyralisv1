"""Shared scenario builders; contains no test cases."""

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime

from psycopg import Connection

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
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)


def _principal(tenant: TenantId, principal_id: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId(principal_id),
        policy_version=1,
    )


def _entitlement(
    *principal_ids: str,
    observed_at: datetime = datetime(2026, 8, 12, tzinfo=UTC),
) -> DocumentEntitlement:
    return DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        allowed_principal_ids=principal_ids,
        observed_at=observed_at,
    )


def _occurrence(
    tenant: TenantId,
    entitlement: DocumentEntitlement,
    *,
    document_key: str = "annual-plan",
    title: str = "Annual Plan",
    blocks: tuple[DocumentBlock, ...] | None = None,
) -> DocumentOccurrence:
    selected_blocks = blocks or (
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text="Finance",
            heading_level=1,
            native_block_id="finance-heading",
        ),
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text="The Quasar operating budget is forty two million dollars.",
            native_block_id="finance-body",
        ),
    )
    return DocumentOccurrence(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("knowledge-docs"),
        document_key=document_key,
        revision_key="r1",
        revision_order=1,
        title=title,
        source_locator=f"https://docs.example/{document_key}",
        mime_type="application/vnd.example.document",
        source_updated_at=datetime(2026, 8, 12, tzinfo=UTC),
        access=AccessLabel(tenant_id=tenant),
        entitlement=entitlement,
        raw_content_digest=hashlib.sha256(f"{document_key}-r1".encode()).hexdigest(),
        blocks=selected_blocks,
    )


def _ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> EvidenceLedger:
    ledger = EvidenceLedger(
        connection_factory,
        clock=FrozenClock(datetime(2026, 8, 12, tzinfo=UTC)),
    )
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("knowledge-docs"),
            descriptor_version=1,
            source_type="synthetic-documents",
            semantic_role="company knowledge base",
            authority_notes="authoritative provider-free fixture",
            freshness_notes="frozen test revision",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    return ledger
