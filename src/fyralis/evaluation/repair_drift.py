import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from itertools import pairwise
from typing import Any

from pydantic import Field, JsonValue

from fyralis.foundation import Contract
from fyralis.semantic_loop import (
    MemoryToolCall,
    RetireCall,
    SameAsCall,
    SemanticCall,
    SemanticTurnResponse,
    citation_tokens,
    strip_citations,
)


class RepairDriftObservation(Contract):
    """Topology-only comparison of a rejected finalization and its repair."""

    error_code: str
    actions_before: int = Field(ge=0)
    actions_after: int = Field(ge=0)
    action_kinds_before: tuple[str, ...]
    action_kinds_after: tuple[str, ...]
    targets_before_digest: str
    targets_after_digest: str
    cited_evidence_before_digest: str
    cited_evidence_after_digest: str
    cited_evidence_before: int = Field(ge=0)
    cited_evidence_after: int = Field(ge=0)
    multi_evidence_actions_before: int = Field(ge=0)
    multi_evidence_actions_after: int = Field(ge=0)
    meaning_characters_before: int = Field(ge=0)
    meaning_characters_after: int = Field(ge=0)
    trigger_evidence_count: int = Field(ge=0)
    trigger_coverage_before: int | None = Field(default=None, ge=0)
    trigger_coverage_after: int | None = Field(default=None, ge=0)
    topology_preserved: bool


def observe_repair_drift(
    rejected: SemanticTurnResponse,
    repaired: SemanticTurnResponse,
    *,
    error_code: str,
    trigger_evidence_tokens: Iterable[str] = (),
) -> RepairDriftObservation:
    """Compare trusted action topology without retaining model-authored meanings."""

    before = _actions(rejected)
    after = _actions(repaired)
    triggers = frozenset(trigger_evidence_tokens)
    before_kinds = _kind_multiset(before)
    after_kinds = _kind_multiset(after)
    before_targets = _digest(_targets(before))
    after_targets = _digest(_targets(after))
    before_citations = _citations(before)
    after_citations = _citations(after)
    before_citation_digest = _digest(_citation_topology(before))
    after_citation_digest = _digest(_citation_topology(after))
    before_multi = sum(len(item) > 1 for item in before_citations)
    after_multi = sum(len(item) > 1 for item in after_citations)
    before_coverage = _trigger_coverage(before_citations, triggers)
    after_coverage = _trigger_coverage(after_citations, triggers)
    topology_preserved = (
        len(before) == len(after)
        and before_kinds == after_kinds
        and before_targets == after_targets
        and before_citation_digest == after_citation_digest
        and before_multi == after_multi
        and before_coverage == after_coverage
    )
    return RepairDriftObservation(
        error_code=error_code,
        actions_before=len(before),
        actions_after=len(after),
        action_kinds_before=before_kinds,
        action_kinds_after=after_kinds,
        targets_before_digest=before_targets,
        targets_after_digest=after_targets,
        cited_evidence_before_digest=before_citation_digest,
        cited_evidence_after_digest=after_citation_digest,
        cited_evidence_before=len({token for item in before_citations for token in item}),
        cited_evidence_after=len({token for item in after_citations for token in item}),
        multi_evidence_actions_before=before_multi,
        multi_evidence_actions_after=after_multi,
        meaning_characters_before=_meaning_characters(before),
        meaning_characters_after=_meaning_characters(after),
        trigger_evidence_count=len(triggers),
        trigger_coverage_before=before_coverage,
        trigger_coverage_after=after_coverage,
        topology_preserved=topology_preserved,
    )


def observations_from_persisted_attempts(
    attempts: Sequence[Mapping[str, Any]],
) -> tuple[RepairDriftObservation, ...]:
    """Recover effective rejected/repair comparisons from persisted attempt receipts."""

    observations: list[RepairDriftObservation] = []
    attempts_by_run: dict[str | None, list[Mapping[str, Any]]] = {}
    for attempt in attempts:
        run_id = attempt.get("semantic_run_id")
        attempts_by_run.setdefault(run_id if isinstance(run_id, str) else None, []).append(attempt)
    for run_attempts in attempts_by_run.values():
        ordered = sorted(run_attempts, key=lambda item: int(item.get("attempt_number", 0)))
        for rejected, repaired in pairwise(ordered):
            error_code = rejected.get("error_code")
            before_json = rejected.get("response_json")
            after_json = repaired.get("response_json")
            if not isinstance(error_code, str) or not isinstance(before_json, Mapping):
                continue
            if not isinstance(after_json, Mapping):
                continue
            try:
                before = _persisted_response(before_json)
                raw_after = _persisted_response(after_json)
            except ValueError:
                continue
            after = _effective_repair(before, raw_after, error_code)
            observations.append(observe_repair_drift(before, after, error_code=error_code))
    return tuple(observations)


