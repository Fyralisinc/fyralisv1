from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors import (
    adapt_notion_document_capture_v1,
    normalize_document,
)
from fyralis.connectors.notion import (
    NotionAttachmentDispositionV1,
    NotionInstallationAuthorityV1,
    NotionResourcePageV1,
    NotionTrustedPageV1,
    bind_notion_resource_delivery_v1,
    build_notion_attachment_inventory_v1,
    build_notion_document_capture_inventory_v1,
)
from fyralis.connectors.runtime import RawCaptureMessageV2, RawDeliveryV1
from fyralis.evidence import DocumentEntitlement, EntitlementCapability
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
            access=AccessLabel(
                tenant_id="tenant-synthetic",
                required_compartments=frozenset({"notion-page-root"}),
            ),
        ),
    ),
)


def _page(
    resource_id: str,
    fixture: str,
    *,
    delivery_order: int,
    request_cursor: str | None = None,
    next_cursor: str | None = None,
    authority: NotionInstallationAuthorityV1 = AUTHORITY,
) -> NotionResourcePageV1:
    raw = (FIXTURES / fixture).read_bytes()
    page = NotionResourcePageV1(
        installation_generation=authority.installation_generation,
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
    message = RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(f"{resource_id}:{delivery_order}".encode()).hexdigest()[:32],
        ingress_kind="notion_poll",
        resource_kind=page.resource_kind,
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.notion",
        object_key=f"raw/v2/{page.raw_digest}",
        object_content_digest=page.raw_digest,
        object_content_length=len(raw),
    )
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.notion",
        partition=0,
        offset=delivery_order,
        message=json.dumps(
            message.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode(),
    )
    return bind_notion_resource_delivery_v1(page, delivery, authority=authority)


def _capture() -> tuple[
    NotionResourcePageV1,
    tuple[NotionResourcePageV1, ...],
    NotionResourcePageV1,
]:
    return (
        _page("page/page-root/metadata", "page.json", delivery_order=1),
        (
            _page(
                "page/page-root/depth/1/block/page-root",
                "blocks_page_1.json",
                delivery_order=2,
                next_cursor="blocks-next",
            ),
            _page(
                "page/page-root/depth/1/block/page-root",
                "blocks_page_2.json",
                delivery_order=3,
                request_cursor="blocks-next",
            ),
            _page(
                "page/page-root/depth/2/block/block-child",
                "nested_blocks.json",
                delivery_order=4,
            ),
        ),
        _page("page/page-root/metadata", "page.json", delivery_order=5),
    )


def _entitlement() -> DocumentEntitlement:
    return DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        allowed_principal_ids=("notion-reader",),
        source_acl_version="synthetic-acl-v1",
        observed_at=datetime(2026, 9, 1, 0, 0, 1, tzinfo=UTC),
    )


def test_accepted_inventory_becomes_deterministic_stable_document_sections() -> None:
    opening, pages, closing = _capture()
    inventory = build_notion_document_capture_inventory_v1(
        opening,
        pages,
        closing,
        installation_generation=2,
        page_id="page-root",
    )

    adapted = adapt_notion_document_capture_v1(
        inventory,
        opening,
        tuple(reversed(pages)),
        closing,
        authority=AUTHORITY,
        entitlement=_entitlement(),
    )
    replay = adapt_notion_document_capture_v1(
        inventory,
        opening,
        pages,
        closing,
        authority=AUTHORITY,
        entitlement=_entitlement(),
    )

    assert adapted == replay
    assert adapted.primary_object_claim.reference_namespace == "notion.page.id"
    assert adapted.primary_object_claim.reference_value == "page-root"
    assert adapted.occurrence.document_key == "notion:page:page-root"
    assert adapted.occurrence.revision_key == "2026-09-01T00:00:00.000000+00:00"
    assert adapted.occurrence.revision_order == 1_788_220_800_000_000
    assert adapted.occurrence.title == "Synthetic root"
    assert adapted.occurrence.access == AUTHORITY.selected_pages[0].access
    assert adapted.occurrence.raw_content_digest == inventory.inventory_digest
    assert tuple(block.native_block_id for block in adapted.occurrence.blocks) == (
        "notion-title:page-root",
        "block-a",
        "block-child",
        "block-nested-a",
        "block-nested-b",
    )
    assert adapted.occurrence.blocks[3].parent_native_block_id == "block-child"
    normalized = normalize_document(adapted.occurrence)
    assert normalized == normalize_document(replay.occurrence)
    assert "Hello caf\u00e9" in "\n".join(section.content for section in normalized.sections)


