"""Native delivery of source previews and exact, authorized range reads.

Canonical Evidence is never shortened. This session projects only the provider wire view.
"""

from __future__ import annotations

import copy
import hashlib
import math
import re
from collections.abc import Callable
from itertools import pairwise
from typing import Any

GUIDANCE = """
SELECTIVE SOURCE READING
Long newly discovered Evidence may have content=null, partial_view=true and navigation instead of
full text. Previews locate possible matches; they are not complete source readings or proof that
other parts contain no answer. Search includes source_reads with complete passages as support.
For more
context, call read_evidence with reads:
[{evidence:<handle>,start:<original character offset>,end:<exclusive offset>}]. Batch independent
reads. Offsets are Unicode characters, not bytes. Use navigation.match_locations to choose ranges;
Reads expand to complete stored paragraphs (lines when no paragraph separators exist). Results
report requested and delivered offsets plus continuation ranges. A source section can itself be
incomplete. Follow the surrounding exchange when a question, conditional or reply is unresolved;
do not declare the answer missing just because it is outside the selected range. Expand with more
ranges, or request start:0,end:total_characters for the full record. An end beyond the record is
capped at its actual length. A start at or beyond its length returns end_of_record=true and
no text; this does not mark unread content as read. Copy supplied ranges instead of estimating
offsets. For another document section use read_document_sections. Read
earlier/later material when it can change the interpretation. Results contain passages with original
start/end/text.
Only unread portions are returned; completely repeated ranges return already_read=true.
Cite the existing Evidence handle, grounding claims only in the exact text you actually read.
Original offsets and source digest are saved with the draft for audit; existing record-level basis
handles remain unchanged. A preview is not evidence of approval, completeness or absence.
"""


def _boundaries(content: str) -> list[int]:
    separator = r"\n[ \t]*\n" if re.search(r"\n[ \t]*\n", content) else r"\n"
    return sorted({0, len(content), *(m.end() for m in re.finditer(separator, content))})


def _passage_spans(content: str) -> list[tuple[int, int]]:
    """Keep paragraph/line boundaries, splitting only oversized embedding inputs."""
    boundaries = _boundaries(content)
    spans = []
    for start, end in pairwise(boundaries):
        while end - start > 1600:
            split = content.rfind(" ", start + 800, start + 1600)
            stop = split + 1 if split >= 0 else start + 1600
            if content[start:stop].strip():
                spans.append((start, stop))
            start = stop
        if content[start:end].strip():
            spans.append((start, end))
    grouped: list[tuple[int, int]] = []
    for start, end in spans:
        if grouped and end - grouped[-1][0] <= 1600:
            grouped[-1] = (grouped[-1][0], end)
        else:
            grouped.append((start, end))
    return grouped


