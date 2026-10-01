from __future__ import annotations

import json
import unicodedata
from datetime import UTC, datetime
from typing import cast

from pydantic import model_validator

from fyralis.connectors.documents import DocumentNormalizationPolicy, normalize_document
from fyralis.connectors.notion.governed import NotionResourcePageV1
from fyralis.connectors.notion.inventory import (
    NotionDocumentCaptureInventoryV1,
    build_notion_document_capture_inventory_v1,
)
from fyralis.connectors.notion.types import NotionInstallationAuthorityV1
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    NormalizedDocumentRevision,
    PriorDocumentSection,
)
from fyralis.foundation import Contract
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1


class NotionDocumentAdaptationV1(Contract):
    occurrence: DocumentOccurrence
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1

    @model_validator(mode="after")
    def claim_matches_document(self) -> NotionDocumentAdaptationV1:
        expected = f"notion:page:{self.primary_object_claim.reference_value}"
        if self.occurrence.document_key != expected:
            raise ValueError("Notion document occurrence and primary claim do not match")
        return self


_NOTION_DOCUMENT_POLICY_V1 = DocumentNormalizationPolicy(
    policy_id="notion-native-stable-v1",
    stable_native_boundaries=True,
    max_native_blocks_per_section=64,
)


def normalize_notion_document_v1(
    occurrence: DocumentOccurrence,
    *,
    prior_sections: tuple[PriorDocumentSection, ...] = (),
) -> NormalizedDocumentRevision:
    return normalize_document(
        occurrence,
        prior_sections=prior_sections,
        policy=_NOTION_DOCUMENT_POLICY_V1,
    )