def test_adapter_reverifies_inventory_and_current_installation_authority() -> None:
    opening, pages, closing = _capture()
    inventory = build_notion_document_capture_inventory_v1(
        opening,
        pages,
        closing,
        installation_generation=2,
        page_id="page-root",
    )
    with pytest.raises(ValueError, match="inventory digest does not match"):
        adapt_notion_document_capture_v1(
            inventory.model_copy(update={"inventory_digest": "0" * 64}),
            opening,
            pages,
            closing,
            authority=AUTHORITY,
            entitlement=_entitlement(),
        )
    with pytest.raises(ValueError, match="current installation"):
        adapt_notion_document_capture_v1(
            inventory,
            opening,
            pages,
            closing,
            authority=AUTHORITY.model_copy(update={"installation_generation": 3}),
            entitlement=_entitlement(),
        )
    with pytest.raises(ValueError, match="disabled"):
        adapt_notion_document_capture_v1(
            inventory,
            opening,
            pages,
            closing,
            authority=AUTHORITY.model_copy(update={"enabled": False}),
            entitlement=_entitlement(),
        )


def test_adapter_uses_only_trusted_access_and_entitlement() -> None:
    opening, pages, closing = _capture()
    metadata = json.loads(opening.raw_response)
    metadata["access"] = {
        "tenant_id": "tenant-attacker",
        "required_compartments": [],
        "tenant_visible": True,
    }
    raw = json.dumps(metadata, sort_keys=True, separators=(",", ":")).encode()
    opening = opening.model_copy(
        update={"raw_response": raw, "raw_digest": hashlib.sha256(raw).hexdigest()}
    )
    closing = closing.model_copy(
        update={"raw_response": raw, "raw_digest": hashlib.sha256(raw).hexdigest()}
    )
    inventory = build_notion_document_capture_inventory_v1(
        opening,
        pages,
        closing,
        installation_generation=2,
        page_id="page-root",
    )
    adapted = adapt_notion_document_capture_v1(
        inventory,
        opening,
        pages,
        closing,
        authority=AUTHORITY,
        entitlement=_entitlement(),
    )

    assert adapted.occurrence.access == AUTHORITY.selected_pages[0].access
    assert adapted.occurrence.entitlement == _entitlement()


def test_adapter_rejects_unsupported_content_instead_of_silently_losing_it() -> None:
    opening, pages, closing = _capture()
    value = json.loads(pages[0].raw_response)
    value["results"][0] = {
        "object": "block",
        "id": "block-a",
        "type": "file",
        "has_children": False,
        "file": {"type": "external", "external": {"url": "https://invalid.example/file"}},
    }
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    changed = pages[0].model_copy(
        update={"raw_response": raw, "raw_digest": hashlib.sha256(raw).hexdigest()}
    )
    inventory = build_notion_document_capture_inventory_v1(
        opening,
        (changed, *pages[1:]),
        closing,
        installation_generation=2,
        page_id="page-root",
    )
    with pytest.raises(ValueError, match="unsupported Notion attachment source: external"):
        adapt_notion_document_capture_v1(
            inventory,
            opening,
            (changed, *pages[1:]),
            closing,
            authority=AUTHORITY,
            entitlement=_entitlement(),
        )


