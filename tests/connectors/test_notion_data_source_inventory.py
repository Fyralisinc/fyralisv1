from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

import pytest

from fyralis.connectors.notion import (
    NotionDataSourceAuthorityV1,
    NotionDataSourcePropertyCaptureInventoryV1,
    NotionPreparedDataSourcePropertyCaptureV1,
    NotionResourcePageV1,
    NotionTrustedDataSourceV1,
    bind_notion_data_source_resource_delivery_v1,
    build_notion_data_source_capture_inventory_v1,
    build_notion_data_source_property_capture_inventory_v1,
    build_notion_data_source_row_capture_inventory_v1,
    prepare_notion_data_source_property_capture_v1,
)
from fyralis.connectors.notion.inventory import NotionCaptureWindowChanged
from fyralis.connectors.runtime import RawCaptureMessageV2, RawCaptureMessageV3, RawDeliveryV1
from fyralis.foundation import AccessLabel

AUTHORITY = NotionDataSourceAuthorityV1(
    enabled=True,
    tenant_id="tenant-synthetic",
    source_instance_id="notion:synthetic",
    connector_installation_id="notion-installation-synthetic",
    installation_generation=4,
    workspace_id="notion-workspace-synthetic",
    selected_data_sources=(
        NotionTrustedDataSourceV1(
            data_source_id="data-source-atlas",
            display_name="Atlas tracker",
            access=AccessLabel(
                tenant_id="tenant-synthetic",
                required_compartments=frozenset({"notion-atlas"}),
            ),
        ),
    ),
)