def adapt_notion_document_capture_v1(
    inventory: NotionDocumentCaptureInventoryV1,
    opening_metadata: NotionResourcePageV1,
    block_pages: tuple[NotionResourcePageV1, ...],
    closing_metadata: NotionResourcePageV1,
    *,
    authority: NotionInstallationAuthorityV1,
    entitlement: DocumentEntitlement,
    predecessor_revision_key: str | None = None,
) -> NotionDocumentAdaptationV1:
    """Adapt one verified complete capture into the canonical document contract."""
    if type(inventory) is not NotionDocumentCaptureInventoryV1:
        raise TypeError("Notion document adapter requires an exact inventory contract")
    if type(block_pages) is not tuple:
        raise TypeError("Notion document adapter requires an exact tuple of block pages")
    if type(authority) is not NotionInstallationAuthorityV1:
        raise TypeError("Notion document adapter requires trusted installation authority")
    if type(entitlement) is not DocumentEntitlement:
        raise TypeError("Notion document adapter requires trusted document entitlement")
    verified_inventory = NotionDocumentCaptureInventoryV1.model_validate(
        inventory.model_dump(mode="python"), strict=True
    )
    trusted = NotionInstallationAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    trusted_entitlement = DocumentEntitlement.model_validate(
        entitlement.model_dump(mode="python"), strict=True
    )
    if not trusted.enabled:
        raise ValueError("Notion current installation is disabled")
    if verified_inventory.installation_generation != trusted.installation_generation:
        raise ValueError("Notion inventory does not match the current installation generation")
    selected = next(
        (page for page in trusted.selected_pages if page.page_id == verified_inventory.page_id),
        None,
    )
    if selected is None:
        raise ValueError("Notion inventory page is outside current selected-page authority")
    rebuilt = build_notion_document_capture_inventory_v1(
        opening_metadata,
        block_pages,
        closing_metadata,
        installation_generation=trusted.installation_generation,
        page_id=verified_inventory.page_id,
        max_depth=verified_inventory.max_depth,
    )
    if rebuilt != verified_inventory:
        raise ValueError("Notion inventory does not match the supplied raw capture")

    metadata = _object(opening_metadata.raw_response, "page metadata")
    created_at = _instant(metadata.get("created_time"), "created time")
    updated_at = _instant(metadata.get("last_edited_time"), "last edited time")
    revision_key = updated_at.astimezone(UTC).isoformat(timespec="microseconds")
    if revision_key != verified_inventory.revision_key:
        raise ValueError("Notion metadata revision does not match its inventory")
    if (
        trusted_entitlement.source_acl_version is None
        or not trusted_entitlement.source_acl_version.strip()
    ):
        raise ValueError("Notion trusted entitlement requires a source ACL version")
    if trusted_entitlement.observed_at < updated_at:
        raise ValueError("Notion trusted entitlement predates the captured page revision")

    title = unicodedata.normalize("NFC", _title(metadata) or selected.display_name).strip()
    locator = metadata.get("url")
    if type(locator) is not str or not locator.strip():
        locator = f"notion://{trusted.workspace_id}/{verified_inventory.page_id}"
    editor = metadata.get("last_edited_by")
    author_locator = None
    if type(editor) is dict:
        editor_id = editor.get("id")
        if type(editor_id) is str and editor_id.strip():
            author_locator = f"notion:user:{editor_id}"
    blocks = (
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=title,
            native_block_id=f"notion-title:{verified_inventory.page_id}",
            heading_level=1,
            source_locator=locator,
        ),
        *_document_blocks(
            verified_inventory.page_id,
            block_pages,
            locator=locator,
        ),
    )
    if len(blocks) == 1:
        raise ValueError("Notion page has no supported nonempty document content")
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="document_is_notion_page",
        object_kind="document",
        reference_namespace="notion.page.id",
        reference_value=verified_inventory.page_id,
    )
    primary_attributes = (
        ("source_primary_claim_kind", claim.claim_kind),
        ("source_primary_object_kind", claim.object_kind),
        ("source_primary_reference_namespace", claim.reference_namespace),
        ("source_primary_reference_value", claim.reference_value),
        ("source_primary_relationship", claim.relationship),
    )
    occurrence = DocumentOccurrence(
        tenant_id=trusted.tenant_id,
        source_instance_id=trusted.source_instance_id,
        document_key=f"notion:page:{verified_inventory.page_id}",
        revision_key=verified_inventory.revision_key,
        predecessor_revision_key=predecessor_revision_key,
        revision_order=_microseconds(updated_at),
        title=title,
        source_locator=locator,
        mime_type="application/vnd.notion.document",
        source_created_at=created_at,
        source_updated_at=updated_at,
        author_locator=author_locator,
        access=selected.access,
        entitlement=trusted_entitlement,
        raw_content_digest=verified_inventory.inventory_digest,
        blocks=blocks,
        attributes=tuple(
            sorted(
                (
                    ("notion_capture_inventory_digest", verified_inventory.inventory_digest),
                    ("notion_page_id", verified_inventory.page_id),
                    *primary_attributes,
                )
            )
        ),
    )
    return NotionDocumentAdaptationV1(
        occurrence=occurrence,
        primary_object_claim=claim,
    )


def _document_blocks(
    page_id: str,
    pages: tuple[NotionResourcePageV1, ...],
    *,
    locator: str,
) -> tuple[DocumentBlock, ...]:
    grouped: dict[str, dict[str | None, NotionResourcePageV1]] = {}
    for page in pages:
        chain = grouped.setdefault(page.resource_id, {})
        if page.request_cursor in chain:
            raise ValueError("Notion block page chain is ambiguous")
        chain[page.request_cursor] = page

    result: list[DocumentBlock] = []

    def visit(parent_id: str, depth: int) -> None:
        resource_id = f"page/{page_id}/depth/{depth}/block/{parent_id}"
        chain = dict(grouped.get(resource_id, {}))
        cursor: str | None = None
        while cursor in chain:
            page = chain.pop(cursor)
            payload = _object(page.raw_response, "block page")
            values = payload.get("results")
            if type(values) is not list:
                raise ValueError("Notion block page results are malformed")
            for value in values:
                if type(value) is not dict:
                    raise ValueError("Notion block is malformed")
                block_id = _string(value.get("id"), "block ID")
                rendered = _render_block(
                    value,
                    parent_id=None if parent_id == page_id else parent_id,
                    locator=f"{locator}#{block_id}",
                )
                if rendered is not None:
                    result.append(rendered)
                has_children = value.get("has_children")
                if type(has_children) is not bool:
                    raise ValueError("Notion block child marker is malformed")
                if has_children:
                    visit(block_id, depth + 1)
            cursor = page.next_cursor
            if cursor is None:
                break
        if chain:
            raise ValueError("Notion block page chain is incomplete")

    visit(page_id, 1)
    return tuple(result)


