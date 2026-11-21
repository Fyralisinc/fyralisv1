from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

import pytest

from fyralis.connectors.notion import (
    NotionDataSourceAuthorityV1,
    NotionTrustedDataSourceV1,
    prepare_notion_data_source_capture_from_v3,
)
from fyralis.connectors.runtime import RawCaptureMessageV2, RawCaptureMessageV3, RawDeliveryV1
from fyralis.foundation import AccessLabel

AUTHORITY = NotionDataSourceAuthorityV1(
    enabled=True,
    tenant_id="tenant-synthetic",
    source_instance_id="notion:synthetic",
    connector_installation_id="notion-data-source-synthetic",
    installation_generation=4,
    workspace_id="notion-workspace-synthetic",
    selected_data_sources=(
        NotionTrustedDataSourceV1(
            data_source_id="data-source-atlas",
            display_name="Atlas tracker",
            access=AccessLabel(tenant_id="tenant-synthetic"),
        ),
    ),
)


def _row(row_id: str = "row-one", *, title: str = "Ship Atlas") -> dict[str, object]:
    return {
        "object": "page",
        "id": row_id,
        "parent": {"type": "data_source_id", "data_source_id": "data-source-atlas"},
        "created_time": "2026-09-01T00:00:00.000Z",
        "last_edited_time": "2026-09-02T00:00:00.000Z",
        "archived": False,
        "in_trash": False,
        "url": f"https://notion.invalid/{row_id}",
        "properties": {
            "Name": {
                "id": "title",
                "type": "title",
                "title": [{"plain_text": title, "type": "text", "text": {"content": title}}],
            }
        },
    }


