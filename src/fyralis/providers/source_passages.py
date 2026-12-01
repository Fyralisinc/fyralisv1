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

    def __init__(
        self,
        message: str,
        *,
        choices: tuple[dict[str, str], ...] = (),
        total_matches: int = 0,
    ) -> None:
        super().__init__(message)
        self.choices = choices
        self.total_matches = total_matches
        self.choices_truncated = total_matches > len(choices)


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


def _surface_matches(
    content: str,
    passage: IssuedPassage,
    surface: str,
) -> list[tuple[int, int]]:
    if hashlib.sha256(content.encode()).hexdigest() != passage.source_sha256:
        raise PassageLocationError("source revision changed; refresh the passage")
    if not 0 <= passage.start <= passage.end <= len(content) or not surface.strip():
        raise PassageLocationError("invalid issued passage or empty surface")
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
    return matches


def _mention_choices(
    content: str,
    passage: IssuedPassage,
    surface: str,
    matches: Sequence[tuple[int, int]],
) -> tuple[dict[str, str], ...]:
    """Issue bounded semantic choices; raw positions are bound by the host, not authored."""
    normalized, _, _ = _fold_with_offsets(surface)
    choices = []
    for left, right in matches[:8]:
        identity = f"{passage.handle}:{passage.source_sha256}:{normalized}:{left}:{right}"
        choices.append(
            {
                "choice": f"{passage.handle}/M{hashlib.sha256(identity.encode()).hexdigest()[:16]}",
                "text": content[left:right],
                "context": content[
                    max(passage.start, left - 48) : min(passage.end, right + 48)
                ].strip(),
            }
        )
    return tuple(choices)


def locate_surface(
    content: str,
    passage: IssuedPassage,
    surface: str,
    *,
    occurrence: int | None = None,
    choice: str | None = None,
    support_quotes: Sequence[str] = (),
) -> tuple[int, int]:
    """Resolve an issued mention choice or preserved historical occurrence to a raw span."""
    matches = _surface_matches(content, passage, surface)
    if choice is not None:
        if occurrence is not None:
            raise PassageLocationError("select a mention choice without a legacy occurrence")
        choices = _mention_choices(content, passage, surface, matches)
        for index, item in enumerate(choices):
            if item["choice"] == choice:
                return matches[index]
        raise PassageLocationError(
            "mention choice was not issued for this passage and surface",
            choices=choices,
            total_matches=len(matches),
        )
    if occurrence is not None and occurrence < 1:
        raise PassageLocationError("passage occurrence must be positive")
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
            raise PassageLocationError(
                "surface absent from passage"
                if not matches
                else "surface ambiguous in passage; select an issued occurrence choice "
                "or a unique exact source support excerpt",
                choices=_mention_choices(content, passage, surface, matches),
                total_matches=len(matches),
            )
        return matches[0]
    if occurrence > len(matches):
        raise PassageLocationError("selected occurrence absent from passage")
    return matches[occurrence - 1]


def ambiguous_mention_choices(
    content: str,
    passages: Sequence[IssuedPassage],
    names: Sequence[str],
) -> list[dict[str, object]]:
    """Expose the existing bounded locator choices during authorized name lookup."""
    result: list[dict[str, object]] = []
    for name in dict.fromkeys(names):
        for passage in passages:
            try:
                locate_surface(content, passage, name)
            except PassageLocationError as error:
                if not error.choices:
                    continue
                result.append(
                    {
                        "text": name,
                        "passage": passage.handle,
                        "occurrence_choices": error.choices,
                        "occurrence_choices_truncated": error.choices_truncated,
                    }
                )
    return result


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
