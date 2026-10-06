from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from time import monotonic

import pytest

from fyralis.connectors import adapt_notion_data_source_row_capture_v1
from fyralis.connectors.notion import (
    NotionDataSourceCaptureInventoryV1,
    NotionPreparedDataSourceCaptureV1,
    build_notion_data_source_property_capture_inventory_v1,
    build_notion_data_source_row_capture_inventory_v1,
    prepare_notion_data_source_capture_v1,
    prepare_notion_data_source_property_capture_v1,
)
from fyralis.evidence import DocumentEntitlement, EntitlementCapability
from tests.connectors.test_notion_data_source_inventory import AUTHORITY, _bound, _list

ROW_COUNT = 1_000
ROWS_PER_QUERY_PAGE = 100


def _row(ordinal: int) -> dict[str, object]:
    row_id = f"row-{ordinal:05d}"
    return {
        "object": "page",
        "id": row_id,
        "parent": {
            "type": "data_source_id",
            "data_source_id": "data-source-atlas",
        },
        "created_time": "2026-09-01T00:00:00.000Z",
        "last_edited_time": "2026-09-02T00:00:00.000Z",
        "archived": False,
        "in_trash": False,
        "url": f"https://notion.invalid/{row_id}",
        "properties": {
            "Name": {
                "id": "title",
                "type": "title",
                "title": [
                    {
                        "plain_text": f"Synthetic row {ordinal:05d}",
                        "type": "text",
                        "text": {"content": f"Synthetic row {ordinal:05d}"},
                    }
                ],
            }
        },
    }


def _property_page(row: dict[str, object], *, order: int):
    row_id = str(row["id"])
    raw = row["properties"]
    assert isinstance(raw, dict)
    title = raw["Name"]
    assert isinstance(title, dict)
    values = title["title"]
    assert isinstance(values, list)
    payload = {
        "object": "list",
        "has_more": False,
        "next_cursor": None,
        "results": [
            {
                "object": "property_item",
                "id": "title",
                "type": "title",
                "title": value,
            }
            for value in values
        ],
        "property_item": {
            "id": "title",
            "type": "title",
            "title": {},
            "next_url": None,
        },
    }
    return _bound(
        f"data_source/data-source-atlas/page/{row_id}/item/title/title",
        "notion_data_source_property_items",
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(),
        order=order,
    )


def _representative_capture(row_count: int = ROW_COUNT):
    rows = tuple(_row(ordinal) for ordinal in range(row_count))
    query_pages = []
    for page_index, start in enumerate(range(0, row_count, ROWS_PER_QUERY_PAGE)):
        next_cursor = (
            None if start + ROWS_PER_QUERY_PAGE >= row_count else f"query-{page_index + 1:03d}"
        )
        request_cursor = None if page_index == 0 else f"query-{page_index:03d}"
        query_pages.append(
            _bound(
                "data_source/data-source-atlas/query",
                "notion_data_source_query",
                _list(list(rows[start : start + ROWS_PER_QUERY_PAGE]), next_cursor=next_cursor),
                order=page_index + 1,
                request_cursor=request_cursor,
                next_cursor=next_cursor,
            )
        )
    terminal_query_order = len(query_pages)
    row_custody = []
    for ordinal, row in enumerate(rows):
        row_id = str(row["id"])
        block_order = terminal_query_order + (ordinal * 3) + 1
        block = _bound(
            f"data_source/data-source-atlas/page/{row_id}/depth/1/block/{row_id}",
            "notion_data_source_block_children",
            _list([]),
            order=block_order,
        )
        closing = _bound(
            f"data_source/data-source-atlas/page/{row_id}/metadata",
            "notion_data_source_page_metadata",
            json.dumps(row, sort_keys=True, separators=(",", ":")).encode(),
            order=block_order + 2,
        )
        row_custody.append(
            (row_id, (block,), (_property_page(row, order=block_order + 1),), closing)
        )
    return tuple(query_pages), tuple(row_custody)