def test_adapter_skips_breadcrumb_navigation_without_losing_other_content() -> None:
    opening, pages, closing = _capture()
    value = json.loads(pages[0].raw_response)
    value["results"][0] = {
        "object": "block",
        "id": "block-a",
        "type": "breadcrumb",
        "has_children": False,
        "breadcrumb": {},
    }
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    changed = pages[0].model_copy(
        update={"raw_response": raw, "raw_digest": hashlib.sha256(raw).hexdigest()}
    )
    block_pages = (changed, *pages[1:])
    inventory = build_notion_document_capture_inventory_v1(
        opening,
        block_pages,
        closing,
        installation_generation=2,
        page_id="page-root",
    )

    adapted = adapt_notion_document_capture_v1(
        inventory,
        opening,
        block_pages,
        closing,
        authority=AUTHORITY,
        entitlement=_entitlement(),
    )

    native_ids = {block.native_block_id for block in adapted.occurrence.blocks}
    assert "block-a" not in native_ids
    assert "block-child" in native_ids


def test_text_attachment_is_digest_bound_and_promoted_without_ephemeral_url() -> None:
    opening, pages, _closing = _capture()
    payload = json.loads(pages[0].raw_response)
    payload["results"][0] = {
        "object": "block",
        "id": "block-a",
        "type": "file",
        "has_children": False,
        "file": {
            "caption": [],
            "name": "decision.md",
            "type": "file",
            "file": {
                "url": "https://temporary.invalid/volatile-signed-url",
                "expiry_time": "2026-10-01T17:00:00Z",
            },
        },
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    changed = pages[0].model_copy(
        update={"raw_response": raw, "raw_digest": hashlib.sha256(raw).hexdigest()}
    )
    block_pages = (changed, *pages[1:])
    closing = _page("page/page-root/metadata", "page.json", delivery_order=6)
    inventory = build_notion_document_capture_inventory_v1(
        opening,
        block_pages,
        closing,
        installation_generation=2,
        page_id="page-root",
    )
    attachment_raw = "Decision: use café-safe bounded custody.\n".encode()
    attachment = NotionResourcePageV1(
        installation_generation=2,
        resource_kind="notion_block_attachment",
        resource_id="page/page-root/attachment/block-a",
        request_cursor=None,
        next_cursor=None,
        complete=True,
        raw_response=attachment_raw,
        raw_digest=hashlib.sha256(attachment_raw).hexdigest(),
    )
    attachment = bind_notion_resource_delivery_v1(
        attachment,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.notion",
            partition=0,
            offset=5,
            message=json.dumps(
                RawCaptureMessageV2(
                    schema_version="raw-capture-message-v2",
                    tenant_id=AUTHORITY.tenant_id,
                    source_instance_id=AUTHORITY.source_instance_id,
                    connector_installation_id=AUTHORITY.connector_installation_id,
                    installation_generation=2,
                    capture_id="a" * 32,
                    ingress_kind="notion_poll",
                    resource_kind="notion_block_attachment",
                    resource_id="page/page-root/attachment/block-a",
                    stream_name="fyralis.v1.raw.notion",
                    object_key=f"raw/v2/{hashlib.sha256(attachment_raw).hexdigest()}",
                    object_content_digest=hashlib.sha256(attachment_raw).hexdigest(),
                    object_content_length=len(attachment_raw),
                ).model_dump(mode="json"),
                sort_keys=True,
                separators=(",", ":"),
            ).encode(),
        ),
        authority=AUTHORITY,
    )
    attachment_inventory = build_notion_attachment_inventory_v1(
        inventory,
        block_pages,
        (attachment,),
    )

    adapted = adapt_notion_document_capture_v1(
        inventory,
        opening,
        block_pages,
        closing,
        authority=AUTHORITY,
        entitlement=_entitlement(),
        attachment_inventory=attachment_inventory,
        attachment_pages=(attachment,),
    )

    entry = attachment_inventory.entries[0]
    assert entry.disposition is NotionAttachmentDispositionV1.PROMOTED_UTF8_TEXT
    assert entry.block_id == "block-a"
    assert entry.raw_digest == hashlib.sha256(attachment_raw).hexdigest()
    assert "temporary.invalid" not in repr(attachment_inventory)
    promoted = next(
        block for block in adapted.occurrence.blocks if block.native_block_id == "block-a"
    )
    assert promoted.text == "Decision: use café-safe bounded custody."
    assert ("notion_attachment_digest", entry.raw_digest) in promoted.attributes
    assert adapted.occurrence.raw_content_digest != inventory.inventory_digest


