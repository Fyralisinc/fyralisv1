from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from psycopg import Connection

from fyralis.app.notion_documents import (
    NotionDocumentLifecycleService,
    NotionDocumentProjectionService,
)
from fyralis.connectors import adapt_notion_page_tombstone_v1
from fyralis.connectors.notion import (
    NotionInstallationAuthorityV1,
    NotionResourcePageV1,
    NotionTrustedPageV1,
    bind_notion_resource_delivery_v1,
)
from fyralis.connectors.runtime import RawCaptureMessageV2, RawDeliveryV1
from fyralis.evidence import (
    DocumentEntitlement,
    EntitlementCapability,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectRegistry
from tests.app.test_notion_document_projection import _adaptation


def _authority(tenant: str) -> NotionInstallationAuthorityV1:
    return NotionInstallationAuthorityV1(
        enabled=True,
        tenant_id=tenant,
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-installation-synthetic",
        installation_generation=2,
        workspace_id="notion-workspace-synthetic",
        selected_pages=(
            NotionTrustedPageV1(
                page_id="page-root",
                display_name="Synthetic root",
                access=AccessLabel(
                    tenant_id=tenant,
                    required_compartments=frozenset({"notion-page-root"}),
                ),
            ),
        ),
    )


def _metadata(authority: NotionInstallationAuthorityV1, *, archived: bool) -> NotionResourcePageV1:
    raw = json.dumps(
        {
            "archived": archived,
            "created_time": "2024-01-01T00:00:00.000Z",
            "id": "page-root",
            "in_trash": False,
            "last_edited_time": "2026-09-02T00:00:00.000Z",
            "object": "page",
            "properties": {},
            "url": "https://notion.invalid/page-root",
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    page = NotionResourcePageV1(
        installation_generation=2,
        resource_kind="notion_page_metadata",
        resource_id="page/page-root/metadata",
        request_cursor=None,
        next_cursor=None,
        complete=True,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    message = RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=2,
        capture_id="d" * 32,
        ingress_kind="notion_poll",
        resource_kind=page.resource_kind,
        resource_id=page.resource_id,
        stream_name="fyralis.v1.raw.notion",
        object_key=f"raw/v2/{page.raw_digest}",
        object_content_digest=page.raw_digest,
        object_content_length=len(raw),
    )
    return bind_notion_resource_delivery_v1(
        page,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.notion",
            partition=0,
            offset=20,
            message=json.dumps(
                message.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
            ).encode(),
        ),
        authority=authority,
    )


def _entitlement() -> DocumentEntitlement:
    return DocumentEntitlement(
        capability=EntitlementCapability.UNAVAILABLE,
        source_acl_version="notion-archived-v2",
        observed_at=datetime(2026, 9, 2, 0, 0, 1, tzinfo=UTC),
    )


def test_explicit_archived_metadata_deactivates_document_and_hides_sections(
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
    projected = NotionDocumentProjectionService(evidence, objects).project(
        _adaptation(tenant), principal=principal, command_id="notion-page-root-r1"
    )
    tombstone = adapt_notion_page_tombstone_v1(
        _metadata(_authority(tenant), archived=True),
        authority=_authority(tenant),
        entitlement=_entitlement(),
        predecessor_revision_key="2026-09-01T00:00:00.000000+00:00",
    )

    first = NotionDocumentLifecycleService(evidence).project_tombstone(
        tombstone, command_id="notion-page-root-archived-v2"
    )
    replay = NotionDocumentLifecycleService(evidence).project_tombstone(
        tombstone, command_id="notion-page-root-archived-v2"
    )

    assert replay == first
    assert first.document.section_count == 0
    assert first.document.removed_sections == 1
    assert first.capture_inventory_digest == tombstone.capture_inventory_digest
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


def test_active_metadata_cannot_be_used_as_a_tombstone(tenant: str) -> None:
    authority = _authority(tenant)

    with pytest.raises(ValueError, match="Notion page metadata is not an explicit tombstone"):
        adapt_notion_page_tombstone_v1(
            _metadata(authority, archived=False),
            authority=authority,
            entitlement=_entitlement(),
            predecessor_revision_key="2026-09-01T00:00:00.000000+00:00",
        )


def test_tombstone_rejects_generation_drift(tenant: str) -> None:
    authority = _authority(tenant)
    changed = authority.model_copy(update={"installation_generation": 3})

    with pytest.raises(
        ValueError, match="Notion tombstone does not match current installation generation"
    ):
        adapt_notion_page_tombstone_v1(
            _metadata(authority, archived=True),
            authority=changed,
            entitlement=_entitlement(),
            predecessor_revision_key="2026-09-01T00:00:00.000000+00:00",
        )
