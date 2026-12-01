from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime

from psycopg import Connection

from fyralis.app.notion_documents import NotionDocumentProjectionService
from fyralis.connectors import (
    NotionDocumentAdaptationV1,
    adapt_notion_document_capture_v1,
    normalize_notion_document_v1,
)
from fyralis.connectors.notion import (
    NotionInstallationAuthorityV1,
    NotionResourcePageV1,
    NotionTrustedPageV1,
    bind_notion_resource_delivery_v1,
    build_notion_document_capture_inventory_v1,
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

BLOCK_COUNT = 5_000
BLOCKS_PER_PAGE = 100
PAGE_ID = "large-page"
AUTHORITY = NotionInstallationAuthorityV1(
    enabled=True,
    tenant_id="tenant-a",
    source_instance_id="notion:large",
    connector_installation_id="notion-installation-large",
    installation_generation=7,
    workspace_id="notion-workspace-large",
    selected_pages=(
        NotionTrustedPageV1(
            page_id=PAGE_ID,
            display_name="Large operations handbook",
            access=AccessLabel(
                tenant_id="tenant-a",
                required_compartments=frozenset({"notion-large"}),
            ),
        ),
    ),
)


def _bound_page(
    resource_id: str,
    payload: dict[str, object],
    *,
    order: int,
    request_cursor: str | None = None,
    next_cursor: str | None = None,
) -> NotionResourcePageV1:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    kind = "notion_page_metadata" if resource_id.endswith("/metadata") else "notion_block_children"
    page = NotionResourcePageV1(
        installation_generation=7,
        resource_kind=kind,
        resource_id=resource_id,
        request_cursor=request_cursor,
        next_cursor=next_cursor,
        complete=next_cursor is None,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    message = RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id=AUTHORITY.tenant_id,
        source_instance_id=AUTHORITY.source_instance_id,
        connector_installation_id=AUTHORITY.connector_installation_id,
        installation_generation=7,
        capture_id=hashlib.sha256(f"{resource_id}:{order}".encode()).hexdigest()[:32],
        ingress_kind="notion_poll",
        resource_kind=kind,
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.notion",
        object_key=f"raw/v2/{page.raw_digest}",
        object_content_digest=page.raw_digest,
        object_content_length=len(raw),
    )
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.notion",
        partition=4,
        offset=order,
        message=json.dumps(
            message.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode(),
    )
    return bind_notion_resource_delivery_v1(page, delivery, authority=AUTHORITY)


def _large_capture(
    *,
    revision_time: str = "2026-09-10T00:00:00.000Z",
    changed_ordinal: int | None = None,
) -> tuple[
    NotionResourcePageV1,
    tuple[NotionResourcePageV1, ...],
    NotionResourcePageV1,
]:
    metadata: dict[str, object] = {
        "object": "page",
        "id": PAGE_ID,
        "created_time": "2024-01-01T00:00:00.000Z",
        "last_edited_time": revision_time,
        "archived": False,
        "in_trash": False,
        "url": "https://notion.invalid/large-page",
        "properties": {},
    }
    resource = f"page/{PAGE_ID}/depth/1/block/{PAGE_ID}"
    pages: list[NotionResourcePageV1] = []
    page_count = BLOCK_COUNT // BLOCKS_PER_PAGE
    for page_index in range(page_count):
        start = page_index * BLOCKS_PER_PAGE
        results = [
            {
                "object": "block",
                "id": f"block-{ordinal:05d}",
                "type": "paragraph",
                "has_children": False,
                "paragraph": {
                    "rich_text": [
                        {
                            "type": "text",
                            "plain_text": (
                                f"Checkpoint {ordinal:05d}: café reliability owner confirms "
                                "the bounded synthetic validation record."
                                + (
                                    " Corrected owner is platform."
                                    if ordinal == changed_ordinal
                                    else ""
                                )
                            ),
                        }
                    ]
                },
            }
            for ordinal in range(start, start + BLOCKS_PER_PAGE)
        ]
        next_cursor = None if page_index == page_count - 1 else f"cursor-{page_index + 1:03d}"
        request_cursor = None if page_index == 0 else f"cursor-{page_index:03d}"
        pages.append(
            _bound_page(
                resource,
                {
                    "object": "list",
                    "results": results,
                    "has_more": next_cursor is not None,
                    "next_cursor": next_cursor,
                },
                order=page_index + 1,
                request_cursor=request_cursor,
                next_cursor=next_cursor,
            )
        )
    opening = _bound_page(f"page/{PAGE_ID}/metadata", metadata, order=0)
    closing = _bound_page(f"page/{PAGE_ID}/metadata", metadata, order=page_count + 1)
    return opening, tuple(pages), closing


def _adapted(
    *,
    revision_time: str = "2026-09-10T00:00:00.000Z",
    changed_ordinal: int | None = None,
    predecessor_revision_key: str | None = None,
) -> NotionDocumentAdaptationV1:
    opening, pages, closing = _large_capture(
        revision_time=revision_time,
        changed_ordinal=changed_ordinal,
    )
    inventory = build_notion_document_capture_inventory_v1(
        opening,
        pages,
        closing,
        installation_generation=7,
        page_id=PAGE_ID,
    )
    entitlement = DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        allowed_principal_ids=("notion-reader",),
        source_acl_version="large-acl-v1",
        observed_at=datetime.fromisoformat(revision_time.replace("Z", "+00:00")),
    )
    return adapt_notion_document_capture_v1(
        inventory,
        opening,
        tuple(reversed(pages)),
        closing,
        authority=AUTHORITY,
        entitlement=entitlement.model_copy(
            update={"observed_at": entitlement.observed_at.replace(microsecond=1)}
        ),
        predecessor_revision_key=predecessor_revision_key,
    )


