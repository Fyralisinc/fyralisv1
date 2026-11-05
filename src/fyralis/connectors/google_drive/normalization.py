from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId

from .custody import replay_google_drive_document_custody_v1
from .types import (
    GoogleDriveDocumentCustodyReceiptV1,
    GoogleDriveId,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveRootCustodyReceiptV1,
    NonBlank,
    PositiveInteger,
)

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDriveDocumentNormalizationError(ValueError):
    """Safe failure while interpreting a verified Google Docs structural response."""


class GoogleDocsStructuralNormalizationV1(Contract):
    """Deterministic structure only; this is not an effective-access or Evidence claim."""

    schema_version: Literal["google-docs-structural-normalization-v1"] = (
        "google-docs-structural-normalization-v1"
    )
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    authority_digest: Sha256Hex
    selected_root_file_id: GoogleDriveId
    file_id: GoogleDriveId
    stable_inventory_digest: Sha256Hex
    inventory_digest: Sha256Hex
    root_receipt_digest: Sha256Hex
    document_custody_digest: Sha256Hex
    metadata_digest: Sha256Hex
    document_digest: Sha256Hex
    title: NonBlank
    source_locator: NonBlank
    source_created_at: datetime
    source_updated_at: datetime
    root_access_ceiling: AccessLabel
    blocks: Annotated[tuple[DocumentBlock, ...], Field(min_length=1)]
    structural_content_digest: Sha256Hex
    normalization_digest: Sha256Hex

    @model_validator(mode="after")
    def digest_and_tenant_are_coherent(self) -> GoogleDocsStructuralNormalizationV1:
        if self.root_access_ceiling.tenant_id != self.tenant_id:
            raise ValueError("Google Docs structural access ceiling tenant does not match")
        if self.source_created_at.tzinfo is None or self.source_updated_at.tzinfo is None:
            raise ValueError("Google Docs structural timestamps must be timezone-aware")
        if not self.title.strip() or not self.source_locator.strip():
            raise ValueError("Google Docs structural identity cannot be blank")
        if self.structural_content_digest != _structural_content_digest(self.title, self.blocks):
            raise ValueError("Google Docs structural content digest does not match")
        if self.normalization_digest != _normalization_digest(self):
            raise ValueError("Google Docs structural normalization digest does not match")
        return self


