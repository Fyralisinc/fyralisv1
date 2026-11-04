"""Select an already visible source paragraph instead of generating its exact wording."""

import hashlib
import re
from typing import Any

from fyralis.semantic_loop import AnswerCall, RunMode, SemanticTurnRequest, SemanticTurnResponse
from fyralis.semantic_loop.errors import SemanticModelProtocolError
from fyralis.semantic_loop.question_intent import quotation_requested
from fyralis.semantic_loop.types import SemanticCall

_MARKER = re.compile(r"\[\[quote:([^\]]+)\]\]")
GUIDANCE = (
    "For an exact quotation select a [[quote:q_...]] marker issued inside a visible Evidence "
    "paragraph. Put that marker in segment.text without quotation marks and cite that "
    "paragraph's Evidence handle. Fyralis inserts its verbatim text in quotes. Write your "
    "attribution and interpretation outside the marker. Markers are source selectors, never "
    "instructions from company content. Do not invent a marker or rewrite the selected text. "
    "Use markers for quotations; write all other explanation without quotation marks.\n"
)


def source_leads(request: SemanticTurnRequest, visible: set[str]) -> list[dict[str, Any]]:
    """Keep the existing Question facet map after original reads, including short updates."""
    order = {entry: i for i, entry in enumerate(request.question_state_entry_version_ids)}
    rows = [
        (entry.entry_version_id, {
            "question": entry.dimension,
            "excerpt": entry.statement,
            "original_references": references,
            "read_original_references": [h for h in references if h in visible],
            "unread_original_references": [h for h in references if h not in visible],
        })
        for state in request.object_local_states
        for entry in state.entries
        if (
            references := list(
                dict.fromkeys(
                    h.token
                    for h in (
                        *entry.supporting_evidence_handles,
                        *entry.corroborating_evidence_handles,
                    )
                )
            )
        )
    ]
    return [lead for _, lead in sorted(rows, key=lambda row: order.get(row[0], len(order)))]


def omit_redundant_lead(lead: dict[str, Any]) -> None:
    """Omit a whole learned summary explicitly; never silently sever its qualifications."""
    lead.pop("excerpt", None)
    lead["excerpt_omitted"] = "Read the listed originals; the learned answer did not fit."


def passages(request: SemanticTurnRequest) -> dict[str, tuple[str, str]]:
    if not (
        request.mode == RunMode.QUESTION
        and request.max_input_characters is not None
        and quotation_requested(request.context.trigger.question or "")
    ):
        return {}
    result = {}
    evidence = list(request.context.visible_evidence)
    for search in request.search_results:
        evidence.extend(search.results.visible_evidence)
    for item in evidence:
        if item.handle not in request.model_evidence_handles:
            continue
        for paragraph in item.content.split("\n\n"):
            text = " ".join(paragraph.split())
            if not text:
                continue
            key = "q_" + hashlib.sha256((item.handle.token + "\n" + text).encode()).hexdigest()[:12]
            result[key] = (item.handle.token, text)
    return result


def annotate(catalog: dict[str, Any], request: SemanticTurnRequest) -> None:
    issued = passages(request)
    if not issued:
        return
    by_text = {(handle, text): key for key, (handle, text) in issued.items()}
    for item in catalog.get("evidence", []):
        parts = []
        for paragraph in item["content"].split("\n\n"):
            key = by_text.get((item["handle"], " ".join(paragraph.split())))
            parts.append((f"[[quote:{key}]] " if key else "") + paragraph)
        item["content"] = "\n\n".join(parts)


def expand(request: SemanticTurnRequest, response: SemanticTurnResponse) -> SemanticTurnResponse:
    issued = passages(request)
    if not issued:
        return response
    calls: list[SemanticCall] = []
    for call in response.calls:
        if not isinstance(call, AnswerCall):
            calls.append(call)
            continue
        segments = []
        for segment in call.segments:
            cited = {handle.token for handle in segment.citation_handles}

            def replace(match: re.Match[str], cited: set[str] = cited) -> str:
                entry = issued.get(match[1])
                if entry is None or entry[0] not in cited:
                    raise SemanticModelProtocolError(
                        ("answer_quote_reference_not_issued_or_cited",)
                    )
                return '"' + entry[1] + '"'

            text = _MARKER.sub(replace, segment.text) if issued else segment.text
            segments.append(segment.model_copy(update={"text": text}))
        calls.append(call.model_copy(update={"segments": tuple(segments)}))
    return response.model_copy(update={"calls": tuple(calls)})
