import hashlib
import json
from typing import Any

from pydantic import BaseModel

from fyralis.retrieval import ContextBundle, SearchResultBundle
from fyralis.semantic_loop.types import (
    SemanticExecutionConfig,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
)


def digest(value: Any) -> str:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def semantic_request_digest(request: SemanticRunRequest) -> str:
    return digest(request)


def execution_config_digest(config: SemanticExecutionConfig) -> str:
    return digest(config)


def context_digest(context: ContextBundle) -> str:
    return digest(context)


def turn_request_digest(request: SemanticTurnRequest) -> str:
    payload = request.model_dump(mode="json")
    if payload.get("signal_type_catalog_version") is None and not payload.get("signal_types"):
        payload.pop("signal_type_catalog_version", None)
        payload.pop("signal_types", None)
    if payload.get("required_state_review_entry_handles") in (None, [], ()):
        payload.pop("required_state_review_entry_handles", None)
    if not payload.get("question_uncertainties"):
        payload.pop("question_uncertainties", None)
    context = payload.get("context")
    if isinstance(context, dict):
        visible_evidence = context.get("visible_evidence")
        if isinstance(visible_evidence, list):
            for evidence in visible_evidence:
                if not isinstance(evidence, dict):
                    continue
                for key in (
                    "source_created_at",
                    "source_updated_at",
                    "author_locator",
                    "source_item_key",
                    "revision_key",
                    "predecessor_revision_key",
                    "quality_flags",
                ):
                    if evidence.get(key) in (None, [], ()):
                        evidence.pop(key, None)
    for state in payload.get("object_local_states", []):
        if isinstance(state, dict):
            if state.get("write_scope") == "direct":
                state.pop("write_scope", None)
            entries = state.get("entries")
            if isinstance(entries, list):
                for entry in entries:
                    if not isinstance(entry, dict):
                        continue
                    if entry.get("effective_at") is None:
                        entry.pop("effective_at", None)
                    if entry.get("basis_quality_flags") in (None, [], ()):
                        entry.pop("basis_quality_flags", None)
                    if entry.get("lifecycle") == "continuous":
                        entry.pop("lifecycle", None)
                    if entry.get("corroborating_evidence_handles") in (None, [], ()):
                        entry.pop("corroborating_evidence_handles", None)
        if (
            isinstance(state, dict)
            and not state.get("entries")
            and isinstance(state.get("legacy_orientation"), str)
        ):
            state["summary"] = state.pop("legacy_orientation")
            state.pop("entries", None)
    return digest(payload)


def turn_response_digest(response: SemanticTurnResponse) -> str:
    payload = response.model_dump(mode="json")
    for call in payload.get("calls", []):
        if not isinstance(call, dict) or call.get("tool") != "update_object_state":
            continue
        if call.get("support") in (None, [], ()):
            call.pop("support", None)
        if call.get("keep") in (None, [], ()):
            call.pop("keep", None)
        for addition in call.get("add", []):
            if isinstance(addition, dict) and addition.get("lifecycle") == "continuous":
                addition.pop("lifecycle", None)
    return digest(payload)


def search_result_digest(result: SearchResultBundle) -> str:
    return digest(result)


def visible_handles(context: ContextBundle) -> tuple[str, ...]:
    return tuple(
        sorted(
            {
                *(str(item.handle) for item in context.visible_evidence),
                *(str(item.handle) for item in context.resolved_objects),
                *(str(item.handle) for item in context.propositions),
                *(str(item.handle) for item in context.source_context),
            }
        )
    )


def redacted_search_summary(result: SearchResultBundle) -> dict[str, object]:
    return {
        "plan_digest": result.plan_digest,
        "result_count": result.result_count,
        "evidence_handles": sorted(str(item.handle) for item in result.results.visible_evidence),
        "object_handles": sorted(str(item.handle) for item in result.results.resolved_objects),
        "proposition_handles": sorted(str(item.handle) for item in result.results.propositions),
        "source_handles": sorted(str(item.handle) for item in result.results.source_context),
        "evidence_candidate_handles": sorted(
            str(item) for item in result.results.evidence_candidates
        ),
        "counterevidence_handles": sorted(
            str(item) for item in result.results.counterevidence_candidates
        ),
        "coverage": result.coverage_limitations.model_dump(mode="json"),
        "budget": result.budget_consumed.model_dump(mode="json"),
        "why_retrieved": [item.model_dump(mode="json") for item in result.why_retrieved],
        "information_needs": [
            {
                "need_id": item.need_id,
                "question_digest": digest(" ".join(item.question.casefold().split())),
                "relevant_handles": sorted(str(handle) for handle in item.relevant_handles),
                "coverage": item.coverage.model_dump(mode="json"),
                "program_receipts": [
                    receipt.model_dump(mode="json") for receipt in item.program_receipts
                ],
            }
            for item in result.information_needs
        ],
    }