def normalize_google_drive_document_custody_v1(
    receipt: GoogleDriveDocumentCustodyReceiptV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: object,
) -> GoogleDocsStructuralNormalizationV1:
    """Replay exact custody, then interpret only the supported Google Docs structure."""
    if type(receipt) is not GoogleDriveDocumentCustodyReceiptV1:
        raise TypeError("Google Docs normalizer requires an exact document custody receipt")
    if type(root_receipt) is not GoogleDriveRootCustodyReceiptV1:
        raise TypeError("Google Docs normalizer requires an exact root custody receipt")
    if type(authority) is not GoogleDriveInstallationAuthorityV1:
        raise TypeError("Google Docs normalizer requires exact installation authority")
    read = replay_google_drive_document_custody_v1(
        receipt, root_receipt, authority, objects=objects
    )
    root = next(
        (
            selected
            for selected in authority.selected_roots
            if selected.root_file_id == receipt.selected_root_file_id
        ),
        None,
    )
    if root is None:
        raise GoogleDriveDocumentNormalizationError(
            "Google Docs structural receipt is outside selected roots"
        )
    metadata = read.metadata
    document = read.document
    title = _text(document.get("title"), "document title")
    created_at = _instant(metadata.get("createdTime"), "created time")
    updated_at = _instant(metadata.get("modifiedTime"), "modified time")
    locator = f"https://docs.google.com/document/d/{receipt.file_id}/edit"
    blocks: list[DocumentBlock] = [
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=title,
            native_block_id=f"google-docs:document:{receipt.file_id}:title",
            heading_level=1,
            source_locator=locator,
        )
    ]
    tabs = document.get("tabs")
    if type(tabs) is not list or not tabs:
        raise GoogleDriveDocumentNormalizationError("Google Docs document has no tabs")
    seen_tab_ids: set[str] = set()
    for tab in tabs:
        _append_tab_blocks(tab, blocks, locator, seen_tab_ids, depth=0)
    if len(blocks) == 1:
        raise GoogleDriveDocumentNormalizationError(
            "Google Docs document has no supported nonempty content"
        )
    document_custody_digest = _contract_digest(receipt)
    structural_content_digest = _structural_content_digest(title, tuple(blocks))
    provisional = GoogleDocsStructuralNormalizationV1.model_construct(
        tenant_id=receipt.tenant_id,
        source_instance_id=receipt.source_instance_id,
        connector_installation_id=receipt.connector_installation_id,
        installation_generation=receipt.installation_generation,
        authority_digest=receipt.authority_digest,
        selected_root_file_id=receipt.selected_root_file_id,
        file_id=receipt.file_id,
        stable_inventory_digest=receipt.stable_inventory_digest,
        inventory_digest=receipt.inventory_digest,
        root_receipt_digest=receipt.root_receipt_digest,
        document_custody_digest=document_custody_digest,
        metadata_digest=receipt.metadata_digest,
        document_digest=receipt.document.page_digest,
        title=title,
        source_locator=locator,
        source_created_at=created_at,
        source_updated_at=updated_at,
        root_access_ceiling=root.access_ceiling,
        blocks=tuple(blocks),
        structural_content_digest=structural_content_digest,
        normalization_digest="0" * 64,
    )
    return GoogleDocsStructuralNormalizationV1(
        tenant_id=receipt.tenant_id,
        source_instance_id=receipt.source_instance_id,
        connector_installation_id=receipt.connector_installation_id,
        installation_generation=receipt.installation_generation,
        authority_digest=receipt.authority_digest,
        selected_root_file_id=receipt.selected_root_file_id,
        file_id=receipt.file_id,
        stable_inventory_digest=receipt.stable_inventory_digest,
        inventory_digest=receipt.inventory_digest,
        root_receipt_digest=receipt.root_receipt_digest,
        document_custody_digest=document_custody_digest,
        metadata_digest=receipt.metadata_digest,
        document_digest=receipt.document.page_digest,
        title=title,
        source_locator=locator,
        source_created_at=created_at,
        source_updated_at=updated_at,
        root_access_ceiling=root.access_ceiling,
        blocks=tuple(blocks),
        structural_content_digest=structural_content_digest,
        normalization_digest=_normalization_digest(provisional),
    )


