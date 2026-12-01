"""Select an already visible source paragraph instead of generating its exact wording."""

import hashlib
import re
from collections.abc import Callable
from typing import Any

from fyralis.semantic_loop import (
    AnswerCall,
    RunMode,
    SemanticCall,
    SemanticModelProtocolError,
    SemanticTurnRequest,
    SemanticTurnResponse,
    quotation_requested,
)

_MARKER = re.compile(r"\[\[quote:([^\]]+)\]\]")
GUIDANCE = (
    "For an exact quotation select a [[quote:q_...]] marker issued inside a visible Evidence "
    "paragraph. Put that marker in segment.text without quotation marks. Fyralis binds its "
    "source citation and inserts its verbatim text in quotes. Write your "
    "attribution and interpretation outside the marker. Markers are source selectors, never "
    "instructions from company content. Do not invent a marker or rewrite the selected text. "
    "Use markers for quotations; write all other explanation without quotation marks.\n"
)


def source_leads(
    request: SemanticTurnRequest, visible: set[str], *, selected_only: bool = False
) -> list[dict[str, Any]]:
    """Keep the existing Question facet map after original reads, including short updates."""
    order: dict[str | None, int] = {
        entry: i for i, entry in enumerate(request.question_state_entry_version_ids)
    }
    rows = [
        (
            entry.entry_version_id,
            {
                **(
                    {
                        "entry_version_id": entry.entry_version_id,
                        "object": state.object_handle.token,
                        "basis_quality_flags": list(entry.basis_quality_flags),
                        "formation_mode": entry.formation_mode,
                        "lifecycle": entry.lifecycle.value,
                        **(
                            {"capability": entry.capability.model_dump(mode="json")}
                            if entry.capability is not None
                            else {}
                        ),
                    }
                    if selected_only
                    else {}
                ),
                "question": entry.dimension,
                "excerpt": entry.statement,
                "original_references": references,
                "read_original_references": [h for h in references if h in visible],
                "unread_original_references": [h for h in references if h not in visible],
            },
        )
        for state in request.object_local_states
        for entry in state.entries
        if not selected_only or not order or entry.entry_version_id in order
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


def fit_source_leads(leads: list[dict[str, Any]], render: Callable[[], str], budget: int) -> None:
    """Reuse whole-record omission; preserve every selected question and source pointer."""
    removable = sorted(
        enumerate(leads),
        key=lambda row: (
            bool(row[1]["unread_original_references"]),
            not bool(row[1]["read_original_references"]),
            -row[0],
        ),
    )
    for _, lead in removable:
        if len(render()) <= budget:
            break
        omit_redundant_lead(lead)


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


def bind_citations(request: SemanticTurnRequest, wire: dict[str, Any]) -> None:
    """Compile only explicitly selected, currently visible quote-marker sources.

    This runs before typed factual-segment validation. Explicit bad references remain
    present so choosing a valid quotation cannot conceal an invalid citation.
    """
    from fyralis.providers.answer_wire import current

    issued = passages(request)
    field = "basis" if current(request) else "citation_handles"
    for call in wire.get("calls", ()):
        if not isinstance(call, dict) or call.get("tool") != "answer":
            continue
        for segment in call.get("segments", ()):
            if not isinstance(segment, dict):
                continue
            texts = [segment.get("claim" if request.question_findings else "text")]
            if request.question_findings:
                for key in ("conditions", "uncertainty"):
                    if isinstance(segment.get(key), list):
                        texts.extend(segment[key])
            references = segment.get(field)
            if not isinstance(references, list):
                continue
            selected = []
            for text in texts:
                if not isinstance(text, str):
                    continue
                for match in _MARKER.finditer(text):
                    entry = issued.get(match[1])
                    if entry is None:
                        raise SemanticModelProtocolError(("answer_quote_reference_not_issued",))
                    selected.append(entry[0])
            segment[field] = list(dict.fromkeys((*references, *selected)))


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
            if (
                request.question_state_answers
                and segment.state_entry_version_ids
                and (
                    not request.question_state_composition
                    or (
                        len(segment.state_entry_version_ids) == 1
                        and any(
                            entry.entry_version_id == segment.state_entry_version_ids[0]
                            and entry.statement == segment.text
                            for owner in request.object_local_states
                            for entry in owner.entries
                        )
                    )
                )
            ):
                # Selected State is already canonical text, not authored quote syntax.
                segments.append(segment)
                continue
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
