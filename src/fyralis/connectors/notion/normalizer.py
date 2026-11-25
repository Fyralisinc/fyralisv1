import json
import unicodedata
from collections import Counter
from datetime import UTC, datetime
from typing import Literal, cast

from fyralis.connectors.runtime import TrialFileCustody, TrialObservationSpool, TrialRawReceiptV1
from fyralis.ingestion import (
    NormalizedObservationV1,
    NotionBlockObservationV1,
    NotionDocumentObservationPayloadV1,
    NotionDocumentObservationPayloadV2,
    RawObjectLineageV1,
    SourceContainerClaimV1,
    TrialSourceAuthorityAssertionV1,
)

from .client import NotionAcquisitionError, notion_configuration_digest_v1
from .types import NotionInstallationConfigV1, NotionNormalizationSummaryV1

NORMALIZER_VERSION = "trial-notion-normalizer-v1"
NORMALIZER_VERSION_V2 = "trial-notion-normalizer-v2"
BlockKind = Literal["heading", "paragraph", "list_item", "table", "code", "quote", "callout"]


def _json(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise NotionAcquisitionError("captured Notion page is malformed") from error
    if type(value) is not dict:
        raise NotionAcquisitionError("captured Notion page is malformed")
    return value


def _string(value: object, label: str) -> str:
    if type(value) is not str or not value:
        raise NotionAcquisitionError(f"captured Notion {label} is malformed")
    return value


def _instant(value: object, label: str) -> datetime:
    raw = _string(value, label)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as error:
        raise NotionAcquisitionError(f"captured Notion {label} is malformed") from error
    if parsed.tzinfo is None:
        raise NotionAcquisitionError(f"captured Notion {label} is timezone-naive")
    return parsed


def _lineage(receipt: TrialRawReceiptV1) -> RawObjectLineageV1:
    return RawObjectLineageV1(
        object_key=receipt.raw_object_key,
        content_digest=receipt.raw_digest,
        content_length=receipt.raw_length,
    )


def _rich_text(value: object) -> str:
    if type(value) is not list:
        return ""
    pieces: list[str] = []
    for item in value:
        if type(item) is not dict or type(item.get("plain_text")) is not str:
            raise NotionAcquisitionError("captured Notion rich text is malformed")
        pieces.append(item["plain_text"])
    return unicodedata.normalize("NFC", "".join(pieces)).strip()


def _title(page: dict[str, object], page_id: str) -> str:
    properties = page.get("properties")
    if type(properties) is dict:
        for value in properties.values():
            if type(value) is not dict:
                continue
            title = value.get("title")
            rendered = _rich_text(title)
            if rendered:
                return rendered
    return page_id


def _render_block(
    value: dict[str, object], parent_id: str | None
) -> NotionBlockObservationV1 | None:
    block_id = _string(value.get("id"), "block ID")
    block_type = _string(value.get("type"), "block type")
    payload = value.get(block_type)
    if type(payload) is not dict:
        return None
    heading_level: int | None = None
    kind: BlockKind
    if block_type.startswith("heading_"):
        try:
            heading_level = int(block_type.removeprefix("heading_"))
        except ValueError:
            return None
        kind = "heading"
        text = _rich_text(payload.get("rich_text"))
    elif block_type in {"paragraph", "toggle", "child_page"}:
        kind = "paragraph"
        text = (
            _string(payload.get("title"), "child-page title")
            if block_type == "child_page"
            else _rich_text(payload.get("rich_text"))
        )
    elif block_type in {"bulleted_list_item", "numbered_list_item", "to_do"}:
        kind = "list_item"
        text = _rich_text(payload.get("rich_text"))
        if block_type == "to_do" and text:
            text = f"[{'x' if payload.get('checked') is True else ' '}] {text}"
    elif block_type == "table_row":
        kind = "table"
        cells = payload.get("cells")
        if type(cells) is not list:
            return None
        text = " | ".join(_rich_text(cell) for cell in cells)
    elif block_type in {"code", "quote", "callout"}:
        kind = cast(BlockKind, block_type)
        text = _rich_text(payload.get("rich_text"))
    else:
        return None
    if not text:
        return None
    return NotionBlockObservationV1(
        block_id=block_id,
        parent_block_id=parent_id,
        kind=kind,
        text=text,
        heading_level=heading_level,
    )


def _reason_counts(reasons: Counter[str]) -> tuple[str, ...]:
    return tuple(f"{reason}:{reasons[reason]}" for reason in sorted(reasons))


def _document_blocks(
    custody: TrialFileCustody,
    *,
    page_id: str,
    page_receipt: TrialRawReceiptV1,
    sealed_resources: set[str],
    max_characters: int,
    max_depth: int,
) -> tuple[
    tuple[NotionBlockObservationV1, ...],
    tuple[RawObjectLineageV1, ...],
    bool,
    Counter[str],
    Counter[str],
]:
    blocks: list[NotionBlockObservationV1] = []
    lineages = {page_receipt.raw_object_key: _lineage(page_receipt)}
    skipped: Counter[str] = Counter()
    truncations: Counter[str] = Counter()
    visited: set[str] = set()
    characters = 0
    truncated = False

    def visit_children(parent_id: str, depth: int) -> None:
        nonlocal characters, truncated
        if truncated:
            return
        if parent_id in visited:
            raise NotionAcquisitionError("captured Notion block graph contains a cycle")
        visited.add(parent_id)
        if f"blocks:{parent_id}" not in sealed_resources:
            raise NotionAcquisitionError("Notion blocks are outside the sealed manifest")
        records = custody.read_resource_pages("notion", f"blocks:{parent_id}")
        if not records:
            raise NotionAcquisitionError("captured Notion block children are incomplete")
        for receipt, raw in records:
            lineages[receipt.raw_object_key] = _lineage(receipt)
            payload = _json(raw)
            results = payload.get("results")
            if type(results) is not list:
                raise NotionAcquisitionError("captured Notion block page is malformed")
            for raw_block in results:
                if type(raw_block) is not dict:
                    raise NotionAcquisitionError("captured Notion block is malformed")
                block = _render_block(raw_block, None if parent_id == page_id else parent_id)
                if block is None:
                    skipped["empty_or_unsupported_block"] += 1
                else:
                    remaining = max_characters - characters
                    if len(block.text) > remaining:
                        text = block.text[:remaining].rstrip()
                        if text:
                            blocks.append(block.model_copy(update={"text": text}))
                        truncations["page_character_bound"] += 1
                        truncated = True
                        break
                    blocks.append(block)
                    characters += len(block.text)
                has_children = raw_block.get("has_children")
                if type(has_children) is not bool:
                    raise NotionAcquisitionError("captured Notion child marker is malformed")
                if has_children:
                    if depth >= max_depth:
                        truncations["block_depth_bound"] += 1
                        truncated = True
                        return
                    else:
                        visit_children(_string(raw_block.get("id"), "block ID"), depth + 1)
                        if truncated:
                            break
            if truncated:
                break

    visit_children(page_id, 1)
    return tuple(blocks), tuple(lineages.values()), truncated, skipped, truncations


def normalize_notion_capture_v1(
    custody: TrialFileCustody,
    configuration: NotionInstallationConfigV1,
    spool: TrialObservationSpool,
) -> NotionNormalizationSummaryV1:
    """Historical contract: archive captures remain skipped and document identity unchanged."""
    return _normalize_notion_capture(custody, configuration, spool, lifecycle=False)


def normalize_notion_capture_v2(
    custody: TrialFileCustody,
    configuration: NotionInstallationConfigV1,
    spool: TrialObservationSpool,
) -> NotionNormalizationSummaryV1:
    """Normalize page edits and metadata-only archive events for current imports."""
    return _normalize_notion_capture(custody, configuration, spool, lifecycle=True)


def _normalize_notion_capture(
    custody: TrialFileCustody,
    configuration: NotionInstallationConfigV1,
    spool: TrialObservationSpool,
    *,
    lifecycle: bool,
) -> NotionNormalizationSummaryV1:
    manifest = custody.verify_sealed()
    if manifest.source_type != "notion":
        raise NotionAcquisitionError("sealed capture is not Notion")
    spool.assert_capture(manifest)
    sealed_resources = set(manifest.resource_ids)
    authority = custody.authority()
    if (
        authority.tenant_id != configuration.tenant_id
        or authority.source_instance_id != configuration.source_instance_id
        or authority.connector_installation_id != configuration.connector_installation_id
        or authority.installation_generation != configuration.installation_generation
        or authority.configuration_digest != notion_configuration_digest_v1(configuration)
    ):
        raise NotionAcquisitionError("Notion normalization configuration does not match capture")

    staged = 0
    duplicates = 0
    skipped: Counter[str] = Counter()
    truncations: Counter[str] = Counter()
    for page_id in sorted(configuration.allowed_page_ids):
        if f"page:{page_id}" not in sealed_resources:
            raise NotionAcquisitionError("Notion page is outside the sealed manifest")
        page_records = custody.read_resource_pages("notion", f"page:{page_id}")
        if len(page_records) != 1:
            raise NotionAcquisitionError("captured Notion page metadata is incomplete")
        page_receipt, page_raw = page_records[0]
        page = _json(page_raw)
        if page.get("id") != page_id:
            raise NotionAcquisitionError("captured Notion page ID does not match allowlist")
        archived = page.get("archived", False)
        in_trash = page.get("in_trash", False)
        if type(archived) is not bool or type(in_trash) is not bool:
            raise NotionAcquisitionError("captured Notion page lifecycle state is malformed")
        is_deleted = archived or in_trash
        if is_deleted and not lifecycle:
            skipped["archived_or_trashed_page"] += 1
            continue
        title = _title(page, page_id)
        created_at = _instant(page.get("created_time"), "created time")
        updated_at = _instant(page.get("last_edited_time"), "last edited time")
        revision = updated_at.astimezone(UTC).isoformat(timespec="microseconds")
        locator = page.get("url")
        if type(locator) is not str or not locator:
            locator = f"notion://{configuration.expected_workspace_identity}/{page_id}"
        editor = page.get("last_edited_by")
        author = None
        if type(editor) is dict and type(editor.get("id")) is str:
            author = f"notion:user:{editor['id']}"

        blocks: tuple[NotionBlockObservationV1, ...]
        lineages: tuple[RawObjectLineageV1, ...]
        if is_deleted:
            blocks = ()
            lineages = (_lineage(page_receipt),)
            truncated = False
        else:
            blocks, lineages, truncated, block_skips, block_truncations = _document_blocks(
                custody,
                page_id=page_id,
                page_receipt=page_receipt,
                sealed_resources=sealed_resources,
                max_characters=configuration.limits.max_characters_per_page,
                max_depth=configuration.limits.max_depth,
            )
            skipped.update(block_skips)
            truncations.update(block_truncations)
        if not blocks and not is_deleted:
            skipped["empty_page"] += 1
            continue
        value = NormalizedObservationV1(
            source_type="notion",
            authority_assertion=TrialSourceAuthorityAssertionV1(
                tenant_id=configuration.tenant_id,
                source_instance_id=configuration.source_instance_id,
                connector_installation_id=configuration.connector_installation_id,
                installation_generation=configuration.installation_generation,
            ),
            provider_item_id=page_id,
            provider_revision_id=revision,
            immutable_event_id=f"notion:{page_id}:{revision}",
            payload=(
                NotionDocumentObservationPayloadV2(
                    page_id=page_id,
                    title=title,
                    blocks=blocks,
                    truncated=truncated,
                    is_deleted=is_deleted,
                )
                if lifecycle
                else NotionDocumentObservationPayloadV1(
                    page_id=page_id,
                    title=title,
                    blocks=blocks,
                    truncated=truncated,
                )
            ),
            source_created_at=created_at,
            source_updated_at=updated_at,
            author_locator=author,
            source_locator=locator,
            container_claim=SourceContainerClaimV1(
                reference_namespace="notion.page.id",
                reference_value=page_id,
                display_name=title,
                object_kind="document",
            ),
            attributes=(("notion_page_id", page_id),),
            raw_objects=lineages,
            normalizer_version=NORMALIZER_VERSION_V2 if lifecycle else NORMALIZER_VERSION,
        )
        if spool.stage(value):
            staged += 1
        else:
            duplicates += 1
    return NotionNormalizationSummaryV1(
        staged=staged,
        duplicates=duplicates,
        skip_reasons=_reason_counts(skipped),
        truncation_reasons=_reason_counts(truncations),
    )