def _persisted_response(payload: Mapping[str, Any]) -> SemanticTurnResponse:
    """Read frozen summary-era State calls without restoring their writable contract."""

    adapted = dict(payload)
    calls = adapted.get("calls")
    if isinstance(calls, list):
        adapted["calls"] = [
            _legacy_state_call(call) if isinstance(call, Mapping) else call for call in calls
        ]
    return SemanticTurnResponse.model_validate_json(json.dumps(adapted, separators=(",", ":")))


def _legacy_state_call(call: Mapping[str, Any]) -> dict[str, Any]:
    if call.get("tool") != "update_object_state" or "summary" not in call:
        return dict(call)
    adapted = {key: value for key, value in call.items() if key != "summary"}
    summary = call.get("summary")
    statement = summary[:1_000] if isinstance(summary, str) and summary else "Legacy State entry."
    adapted["add"] = [
        {
            "dimension": "legacy evaluation state",
            "statement": statement,
            "basis_evidence_handles": [{"kind": "evidence", "token": "legacy_evaluation_basis"}],
        }
    ]
    return adapted


def _effective_repair(
    rejected: SemanticTurnResponse,
    repaired: SemanticTurnResponse,
    error_code: str,
) -> SemanticTurnResponse:
    """Recombine local repair calls with the frozen siblings retained by the runtime."""

    if not error_code.startswith("semantic_repair[") or "]|" not in error_code:
        return repaired
    ordinal_text = error_code.removeprefix("semantic_repair[").split("]|", 1)[0]
    try:
        invalid = {int(item) for item in ordinal_text.split(",") if item}
    except ValueError:
        return repaired
    if not invalid or any(ordinal < 1 or ordinal > len(rejected.calls) for ordinal in invalid):
        return repaired
    insertion = min(invalid)
    calls: list[SemanticCall] = []
    for ordinal, call in enumerate(rejected.calls, start=1):
        if ordinal == insertion:
            calls.extend(repaired.calls)
        if ordinal not in invalid:
            calls.append(call)
    return SemanticTurnResponse(calls=tuple(calls))


def summarize_repair_drift(
    observations: Sequence[RepairDriftObservation],
) -> dict[str, JsonValue]:
    """Produce a compact, JSON-safe aggregate for evaluation artifacts."""

    summary: dict[str, JsonValue] = {
        "observed_repairs": len(observations),
        "topology_preserved": sum(item.topology_preserved for item in observations),
        "topology_drifted": sum(not item.topology_preserved for item in observations),
        "action_expansion_events": sum(
            item.actions_after > item.actions_before for item in observations
        ),
        "multi_evidence_loss_events": sum(
            item.multi_evidence_actions_after < item.multi_evidence_actions_before
            for item in observations
        ),
        "errors": dict(sorted(Counter(item.error_code for item in observations).items())),
    }
    return summary


def _actions(response: SemanticTurnResponse) -> tuple[MemoryToolCall, ...]:
    finalization = response.finalization
    return () if finalization is None else finalization.actions


def _kind_multiset(actions: tuple[MemoryToolCall, ...]) -> tuple[str, ...]:
    return tuple(sorted(item.tool for item in actions))


def _targets(actions: tuple[MemoryToolCall, ...]) -> list[tuple[str, str | None]]:
    return [
        (item.tool, None if not hasattr(item, "target") else item.target.token) for item in actions
    ]


def _action_citations(action: MemoryToolCall) -> tuple[str, ...]:
    if isinstance(action, SameAsCall):
        return tuple(item.token for item in action.evidence_handles)
    language = action.reason if isinstance(action, RetireCall) else action.statement
    return citation_tokens(language)


def _citations(actions: tuple[MemoryToolCall, ...]) -> tuple[tuple[str, ...], ...]:
    return tuple(_action_citations(item) for item in actions)


def _citation_topology(actions: tuple[MemoryToolCall, ...]) -> list[tuple[str, list[str]]]:
    return [(item.tool, sorted(_action_citations(item))) for item in actions]


def _meaning_characters(actions: tuple[MemoryToolCall, ...]) -> int:
    total = 0
    for item in actions:
        if isinstance(item, SameAsCall):
            continue
        language = item.reason if isinstance(item, RetireCall) else item.statement
        total += len(strip_citations(language))
    return total


def _trigger_coverage(
    citations: tuple[tuple[str, ...], ...], triggers: frozenset[str]
) -> int | None:
    if not triggers:
        return None
    return len(triggers & {token for item in citations for token in item})


def _digest(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