def _append_tab_blocks(
    raw_tab: object,
    blocks: list[DocumentBlock],
    locator: str,
    seen_tab_ids: set[str],
    *,
    depth: int,
) -> None:
    tab = _object(raw_tab, "tab")
    properties = _object(tab.get("tabProperties"), "tab properties")
    tab_id = _text(properties.get("tabId"), "tab ID")
    if tab_id in seen_tab_ids:
        raise GoogleDriveDocumentNormalizationError("Google Docs tab identity is duplicated")
    seen_tab_ids.add(tab_id)
    tab_locator = f"{locator}?tab={tab_id}"
    tab_title = properties.get("title")
    if type(tab_title) is str and tab_title.strip():
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind.HEADING,
                text=_normalize_text(tab_title),
                native_block_id=f"google-docs:tab:{tab_id}:title",
                heading_level=min(depth + 2, 6),
                source_locator=tab_locator,
            )
        )
    document_tab = _object(tab.get("documentTab"), "document tab")
    for field in ("headers", "footers", "footnotes"):
        value = document_tab.get(field)
        if value not in (None, {}, []):
            raise GoogleDriveDocumentNormalizationError(
                f"Google Docs {field} content is not supported"
            )
    body = _object(document_tab.get("body"), "document body")
    content = body.get("content", [])
    if type(content) is not list:
        raise GoogleDriveDocumentNormalizationError("Google Docs body content is malformed")
    seen_ranges: set[tuple[int, int]] = set()
    for index, element in enumerate(content):
        structural = _object(element, "structural element")
        start, end = _range(
            structural,
            allow_omitted_zero_start=index == 0 and "sectionBreak" in structural,
        )
        native_range = (start, end)
        if native_range in seen_ranges:
            raise GoogleDriveDocumentNormalizationError("Google Docs duplicate structural range")
        seen_ranges.add(native_range)
        source_locator = f"{tab_locator}#range={start}-{end}"
        native_id = f"google-docs:tab:{tab_id}:range:{start}-{end}"
        semantic_keys = set(structural) - {"startIndex", "endIndex"}
        if semantic_keys == {"sectionBreak"}:
            continue
        if semantic_keys == {"paragraph"}:
            block = _paragraph_block(
                structural["paragraph"], native_id=native_id, source_locator=source_locator
            )
            if block is not None:
                blocks.append(block)
            continue
        if semantic_keys == {"table"}:
            blocks.append(
                DocumentBlock(
                    kind=DocumentBlockKind.TABLE,
                    text=_table_text(structural["table"]),
                    native_block_id=native_id,
                    source_locator=source_locator,
                )
            )
            continue
        if semantic_keys == {"tableOfContents"}:
            text = _structure_text(
                _object(structural["tableOfContents"], "table of contents").get("content")
            )
            if text.strip():
                blocks.append(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        text=text,
                        native_block_id=native_id,
                        source_locator=source_locator,
                        attributes=(("google_docs_structure", "table_of_contents"),),
                    )
                )
            continue
        raise GoogleDriveDocumentNormalizationError(
            "Google Docs structural element kind is not supported"
        )
    child_tabs = tab.get("childTabs", [])
    if type(child_tabs) is not list:
        raise GoogleDriveDocumentNormalizationError("Google Docs child tabs are malformed")
    for child in child_tabs:
        _append_tab_blocks(child, blocks, locator, seen_tab_ids, depth=depth + 1)


def _paragraph_block(raw: object, *, native_id: str, source_locator: str) -> DocumentBlock | None:
    paragraph = _object(raw, "paragraph")
    elements = paragraph.get("elements", [])
    if type(elements) is not list:
        raise GoogleDriveDocumentNormalizationError("Google Docs paragraph elements are malformed")
    pieces: list[str] = []
    for raw_element in elements:
        element = _object(raw_element, "paragraph element")
        semantic_keys = set(element) - {"startIndex", "endIndex"}
        if semantic_keys != {"textRun"}:
            kind = next(iter(sorted(semantic_keys)), "unknown")
            raise GoogleDriveDocumentNormalizationError(
                f"Google Docs paragraph element {kind} is not supported"
            )
        text_run = _object(element["textRun"], "text run")
        content = text_run.get("content")
        if type(content) is not str:
            raise GoogleDriveDocumentNormalizationError("Google Docs text run is malformed")
        pieces.append(content)
    text = _normalize_text("".join(pieces).rstrip("\n"))
    if not text.strip():
        return None
    bullet = paragraph.get("bullet")
    if bullet is not None:
        bullet_value = _object(bullet, "bullet")
        list_id = _text(bullet_value.get("listId"), "list ID")
        nesting = bullet_value.get("nestingLevel", 0)
        if type(nesting) is not int or nesting < 0:
            raise GoogleDriveDocumentNormalizationError(
                "Google Docs bullet nesting level is malformed"
            )
        return DocumentBlock(
            kind=DocumentBlockKind.LIST_ITEM,
            text=text,
            native_block_id=native_id,
            source_locator=source_locator,
            attributes=(
                ("google_docs_list_id", list_id),
                ("google_docs_nesting_level", str(nesting)),
            ),
        )
    style = paragraph.get("paragraphStyle", {})
    style_value = _object(style, "paragraph style")
    named_style = style_value.get("namedStyleType")
    heading_level = _heading_level(named_style)
    if heading_level is not None:
        return DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=text,
            native_block_id=native_id,
            heading_level=heading_level,
            source_locator=source_locator,
        )
    return DocumentBlock(
        kind=DocumentBlockKind.PARAGRAPH,
        text=text,
        native_block_id=native_id,
        source_locator=source_locator,
    )


