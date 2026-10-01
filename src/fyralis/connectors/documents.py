from __future__ import annotations

import hashlib
import json
import unicodedata
from dataclasses import dataclass
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.evidence import (
    DocumentAlignment,
    DocumentBlock,
    DocumentBlockKind,
    DocumentOccurrence,
    DocumentSectionCandidate,
    DocumentSectionKind,
    NormalizedDocumentRevision,
    PriorDocumentSection,
)
from fyralis.foundation import Contract

NonEmpty = Annotated[str, Field(min_length=1)]


class DocumentNormalizationError(ValueError):
    pass


class DocumentNormalizationPolicy(Contract):
    policy_id: NonEmpty = "document-structural-v1"
    target_characters: Annotated[int, Field(ge=256, le=100_000)] = 4_000
    hard_max_characters: Annotated[int, Field(ge=256, le=100_000)] = 8_000
    max_sections: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    stable_native_boundaries: bool = False
    max_native_blocks_per_section: Annotated[int, Field(ge=1, le=1_000)] = 32

    @model_validator(mode="after")
    def sensible_limits(self) -> DocumentNormalizationPolicy:
        if self.target_characters > self.hard_max_characters:
            raise ValueError("document target size cannot exceed its hard maximum")
        if self.stable_native_boundaries and self.policy_id == "document-structural-v1":
            raise ValueError("stable native boundaries require a distinct policy identity")
        return self

    @property
    def digest(self) -> str:
        value = self.model_dump(mode="json")
        if not self.stable_native_boundaries:
            del value["stable_native_boundaries"]
            del value["max_native_blocks_per_section"]
        return _digest(value)


@dataclass(frozen=True)
class _DraftSection:
    heading_path: tuple[str, ...]
    kind: DocumentSectionKind
    body: str
    native_block_ids: tuple[str, ...]
    source_locator: str

    @property
    def content(self) -> str:
        heading = "\n".join(
            f"{'#' * min(index + 1, 6)} {value}" for index, value in enumerate(self.heading_path)
        )
        return f"{heading}\n\n{self.body}" if heading else self.body


def normalize_document(
    occurrence: DocumentOccurrence,
    *,
    prior_sections: tuple[PriorDocumentSection, ...] = (),
    policy: DocumentNormalizationPolicy | None = None,
) -> NormalizedDocumentRevision:
    """Build one deterministic complete structural manifest without model assistance."""

    selected = policy or DocumentNormalizationPolicy()
    if not occurrence.is_complete:
        raise DocumentNormalizationError("incomplete document occurrences cannot be normalized")
    if occurrence.is_deleted:
        return NormalizedDocumentRevision(
            occurrence=occurrence,
            normalizer_policy_id=selected.policy_id,
            normalizer_policy_digest=selected.digest,
            normalized_content_digest=_digest([]),
            sections=(),
            removed_prior_section_keys=tuple(item.section_key for item in prior_sections),
        )

    drafts = _draft_sections(occurrence, selected)
    if len(drafts) > selected.max_sections:
        raise DocumentNormalizationError(
            f"document produced {len(drafts)} sections, exceeding {selected.max_sections}"
        )
    sections, matched = _align_sections(occurrence, drafts, prior_sections)
    normalized_digest = _digest(
        [
            {
                "content": section.content,
                "heading_path": section.heading_path,
                "kind": section.section_kind.value,
                "native_block_ids": section.native_block_ids,
                "ordinal": section.ordinal,
                "section_key": section.section_key,
            }
            for section in sections
        ]
    )
    removed = tuple(
        prior.section_key for prior in prior_sections if prior.section_key not in matched
    )
    return NormalizedDocumentRevision(
        occurrence=occurrence,
        normalizer_policy_id=selected.policy_id,
        normalizer_policy_digest=selected.digest,
        normalized_content_digest=normalized_digest,
        sections=sections,
        removed_prior_section_keys=removed,
    )


