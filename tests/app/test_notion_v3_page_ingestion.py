from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from fyralis.app.notion_documents import NotionDocumentProjectionService
from fyralis.app.notion_ingestion import NotionPageIngestionService
from fyralis.connectors.notion import (
    NotionInstallationAuthorityV1,
    NotionTrustedPageV1,
    notion_acquisition_installation_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureCommandV3,
    capture_and_advance_raw_page_v3,
)
from fyralis.evidence import (
    DocumentEntitlement,
    EntitlementCapability,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import ObjectRegistry

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "notion" / "trial_v1"
NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


def test_latest_v3_page_family_projects_once_through_existing_aggregate_transaction(
    connection_factory,
    tenant,
) -> None:
    authority = NotionInstallationAuthorityV1(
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
                access=AccessLabel(tenant_id=tenant),
            ),
        ),
    )
    installation = notion_acquisition_installation_v1(
        authority,
        authority_digest="a" * 64,
        credential_reference="secret://synthetic/notion/token",
    )
    state = PostgresAcquisitionState(connection_factory)
    state.register_installation(installation, now=NOW)
    resources = {
        resource_id: AcquisitionResourceV1(
            tenant_id=tenant,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            resource_id=resource_id,
            lane=AcquisitionLaneV1.LIVE,
        )
        for resource_id in (
            "page/page-root/metadata",
            "page/page-root/depth/1/block/page-root",
            "page/page-root/depth/2/block/block-child",
        )
    }
    for resource in resources.values():
        state.register_resource(resource, now=NOW)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    def capture(
        resource_id: str,
        fixture: str | None,
        resource_kind: str,
        *,
        index: int,
        cursor_after: str | None = None,
        complete: bool = True,
        raw_override: bytes | None = None,
    ) -> None:
        observed_at = NOW + timedelta(microseconds=index)
        lease = state.acquire_next_lease(
            installation,
            owner_id=f"notion-page-{index}",
            now=observed_at,
            ttl=timedelta(minutes=1),
            resource_id=resource_id,
        )
        if raw_override is None:
            assert fixture is not None
            raw = (FIXTURES / fixture).read_bytes()
        else:
            raw = raw_override
        capture_and_advance_raw_page_v3(
            state,
            installation,
            lease,
            RawCaptureCommandV3(
                tenant_id=tenant,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                capture_id=hashlib.sha256(f"{resource_id}:{index}".encode()).hexdigest()[:32],
                captured_at=observed_at,
                ingress_kind="notion_poll",
                resource_kind=resource_kind,
                resource_id=resource_id,
                stream_name="fyralis.v1.raw.notion",
            ),
            SimpleNamespace(
                installation_generation=authority.installation_generation,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            ),
            cursor_after=cursor_after,
            cycle_complete=complete,
            next_eligible_at=observed_at + timedelta(microseconds=1),
            objects=objects,
            broker=broker,
            now=observed_at,
        )
        state.release_lease(installation, lease, now=observed_at)

    capture("page/page-root/metadata", "page.json", "notion_page_metadata", index=0)
    capture(
        "page/page-root/depth/1/block/page-root",
        "blocks_page_1.json",
        "notion_block_children",
        index=1,
        cursor_after="blocks-next",
        complete=False,
    )
    capture(
        "page/page-root/depth/1/block/page-root",
        "blocks_page_2.json",
        "notion_block_children",
        index=2,
    )
    capture(
        "page/page-root/depth/2/block/block-child",
        "nested_blocks.json",
        "notion_block_children",
        index=3,
    )
    capture("page/page-root/metadata", "page.json", "notion_page_metadata", index=4)

    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW + timedelta(seconds=1)))
    evidence.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=authority.source_instance_id,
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
        policy_version=1,
    )
    service = NotionPageIngestionService(
        acquisition=state,
        objects=objects,
        evidence=evidence,
        projection=NotionDocumentProjectionService(
            evidence,
            ObjectRegistry(
                connection_factory,
                evidence,
                clock=FrozenClock(NOW + timedelta(seconds=1)),
            ),
        ),
    )
    entitlement = DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        allowed_principal_ids=("notion-reader",),
        source_acl_version="notion-page-root-acl-v1",
        observed_at=NOW + timedelta(seconds=1),
    )

    first = service.project_latest(
        installation=installation,
        authority=authority,
        page_id="page-root",
        entitlement=entitlement,
        principal=principal,
    )
    replay = service.project_latest(
        installation=installation,
        authority=authority,
        page_id="page-root",
        entitlement=entitlement,
        principal=principal,
    )

    assert replay == first
    assert first.capture_inventory_digest
    assert first.document.section_count >= 1
    manifest = evidence.document_manifest(
        tenant, authority.source_instance_id, "notion:page:page-root", principal
    )
    assert manifest is not None
    assert manifest.revision_key == "2026-09-01T00:00:00.000000+00:00"
    first_lineage = evidence.current_document_lineage(
        tenant, authority.source_instance_id, "notion:page:page-root"
    )
    assert first_lineage is not None
    assert first_lineage.current_revision_key == "2026-09-01T00:00:00.000000+00:00"
    assert first_lineage.predecessor_revision_key is None
    assert (
        evidence.current_document_lineage(
            TenantId("tenant-other"),
            authority.source_instance_id,
            "notion:page:page-root",
        )
        is None
    )

    changed_metadata = json.loads((FIXTURES / "page.json").read_bytes())
    changed_metadata["last_edited_time"] = "2026-11-04T00:00:00.000Z"
    changed_raw = json.dumps(changed_metadata, sort_keys=True, separators=(",", ":")).encode()
    capture(
        "page/page-root/metadata",
        None,
        "notion_page_metadata",
        index=5,
        raw_override=changed_raw,
    )
    capture(
        "page/page-root/depth/1/block/page-root",
        "blocks_page_1.json",
        "notion_block_children",
        index=6,
        cursor_after="blocks-next",
        complete=False,
    )
    capture(
        "page/page-root/depth/1/block/page-root",
        "blocks_page_2.json",
        "notion_block_children",
        index=7,
    )
    capture(
        "page/page-root/depth/2/block/block-child",
        "nested_blocks.json",
        "notion_block_children",
        index=8,
    )
    capture(
        "page/page-root/metadata",
        None,
        "notion_page_metadata",
        index=9,
        raw_override=changed_raw,
    )
    changed_entitlement = entitlement.model_copy(
        update={
            "source_acl_version": "notion-page-root-acl-v2",
            "observed_at": datetime(2026, 11, 5, tzinfo=UTC),
        }
    )

    updated = service.project_latest(
        installation=installation,
        authority=authority,
        page_id="page-root",
        entitlement=changed_entitlement,
        principal=principal,
    )
    updated_replay = service.project_latest(
        installation=installation,
        authority=authority,
        page_id="page-root",
        entitlement=changed_entitlement,
        principal=principal,
    )

    assert updated_replay == updated
    updated_manifest = evidence.document_manifest(
        tenant, authority.source_instance_id, "notion:page:page-root", principal
    )
    assert updated_manifest is not None
    assert updated_manifest.revision_key == "2026-11-04T00:00:00.000000+00:00"
    updated_lineage = evidence.current_document_lineage(
        tenant, authority.source_instance_id, "notion:page:page-root"
    )
    assert updated_lineage is not None
    assert updated_lineage.current_revision_key == "2026-11-04T00:00:00.000000+00:00"
    assert updated_lineage.predecessor_revision_key == "2026-09-01T00:00:00.000000+00:00"
