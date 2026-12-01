from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors.notion import (
    NotionDocumentCaptureInventoryV1,
    NotionInstallationAuthorityV1,
    NotionResourcePageV1,
    NotionTrustedPageV1,
    bind_notion_resource_delivery_v1,
    build_notion_document_capture_inventory_v1,
)
from fyralis.connectors.notion.inventory import NotionCaptureWindowChanged
from fyralis.connectors.runtime import RawCaptureMessageV2, RawCaptureMessageV3, RawDeliveryV1
from fyralis.foundation import AccessLabel

FIXTURES = Path(__file__).parent / "fixtures" / "notion" / "trial_v1"
AUTHORITY = NotionInstallationAuthorityV1(
    enabled=True,
    tenant_id="tenant-synthetic",
    source_instance_id="notion:synthetic",
    connector_installation_id="notion-installation-synthetic",
    installation_generation=2,
    workspace_id="notion-workspace-synthetic",
    selected_pages=(
        NotionTrustedPageV1(
            page_id="page-root",
            display_name="Synthetic root",
            access=AccessLabel(tenant_id="tenant-synthetic"),
        ),
    ),
)


def _raw(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _page(
    resource_id: str,
    fixture: str,
    *,
    request_cursor: str | None = None,
    next_cursor: str | None = None,
    generation: int = 2,
    delivery_order: int,
    authority: NotionInstallationAuthorityV1 = AUTHORITY,
    current_capture: bool = False,
) -> NotionResourcePageV1:
    raw = _raw(fixture)
    page = NotionResourcePageV1(
        installation_generation=generation,
        resource_kind=(
            "notion_page_metadata" if resource_id.endswith("/metadata") else "notion_block_children"
        ),
        resource_id=resource_id,
        request_cursor=request_cursor,
        next_cursor=next_cursor,
        complete=next_cursor is None,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    common = dict(
        tenant_id="tenant-synthetic",
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-installation-synthetic",
        installation_generation=generation,
        capture_id=hashlib.sha256(f"{resource_id}:{delivery_order}".encode()).hexdigest()[:32],
        ingress_kind="notion_poll",
        resource_kind=page.resource_kind,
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
        offset=delivery_order,
        message=json.dumps(
            message.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        ).encode(),
    )
    return bind_notion_resource_delivery_v1(page, delivery, authority=authority)


def test_delivery_binding_accepts_current_v3_and_historical_v2_messages() -> None:
    historical = _page("page/page-root/metadata", "page.json", delivery_order=1)
    current = _page(
        "page/page-root/metadata",
        "page.json",
        delivery_order=2,
        current_capture=True,
    )

    assert historical.delivery_order == 1
    assert current.delivery_order == 2
    assert historical.raw_digest == current.raw_digest


def _complete_input() -> tuple[
    NotionResourcePageV1,
    tuple[NotionResourcePageV1, ...],
    NotionResourcePageV1,
]:
    metadata = _page("page/page-root/metadata", "page.json", delivery_order=1)
    blocks = (
        _page(
            "page/page-root/depth/1/block/page-root",
            "blocks_page_1.json",
            next_cursor="blocks-next",
            delivery_order=2,
        ),
        _page(
            "page/page-root/depth/1/block/page-root",
            "blocks_page_2.json",
            request_cursor="blocks-next",
            delivery_order=3,
        ),
        _page(
            "page/page-root/depth/2/block/block-child",
            "nested_blocks.json",
            delivery_order=4,
        ),
    )
    return metadata, blocks, _page("page/page-root/metadata", "page.json", delivery_order=5)


def test_complete_notion_inventory_is_deterministic_and_preserves_parent_topology() -> None:
    opening, blocks, closing = _complete_input()

    inventory = build_notion_document_capture_inventory_v1(
        opening,
        blocks,
        closing,
        installation_generation=2,
        page_id="page-root",
    )
    replay = build_notion_document_capture_inventory_v1(
        opening,
        tuple(reversed(blocks)),
        closing,
        installation_generation=2,
        page_id="page-root",
    )

    assert inventory == replay
    assert inventory.complete is True
    assert inventory.revision_key == "2026-09-01T00:00:00.000000+00:00"
    assert inventory.block_topology == (
        ("block-a", "", 1),
        ("block-child", "", 1),
        ("block-nested-a", "block-child", 2),
        ("block-nested-b", "block-child", 2),
    )
    assert len(inventory.block_page_digests) == 3
    with pytest.raises(ValueError, match="digest does not match"):
        NotionDocumentCaptureInventoryV1.model_validate(
            {**inventory.model_dump(mode="python"), "inventory_digest": "0" * 64},
            strict=True,
        )


def test_notion_inventory_rejects_revision_conflict_and_incomplete_descendants() -> None:
    opening, blocks, closing = _complete_input()
    changed_raw = closing.raw_response.replace(
        b"2026-09-01T00:00:00.000Z", b"2026-09-02T00:00:00.000Z"
    )
    changed = closing.model_copy(
        update={
            "raw_response": changed_raw,
            "raw_digest": hashlib.sha256(changed_raw).hexdigest(),
        }
    )
    with pytest.raises(NotionCaptureWindowChanged, match="revision changed"):
        build_notion_document_capture_inventory_v1(
            opening,
            blocks,
            changed,
            installation_generation=2,
            page_id="page-root",
        )
    with pytest.raises(ValueError, match="terminal page chain"):
        build_notion_document_capture_inventory_v1(
            opening,
            blocks[:2],
            closing,
            installation_generation=2,
            page_id="page-root",
        )


def test_notion_inventory_rejects_same_revision_content_conflict_and_unrelated_pages() -> None:
    opening, blocks, closing = _complete_input()
    changed_raw = closing.raw_response.replace(b'"archived":false', b'"archived":true')
    changed = closing.model_copy(
        update={
            "raw_response": changed_raw,
            "raw_digest": hashlib.sha256(changed_raw).hexdigest(),
        }
    )
    with pytest.raises(ValueError, match="same-revision metadata conflict") as conflict:
        build_notion_document_capture_inventory_v1(
            opening,
            blocks,
            changed,
            installation_generation=2,
            page_id="page-root",
        )
    assert type(conflict.value) is ValueError
    unrelated = blocks[2].model_copy(
        update={"resource_id": "page/page-root/depth/2/block/unrelated"}
    )
    with pytest.raises(ValueError, match="unrelated block resource"):
        build_notion_document_capture_inventory_v1(
            opening,
            (*blocks, unrelated),
            closing,
            installation_generation=2,
            page_id="page-root",
        )


def test_notion_inventory_rejects_generation_and_raw_digest_drift() -> None:
    opening, blocks, closing = _complete_input()
    with pytest.raises(ValueError, match="generation drift"):
        build_notion_document_capture_inventory_v1(
            opening,
            (blocks[0].model_copy(update={"installation_generation": 3}), *blocks[1:]),
            closing,
            installation_generation=2,
            page_id="page-root",
        )
    with pytest.raises(ValueError, match="digest verification"):
        build_notion_document_capture_inventory_v1(
            opening,
            (blocks[0].model_copy(update={"raw_digest": "0" * 64}), *blocks[1:]),
            closing,
            installation_generation=2,
            page_id="page-root",
        )


def test_notion_inventory_rejects_unbound_or_out_of_window_delivery_order() -> None:
    opening, blocks, closing = _complete_input()
    with pytest.raises(ValueError, match="block delivery order"):
        build_notion_document_capture_inventory_v1(
            opening,
            (blocks[0].model_copy(update={"delivery_order": 5}), *blocks[1:]),
            closing,
            installation_generation=2,
            page_id="page-root",
        )
    with pytest.raises(ValueError, match="metadata delivery order"):
        build_notion_document_capture_inventory_v1(
            opening.model_copy(update={"delivery_partition": None, "delivery_order": None}),
            blocks,
            closing,
            installation_generation=2,
            page_id="page-root",
        )
    wrong_authority = AUTHORITY.model_copy(update={"tenant_id": "tenant-other"})
    with pytest.raises(ValueError, match="does not match its captured page"):
        _page(
            "page/page-root/metadata",
            "page.json",
            delivery_order=9,
            authority=wrong_authority,
        )


def test_only_optional_top_level_request_diagnostic_is_nonsemantic():
    opening, blocks, closing = _complete_input()

    def replace(page, **fields):
        payload = json.loads(page.raw_response)
        payload.update(fields)
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return page.model_copy(
            update={"raw_response": raw, "raw_digest": hashlib.sha256(raw).hexdigest()}
        )

    first = replace(opening, request_id="request-opening")
    last = replace(closing, request_id="request-closing")
    inventory = build_notion_document_capture_inventory_v1(
        first, blocks, last, installation_generation=2, page_id="page-root"
    )
    assert inventory.opening_metadata_digest == first.raw_digest
    assert inventory.closing_metadata_digest == last.raw_digest
    assert first.raw_digest != last.raw_digest
    for extra in ({"properties": {"request_id": "changed"}}, {"unknown_request_id": "changed"}):
        with pytest.raises(ValueError, match="same-revision metadata conflict"):
            build_notion_document_capture_inventory_v1(
                first,
                blocks,
                replace(last, **extra),
                installation_generation=2,
                page_id="page-root",
            )


@pytest.mark.parametrize("value", (None, False, 1, "", "  ", "x" * 4097, {}))
def test_malformed_metadata_request_diagnostic_is_hard_rejected(value):
    from fyralis.connectors.notion.inventory import notion_metadata_comparison_bytes_v1

    with pytest.raises(ValueError, match="request_id is malformed") as error:
        notion_metadata_comparison_bytes_v1({"request_id": value})
    assert type(error.value) is ValueError


def test_notion_inventory_accepts_volatile_response_and_hosted_file_fields() -> None:
    opening, blocks, closing = _complete_input()
    opening_value = json.loads(opening.raw_response)
    closing_value = json.loads(closing.raw_response)
    opening_value["request_id"] = "request-opening"
    closing_value["request_id"] = "request-closing"
    opening_value["cover"] = {
        "type": "file",
        "file": {"url": "https://files.example/open", "expiry_time": "2026-11-06T01:00:00Z"},
    }
    closing_value["cover"] = {
        "type": "file",
        "file": {"url": "https://files.example/close", "expiry_time": "2026-11-06T02:00:00Z"},
    }

    def replaced(page: NotionResourcePageV1, value: object) -> NotionResourcePageV1:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
        return page.model_copy(
            update={"raw_response": raw, "raw_digest": hashlib.sha256(raw).hexdigest()}
        )

    inventory = build_notion_document_capture_inventory_v1(
        replaced(opening, opening_value),
        blocks,
        replaced(closing, closing_value),
        installation_generation=2,
        page_id="page-root",
    )

    assert inventory.page_id == "page-root"


def test_volatile_hosted_decoration_fields_do_not_hide_other_metadata_or_malformed_urls() -> None:
    from fyralis.connectors.notion.inventory import notion_metadata_comparison_bytes_v1

    def project(kind: str, url: str, **metadata: object) -> bytes:
        return notion_metadata_comparison_bytes_v1(
            {"icon": {"type": kind, kind: {"url": url, **metadata}}}
        )

    assert project("file", "https://files.example/one") == project(
        "file", "https://files.example/two"
    )
    assert project("file", "https://files.example/a", id="old") != project(
        "file", "https://files.example/a", id="new"
    )
    assert project("external", "https://links.example/one") != project(
        "external", "https://links.example/two"
    )
    with pytest.raises(ValueError, match="URL is malformed"):
        project("file", "no-scheme")