def _draft_sections(
    occurrence: DocumentOccurrence,
    policy: DocumentNormalizationPolicy,
) -> tuple[_DraftSection, ...]:
    heading_levels: dict[int, str] = {}
    result: list[_DraftSection] = []
    pending: list[tuple[DocumentBlock, str]] = []
    pending_path: tuple[str, ...] = ()
    pending_kind = DocumentSectionKind.TEXT

    def flush() -> None:
        nonlocal pending, pending_path, pending_kind
        if not pending:
            return
        body = "\n\n".join(text for _, text in pending if text)
        native_ids = tuple(
            block.native_block_id for block, _ in pending if block.native_block_id is not None
        )
        first = pending[0][0]
        result.append(
            _DraftSection(
                heading_path=pending_path,
                kind=pending_kind,
                body=body,
                native_block_ids=native_ids,
                source_locator=_block_locator(occurrence, first),
            )
        )
        pending = []
        pending_kind = DocumentSectionKind.TEXT

    for block in occurrence.blocks:
        if block.kind == DocumentBlockKind.HEADING:
            flush()
            level = block.heading_level
            if level is None:
                raise DocumentNormalizationError("heading block lost its level")
            heading_levels = {key: value for key, value in heading_levels.items() if key < level}
            heading_levels[level] = _normalize_text(block.text).strip()
            pending_path = tuple(heading_levels[key] for key in sorted(heading_levels))
            continue
        text = _normalize_text(block.text).strip()
        if block.kind == DocumentBlockKind.SEPARATOR or not text:
            continue
        if (
            pending
            and policy.stable_native_boundaries
            and (
                len(pending) >= policy.max_native_blocks_per_section
                or _stable_native_boundary(block.native_block_id)
            )
        ):
            flush()
        kind = _section_kind(block)
        rendered_heading = _render_heading(pending_path)
        prefix_length = len(rendered_heading) + (2 if rendered_heading else 0)
        pieces = _split_text(text, max(1, policy.hard_max_characters - prefix_length))
        for piece in pieces:
            projected = _render_length(pending_path, [*(text for _, text in pending), piece])
            incompatible = pending and (kind != pending_kind or kind != DocumentSectionKind.TEXT)
            character_limit = (
                policy.hard_max_characters
                if policy.stable_native_boundaries
                else policy.target_characters
            )
            if pending and (projected > character_limit or incompatible):
                flush()
            pending_path = tuple(heading_levels[key] for key in sorted(heading_levels))
            pending_kind = kind
            pending.append((block, piece))
            if _render_length(pending_path, [piece]) > policy.hard_max_characters:
                raise DocumentNormalizationError("normalizer emitted an over-limit block piece")
            if kind != DocumentSectionKind.TEXT:
                flush()
    flush()
    if not result:
        raise DocumentNormalizationError("document normalization produced no nonempty sections")
    for section in result:
        if len(section.content) > policy.hard_max_characters:
            raise DocumentNormalizationError("normalizer emitted an over-limit section")
    return tuple(result)


def _stable_native_boundary(native_block_id: str | None) -> bool:
    if native_block_id is None:
        return False
    digest = hashlib.sha256(native_block_id.encode()).digest()
    return int.from_bytes(digest[:2], "big") % 128 == 0


def _align_sections(
    occurrence: DocumentOccurrence,
    drafts: tuple[_DraftSection, ...],
    prior_sections: tuple[PriorDocumentSection, ...],
) -> tuple[tuple[DocumentSectionCandidate, ...], frozenset[str]]:
    prior_by_key = {item.section_key: item for item in prior_sections}
    native_to_keys: dict[str, set[str]] = {}
    for prior in prior_sections:
        for native_id in prior.native_block_ids:
            native_to_keys.setdefault(native_id, set()).add(prior.section_key)
    matched: set[str] = set()
    sections: list[DocumentSectionCandidate] = []
    for ordinal, draft in enumerate(drafts, start=1):
        content = draft.content
        content_digest = _digest(content)
        native_candidates = {
            key
            for native_id in draft.native_block_ids
            for key in native_to_keys.get(native_id, set())
            if key not in matched
        }
        exact_candidates = {
            item.section_key
            for item in prior_sections
            if item.section_key not in matched
            and item.content_digest == content_digest
            and item.heading_path == draft.heading_path
        }
        structural_candidates = {
            item.section_key
            for item in prior_sections
            if item.section_key not in matched
            and item.ordinal == ordinal
            and item.heading_path == draft.heading_path
        }
        prior_key: str | None = None
        alignment: DocumentAlignment
        if len(native_candidates) == 1:
            prior_key = next(iter(native_candidates))
            prior = prior_by_key[prior_key]
            alignment = (
                DocumentAlignment.NATIVE_EXACT
                if prior.content_digest == content_digest
                else DocumentAlignment.DETERMINISTIC_STRUCTURAL
            )
        elif len(native_candidates) > 1:
            alignment = DocumentAlignment.AMBIGUOUS_NEW
        elif len(exact_candidates) == 1:
            prior_key = next(iter(exact_candidates))
            alignment = DocumentAlignment.DIGEST_EXACT
        elif len(exact_candidates) > 1:
            alignment = DocumentAlignment.AMBIGUOUS_NEW
        elif len(structural_candidates) == 1:
            prior_key = next(iter(structural_candidates))
            alignment = DocumentAlignment.DETERMINISTIC_STRUCTURAL
        elif len(structural_candidates) > 1:
            alignment = DocumentAlignment.AMBIGUOUS_NEW
        else:
            alignment = DocumentAlignment.NEW
        if prior_key is None:
            section_key = _new_section_key(occurrence, ordinal, draft, content_digest)
        else:
            section_key = prior_key
            matched.add(prior_key)
        sections.append(
            DocumentSectionCandidate(
                section_key=section_key,
                ordinal=ordinal,
                heading_path=draft.heading_path,
                section_kind=draft.kind,
                content=content,
                content_digest=content_digest,
                native_block_ids=draft.native_block_ids,
                source_locator=draft.source_locator,
                alignment=alignment,
                prior_section_key=prior_key,
            )
        )
    return tuple(sections), frozenset(matched)


def _split_text(text: str, limit: int) -> tuple[str, ...]:
    if len(text) <= limit:
        return (text,)
    pieces: list[str] = []
    start = 0
    while len(text) - start > limit:
        window = text[start : start + limit]
        split = max(
            window.rfind("\n"),
            window.rfind(". "),
            window.rfind("! "),
            window.rfind("? "),
            window.rfind(" "),
        )
        if split < max(1, limit // 3):
            split = limit
        elif window[split : split + 2] in {". ", "! ", "? "}:
            split += 1
        piece = text[start : start + split].strip()
        if not piece:
            piece = text[start : start + limit]
            split = limit
        pieces.append(piece)
        start += split
        while start < len(text) and text[start].isspace():
            start += 1
    remaining = text[start:].strip()
    if remaining:
        pieces.append(remaining)
    return tuple(pieces)


def _section_kind(block: DocumentBlock) -> DocumentSectionKind:
    if block.kind == DocumentBlockKind.TABLE:
        return DocumentSectionKind.TABLE
    if block.kind == DocumentBlockKind.CODE:
        return DocumentSectionKind.CODE
    return DocumentSectionKind.TEXT


def _block_locator(occurrence: DocumentOccurrence, block: DocumentBlock) -> str:
    if block.source_locator:
        return block.source_locator
    if block.native_block_id:
        return f"{occurrence.source_locator}#block={block.native_block_id}"
    return occurrence.source_locator


def _new_section_key(
    occurrence: DocumentOccurrence,
    ordinal: int,
    draft: _DraftSection,
    content_digest: str,
) -> str:
    return (
        "sec_"
        + _digest(
            {
                "document_key": occurrence.document_key,
                "revision_key": occurrence.revision_key,
                "ordinal": ordinal,
                "native_block_ids": draft.native_block_ids,
                "content_digest": content_digest,
            }
        )[:24]
    )


def _render_heading(path: tuple[str, ...]) -> str:
    return "\n".join(f"{'#' * min(index + 1, 6)} {value}" for index, value in enumerate(path))


def _render_length(path: tuple[str, ...], bodies: list[str]) -> int:
    heading = _render_heading(path)
    body = "\n\n".join(bodies)
    return len(f"{heading}\n\n{body}" if heading else body)


def _normalize_text(value: str) -> str:
    return unicodedata.normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n"))


def _digest(value: object) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(encoded).hexdigest()