def _row(*, title: str = "Ship Atlas") -> dict[str, object]:
    return {
        "object": "page",
        "id": "row-one",
        "parent": {
            "type": "data_source_id",
            "data_source_id": "data-source-atlas",
        },
        "created_time": "2026-09-01T00:00:00.000Z",
        "last_edited_time": "2026-09-02T00:00:00.000Z",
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


def _property_list(*, text: str, next_cursor: str | None = None) -> bytes:
    return json.dumps(
        {
            "object": "list",
            "has_more": next_cursor is not None,
            "next_cursor": next_cursor,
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
                "next_url": (
                    "https://untrusted-next-url.invalid/page" if next_cursor is not None else None
                ),
            },
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _bound(
    resource_id: str,
    resource_kind: str,
    raw: bytes,
    *,
    order: int,
    request_cursor: str | None = None,
    next_cursor: str | None = None,
    current_capture: bool = False,
) -> NotionResourcePageV1:
    page = NotionResourcePageV1(
        installation_generation=4,
        resource_kind=resource_kind,
        resource_id=resource_id,
        request_cursor=request_cursor,
        next_cursor=next_cursor,
        complete=next_cursor is None,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    common = dict(
        tenant_id=AUTHORITY.tenant_id,
        source_instance_id=AUTHORITY.source_instance_id,
        connector_installation_id=AUTHORITY.connector_installation_id,
        installation_generation=AUTHORITY.installation_generation,
        capture_id=hashlib.sha256(f"{resource_id}:{order}".encode()).hexdigest()[:32],
        ingress_kind="notion_poll",
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.notion",
        object_content_digest=page.raw_digest,
        object_content_length=len(raw),
    )
    message = (
        RawCaptureMessageV3(
            schema_version="raw-capture-message-v3",
            captured_at=datetime(2026, 10, 1, 16, 0, tzinfo=UTC),
            object_key=f"raw/v3/{page.raw_digest}",
            **common,
        )
        if current_capture
        else RawCaptureMessageV2(
            schema_version="raw-capture-message-v2",
            object_key=f"raw/v2/{page.raw_digest}",
            **common,
        )
    )
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.notion",
        partition=0,
        offset=order,
        message=json.dumps(
            message.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode(),
    )
    return bind_notion_data_source_resource_delivery_v1(page, delivery, authority=AUTHORITY)


def test_data_source_delivery_binding_accepts_current_v3_and_historical_v2() -> None:
    raw = _list([_row()])
    historical = _bound(
        "data_source/data-source-atlas/query",
        "notion_data_source_query",
        raw,
        order=1,
    )
    current = _bound(
        "data_source/data-source-atlas/query",
        "notion_data_source_query",
        raw,
        order=2,
        current_capture=True,
    )

    assert historical.delivery_order == 1
    assert current.delivery_order == 2
    assert historical.raw_digest == current.raw_digest


def _capture() -> tuple[
    tuple[NotionResourcePageV1, ...],
    tuple[NotionResourcePageV1, ...],
    NotionResourcePageV1,
]:
    query = (
        _bound(
            "data_source/data-source-atlas/query",
            "notion_data_source_query",
            _list([_row()], next_cursor="query-next"),
            order=1,
            next_cursor="query-next",
        ),
        _bound(
            "data_source/data-source-atlas/query",
            "notion_data_source_query",
            _list([]),
            order=2,
            request_cursor="query-next",
        ),
    )
    blocks = (
        _bound(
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
            order=3,
        ),
        _bound(
            "data_source/data-source-atlas/page/row-one/depth/2/block/block-parent",
            "notion_data_source_block_children",
            _list(
                [
                    {
                        "object": "block",
                        "id": "block-child",
                        "type": "paragraph",
                        "has_children": False,
                        "paragraph": {
                            "rich_text": [
                                {
                                    "plain_text": "Dependency approved.",
                                    "type": "text",
                                    "text": {"content": "Dependency approved."},
                                }
                            ]
                        },
                    }
                ]
            ),
            order=4,
        ),
    )
    closing = _bound(
        "data_source/data-source-atlas/page/row-one/metadata",
        "notion_data_source_page_metadata",
        json.dumps(_row(), sort_keys=True, separators=(",", ":")).encode(),
        order=5,
    )
    return query, blocks, closing


def test_complete_data_source_and_row_inventories_are_deterministic() -> None:
    query_pages, block_pages, closing = _capture()

    data_source = build_notion_data_source_capture_inventory_v1(
        query_pages,
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )
    row = build_notion_data_source_row_capture_inventory_v1(
        data_source,
        query_pages,
        tuple(reversed(block_pages)),
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )

    assert data_source.row_page_ids == ("row-one",)
    assert data_source.query_page_digests == (
        ("", 1, query_pages[0].raw_digest),
        ("query-next", 2, query_pages[1].raw_digest),
    )
    assert row.revision_key == "2026-09-02T00:00:00.000000+00:00"
    assert row.block_topology == (
        ("block-child", "block-parent", 2),
        ("block-parent", "", 1),
    )
    assert row == build_notion_data_source_row_capture_inventory_v1(
        data_source,
        query_pages,
        block_pages,
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )


def test_data_source_inventory_rejects_partial_query_and_row_revision_conflicts() -> None:
    query_pages, block_pages, closing = _capture()
    with pytest.raises(ValueError, match="terminal page chain"):
        build_notion_data_source_capture_inventory_v1(
            query_pages[:1],
            authority=AUTHORITY,
            data_source_id="data-source-atlas",
        )

    inventory = build_notion_data_source_capture_inventory_v1(
        query_pages,
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )
    changed_raw = json.dumps(
        _row(title="Conflicting title"), sort_keys=True, separators=(",", ":")
    ).encode()
    changed = closing.model_copy(
        update={"raw_response": changed_raw, "raw_digest": hashlib.sha256(changed_raw).hexdigest()}
    )
    with pytest.raises(ValueError, match="same-revision row conflict"):
        build_notion_data_source_row_capture_inventory_v1(
            inventory,
            query_pages,
            block_pages,
            changed,
            authority=AUTHORITY,
            row_page_id="row-one",
        )


def test_row_inventory_rejects_unfenced_or_unrelated_blocks() -> None:
    query_pages, block_pages, closing = _capture()
    inventory = build_notion_data_source_capture_inventory_v1(
        query_pages,
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )
    with pytest.raises(ValueError, match="delivery order"):
        build_notion_data_source_row_capture_inventory_v1(
            inventory,
            query_pages,
            (block_pages[0].model_copy(update={"delivery_order": 5}), block_pages[1]),
            closing,
            authority=AUTHORITY,
            row_page_id="row-one",
        )
    unrelated = block_pages[1].model_copy(
        update={
            "resource_id": (
                "data_source/data-source-atlas/page/row-other/depth/2/block/block-parent"
            )
        }
    )
    with pytest.raises(ValueError, match="unrelated block resource"):
        build_notion_data_source_row_capture_inventory_v1(
            inventory,
            query_pages,
            (block_pages[0], unrelated),
            closing,
            authority=AUTHORITY,
            row_page_id="row-one",
        )


def test_property_inventory_requires_terminal_revision_fenced_chains() -> None:
    query_pages, _block_pages, closing = _capture()
    data_source = build_notion_data_source_capture_inventory_v1(
        query_pages,
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )
    resource_id = "data_source/data-source-atlas/page/row-one/item/title/title"
    property_pages = (
        _bound(
            resource_id,
            "notion_data_source_property_items",
            _property_list(text="Ship ", next_cursor="title-next"),
            order=3,
            next_cursor="title-next",
        ),
        _bound(
            resource_id,
            "notion_data_source_property_items",
            _property_list(text="Atlas"),
            order=4,
            request_cursor="title-next",
        ),
    )

    inventory = build_notion_data_source_property_capture_inventory_v1(
        data_source,
        query_pages,
        tuple(reversed(property_pages)),
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )

    assert isinstance(inventory, NotionDataSourcePropertyCaptureInventoryV1)
    assert inventory.revision_key == "2026-09-02T00:00:00.000000+00:00"
    assert inventory.property_declarations == (("title", "title"),)
    assert inventory.property_page_digests == (
        ("title", "title", 0, "", 3, property_pages[0].raw_digest),
        ("title", "title", 1, "title-next", 4, property_pages[1].raw_digest),
    )
    assert inventory == build_notion_data_source_property_capture_inventory_v1(
        data_source,
        query_pages,
        property_pages,
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )
    tampered = inventory.model_dump(mode="python")
    page_digests = inventory.property_page_digests
    tampered["property_page_digests"] = tuple(
        (property_id, property_type, index, "forged", order, digest)
        for property_id, property_type, index, _cursor, order, digest in page_digests
    )
    with pytest.raises(ValueError, match="page cursors are inconsistent"):
        NotionDataSourcePropertyCaptureInventoryV1.model_validate(tampered, strict=True)
    tampered = inventory.model_dump(mode="python")
    tampered["property_page_digests"] = (
        inventory.property_page_digests[0],
        (
            inventory.property_page_digests[1][0],
            inventory.property_page_digests[1][1],
            2,
            *inventory.property_page_digests[1][3:],
        ),
    )
    tampered["inventory_digest"] = hashlib.sha256(
        json.dumps(
            {key: value for key, value in tampered.items() if key != "inventory_digest"},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    with pytest.raises(ValueError, match="page chain positions are inconsistent"):
        NotionDataSourcePropertyCaptureInventoryV1.model_validate(tampered, strict=True)


def test_property_inventory_rejects_partial_concurrent_and_unrelated_chains() -> None:
    query_pages, _block_pages, closing = _capture()
    data_source = build_notion_data_source_capture_inventory_v1(
        query_pages,
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )
    resource_id = "data_source/data-source-atlas/page/row-one/item/title/title"
    first = _bound(
        resource_id,
        "notion_data_source_property_items",
        _property_list(text="Ship ", next_cursor="title-next"),
        order=3,
        next_cursor="title-next",
    )
    terminal = _bound(
        resource_id,
        "notion_data_source_property_items",
        _property_list(text="Atlas"),
        order=4,
        request_cursor="title-next",
    )
    arguments = {
        "authority": AUTHORITY,
        "row_page_id": "row-one",
    }

    with pytest.raises(ValueError, match="terminal page chain"):
        build_notion_data_source_property_capture_inventory_v1(
            data_source, query_pages, (first,), closing, **arguments
        )
    with pytest.raises(ValueError, match="delivery order"):
        build_notion_data_source_property_capture_inventory_v1(
            data_source,
            query_pages,
            (first, terminal.model_copy(update={"delivery_order": 5})),
            closing,
            **arguments,
        )
    with pytest.raises(ValueError, match="delivery order"):
        build_notion_data_source_property_capture_inventory_v1(
            data_source,
            query_pages,
            (
                first.model_copy(update={"delivery_order": 4}),
                terminal.model_copy(update={"delivery_order": 3}),
            ),
            closing,
            **arguments,
        )
    unrelated = terminal.model_copy(
        update={"resource_id": ("data_source/data-source-atlas/page/row-one/item/rich_text/notes")}
    )
    with pytest.raises(ValueError, match="unrelated property resource"):
        build_notion_data_source_property_capture_inventory_v1(
            data_source, query_pages, (first, unrelated), closing, **arguments
        )


@pytest.mark.parametrize(
    ("property_type", "property_id", "item_value"),
    [
        ("title", "title", {"plain_text": "Ship Atlas", "type": "text"}),
        ("rich_text", "notes", {"plain_text": "Approved", "type": "text"}),
        (
            "people",
            "owners",
            {
                "avatar_url": "https://volatile.invalid/avatar.png",
                "id": "user-one",
                "name": "Ada",
                "object": "user",
                "type": "person",
            },
        ),
    ],
)
def test_prepared_property_capture_materializes_only_stable_complete_values(
    property_type: str,
    property_id: str,
    item_value: dict[str, object],
) -> None:
    row = _row(title="query-row-may-be-truncated")
    row["properties"] = {
        "Value": {
            "id": property_id,
            "type": property_type,
            property_type: [],
        }
    }
    query = (
        _bound(
            "data_source/data-source-atlas/query",
            "notion_data_source_query",
            _list([row]),
            order=1,
        ),
    )
    raw_property = json.dumps(
        {
            "object": "list",
            "has_more": False,
            "next_cursor": None,
            "results": [
                {
                    "object": "property_item",
                    "id": property_id,
                    "type": property_type,
                    property_type: item_value,
                }
            ],
            "property_item": {
                "id": property_id,
                "type": property_type,
                property_type: {},
                "next_url": None,
            },
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    resource = f"data_source/data-source-atlas/page/row-one/item/{property_type}/{property_id}"
    property_pages = (_bound(resource, "notion_data_source_property_items", raw_property, order=2),)
    closing = _bound(
        "data_source/data-source-atlas/page/row-one/metadata",
        "notion_data_source_page_metadata",
        json.dumps(row, sort_keys=True, separators=(",", ":")).encode(),
        order=3,
    )
    data_source = build_notion_data_source_capture_inventory_v1(
        query, authority=AUTHORITY, data_source_id="data-source-atlas"
    )
    inventory = build_notion_data_source_property_capture_inventory_v1(
        data_source,
        query,
        property_pages,
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )

    prepared = prepare_notion_data_source_property_capture_v1(
        inventory,
        data_source,
        query,
        property_pages,
        closing,
        authority=AUTHORITY,
    )

    assert isinstance(prepared, NotionPreparedDataSourcePropertyCaptureV1)
    expected = dict(item_value)
    expected.pop("avatar_url", None)
    assert prepared.property_value(property_id, property_type) == (expected,)


def test_prepared_property_capture_returns_complete_relation_references() -> None:
    row = _row()
    row["properties"] = {"Dependency": {"id": "relation", "type": "relation", "relation": []}}
    query = (
        _bound(
            "data_source/data-source-atlas/query",
            "notion_data_source_query",
            _list([row]),
            order=1,
        ),
    )
    raw_property = json.dumps(
        {
            "object": "list",
            "has_more": False,
            "next_cursor": None,
            "results": [
                {
                    "object": "property_item",
                    "id": "relation",
                    "type": "relation",
                    "relation": {"id": "related-page"},
                }
            ],
            "property_item": {
                "id": "relation",
                "type": "relation",
                "relation": {},
                "next_url": None,
            },
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    property_pages = (
        _bound(
            "data_source/data-source-atlas/page/row-one/item/relation/relation",
            "notion_data_source_property_items",
            raw_property,
            order=2,
        ),
    )
    closing = _bound(
        "data_source/data-source-atlas/page/row-one/metadata",
        "notion_data_source_page_metadata",
        json.dumps(row, sort_keys=True, separators=(",", ":")).encode(),
        order=3,
    )
    data_source = build_notion_data_source_capture_inventory_v1(
        query, authority=AUTHORITY, data_source_id="data-source-atlas"
    )
    inventory = build_notion_data_source_property_capture_inventory_v1(
        data_source,
        query,
        property_pages,
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )

    prepared = prepare_notion_data_source_property_capture_v1(
        inventory, data_source, query, property_pages, closing, authority=AUTHORITY
    )
    assert prepared.property_value("relation", "relation") == (
        {"reference_namespace": "notion.page.id", "reference_value": "related-page"},
    )


def test_prepared_property_capture_rejects_bytes_outside_its_receipt() -> None:
    query, _blocks, closing = _capture()
    data_source = build_notion_data_source_capture_inventory_v1(
        query, authority=AUTHORITY, data_source_id="data-source-atlas"
    )
    resource = "data_source/data-source-atlas/page/row-one/item/title/title"
    original = (
        _bound(
            resource,
            "notion_data_source_property_items",
            _property_list(text="Ship Atlas"),
            order=3,
        ),
    )
    inventory = build_notion_data_source_property_capture_inventory_v1(
        data_source,
        query,
        original,
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )
    substituted = (
        _bound(
            resource,
            "notion_data_source_property_items",
            _property_list(text="Substituted"),
            order=3,
        ),
    )

    with pytest.raises(ValueError, match="does not match supplied custody"):
        prepare_notion_data_source_property_capture_v1(
            inventory,
            data_source,
            query,
            substituted,
            closing,
            authority=AUTHORITY,
        )


@pytest.mark.parametrize("kind", ("row", "property"))
def test_opening_closing_provider_revision_race_is_typed(kind):
    query, blocks, closing = _capture()
    inventory = build_notion_data_source_capture_inventory_v1(
        query, authority=AUTHORITY, data_source_id="data-source-atlas"
    )
    raw = closing.raw_response.replace(b"2026-09-02T00:00:00.000Z", b"2026-09-03T00:00:00.000Z")
    changed = closing.model_copy(
        update={
            "raw_response": raw,
            "raw_digest": hashlib.sha256(raw).hexdigest(),
        }
    )

    def build(value):
        if kind == "row":
            return build_notion_data_source_row_capture_inventory_v1(
                inventory, query, blocks, value, authority=AUTHORITY, row_page_id="row-one"
            )
        return build_notion_data_source_property_capture_inventory_v1(
            inventory, query, (), value, authority=AUTHORITY, row_page_id="row-one"
        )

    with pytest.raises(NotionCaptureWindowChanged):
        build(changed)
    conflicting_raw = closing.raw_response.replace(b"Ship Atlas", b"Conflicting title")
    conflict = closing.model_copy(
        update={
            "raw_response": conflicting_raw,
            "raw_digest": hashlib.sha256(conflicting_raw).hexdigest(),
        }
    )
    with pytest.raises(ValueError, match="same-revision row conflict") as rejected:
        build(conflict)
    assert type(rejected.value) is ValueError


@pytest.mark.parametrize("kind", ("row", "property"))
def test_row_metadata_request_diagnostic_changes_keep_raw_custody(kind):
    query, blocks, closing = _capture()
    inventory = build_notion_data_source_capture_inventory_v1(
        query, authority=AUTHORITY, data_source_id="data-source-atlas"
    )
    payload = json.loads(closing.raw_response)
    payload["request_id"] = "request-for-closing-metadata"
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    changed = closing.model_copy(
        update={"raw_response": raw, "raw_digest": hashlib.sha256(raw).hexdigest()}
    )
    if kind == "row":
        built = build_notion_data_source_row_capture_inventory_v1(
            inventory, query, blocks, changed, authority=AUTHORITY, row_page_id="row-one"
        )
    else:
        properties = (
            _bound(
                "data_source/data-source-atlas/page/row-one/item/title/title",
                "notion_data_source_property_items",
                _property_list(text="Ship Atlas"),
                order=3,
            ),
        )
        built = build_notion_data_source_property_capture_inventory_v1(
            inventory, query, properties, changed, authority=AUTHORITY, row_page_id="row-one"
        )
    assert built.closing_metadata_digest == changed.raw_digest
    assert changed.raw_digest != closing.raw_digest


def test_row_inventory_ignores_only_provider_volatile_same_revision_metadata() -> None:
    query_pages, block_pages, closing = _capture()
    opening_value = _row()
    opening_value["request_id"] = "request-opening"
    opening_value["cover"] = {
        "type": "file",
        "file": {"url": "https://files.example/open", "expiry_time": "2026-11-06T01:00:00Z"},
    }
    closing_value = _row()
    closing_value["request_id"] = "request-closing"
    closing_value["cover"] = {
        "type": "file",
        "file": {"url": "https://files.example/close", "expiry_time": "2026-11-06T02:00:00Z"},
    }
    opening_raw = _list([opening_value], next_cursor="query-next")
    query_pages = (
        query_pages[0].model_copy(
            update={
                "raw_response": opening_raw,
                "raw_digest": hashlib.sha256(opening_raw).hexdigest(),
            }
        ),
        query_pages[1],
    )
    closing_raw = json.dumps(closing_value, sort_keys=True, separators=(",", ":")).encode()
    closing = closing.model_copy(
        update={
            "raw_response": closing_raw,
            "raw_digest": hashlib.sha256(closing_raw).hexdigest(),
        }
    )
    inventory = build_notion_data_source_capture_inventory_v1(
        query_pages,
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )

    row = build_notion_data_source_row_capture_inventory_v1(
        inventory,
        query_pages,
        block_pages,
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )

    assert row.revision_key == "2026-09-02T00:00:00.000000+00:00"
