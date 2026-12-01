"""Exact hosted-file custody for a verified selected data-source row."""

from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import field_validator, model_validator

from fyralis.foundation import Contract

from .coverage import NotionUnsupportedCoverage
from .data_source_inventory import (
    NotionDataSourceRowCaptureInventoryV1,
    NotionId,
    Sha256Hex,
    _decode,
)
from .governed import NotionResourcePageV1
from .inventory import (
    _PROMOTABLE_TEXT_SUFFIXES,
    NotionAttachmentDispositionV1,
    NotionAttachmentInventoryEntryV1,
    NotionAttachmentInventoryV1,
    _canonical,
)
from .types import canonical_notion_object_id


class NotionDataSourceAttachmentInventoryV1(Contract):
    schema_version: Literal["notion-data-source-attachment-inventory-v1"] = (
        "notion-data-source-attachment-inventory-v1"
    )
    row_inventory_digest: Sha256Hex
    data_source_id: NotionId
    page_id: NotionId
    entries: tuple[NotionAttachmentInventoryEntryV1, ...]
    attachment_page_digests: tuple[tuple[NotionId, int, int, Sha256Hex], ...]
    inventory_digest: Sha256Hex

    @field_validator("entries")
    @classmethod
    def sorted_unique_entries(
        cls, values: tuple[NotionAttachmentInventoryEntryV1, ...]
    ) -> tuple[NotionAttachmentInventoryEntryV1, ...]:
        return NotionAttachmentInventoryV1.entries_are_unique_and_sorted(values)

    @model_validator(mode="after")
    def exact_digest(self) -> NotionDataSourceAttachmentInventoryV1:
        values = self.model_dump(mode="json", exclude={"inventory_digest"})
        if hashlib.sha256(_canonical(values)).hexdigest() != self.inventory_digest:
            raise ValueError("Notion row attachment inventory digest is inconsistent")
        ids = [item[0] for item in self.attachment_page_digests]
        if (
            ids != sorted(ids)
            or len(ids) != len(set(ids))
            or set(ids) != {entry.block_id for entry in self.entries}
        ):
            raise ValueError("Notion row attachment custody identities are inconsistent")
        return self


def build_notion_data_source_attachment_inventory_v1(
    inventory: NotionDataSourceRowCaptureInventoryV1,
    block_pages: tuple[NotionResourcePageV1, ...],
    attachment_pages: tuple[NotionResourcePageV1, ...],
) -> NotionDataSourceAttachmentInventoryV1:
    verified = NotionDataSourceRowCaptureInventoryV1.model_validate(
        inventory.model_dump(mode="python"), strict=True
    )
    expected = set(verified.block_page_digests)
    actual = {
        (page.resource_id, page.request_cursor or "", page.delivery_order, page.raw_digest)
        for page in block_pages
    }
    if expected != actual or len(actual) != len(block_pages):
        raise ValueError("Notion row attachment inventory lacks exact block custody")
    discovered: dict[str, str] = {}
    unsupported = False
    for page in block_pages:
        if (
            page.resource_kind != "notion_data_source_block_children"
            or hashlib.sha256(page.raw_response).hexdigest() != page.raw_digest
        ):
            raise ValueError("Notion row attachment block custody is malformed")
        payload = _decode(page.raw_response)
        results = payload.get("results")
        if type(results) is not list:
            raise ValueError("Notion row attachment block page is malformed")
        for block in results:
            if type(block) is not dict:
                raise ValueError("Notion row attachment block is malformed")
            if block.get("type") != "file":
                continue
            identifier = block.get("id")
            file = block.get("file")
            if type(identifier) is not str or type(file) is not dict:
                raise ValueError("Notion row attachment declaration is malformed")
            block_id = canonical_notion_object_id(identifier)
            kind = file.get("type")
            if kind not in {"file", "external", "file_upload"}:
                raise ValueError("Notion row attachment source is malformed")
            source = file.get(kind)
            if (
                type(source) is not dict
                or type(source.get("id" if kind == "file_upload" else "url")) is not str
            ):
                raise ValueError("Notion row attachment source metadata is malformed")
            if kind != "file":
                unsupported = True
                continue
            name = file.get("name")
            if (
                type(name) is not str
                or not name.strip()
                or len(name) > 4096
                or block_id in discovered
            ):
                raise ValueError("Notion row attachment name or identity is malformed")
            discovered[block_id] = name
    captured: dict[str, NotionResourcePageV1] = {}
    orders = {item[2] for item in verified.block_page_digests}
    for page in attachment_pages:
        parts = page.resource_id.split("/")
        if (
            len(parts) != 6
            or parts[:4] != ["data_source", verified.data_source_id, "page", verified.row_page_id]
            or parts[4] != "attachment"
            or canonical_notion_object_id(parts[5]) not in discovered
        ):
            raise ValueError("Notion attachment is outside its selected row/block")
        block_id = canonical_notion_object_id(parts[5])
        if (
            page.installation_generation != verified.installation_generation
            or page.resource_kind != "notion_data_source_block_attachment"
            or page.request_cursor is not None
            or page.next_cursor is not None
            or not page.complete
            or page.delivery_authority_digest != verified.capture_authority_digest
            or page.delivery_partition != verified.delivery_partition
            or page.delivery_order is None
            or not verified.query_terminal_delivery_order
            < page.delivery_order
            < verified.closing_metadata_delivery_order
            or hashlib.sha256(page.raw_response).hexdigest() != page.raw_digest
            or block_id in captured
            or page.delivery_order in orders
        ):
            raise ValueError("Notion row attachment custody is inconsistent")
        captured[block_id] = page
        orders.add(page.delivery_order)
    if set(captured) != set(discovered):
        raise ValueError("Notion row attachment custody is incomplete")
    entries = []
    page_digests = []
    for block_id, name in sorted(discovered.items()):
        page = captured[block_id]
        disposition = NotionAttachmentDispositionV1.BINARY
        suffix = "." + name.rsplit(".", 1)[-1].casefold() if "." in name else ""
        if suffix in _PROMOTABLE_TEXT_SUFFIXES:
            try:
                decoded = page.raw_response.decode("utf-8")
            except UnicodeDecodeError:
                pass
            else:
                if "\x00" not in decoded:
                    disposition = NotionAttachmentDispositionV1.PROMOTED_UTF8_TEXT
        entries.append(
            NotionAttachmentInventoryEntryV1(
                block_id=block_id,
                file_name=name,
                raw_digest=page.raw_digest,
                content_length=len(page.raw_response),
                disposition=disposition,
            )
        )
        assert page.delivery_partition is not None and page.delivery_order is not None
        page_digests.append(
            (block_id, page.delivery_partition, page.delivery_order, page.raw_digest)
        )
    if unsupported:
        raise NotionUnsupportedCoverage("attachment", "file")
    values = {
        "schema_version": "notion-data-source-attachment-inventory-v1",
        "row_inventory_digest": verified.inventory_digest,
        "data_source_id": verified.data_source_id,
        "page_id": verified.row_page_id,
        "entries": [entry.model_dump(mode="json") for entry in entries],
        "attachment_page_digests": page_digests,
    }
    return NotionDataSourceAttachmentInventoryV1(
        row_inventory_digest=verified.inventory_digest,
        data_source_id=verified.data_source_id,
        page_id=verified.row_page_id,
        entries=tuple(entries),
        attachment_page_digests=tuple(page_digests),
        inventory_digest=hashlib.sha256(_canonical(values)).hexdigest(),
    )