def test_binary_attachment_is_custodied_but_not_guessed_as_document_text() -> None:
    opening, pages, _closing = _capture()
    payload = json.loads(pages[0].raw_response)
    payload["results"][0] = {
        "object": "block",
        "id": "block-a",
        "type": "file",
        "has_children": False,
        "file": {
            "caption": [],
            "name": "payload.txt",
            "type": "file",
            "file": {"url": "https://temporary.invalid/value"},
        },
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    changed = pages[0].model_copy(
        update={"raw_response": raw, "raw_digest": hashlib.sha256(raw).hexdigest()}
    )
    block_pages = (changed, *pages[1:])
    closing = _page("page/page-root/metadata", "page.json", delivery_order=6)
    inventory = build_notion_document_capture_inventory_v1(
        opening, block_pages, closing, installation_generation=2, page_id="page-root"
    )
    attachment_raw = b"\xff\x00binary"
    attachment = NotionResourcePageV1(
        installation_generation=2,
        resource_kind="notion_block_attachment",
        resource_id="page/page-root/attachment/block-a",
        request_cursor=None,
        next_cursor=None,
        complete=True,
        raw_response=attachment_raw,
        raw_digest=hashlib.sha256(attachment_raw).hexdigest(),
        delivery_partition=0,
        delivery_order=5,
        delivery_authority_digest=opening.delivery_authority_digest,
    )
    attachment_inventory = build_notion_attachment_inventory_v1(
        inventory, block_pages, (attachment,)
    )

    assert attachment_inventory.entries[0].disposition is NotionAttachmentDispositionV1.BINARY
    adapted = adapt_notion_document_capture_v1(
        inventory,
        opening,
        block_pages,
        closing,
        authority=AUTHORITY,
        entitlement=_entitlement(),
        attachment_inventory=attachment_inventory,
        attachment_pages=(attachment,),
    )
    assert all(block.native_block_id != "block-a" for block in adapted.occurrence.blocks)


def test_temporary_attachment_url_rotation_does_not_change_canonical_document() -> None:
    opening, pages, _closing = _capture()
    attachment_raw = b"Stable attachment content.\n"

    def adapt_with_url(url: str):
        payload = json.loads(pages[0].raw_response)
        payload["results"][0] = {
            "object": "block",
            "id": "block-a",
            "type": "file",
            "has_children": False,
            "file": {
                "caption": [],
                "name": "stable.txt",
                "type": "file",
                "file": {"url": url, "expiry_time": "2026-10-01T17:00:00Z"},
            },
        }
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        changed = pages[0].model_copy(
            update={"raw_response": raw, "raw_digest": hashlib.sha256(raw).hexdigest()}
        )
        block_pages = (changed, *pages[1:])
        closing = _page("page/page-root/metadata", "page.json", delivery_order=6)
        document_inventory = build_notion_document_capture_inventory_v1(
            opening, block_pages, closing, installation_generation=2, page_id="page-root"
        )
        attachment = NotionResourcePageV1(
            installation_generation=2,
            resource_kind="notion_block_attachment",
            resource_id="page/page-root/attachment/block-a",
            request_cursor=None,
            next_cursor=None,
            complete=True,
            raw_response=attachment_raw,
            raw_digest=hashlib.sha256(attachment_raw).hexdigest(),
            delivery_partition=0,
            delivery_order=5,
            delivery_authority_digest=opening.delivery_authority_digest,
        )
        attachment_inventory = build_notion_attachment_inventory_v1(
            document_inventory, block_pages, (attachment,)
        )
        return adapt_notion_document_capture_v1(
            document_inventory,
            opening,
            block_pages,
            closing,
            authority=AUTHORITY,
            entitlement=_entitlement(),
            attachment_inventory=attachment_inventory,
            attachment_pages=(attachment,),
        )

    first = adapt_with_url("https://temporary.invalid/first-signature")
    second = adapt_with_url("https://temporary.invalid/second-signature")

    assert first.occurrence == second.occurrence