def _digest(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


def _goal_basis_handles(payload: dict[str, Any]) -> set[str]:
    # Goal definitions, including history-only definitions, expose Evidence references.
    # Lookup page membership contains only Goal handles, so it grants no further reads.
    return {
        handle
        for field in ("goals", "goal_lookup_definitions")
        for goal in payload.get(field, [])
        for handle in goal.get("basis_evidence", [])
        if isinstance(handle, str)
    }


class EvidenceReadError(ValueError):
    """Safe structured feedback, created only after the source is reauthorized."""

    def __init__(self, feedback: dict[str, Any]) -> None:
        super().__init__(feedback["message"])
        self.feedback = feedback


class EvidenceNavigation:
    def __init__(
        self,
        initial: dict[str, Any],
        current: Callable[[], dict[str, Any]],
        *,
        read_contents: Callable[[tuple[str, ...]], dict[str, str]] | None = None,
        passage_vectors: Callable[[tuple[str, ...]], tuple[tuple[float, ...], ...]] | None = None,
    ) -> None:
        self._current = current
        self._read_contents = read_contents
        self._passage_vectors = passage_vectors
        # Issuance and source metadata only. Every public read fetches fresh authorized text.
        self._issued = {item["handle"]: copy.deepcopy(item) for item in initial.get("evidence", [])}
        self._goal_basis = _goal_basis_handles(initial)
        self._full = {item["handle"] for item in initial.get("evidence", [])}
        self._previewed: dict[str, str] = {}
        self._reads: dict[str, list[tuple[int, int]]] = {}
        self.receipts: list[dict[str, Any]] = []
        self.questions: tuple[str, ...] = ()

    def project(
        self,
        delta: dict[str, Any],
        *,
        prepared: dict[str, Any],
        include_passages: bool = False,
        full_handles: set[str] | None = None,
    ) -> dict[str, Any]:
        result = copy.deepcopy(delta)
        self._issued = {
            item["handle"]: copy.deepcopy(item) for item in prepared.get("evidence", [])
        }
        self._goal_basis = _goal_basis_handles(prepared)
        # A previously issued preview may be unchanged in the ordinary delta. An explicit
        # section read must still deliver its full text before treating it as read.
        upserts = result.get("evidence", {}).get("upsert", [])
        upsert_handles = {item["handle"] for item in upserts}
        for handle in sorted(full_handles or ()):
            if handle not in self._full and handle not in upsert_handles and handle in self._issued:
                result.setdefault("evidence", {}).setdefault("upsert", []).append(
                    copy.deepcopy(self._issued[handle])
                )
        # Explicit document reads deliver full sections, not a ranked preview.
        for item in result.get("evidence", {}).get("upsert", []):
            if item["handle"] in (full_handles or set()):
                self._full.add(item["handle"])
        matches_by_handle = self._rank_passages(result)
        requests = []
        for item in result.get("evidence", {}).get("upsert", []):
            handle = item["handle"]
            content = item.get("content")
            if content is None or handle in self._full:
                continue
            if len(content) <= 2000 and handle not in self._previewed:
                self._full.add(handle)
                continue
            digest = _digest(content)
            if handle in self._previewed and self._previewed[handle] != digest:
                self._reads.pop(handle, None)
            self._previewed[handle] = digest
            # Rankings select useful reading locations, never establish a semantic fact.
            matches = matches_by_handle[handle]
            item.pop(
                "references", None
            )  # Original offsets belong to the full source, not a preview.
            item["content"] = None
            item["partial_view"] = True
            item["navigation"] = {
                "total_characters": len(content),
                "source_sha256": self._previewed[handle],
                "match_locations": [
                    {"start": start, "end": end, "preview": content[start:end][:240]}
                    for start, end in matches
                ],
                "selection": "semantic" if self._passage_vectors and self.questions else "lexical",
                "instruction": "Read useful sections before using this record as support.",
            }
            if include_passages and matches:
                start, end = matches[0]
                requests.append(
                    {
                        "evidence": handle,
                        "start": max(0, start - 500),
                        "end": min(len(content), end + 1000),
                    }
                )
        if requests:
            result["source_reads"] = []
            for offset in range(0, len(requests), 8):
                result["source_reads"].extend(
                    self._read_from_payload(requests[offset : offset + 8], prepared)["reads"]
                )
        return result

    def read(self, reads: list[dict[str, Any]]) -> dict[str, Any]:
        if not 1 <= len(reads) <= 8:
            raise ValueError("read one to eight ranges at a time")
        if self._read_contents is None:
            # Other adapters retain their existing freshly authorized full-view callback.
            prepared = self._current()
        else:
            handles = []
            for query in reads:
                if set(query) != {"evidence", "start", "end"}:
                    raise ValueError("each read requires evidence, start and end")
                handle = query["evidence"]
                if not isinstance(handle, str) or (
                    handle not in self._issued and handle not in self._goal_basis
                ):
                    raise ValueError("Evidence is not currently issued and authorized")
                handles.append(handle)
            unique = tuple(dict.fromkeys(handles))
            contents = self._read_contents(unique)
            if set(contents) != set(unique):
                raise ValueError("Evidence is not currently issued and authorized")
            if any(
                handle in self._issued
                and _digest(contents[handle]) != _digest(self._issued[handle]["content"])
                for handle in unique
            ):
                raise ValueError("Evidence revision changed; refresh context")
            prepared = {
                "evidence": [
                    {**self._issued.get(handle, {"handle": handle}), "content": contents[handle]}
                    for handle in unique
                ]
            }
        return self._read_from_payload(reads, prepared)

    def _rank_passages(self, delta: dict[str, Any]) -> dict[str, list[tuple[int, int]]]:
        candidates: dict[str, tuple[str, list[tuple[int, int]]]] = {}
        texts: list[str] = []
        for item in delta.get("evidence", {}).get("upsert", []):
            content = item.get("content")
            if (
                not content
                or item["handle"] in self._full
                or (len(content) <= 2000 and item["handle"] not in self._previewed)
            ):
                continue
            spans = _passage_spans(content)
            candidates[item["handle"]] = (content, spans)
            texts.extend(content[start:end] for start, end in spans)
        vectors = None
        if self._passage_vectors is not None and self.questions and texts:
            unique = tuple(dict.fromkeys((*self.questions, *texts)))
            raw = self._passage_vectors(unique)
            if len(raw) != len(unique):
                raise ValueError("passage ranking vector count mismatch")
            vectors = {}
            for text, vector in zip(unique, raw, strict=True):
                if len(vector) != 512 or not all(math.isfinite(value) for value in vector):
                    raise ValueError("passage ranking invalid vector")
                norm = math.sqrt(sum(value * value for value in vector))
                if norm == 0:
                    raise ValueError("passage ranking invalid vector")
                vectors[text] = tuple(value / norm for value in vector)
        terms = {t.casefold() for q in self.questions for t in re.findall(r"\w{4,}", q)}
        result = {}
        for handle, (content, spans) in candidates.items():

            def score(span: tuple[int, int], source: str = content) -> float:
                text = source[span[0] : span[1]]
                if vectors is not None:
                    return max(
                        sum(a * b for a, b in zip(vectors[question], vectors[text], strict=True))
                        for question in self.questions
                    )
                return float(len(terms & set(re.findall(r"\w+", text.casefold()))))

            result[handle] = sorted(spans, key=lambda span: (-score(span), span[0]))[:3]
        return result

    def _read_from_payload(
        self, reads: list[dict[str, Any]], prepared: dict[str, Any]
    ) -> dict[str, Any]:
        # Automatic passages belong to the operation that freshly prepared the
        # delta. Reuse that operation's authorized text, never a prior-call cache.
        records = {item["handle"]: item for item in prepared.get("evidence", [])}
        pending = []
        for index, query in enumerate(reads):
            if set(query) != {"evidence", "start", "end"}:
                raise ValueError("each read requires evidence, start and end")
            handle, start, end = query["evidence"], query["start"], query["end"]
            if not isinstance(handle, str) or handle not in records:
                raise ValueError("Evidence is not currently issued and authorized")
            record = records[handle]
            content = record["content"]
            if type(start) is not int or type(end) is not int or start < 0 or end <= start:
                raise EvidenceReadError(
                    {
                        "code": "evidence_range_out_of_bounds"
                        if type(start) is int and type(end) is int
                        else "evidence_range_type_invalid",
                        "path": f"/reads/{index}",
                        "evidence": handle,
                        "requested": {"start": start, "end": end},
                        "total_characters": len(content),
                        "offset_scope": "section" if record.get("document_key") else "record",
                        "section_ordinal": record.get("section_ordinal"),
                        "section_count": record.get("section_count"),
                        "already_fully_delivered": handle in self._full,
                        "message": (
                            "Offsets must be integers with start >= 0 and end > start. "
                            "Reads beyond the section boundary return end_of_record."
                        ),
                        "next_action": (
                            "Use valid section-local offsets. For parent-document "
                            "continuation use read_document_sections when available; "
                            "never use document-wide offsets against a section."
                        ),
                    }
                )
            digest = _digest(content)
            if handle in self._previewed and self._previewed[handle] != digest:
                raise ValueError("Evidence revision changed; refresh context")
            boundaries = _boundaries(content)
            requested = {"start": start, "end": end}
            end = min(end, len(content))
            start = min(start, len(content))
            start = max(b for b in boundaries if b <= start)
            end = min(b for b in boundaries if b >= end)
            pending.append((handle, start, end, record, digest, requested, boundaries))
        results = []
        for handle, start, end, record, digest, requested, boundaries in pending:
            seen = self._reads.setdefault(handle, [])
            already = handle in self._full or any(a <= start and end <= b for a, b in seen)
            result = {
                "evidence": handle,
                "start": start,
                "end": end,
                "requested": requested,
                "continuation": {
                    "before": {
                        "start": max(b for b in boundaries if b <= max(0, start - 1000)),
                        "end": start,
                    }
                    if start
                    else None,
                    "after": {
                        "start": end,
                        "end": min(
                            b for b in boundaries if b >= min(len(record["content"]), end + 1000)
                        ),
                    }
                    if end < len(record["content"])
                    else None,
                },
                "source_sha256": digest,
                "already_read": already,
                "source": {k: v for k, v in record.items() if k not in {"content", "references"}},
            }
            if requested["start"] >= len(record["content"]):
                result.update(
                    end_of_record=True,
                    total_characters=len(record["content"]),
                    already_fully_delivered=handle in self._full,
                    offset_scope="section" if record.get("document_key") else "record",
                    passages=[],
                    next_action=(
                        "This section ends here. Use read_document_sections for surrounding "
                        "document sections; use a supplied in-section range for unread text."
                        if record.get("document_key")
                        else "Record end reached. Use a supplied in-record range for unread text."
                    ),
                )
                results.append(result)
                continue
            if not already:
                cursor = start
                passages = []
                for a, b in seen:
                    if cursor < min(a, end):
                        passages.append(
                            {
                                "start": cursor,
                                "end": min(a, end),
                                "text": record["content"][cursor : min(a, end)],
                            }
                        )
                    cursor = max(cursor, b)
                    if cursor >= end:
                        break
                if cursor < end:
                    passages.append(
                        {"start": cursor, "end": end, "text": record["content"][cursor:end]}
                    )
                result["passages"] = passages
                seen.append((start, end))
                seen.sort()
                merged: list[tuple[int, int]] = []
                for a, b in seen:
                    if merged and a <= merged[-1][1]:
                        merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
                    else:
                        merged.append((a, b))
                self._reads[handle] = merged
                self.receipts.append(
                    {"evidence": handle, "start": start, "end": end, "source_sha256": digest}
                )
            results.append(result)
        return {"reads": results}

    def validate(self, payload: dict[str, Any]) -> tuple[str, ...]:
        # Require intentional reading, not preview-only basis.
        unread = (
            set(self._previewed) - self._full - {h for h, ranges in self._reads.items() if ranges}
        )
        found: set[str] = set()

        def visit(value: Any) -> None:
            if isinstance(value, str) and value in unread:
                found.add(value)
            elif isinstance(value, dict):
                for child in value.values():
                    visit(child)
            elif isinstance(value, (list, tuple)):
                for child in value:
                    visit(child)

        visit(payload)
        return tuple(
            f"Read previewed Evidence {handle} before citing it" for handle in sorted(found)
        )
