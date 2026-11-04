"""Compile explicit answer support choices into the existing native AnswerSegment."""

from typing import Any

from fyralis.foundation import RunHandle
from fyralis.providers.wire_references import IssuedReferenceError
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunMode,
    SemanticTurnRequest,
)


def current(request: SemanticTurnRequest) -> bool:
    # Unbounded older protocol requests are explicit historical qualification
    # inputs. Current native and bounded product/Goal questions share one wire.
    return request.protocol_version == INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION or (
        request.mode == RunMode.QUESTION and request.max_input_characters is not None
    )


def segment_schema(request: SemanticTurnRequest, evidence_tokens: list[str]) -> dict[str, Any]:
    versions = sorted({
        entry.entry_version_id for state in request.object_local_states for entry in state.entries
        if entry.entry_version_id is not None
    })
    properties: dict[str, Any] = {
        "text": {"type": "string", "minLength": 1}, "factual": {"type": "boolean"},
    }
    if current(request):
        properties["basis"] = {
            "type": "array",
            "items": {"type": "string", "enum": sorted(set((*versions, *evidence_tokens)))},
        }
    else:
        properties.update({
            "state_entry_version_ids": {
                "type": "array", "items": {"type": "string", "enum": versions},
            },
            "citation_handles": {
                "type": "array", "items": {"type": "string", "enum": evidence_tokens},
            },
        })
    return {"type": "object", "additionalProperties": False,
            "properties": properties, "required": list(properties)}


def compile_segment(
    request: SemanticTurnRequest, value: dict[str, Any], evidence: dict[str, RunHandle]
) -> dict[str, Any]:
    if not current(request):
        return value
    if set(value) != {"text", "factual", "basis"}:
        raise ValueError("answer_segment_requires_text_factual_basis")
    basis = value["basis"]
    states = {
        entry.entry_version_id: entry
        for state in request.object_local_states for entry in state.entries
        if entry.entry_version_id is not None
    }
    eligible = tuple(sorted(set((*states, *evidence))))
    if not isinstance(basis, list) or any(not isinstance(ref, str) for ref in basis):
        raise IssuedReferenceError("segments.basis", "Evidence", basis, eligible)
    versions: list[str] = []
    citations: list[str] = []
    for ref in basis:
        if ref in states and ref in evidence:
            raise ValueError("answer_basis_reference_is_ambiguous")
        if ref in states:
            versions.append(ref)
            citations.extend(handle.token for handle in states[ref].supporting_evidence_handles)
        elif ref in evidence:
            citations.append(ref)
        else:
            raise IssuedReferenceError("segments.basis", "Evidence", basis, eligible)
    return {
        "text": value["text"], "factual": value["factual"],
        "state_entry_version_ids": list(dict.fromkeys(versions)),
        "citation_handles": list(dict.fromkeys(citations)),
    }
