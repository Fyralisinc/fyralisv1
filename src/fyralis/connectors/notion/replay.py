from __future__ import annotations

import hashlib
import json
from dataclasses import InitVar, dataclass

from fyralis.connectors.runtime import (
    RawCaptureMessageV3,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)

from .governed import NotionResourcePageV1
from .inventory import (
    NotionAttachmentInventoryV1,
    NotionDocumentCaptureInventoryV1,
    bind_notion_resource_delivery_v1,
    build_notion_attachment_inventory_v1,
    build_notion_document_capture_inventory_v1,
)
from .types import NotionInstallationAuthorityV1, canonical_notion_object_id

_PREPARED_DOCUMENT_CAPTURE_TOKEN = object()


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class NotionPreparedDocumentCaptureV1:
    """Process-local pages from one verified V3 document-capture window."""

    inventory: NotionDocumentCaptureInventoryV1
    attachment_inventory: NotionAttachmentInventoryV1
    _opening_metadata: NotionResourcePageV1
    _block_pages: tuple[NotionResourcePageV1, ...]
    _attachment_pages: tuple[NotionResourcePageV1, ...]
    _closing_metadata: NotionResourcePageV1
    _token: InitVar[object]

    def __post_init__(self, _token: object) -> None:
        if _token is not _PREPARED_DOCUMENT_CAPTURE_TOKEN:
            raise TypeError("prepared Notion document capture must be created by its verifier")

    def document_pages(
        self,
    ) -> tuple[
        NotionResourcePageV1,
        tuple[NotionResourcePageV1, ...],
        NotionResourcePageV1,
    ]:
        return self._opening_metadata, self._block_pages, self._closing_metadata

    def attachment_pages(self) -> tuple[NotionResourcePageV1, ...]:
        return self._attachment_pages


def prepare_notion_document_capture_from_v3(
    captures: tuple[tuple[RawDeliveryV1, bytes], ...],
    *,
    authority: NotionInstallationAuthorityV1,
    page_id: str,
    max_depth: int = 32,
) -> NotionPreparedDocumentCaptureV1:
    """Reconstruct cursor metadata and verify one ordered V3 page-capture window."""
    if type(captures) is not tuple:
        raise TypeError("Notion V3 document captures must be an exact tuple")
    if len(captures) < 3:
        raise ValueError("Notion V3 document capture lacks a complete page window")

    canonical_page_id = canonical_notion_object_id(page_id)
    expected_metadata_resource = f"page/{canonical_page_id}/metadata"
    partition = captures[0][0].partition
    previous_offset = -1
    capture_ids: set[str] = set()
    pages: list[NotionResourcePageV1] = []
    next_cursor_by_resource: dict[str, str | None] = {}
    completed_resources: set[str] = set()

    for delivery, raw_response in captures:
        if delivery.partition != partition:
            raise ValueError("Notion V3 document capture must remain on one partition")
        if delivery.offset <= previous_offset:
            raise ValueError("Notion V3 document deliveries must be strictly ordered")
        previous_offset = delivery.offset
        try:
            message = deserialize_raw_capture_message(delivery.message)
        except ValueError as error:
            raise ValueError("Notion V3 document delivery message is invalid") from error
        if not isinstance(message, RawCaptureMessageV3):
            raise ValueError("Notion document reconstruction accepts only V3 custody")
        if message.capture_id in capture_ids:
            raise ValueError("Notion V3 document capture identity is duplicated")
        capture_ids.add(message.capture_id)
        if (
            hashlib.sha256(raw_response).hexdigest() != message.object_content_digest
            or len(raw_response) != message.object_content_length
        ):
            raise ValueError("Notion V3 document raw object failed digest verification")

        if message.resource_kind == "notion_page_metadata":
            if message.resource_id != expected_metadata_resource:
                raise ValueError("Notion V3 document metadata resource does not match")
            request_cursor = None
            next_cursor = None
            complete = True
        elif message.resource_kind == "notion_block_children":
            if message.resource_id in completed_resources:
                raise ValueError("Notion V3 document capture contains more than one page cycle")
            request_cursor = next_cursor_by_resource.get(message.resource_id)
            next_cursor, complete = _pagination(raw_response)
            next_cursor_by_resource[message.resource_id] = next_cursor
            if complete:
                completed_resources.add(message.resource_id)
        elif message.resource_kind == "notion_block_attachment":
            request_cursor = None
            next_cursor = None
            complete = True
        else:
            raise ValueError("Notion V3 document capture contains an unsupported resource")

        page = NotionResourcePageV1(
            installation_generation=message.installation_generation,
            resource_kind=message.resource_kind,
            resource_id=message.resource_id,
            request_cursor=request_cursor,
            next_cursor=next_cursor,
            complete=complete,
            raw_response=raw_response,
            raw_digest=message.object_content_digest,
        )
        pages.append(bind_notion_resource_delivery_v1(page, delivery, authority=authority))

    opening = pages[0]
    closing = pages[-1]
    middle = pages[1:-1]
    blocks = tuple(page for page in middle if page.resource_kind == "notion_block_children")
    attachments = tuple(page for page in middle if page.resource_kind == "notion_block_attachment")
    if (
        opening.resource_kind != "notion_page_metadata"
        or closing.resource_kind != "notion_page_metadata"
        or len(blocks) + len(attachments) != len(middle)
    ):
        raise ValueError("Notion V3 document capture window must be metadata-bounded")

    inventory = build_notion_document_capture_inventory_v1(
        opening,
        blocks,
        closing,
        installation_generation=authority.installation_generation,
        page_id=canonical_page_id,
        max_depth=max_depth,
    )
    attachment_inventory = build_notion_attachment_inventory_v1(
        inventory,
        blocks,
        attachments,
    )
    return NotionPreparedDocumentCaptureV1(
        inventory,
        attachment_inventory,
        opening,
        blocks,
        attachments,
        closing,
        _token=_PREPARED_DOCUMENT_CAPTURE_TOKEN,
    )


def _pagination(raw_response: bytes) -> tuple[str | None, bool]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        payload = json.loads(raw_response, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("Notion V3 block page is invalid UTF-8 JSON") from error
    if type(payload) is not dict or payload.get("object") != "list":
        raise ValueError("Notion V3 block page is malformed")
    if type(payload.get("results")) is not list or type(payload.get("has_more")) is not bool:
        raise ValueError("Notion V3 block page is malformed")
    has_more = payload["has_more"]
    next_cursor = payload.get("next_cursor")
    if has_more:
        if type(next_cursor) is not str or not next_cursor.strip() or len(next_cursor) > 4096:
            raise ValueError("Notion V3 block page cursor is malformed")
        return next_cursor, False
    if next_cursor is not None:
        raise ValueError("Notion V3 terminal block page cursor is malformed")
    return None, True


__all__ = [
    "NotionPreparedDocumentCaptureV1",
    "prepare_notion_document_capture_from_v3",
]