def test_prepared_query_custody_scales_across_one_thousand_rows() -> None:
    query_pages, row_custody = _representative_capture()

    prepared = prepare_notion_data_source_capture_v1(
        query_pages,
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )
    first = tuple(
        build_notion_data_source_row_capture_inventory_v1(
            prepared.inventory,
            prepared,
            block_pages,
            closing,
            authority=AUTHORITY,
            row_page_id=row_id,
        )
        for row_id, block_pages, _property_pages, closing in row_custody
    )
    replay = tuple(
        build_notion_data_source_row_capture_inventory_v1(
            prepared.inventory,
            prepared,
            block_pages,
            closing,
            authority=AUTHORITY,
            row_page_id=row_id,
        )
        for row_id, block_pages, _property_pages, closing in reversed(row_custody)
    )

    assert len(first) == ROW_COUNT
    assert tuple(item.row_page_id for item in first) == prepared.inventory.row_page_ids
    assert {item.inventory_digest for item in replay} == {item.inventory_digest for item in first}
    assert all(
        item.data_source_inventory_digest == prepared.inventory.inventory_digest for item in first
    )

    entitlement = DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        allowed_principal_ids=("notion-reader",),
        source_acl_version="representative-scale-acl-v1",
        observed_at=datetime(2026, 9, 2, 0, 0, 1, tzinfo=UTC),
    )
    adaptations = tuple(
        adapt_notion_data_source_row_capture_v1(
            inventory,
            prepared.inventory,
            prepared,
            block_pages,
            closing,
            authority=AUTHORITY,
            entitlement=entitlement,
            property_capture=prepare_notion_data_source_property_capture_v1(
                build_notion_data_source_property_capture_inventory_v1(
                    prepared.inventory,
                    prepared,
                    property_pages,
                    closing,
                    authority=AUTHORITY,
                    row_page_id=row_id,
                ),
                prepared.inventory,
                prepared,
                property_pages,
                closing,
                authority=AUTHORITY,
            ),
        )
        for inventory, (row_id, block_pages, property_pages, closing) in zip(
            first, row_custody, strict=True
        )
    )
    assert len(adaptations) == ROW_COUNT
    assert adaptations[0].occurrence.document_key == "notion:page:row-00000"
    assert adaptations[-1].occurrence.document_key == "notion:page:row-00999"
    assert len({item.occurrence.raw_content_digest for item in adaptations}) == ROW_COUNT


@pytest.mark.skipif(
    os.environ.get("FYRALIS_NOTION_DATABASE_LOAD") != "1",
    reason="set FYRALIS_NOTION_DATABASE_LOAD=1 for the representative Notion database load gate",
)
def test_representative_11301_rows_stream_within_local_resource_ceiling() -> None:
    import resource

    row_count = 11_301
    query_pages, row_custody = _representative_capture(row_count)
    entitlement = DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        allowed_principal_ids=("notion-reader",),
        source_acl_version="representative-load-acl-v1",
        observed_at=datetime(2026, 9, 2, 0, 0, 1, tzinfo=UTC),
    )
    started = monotonic()
    prepared = prepare_notion_data_source_capture_v1(
        query_pages,
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )
    digest = hashlib.sha256()
    for row_id, block_pages, property_pages, closing in row_custody:
        inventory = build_notion_data_source_row_capture_inventory_v1(
            prepared.inventory,
            prepared,
            block_pages,
            closing,
            authority=AUTHORITY,
            row_page_id=row_id,
        )
        adapted = adapt_notion_data_source_row_capture_v1(
            inventory,
            prepared.inventory,
            prepared,
            block_pages,
            closing,
            authority=AUTHORITY,
            entitlement=entitlement,
            property_capture=prepare_notion_data_source_property_capture_v1(
                build_notion_data_source_property_capture_inventory_v1(
                    prepared.inventory,
                    prepared,
                    property_pages,
                    closing,
                    authority=AUTHORITY,
                    row_page_id=row_id,
                ),
                prepared.inventory,
                prepared,
                property_pages,
                closing,
                authority=AUTHORITY,
            ),
        )
        digest.update(adapted.occurrence.raw_content_digest.encode())
    elapsed = monotonic() - started
    peak_mib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

    assert len(prepared.inventory.row_page_ids) == row_count
    assert digest.hexdigest() == "9aafd18af9bdf7b8b31ca51d993044ff22b3eaa4495a662041acaa45ac21219d"
    assert elapsed < 120
    assert peak_mib < 768


def test_prepared_query_custody_cannot_be_forged_or_reused_under_changed_authority() -> None:
    query_pages, row_custody = _representative_capture()
    prepared = prepare_notion_data_source_capture_v1(
        query_pages,
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )
    assert "Synthetic row" not in repr(prepared)

    with pytest.raises(TypeError, match="must be created by its verifier"):
        NotionPreparedDataSourceCaptureV1(prepared.inventory, {}, _token=object())

    copied_inventory = NotionDataSourceCaptureInventoryV1.model_validate(
        prepared.inventory.model_dump(mode="python"), strict=True
    )
    row_id, block_pages, _property_pages, closing = row_custody[0]
    with pytest.raises(ValueError, match="requires its exact verified inventory"):
        build_notion_data_source_row_capture_inventory_v1(
            copied_inventory,
            prepared,
            block_pages,
            closing,
            authority=AUTHORITY,
            row_page_id=row_id,
        )

    changed_authority = AUTHORITY.model_copy(
        update={
            "selected_data_sources": (
                AUTHORITY.selected_data_sources[0].model_copy(
                    update={"display_name": "Changed trusted selection"}
                ),
            )
        }
    )
    with pytest.raises(ValueError, match="does not match supplied query custody"):
        build_notion_data_source_row_capture_inventory_v1(
            prepared.inventory,
            prepared,
            block_pages,
            closing,
            authority=changed_authority,
            row_page_id=row_id,
        )
