from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from fyralis.app.notion_documents import NotionDocumentProjectionService
from fyralis.app.notion_ingestion import NotionDataSourceIngestionService
from fyralis.connectors.notion import (
    NotionDataSourceAuthorityV1,
    NotionTrustedDataSourceV1,
    notion_data_source_acquisition_installation_v1,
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
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectRegistry

NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


def _row(*, edited_at: str, title: str) -> dict[str, object]:
    return {
        "object": "page",
        "id": "row-one",
        "parent": {"type": "data_source_id", "data_source_id": "data-source-atlas"},
        "created_time": "2026-09-01T00:00:00.000Z",
        "last_edited_time": edited_at,
        "archived": False,
        "in_trash": False,
        "url": "https://notion.invalid/row-one",
        "properties": {
            "Name": {
                "id": "title",
                "type": "title",
                "title": [{"plain_text": title, "type": "text", "text": {"content": title}}],
            }
        },
    }


def _list(results: list[dict[str, object]]) -> bytes:
    return json.dumps(
        {"object": "list", "has_more": False, "next_cursor": None, "results": results},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _property_list(title: str) -> bytes:
    return json.dumps(
        {
            "object": "list",
            "has_more": False,
            "next_cursor": None,
            "results": [
                {
                    "object": "property_item",
                    "id": "title",
                    "type": "title",
                    "title": {"plain_text": title},
                }
            ],
            "property_item": {
                "id": "title",
                "type": "title",
                "title": {},
                "next_url": None,
            },
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def test_latest_closed_v3_data_source_cycle_projects_and_replays_rows(
    connection_factory,
    tenant,
) -> None:
    authority = NotionDataSourceAuthorityV1(
        enabled=True,
        tenant_id=tenant,
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-data-source-synthetic",
        installation_generation=3,
        workspace_id="notion-workspace-synthetic",
        selected_data_sources=(
            NotionTrustedDataSourceV1(
                data_source_id="data-source-atlas",
                display_name="Atlas tracker",
                access=AccessLabel(tenant_id=tenant),
            ),
        ),
    )
    installation = notion_data_source_acquisition_installation_v1(
        authority,
        authority_digest="b" * 64,
        credential_reference="secret://synthetic/notion/token",
    )
    state = PostgresAcquisitionState(connection_factory)
    state.register_installation(installation, now=NOW)
    resource_ids = (
        "data_source/data-source-atlas/query",
        "data_source/data-source-atlas/page/row-one/depth/1/block/row-one",
        "data_source/data-source-atlas/page/row-one/item/title/title",
        "data_source/data-source-atlas/page/row-one/metadata",
    )
    for resource_id in resource_ids:
        state.register_resource(
            AcquisitionResourceV1(
                tenant_id=tenant,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                resource_id=resource_id,
                lane=AcquisitionLaneV1.LIVE,
            ),
            now=NOW,
        )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    def capture(resource_id: str, resource_kind: str, raw: bytes, *, index: int) -> None:
        observed_at = NOW + timedelta(microseconds=index)
        lease = state.acquire_next_lease(
            installation,
            owner_id=f"notion-data-source-{index}",
            now=observed_at,
            ttl=timedelta(minutes=1),
            resource_id=resource_id,
        )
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
            cursor_after=None,
            cycle_complete=True,
            next_eligible_at=observed_at + timedelta(microseconds=1),
            objects=objects,
            broker=broker,
            now=observed_at,
        )
        state.release_lease(installation, lease, now=observed_at)

    query_resource = "data_source/data-source-atlas/query"
    block_resource = "data_source/data-source-atlas/page/row-one/depth/1/block/row-one"
    property_resource = "data_source/data-source-atlas/page/row-one/item/title/title"
    metadata_resource = "data_source/data-source-atlas/page/row-one/metadata"
    first_row = _row(edited_at="2026-09-02T00:00:00.000Z", title="Ship Atlas")
    capture(query_resource, "notion_data_source_query", _list([first_row]), index=0)
    capture(
        block_resource,
        "notion_data_source_block_children",
        _list(
            [
                {
                    "object": "block",
                    "id": "block-one",
                    "type": "paragraph",
                    "has_children": False,
                    "paragraph": {
                        "rich_text": [{"plain_text": "Initial work is ready.", "type": "text"}]
                    },
                }
            ]
        ),
        index=1,
    )
    capture(
        property_resource,
        "notion_data_source_property_items",
        _property_list("Ship Atlas"),
        index=2,
    )
    capture(
        metadata_resource,
        "notion_data_source_page_metadata",
        json.dumps(first_row, sort_keys=True, separators=(",", ":")).encode(),
        index=3,
    )
    second_row = _row(edited_at="2026-11-04T00:00:00.000Z", title="Ship Atlas safely")
    capture(query_resource, "notion_data_source_query", _list([second_row]), index=4)

    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW + timedelta(seconds=1)))
    evidence.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=authority.source_instance_id,
            descriptor_version=1,
            source_type="notion",
            semantic_role="company knowledge database row",
            authority_notes="provider-free governed Notion data-source capture",
            freshness_notes="complete revision-consistent query and row inventory",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("notion-reader"),
        policy_version=1,
    )
    service = NotionDataSourceIngestionService(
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
    first_entitlement = DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        allowed_principal_ids=("notion-reader",),
        source_acl_version="notion-row-one-acl-v1",
        observed_at=NOW + timedelta(seconds=1),
    )

    with pytest.raises(ValueError, match="current enabled authority"):
        service.project_latest(
            installation=installation,
            authority=authority.model_copy(update={"enabled": False}),
            data_source_id="data-source-atlas",
            entitlements={"row-one": first_entitlement},
            principal=principal,
        )
    with pytest.raises(ValueError, match="exactly every returned row"):
        service.project_latest(
            installation=installation,
            authority=authority,
            data_source_id="data-source-atlas",
            entitlements={},
            principal=principal,
        )
    first = service.project_latest(
        installation=installation,
        authority=authority,
        data_source_id="data-source-atlas",
        entitlements={"row-one": first_entitlement},
        principal=principal,
    )
    replay = service.project_latest(
        installation=installation,
        authority=authority,
        data_source_id="data-source-atlas",
        entitlements={"row-one": first_entitlement},
        principal=principal,
    )
    assert replay == first
    assert len(first) == 1
    assert first[0].data_source_inventory_digest
    assert first[0].property_inventory_digest

    capture(
        block_resource,
        "notion_data_source_block_children",
        _list(
            [
                {
                    "object": "block",
                    "id": "block-one",
                    "type": "paragraph",
                    "has_children": False,
                    "paragraph": {
                        "rich_text": [
                            {"plain_text": "The safer revision is ready.", "type": "text"}
                        ]
                    },
                }
            ]
        ),
        index=5,
    )
    capture(
        property_resource,
        "notion_data_source_property_items",
        _property_list("Ship Atlas safely"),
        index=6,
    )
    capture(
        metadata_resource,
        "notion_data_source_page_metadata",
        json.dumps(second_row, sort_keys=True, separators=(",", ":")).encode(),
        index=7,
    )
    capture(query_resource, "notion_data_source_query", _list([second_row]), index=8)
    second_entitlement = first_entitlement.model_copy(
        update={
            "source_acl_version": "notion-row-one-acl-v2",
            "observed_at": datetime(2026, 11, 5, tzinfo=UTC),
        }
    )

    updated = service.project_latest(
        installation=installation,
        authority=authority,
        data_source_id="data-source-atlas",
        entitlements={"row-one": second_entitlement},
        principal=principal,
    )
    updated_replay = service.project_latest(
        installation=installation,
        authority=authority,
        data_source_id="data-source-atlas",
        entitlements={"row-one": second_entitlement},
        principal=principal,
    )
    assert updated_replay == updated
    lineage = evidence.current_document_lineage(
        tenant, authority.source_instance_id, "notion:page:row-one"
    )
    assert lineage is not None
    assert lineage.current_revision_key == "2026-11-04T00:00:00.000000+00:00"
    assert lineage.predecessor_revision_key == "2026-09-02T00:00:00.000000+00:00"