def _table_text(raw: object) -> str:
    table = _object(raw, "table")
    rows = table.get("tableRows")
    if type(rows) is not list or not rows:
        raise GoogleDriveDocumentNormalizationError("Google Docs table rows are malformed")
    rendered_rows: list[str] = []
    width: int | None = None
    for raw_row in rows:
        row = _object(raw_row, "table row")
        cells = row.get("tableCells")
        if type(cells) is not list or not cells:
            raise GoogleDriveDocumentNormalizationError("Google Docs table cells are malformed")
        if width is None:
            width = len(cells)
        elif len(cells) != width:
            raise GoogleDriveDocumentNormalizationError("Google Docs table width is inconsistent")
        rendered_rows.append(
            "\t".join(_structure_text(_object(cell, "table cell").get("content")) for cell in cells)
        )
    text = "\n".join(rendered_rows)
    if not text.strip():
        raise GoogleDriveDocumentNormalizationError("Google Docs table has no text content")
    return text


def _structure_text(raw: object) -> str:
    if type(raw) is not list:
        raise GoogleDriveDocumentNormalizationError("Google Docs nested content is malformed")
    parts: list[str] = []
    for raw_element in raw:
        element = _object(raw_element, "nested structural element")
        semantic_keys = set(element) - {"startIndex", "endIndex"}
        if semantic_keys != {"paragraph"}:
            raise GoogleDriveDocumentNormalizationError(
                "Google Docs nested structural element is not supported"
            )
        block = _paragraph_block(element["paragraph"], native_id="nested", source_locator="nested")
        if block is not None:
            parts.append(block.text)
    return "\n".join(parts)


def _heading_level(value: object) -> int | None:
    if value == "TITLE":
        return 1
    if value == "SUBTITLE":
        return 2
    if type(value) is str and value.startswith("HEADING_"):
        suffix = value.removeprefix("HEADING_")
        if suffix in {"1", "2", "3", "4", "5", "6"}:
            return int(suffix)
    return None


def _range(
    value: dict[str, object], *, allow_omitted_zero_start: bool = False
) -> tuple[int, int]:
    start = (
        0
        if allow_omitted_zero_start and "startIndex" not in value
        else value.get("startIndex")
    )
    end = value.get("endIndex")
    if type(start) is not int or type(end) is not int or start < 0 or end <= start:
        raise GoogleDriveDocumentNormalizationError("Google Docs structural range is malformed")
    return start, end


def _instant(value: object, label: str) -> datetime:
    if type(value) is not str:
        raise GoogleDriveDocumentNormalizationError(f"Google Docs {label} is malformed")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise GoogleDriveDocumentNormalizationError(f"Google Docs {label} is malformed") from error
    if result.tzinfo is None:
        raise GoogleDriveDocumentNormalizationError(f"Google Docs {label} is malformed")
    return result


def _text(value: object, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise GoogleDriveDocumentNormalizationError(f"Google Docs {label} is malformed")
    return _normalize_text(value)


def _normalize_text(value: str) -> str:
    return unicodedata.normalize("NFC", value)


def _object(value: object, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise GoogleDriveDocumentNormalizationError(f"Google Docs {label} is malformed")
    return value


def _contract_digest(value: Contract) -> str:
    return hashlib.sha256(
        json.dumps(
            value.model_dump(mode="json"),
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def _normalization_digest(value: GoogleDocsStructuralNormalizationV1) -> str:
    payload = value.model_dump(mode="json", exclude={"normalization_digest"})
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _structural_content_digest(title: str, blocks: tuple[DocumentBlock, ...]) -> str:
    payload = {
        "blocks": [block.model_dump(mode="json") for block in blocks],
        "title": title,
    }
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