def test_large_notion_capture_is_complete_deterministic_and_lossless() -> None:
    adapted = _adapted()
    normalized = normalize_notion_document_v1(adapted.occurrence)

    native_ids = tuple(
        block_id for section in normalized.sections for block_id in section.native_block_ids
    )
    assert len(adapted.occurrence.blocks) == BLOCK_COUNT + 1
    assert len(native_ids) == BLOCK_COUNT
    assert len(set(native_ids)) == BLOCK_COUNT
    assert native_ids[0] == "block-00000"
    assert native_ids[-1] == "block-04999"
    assert all(len(section.content) <= 8_000 for section in normalized.sections)
    assert normalized == normalize_notion_document_v1(adapted.occurrence)


def test_large_notion_capture_projects_all_sections_and_replays(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    adapted = _adapted()
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id=AUTHORITY.tenant_id,
            source_instance_id=AUTHORITY.source_instance_id,
            descriptor_version=1,
            source_type="notion",
            semantic_role="company knowledge document",
            authority_notes="provider-free governed Notion scale capture",
            freshness_notes="one complete synthetic inventory",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    principal = PrincipalContext(
        tenant_id=AUTHORITY.tenant_id,
        principal_id=PrincipalId("notion-reader"),
        compartments=frozenset({"notion-large"}),
        policy_version=1,
    )
    service = NotionDocumentProjectionService(evidence, objects)

    first = service.project(adapted, principal=principal, command_id="large-notion-r1")
    replay = service.project(adapted, principal=principal, command_id="large-notion-r1")

    assert replay == first
    assert first.document.section_count > 50
    assert len(first.document.inserted_evidence) == first.document.section_count
    assert len(first.binding_ids) == first.document.section_count
    assert (
        evidence.document_manifest(
            AUTHORITY.tenant_id,
            AUTHORITY.source_instance_id,
            adapted.occurrence.document_key,
            principal,
        )
        is not None
    )

    second_adapted = _adapted(
        revision_time="2026-09-11T00:00:00.000Z",
        changed_ordinal=2_500,
        predecessor_revision_key=adapted.occurrence.revision_key,
    )
    second = service.project(
        second_adapted,
        principal=principal,
        command_id="large-notion-r2",
    )

    assert second.document.changed_sections == 1
    assert second.document.added_sections == 0
    assert second.document.removed_sections == 0
    assert second.document.unchanged_sections == first.document.section_count - 1
    assert len(second.document.inserted_evidence) == 1
