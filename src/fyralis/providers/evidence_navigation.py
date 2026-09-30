"""Native delivery of source previews and exact, authorized range reads.

Canonical Evidence is never shortened. This session projects only the provider wire view.
"""

from __future__ import annotations

import copy
import hashlib
import re
from collections.abc import Callable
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
capped at its actual length; the start must still point inside the authorized record. Read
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


def _digest(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


class EvidenceNavigation:
    def __init__(self, initial: dict[str, Any], current: Callable[[], dict[str, Any]]) -> None:
        self._current = current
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
    ) -> dict[str, Any]:
        result = copy.deepcopy(delta)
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
            # Match locations are navigation hints, not an automatic relevance verdict.
            terms = {t.casefold() for q in self.questions for t in re.findall(r"\w{4,}", q)}
            lines = list(re.finditer(r"[^\n]*(?:\n|$)", content))
            matches = sorted(
                (m for m in lines if m.group()),
                key=lambda m: (
                    -len(terms & set(re.findall(r"\w+", m.group().casefold()))),
                    m.start(),
                ),
            )[:3]
            item.pop(
                "references", None
            )  # Original offsets belong to the full source, not a preview.
            item["content"] = None
            item["partial_view"] = True
            item["navigation"] = {
                "total_characters": len(content),
                "source_sha256": self._previewed[handle],
                "match_locations": [
                    {"start": m.start(), "end": m.end(), "preview": m.group()[:240]}
                    for m in matches
                ],
                "instruction": "Read original ranges before using this record as support.",
            }
            if include_passages and matches:
                best = matches[0]
                requests.append(
                    {
                        "evidence": handle,
                        "start": max(0, best.start() - 500),
                        "end": min(len(content), best.end() + 1000),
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
        # current_turn rechecks access; cached text is not authority.
        return self._read_from_payload(reads, self._current())

    def _read_from_payload(
        self, reads: list[dict[str, Any]], prepared: dict[str, Any]
    ) -> dict[str, Any]:
        # Automatic passages belong to the operation that freshly prepared the
        # delta. Reuse that operation's authorized text, never a prior-call cache.
        records = {item["handle"]: item for item in prepared.get("evidence", [])}
        pending = []
        for query in reads:
            if set(query) != {"evidence", "start", "end"}:
                raise ValueError("each read requires evidence, start and end")
            handle, start, end = query["evidence"], query["start"], query["end"]
            if not isinstance(handle, str) or handle not in records:
                raise ValueError("Evidence is not currently issued and authorized")
            record = records[handle]
            content = record["content"]
            if (
                type(start) is not int
                or type(end) is not int
                or not 0 <= start < len(content)
                or end <= start
            ):
                raise ValueError("invalid original character range")
            digest = _digest(content)
            if handle in self._previewed and self._previewed[handle] != digest:
                raise ValueError("Evidence revision changed; refresh context")
            boundaries = _boundaries(content)
            requested = {"start": start, "end": end}
            end = min(end, len(content))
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
        unread = set(self._previewed) - {h for h, ranges in self._reads.items() if ranges}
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