def _render_block(
    value: dict[str, object],
    *,
    parent_id: str | None,
    locator: str,
) -> DocumentBlock | None:
    block_id = _string(value.get("id"), "block ID")
    block_type = _string(value.get("type"), "block type")
    payload = value.get(block_type)
    if type(payload) is not dict:
        raise ValueError("Notion block payload is malformed")
    kind: DocumentBlockKind
    heading_level: int | None = None
    if block_type.startswith("heading_"):
        suffix = block_type.removeprefix("heading_")
        if suffix not in {"1", "2", "3"}:
            raise ValueError("unsupported Notion heading level")
        kind = DocumentBlockKind.HEADING
        heading_level = min(int(suffix) + 1, 6)
        text = _rich_text(payload.get("rich_text"))
    elif block_type in {"paragraph", "toggle"}:
        kind = DocumentBlockKind.PARAGRAPH
        text = _rich_text(payload.get("rich_text"))
    elif block_type == "child_page":
        kind = DocumentBlockKind.PARAGRAPH
        text = _string(payload.get("title"), "child-page title")
    elif block_type in {"bulleted_list_item", "numbered_list_item", "to_do"}:
        kind = DocumentBlockKind.LIST_ITEM
        text = _rich_text(payload.get("rich_text"))
        if block_type == "to_do" and text:
            text = f"[{'x' if payload.get('checked') is True else ' '}] {text}"
    elif block_type == "table_row":
        cells = payload.get("cells")
        if type(cells) is not list:
            raise ValueError("Notion table row cells are malformed")
        kind = DocumentBlockKind.TABLE
        text = " | ".join(_rich_text(cell) for cell in cells)
    elif block_type in {"code", "quote", "callout"}:
        kind = DocumentBlockKind(block_type)
        text = _rich_text(payload.get("rich_text"))
    elif block_type == "divider":
        kind = DocumentBlockKind.SEPARATOR
        text = ""
    elif block_type in {"table", "column_list", "column", "synced_block"}:
        return None
    else:
        raise ValueError(f"unsupported Notion block type: {block_type}")
    text = unicodedata.normalize("NFC", text).strip()
    if not text and kind is not DocumentBlockKind.SEPARATOR:
        return None
    return DocumentBlock(
        kind=kind,
        text=text,
        native_block_id=block_id,
        parent_native_block_id=parent_id,
        heading_level=heading_level,
        source_locator=locator,
        attributes=(("notion_block_type", block_type),),
    )


def _object(raw: bytes, label: str) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError(f"Notion {label} contains a duplicate field")
            value[key] = item
        return value

    try:
        decoded = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Notion {label} is malformed") from error
    if type(decoded) is not dict:
        raise ValueError(f"Notion {label} is malformed")
    return cast(dict[str, object], decoded)


def _rich_text(value: object) -> str:
    if type(value) is not list:
        raise ValueError("Notion rich text is malformed")
    parts: list[str] = []
    for item in value:
        if type(item) is not dict or type(item.get("plain_text")) is not str:
            raise ValueError("Notion rich text is malformed")
        parts.append(item["plain_text"])
    return "".join(parts)


def _title(metadata: dict[str, object]) -> str | None:
    properties = metadata.get("properties")
    if type(properties) is not dict:
        raise ValueError("Notion page properties are malformed")
    for key in sorted(properties):
        value = properties[key]
        if type(value) is not dict or "title" not in value:
            continue
        title = unicodedata.normalize("NFC", _rich_text(value["title"])).strip()
        if title:
            return title
    return None


def _string(value: object, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise ValueError(f"Notion {label} is malformed")
    return value


def _instant(value: object, label: str) -> datetime:
    raw = _string(value, label)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"Notion {label} is malformed") from error
    if parsed.tzinfo is None:
        raise ValueError(f"Notion {label} is timezone-naive")
    return parsed


def _microseconds(value: datetime) -> int:
    instant = value.astimezone(UTC)
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    delta = instant - epoch
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds
