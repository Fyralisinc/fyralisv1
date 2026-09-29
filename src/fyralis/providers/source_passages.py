"""Stable, source-local selectors for text already delivered to a model."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

from fyralis.providers.evidence_navigation import _boundaries


class PassageLocationError(ValueError):
    """The selected passage cannot identify one explicit source occurrence."""


@dataclass(frozen=True)
class IssuedPassage:
    handle: str
    source_sha256: str
    start: int
    end: int

    def card(self, content: str) -> dict[str, str | int]:
        return {
            "handle": self.handle,
            "start": self.start,
            "end": self.end,
            "preview": content[self.start : self.end].strip()[:80],
        }


def issue_passages(
    source: str,
    content: str,
    *,
    target_size: int = 3500,
    start: int = 0,
    end: int | None = None,
) -> tuple[IssuedPassage, ...]:
    """Index exactly the delivered range, preserving offsets in the raw source."""
    if not source or target_size < 128:
        raise ValueError("invalid passage source or target size")
    last = len(content) if end is None else end
    if not 0 <= start <= last <= len(content):
        raise ValueError("invalid delivered source range")
    range_start = start
    delivered = content[range_start:last]
    boundaries = _boundaries(delivered)
    spans: list[tuple[int, int]] = []
    start = 0
    for index, end in enumerate(boundaries[1:], 1):
        if end - start > target_size and start < end:
            prior = boundaries[index - 1]
            if prior > start:
                spans.append((start, prior))
                start = prior
        while end - start > target_size:
            split = start + target_size
            # Prefer a word boundary, but never leave an oversized paragraph unsplit.
            match = list(re.finditer(r"\s+", delivered[start:split]))
            if match and match[-1].end() > target_size // 2:
                split = start + match[-1].end()
            spans.append((start, split))
            start = split
    if start < len(delivered) or not spans:
        spans.append((start, len(delivered)))
    digest = hashlib.sha256(content.encode()).hexdigest()
    return tuple(
        IssuedPassage(f"{source}/P{index}", digest, left + range_start, right + range_start)
        for index, (left, right) in enumerate(spans, 1)
    )


def _fold_with_offsets(value: str) -> tuple[str, tuple[int, ...], tuple[int, ...]]:
    folded: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    index = 0
    while index < len(value):
        end = index + 1
        while end < len(value) and unicodedata.combining(value[end]):
            end += 1
        for normalized in unicodedata.normalize("NFKC", value[index:end]).casefold():
            folded.append(normalized)
            starts.append(index)
            ends.append(end)
        index = end
    return "".join(folded), tuple(starts), tuple(ends)


def _word(character: str) -> bool:
    return character.isalnum() or character == "_"


def _display_with_raw_offsets(value: str) -> tuple[str, tuple[int, ...]]:
    """Render inline link labels while keeping each displayed character's raw offset."""
    display: list[str] = []
    offsets: list[int] = []
    previous = 0
    links = re.finditer(
        r"\[([^\[\]\n]+)\]\((?:https?://|/)[^)\n]+\)"
        r"|\[(https?://[^|\]\n]+)\|\2\|smart-link\]",
        value,
    )
    for link in links:
        display.extend(value[previous : link.start()])
        offsets.extend(range(previous, link.start()))
        group = 1 if link.group(1) is not None else 2
        display.extend(link.group(group))
        offsets.extend(range(link.start(group), link.end(group)))
        previous = link.end()
    display.extend(value[previous:])
    offsets.extend(range(previous, len(value)))
    return "".join(display), tuple(offsets)


def locate_surface(
    content: str,
    passage: IssuedPassage,
    surface: str,
    *,
    occurrence: int | None = None,
    support_quotes: Sequence[str] = (),
) -> tuple[int, int]:
    """Return one raw whole-mention span inside an issued passage.

    Normalization can change character count, so the returned offsets always index the
    original source. Explicit occurrence is local to the selected passage.
    """
    if hashlib.sha256(content.encode()).hexdigest() != passage.source_sha256:
        raise PassageLocationError("source revision changed; refresh the passage")
    if not 0 <= passage.start <= passage.end <= len(content) or not surface.strip():
        raise PassageLocationError("invalid issued passage or empty surface")
    if occurrence is not None and occurrence < 1:
        raise PassageLocationError("passage occurrence must be positive")
    raw = content[passage.start : passage.end]
    display, display_offsets = _display_with_raw_offsets(raw)
    folded, starts, ends = _fold_with_offsets(display)
    needle, _, _ = _fold_with_offsets(surface)
    if not needle:
        raise PassageLocationError("empty normalized surface")
    matches: list[tuple[int, int]] = []
    cursor = 0
    while (index := folded.find(needle, cursor)) >= 0:
        cursor = index + 1
        last = index + len(needle) - 1
        if (index and starts[index] == starts[index - 1]) or (
            last + 1 < len(starts) and starts[last] == starts[last + 1]
        ):
            continue
        start = starts[index]
        end = ends[last]
        if (start and _word(display[start - 1]) and _word(display[start])) or (
            end < len(display) and _word(display[end - 1]) and _word(display[end])
        ):
            continue
        span = (
            passage.start + display_offsets[start],
            passage.start + display_offsets[end - 1] + 1,
        )
        if not matches or matches[-1] != span:
            matches.append(span)
    if occurrence is None and len(matches) > 1:
        # An existing source support excerpt can identify one of several exact
        # mentions without asking the model to count occurrences. It is only a
        # locator hint: altered, repeated or broad excerpts cannot choose one.
        hinted: set[tuple[int, int]] = set()
        for quote in support_quotes:
            if not quote:
                continue
            left = content.find(quote, passage.start, passage.end)
            if left < 0 or content.find(quote, left + 1, passage.end) >= 0:
                continue
            within = [span for span in matches if left <= span[0] and span[1] <= left + len(quote)]
            if len(within) == 1:
                hinted.add(within[0])
        if len(hinted) == 1:
            return next(iter(hinted))
    if occurrence is None:
        if len(matches) != 1:
            snippets = []
            for index, (left, right) in enumerate(matches[:8], 1):
                snippet = content[
                    max(passage.start, left - 32) : min(passage.end, right + 32)
                ].strip()
                snippets.append(f"{index}: {snippet!r}")
            options = "; ".join(snippets)
            raise PassageLocationError(
                "surface absent from passage"
                if not matches
                else f"surface ambiguous in passage; choose occurrence 1..{len(matches)}"
                + (f"; options: {options}" if options else "")
            )
        return matches[0]
    if occurrence > len(matches):
        raise PassageLocationError("selected occurrence absent from passage")
    return matches[occurrence - 1]


def locate_supported_surface(
    content: str,
    passages: Sequence[IssuedPassage],
    surface: str,
    support_quotes: Sequence[str],
) -> tuple[int, int] | None:
    """Use a unique exact source excerpt to select one delivered mention.

    The excerpt is a location hint, not a new source or semantic authority. A
    repeated or altered excerpt cannot resolve a passage or occurrence.
    """
    hinted: set[tuple[int, int]] = set()
    for quote in support_quotes:
        if not quote:
            continue
        placements: list[tuple[int, int]] = []
        for passage in passages:
            if hashlib.sha256(content.encode()).hexdigest() != passage.source_sha256:
                raise PassageLocationError("source revision changed; refresh the passage")
            left = content.find(quote, passage.start, passage.end)
            while left >= 0:
                placements.append((left, left + len(quote)))
                left = content.find(quote, left + 1, passage.end)
        if len(placements) != 1:
            continue
        left, right = placements[0]
        excerpt = IssuedPassage("support", passages[0].source_sha256, left, right)
        try:
            hinted.add(locate_surface(content, excerpt, surface))
        except PassageLocationError:
            continue
    if len(hinted) > 1:
        raise PassageLocationError("source support excerpts select conflicting mentions")
    return next(iter(hinted)) if hinted else None