def _list(results: list[dict[str, object]], *, next_cursor: str | None = None) -> bytes:
    return json.dumps(
        {
            "object": "list",
            "has_more": next_cursor is not None,
            "next_cursor": next_cursor,
            "results": results,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _property_list(*, text: str) -> bytes:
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
                    "title": {"plain_text": text},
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


def _capture(
    resource_id: str,
    resource_kind: str,
    raw: bytes,
    *,
    offset: int,
    partition: int = 1,
    version: int = 3,
) -> tuple[RawDeliveryV1, bytes]:
    digest = hashlib.sha256(raw).hexdigest()
    common = dict(
        tenant_id=AUTHORITY.tenant_id,
        source_instance_id=AUTHORITY.source_instance_id,
        connector_installation_id=AUTHORITY.connector_installation_id,
        installation_generation=AUTHORITY.installation_generation,
        capture_id=hashlib.sha256(f"{resource_id}:{offset}".encode()).hexdigest()[:32],
        ingress_kind="notion_poll",
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.notion",
        object_content_digest=digest,
        object_content_length=len(raw),
    )
    message = (
        RawCaptureMessageV3(
            schema_version="raw-capture-message-v3",
            captured_at=datetime(2026, 11, 3, 12, 0, tzinfo=UTC),
            object_key=f"raw/v3/{digest}",
            **common,
        )
        if version == 3
        else RawCaptureMessageV2(
            schema_version="raw-capture-message-v2",
            object_key=f"raw/v2/{digest}",
            **common,
        )
    )
    return (
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.notion",
            partition=partition,
            offset=offset,
            message=json.dumps(
                message.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
            ).encode(),
        ),
        raw,
    )


def _complete_capture() -> tuple[tuple[RawDeliveryV1, bytes], ...]:
    query_resource = "data_source/data-source-atlas/query"
    return (
        _capture(
            query_resource,
            "notion_data_source_query",
            _list([_row()], next_cursor="query-next"),
            offset=10,
        ),
        _capture(
            query_resource,
            "notion_data_source_query",
            _list([]),
            offset=11,
        ),
        _capture(
            "data_source/data-source-atlas/page/row-one/depth/1/block/row-one",
            "notion_data_source_block_children",
            _list(
                [
                    {
                        "object": "block",
                        "id": "block-parent",
                        "type": "paragraph",
                        "has_children": True,
                        "paragraph": {"rich_text": []},
                    }
                ]
            ),
            offset=20,
        ),
        _capture(
            "data_source/data-source-atlas/page/row-one/depth/2/block/block-parent",
            "notion_data_source_block_children",
            _list(
                [
                    {
                        "object": "block",
                        "id": "block-child",
                        "type": "paragraph",
                        "has_children": False,
                        "paragraph": {"rich_text": []},
                    }
                ]
            ),
            offset=21,
        ),
        _capture(
            "data_source/data-source-atlas/page/row-one/item/title/title",
            "notion_data_source_property_items",
            _property_list(text="Ship Atlas"),
            offset=25,
        ),
        _capture(
            "data_source/data-source-atlas/page/row-one/metadata",
            "notion_data_source_page_metadata",
            json.dumps(_row(), sort_keys=True, separators=(",", ":")).encode(),
            offset=30,
        ),
    )


def test_v3_replay_prepares_complete_query_and_row_inventories() -> None:
    prepared = prepare_notion_data_source_capture_from_v3(
        _complete_capture(), authority=AUTHORITY, data_source_id="data-source-atlas"
    )

    assert prepared.inventory.row_page_ids == ("row-one",)
    assert prepared.inventory.delivery_partition == 1
    row = prepared.row_capture("row-one")
    assert row.inventory.revision_key == "2026-09-02T00:00:00.000000+00:00"
    assert row.inventory.block_topology == (
        ("block-child", "block-parent", 2),
        ("block-parent", "", 1),
    )
    assert row.property_inventory is not None
    assert row.property_inventory.property_declarations == (("title", "title"),)
    assert row.property_capture is not None
    assert row.property_capture.property_value("title", "title") == ({"plain_text": "Ship Atlas"},)
    assert (
        prepare_notion_data_source_capture_from_v3(
            _complete_capture(), authority=AUTHORITY, data_source_id="data-source-atlas"
        ).inventory
        == prepared.inventory
    )


def test_v3_data_source_replay_rejects_partial_rows_and_v2() -> None:
    captures = _complete_capture()
    with pytest.raises(ValueError, match="terminal page chain"):
        prepare_notion_data_source_capture_from_v3(
            (captures[0], *captures[2:]),
            authority=AUTHORITY,
            data_source_id="data-source-atlas",
        )
    with pytest.raises(ValueError, match="V3"):
        prepare_notion_data_source_capture_from_v3(
            (
                _capture(
                    "data_source/data-source-atlas/query",
                    "notion_data_source_query",
                    _list([_row()], next_cursor="query-next"),
                    offset=10,
                    version=2,
                ),
                *captures[1:],
            ),
            authority=AUTHORITY,
            data_source_id="data-source-atlas",
        )
    with pytest.raises(ValueError, match="terminal page chain"):
        prepare_notion_data_source_capture_from_v3(
            (*captures[:3], *captures[4:]),
            authority=AUTHORITY,
            data_source_id="data-source-atlas",
        )


def test_v3_data_source_replay_rejects_omitted_or_unrelated_returned_row() -> None:
    captures = _complete_capture()
    with pytest.raises(ValueError, match="closing metadata"):
        prepare_notion_data_source_capture_from_v3(
            captures[:-1], authority=AUTHORITY, data_source_id="data-source-atlas"
        )
    with pytest.raises(ValueError, match="outside the complete data-source inventory"):
        prepare_notion_data_source_capture_from_v3(
            (
                *captures,
                _capture(
                    "data_source/data-source-atlas/page/row-other/metadata",
                    "notion_data_source_page_metadata",
                    json.dumps(_row("row-other"), sort_keys=True, separators=(",", ":")).encode(),
                    offset=31,
                ),
            ),
            authority=AUTHORITY,
            data_source_id="data-source-atlas",
        )


def test_v3_replay_validates_custodied_schema_without_rendering_it_as_a_row() -> None:
    schema = {"object": "data_source", "id": "data-source-atlas", "properties": {}}
    capture = _capture(
        "data_source/data-source-atlas/schema",
        "notion_data_source_schema",
        json.dumps(schema).encode(),
        offset=12,
    )
    original = _complete_capture()
    prepared = prepare_notion_data_source_capture_from_v3(
        (*original[:2], capture, *original[2:]),
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )
    assert prepared.inventory.row_page_ids == ("row-one",)
    for changes in ({"id": "foreign"}, {"object": "page"}, {"properties": []}):
        malformed = _capture(
            "data_source/data-source-atlas/schema",
            "notion_data_source_schema",
            json.dumps(dict(schema, **changes)).encode(),
            offset=12,
        )
        with pytest.raises(ValueError, match="schema does not match"):
            prepare_notion_data_source_capture_from_v3(
                (*original[:2], malformed, *original[2:]),
                authority=AUTHORITY,
                data_source_id="data-source-atlas",
            )
    unknown = _capture(
        "data_source/data-source-atlas/schema",
        "unknown_schema_kind",
        json.dumps(schema).encode(),
        offset=12,
    )
    with pytest.raises(ValueError, match="unsupported resource"):
        prepare_notion_data_source_capture_from_v3(
            (*original[:2], unknown, *original[2:]),
            authority=AUTHORITY,
            data_source_id="data-source-atlas",
        )
