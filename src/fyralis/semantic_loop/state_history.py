"""Provider-free, same-Object historical State selection experiment.

This module ranks only State versions that an access- and snapshot-safe store read has already
authorized.  It does not add a Retrieval domain, provider tool, memory primitive, or runtime
activation path.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, ObjectId

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
NonEmpty = Annotated[str, Field(min_length=1)]
SELECTOR_VERSION: Literal["same-object-state-history-v2"] = "same-object-state-history-v2"

_WORD = re.compile(r"[\w]+(?:[.'-][\w]+)*", re.UNICODE)
_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "for",
        "how",
        "in",
        "is",
        "of",
        "on",
        "or",
        "status",
        "the",
        "to",
        "what",
        "when",
        "who",
        "why",
    }
)


class StateHistoryCandidate(Contract):
    """One already-authorized immutable State version for a single touched Object."""

    object_id: ObjectId
    state_version: Annotated[int, Field(ge=1)]
    summary: Annotated[str, Field(min_length=1)]
    effect_digest: Digest


class StateHistorySelectorConfig(Contract):
    max_candidates: Annotated[int, Field(ge=1, le=256)] = 256
    max_anchors: Annotated[int, Field(ge=1, le=2)] = 2
    window_radius: Annotated[int, Field(ge=0, le=3)] = 1
    max_versions: Annotated[int, Field(ge=1, le=8)] = 8
    max_characters: Annotated[int, Field(ge=1, le=8_000)] = 8_000
    duplicate_jaccard_threshold: Annotated[float, Field(ge=0.5, le=1.0)] = 0.8


CandidateDisposition = Literal[
    "anchor",
    "adjacent_window",
    "duplicate_current",
    "zero_lexical_signal",
    "below_anchor_limit",
    "budget_omitted",
]


class StateHistoryCandidateAssessment(Contract):
    state_version: Annotated[int, Field(ge=1)]
    effect_digest: Digest
    score: Annotated[int, Field(ge=0)]
    matched_novel_trigger_terms: tuple[NonEmpty, ...] = ()
    matched_shared_trigger_terms: tuple[NonEmpty, ...] = ()
    current_similarity: Annotated[float, Field(ge=0.0, le=1.0)]
    duplicate_current: bool
    rank: Annotated[int, Field(ge=1)] | None = None
    disposition: CandidateDisposition


class StateHistorySelectionWindow(Contract):
    anchor_versions: Annotated[tuple[int, ...], Field(min_length=1, max_length=2)]
    state_versions: Annotated[tuple[int, ...], Field(min_length=1, max_length=8)]

    @model_validator(mode="after")
    def ordered_window(self) -> StateHistorySelectionWindow:
        if self.state_versions != tuple(sorted(set(self.state_versions))):
            raise ValueError("selected State-history windows must be ordered and unique")
        if self.anchor_versions != tuple(sorted(set(self.anchor_versions))):
            raise ValueError("State-history window anchors must be ordered and unique")
        if not set(self.anchor_versions) <= set(self.state_versions):
            raise ValueError("State-history window anchors must be selected")
        return self


class SelectedHistoricalState(Contract):
    state_version: Annotated[int, Field(ge=1)]
    summary: Annotated[str, Field(min_length=1)]
    effect_digest: Digest


class StateHistorySelectionReceipt(Contract):
    selector_version: Literal["same-object-state-history-v2"] = SELECTOR_VERSION
    object_id: ObjectId
    query_digest: Digest
    candidate_set_digest: Digest
    config: StateHistorySelectorConfig
    novel_trigger_terms: tuple[NonEmpty, ...]
    shared_trigger_terms: tuple[NonEmpty, ...]
    ignored_common_terms: tuple[NonEmpty, ...]
    candidate_assessments: tuple[StateHistoryCandidateAssessment, ...]
    anchor_versions: Annotated[tuple[int, ...], Field(max_length=2)]
    expanded_versions_before_budget: tuple[int, ...]
    selected_windows: tuple[StateHistorySelectionWindow, ...]
    selected_states: Annotated[tuple[SelectedHistoricalState, ...], Field(max_length=8)]
    budget_omitted_versions: tuple[int, ...]
    selected_character_count: Annotated[int, Field(ge=0, le=8_000)]
    receipt_digest: Digest

    @model_validator(mode="after")
    def coherent_receipt(self) -> StateHistorySelectionReceipt:
        selected_versions = tuple(item.state_version for item in self.selected_states)
        if selected_versions != tuple(sorted(set(selected_versions))):
            raise ValueError("selected historical States must be ordered and unique")
        if self.selected_character_count != sum(len(item.summary) for item in self.selected_states):
            raise ValueError("selected State-history character count does not match")
        if not set(self.anchor_versions) <= set(selected_versions):
            raise ValueError("every State-history anchor must survive the budget")
        window_versions = tuple(
            sorted(
                {version for window in self.selected_windows for version in window.state_versions}
            )
        )
        if window_versions != selected_versions:
            raise ValueError("every selected historical State must belong to an anchored window")
        if self.receipt_digest != _receipt_digest(self):
            raise ValueError("State-history selection receipt digest does not match")
        return self


@dataclass(frozen=True)
class _ScoredCandidate:
    candidate: StateHistoryCandidate
    score: int
    novel_matches: tuple[str, ...]
    shared_matches: tuple[str, ...]
    similarity: float
    duplicate: bool


@dataclass(frozen=True)
class _PreparedStateHistoryText:
    current_state: str
    candidates: tuple[StateHistoryCandidate, ...]
    candidate_tokens: dict[int, frozenset[str]]
    normalized_candidates: dict[int, str | None]
    current_tokens: frozenset[str]
    common_terms: frozenset[str]
    normalized_current: str
    candidate_set_digest: str


def _prepare_state_history_text(
    current_state: str,
    candidates: tuple[StateHistoryCandidate, ...],
    previous: _PreparedStateHistoryText | None = None,
) -> _PreparedStateHistoryText:
    """Prepare content only; neither this value nor its reuse grants read authority."""
    ordered = tuple(sorted(candidates, key=lambda item: item.state_version))
    if (
        previous is not None
        and previous.current_state == current_state
        and previous.candidates == ordered
    ):
        return previous
    old_text = (
        {item.state_version: item.summary for item in previous.candidates} if previous else {}
    )
    # Historical snapshots repeat most entry lines. The word expression cannot
    # cross a newline, so their exact token union can share lexical work without
    # changing full-text normalization, candidate digests or read authority.
    line_tokens: dict[str, frozenset[str]] = {}

    def shared_tokens(value: str) -> frozenset[str]:
        result: set[str] = set()
        for line in value.split("\n"):
            if line not in line_tokens:
                line_tokens[line] = _tokens(line)
            result.update(line_tokens[line])
        return frozenset(result)

    candidate_tokens = {
        item.state_version: (
            previous.candidate_tokens[item.state_version]
            if previous is not None and old_text.get(item.state_version) == item.summary
            else shared_tokens(item.summary)
        )
        for item in ordered
    }
    current_tokens = (
        previous.current_tokens
        if previous is not None and previous.current_state == current_state
        else shared_tokens(current_state)
    )
    normalized_current = (
        previous.normalized_current
        if previous is not None and previous.current_state == current_state
        else _normalized(current_state)
    )
    normalized = {
        item.state_version: (
            None
            if candidate_tokens[item.state_version]
            and candidate_tokens[item.state_version] <= current_tokens
            else previous.normalized_candidates[item.state_version]
            if previous is not None
            and old_text.get(item.state_version) == item.summary
            and previous.normalized_candidates[item.state_version] is not None
            else normalized_current
            if item.summary == current_state
            else _normalized(item.summary)
        )
        for item in ordered
    }
    common = (
        frozenset.intersection(current_tokens, *candidate_tokens.values())
        if ordered
        else frozenset()
    )
    return _PreparedStateHistoryText(
        current_state=current_state,
        candidates=ordered,
        candidate_tokens=candidate_tokens,
        normalized_candidates=normalized,
        current_tokens=current_tokens,
        common_terms=common,
        normalized_current=normalized_current,
        candidate_set_digest=_digest([item.model_dump(mode="json") for item in ordered]),
    )


def select_same_object_state_history(
    *,
    object_id: ObjectId,
    trigger: str,
    current_state: str,
    candidates: tuple[StateHistoryCandidate, ...],
    config: StateHistorySelectorConfig | None = None,
) -> StateHistorySelectionReceipt:
    """Select at most two lexical anchors and their bounded adjacent State windows."""
    return _select_prepared_state_history(
        object_id=object_id,
        trigger=trigger,
        current_state=current_state,
        candidates=candidates,
        config=config,
    )


def _select_prepared_state_history(
    *,
    object_id: ObjectId,
    trigger: str,
    current_state: str,
    candidates: tuple[StateHistoryCandidate, ...],
    config: StateHistorySelectorConfig | None = None,
    prepared: _PreparedStateHistoryText | None = None,
) -> StateHistorySelectionReceipt:

    if not trigger.strip() or not current_state.strip():
        raise ValueError("State-history selection requires trigger and current State text")
    selector_config = config or StateHistorySelectorConfig()
    if any(item.object_id != object_id for item in candidates):
        raise ValueError("State-history selection candidates must belong to the touched Object")
    if len(candidates) > selector_config.max_candidates:
        raise ValueError("State-history selection candidate budget exceeded")
    versions = tuple(item.state_version for item in candidates)
    if len(versions) != len(set(versions)):
        raise ValueError("State-history selection candidate versions must be unique")
    prepared = _prepare_state_history_text(current_state, candidates, prepared)
    ordered = prepared.candidates
    candidate_tokens = prepared.candidate_tokens
    current_tokens = prepared.current_tokens
    common_terms = prepared.common_terms
    trigger_terms = _tokens(trigger) - common_terms
    current_query_terms = current_tokens - common_terms
    novel_terms = trigger_terms - current_query_terms
    shared_terms = trigger_terms & current_query_terms

    normalized_current = prepared.normalized_current
    raw: list[_ScoredCandidate] = []
    for candidate_item in ordered:
        terms = candidate_tokens[candidate_item.state_version]
        similarity = _jaccard(terms, current_tokens)
        duplicate = (
            bool(terms)
            and (
                terms <= current_tokens or similarity >= selector_config.duplicate_jaccard_threshold
            )
        ) or prepared.normalized_candidates[candidate_item.state_version] == normalized_current
        novel_matches = tuple(sorted(terms & novel_terms))
        shared_matches = tuple(sorted(terms & shared_terms))
        score = 4 * len(novel_matches) + 2 * len(shared_matches)
        raw.append(
            _ScoredCandidate(
                candidate=candidate_item,
                score=score,
                novel_matches=novel_matches,
                shared_matches=shared_matches,
                similarity=similarity,
                duplicate=duplicate,
            )
        )

    ranked = sorted(
        (scored for scored in raw if not scored.duplicate and scored.score > 0),
        key=lambda scored: (
            -scored.score,
            -scored.candidate.state_version,
            scored.candidate.effect_digest,
        ),
    )
    rank_by_version = {
        scored.candidate.state_version: rank for rank, scored in enumerate(ranked, start=1)
    }
    anchor_candidates = tuple(scored.candidate for scored in ranked[: selector_config.max_anchors])
    anchor_versions = tuple(anchor.state_version for anchor in anchor_candidates)
    duplicate_versions = {scored.candidate.state_version for scored in raw if scored.duplicate}
    selectable = {
        candidate_item.state_version: candidate_item
        for candidate_item in ordered
        if candidate_item.state_version not in duplicate_versions
    }
    expanded = {
        version
        for anchor in anchor_versions
        for version in selectable
        if abs(version - anchor) <= selector_config.window_radius
    }
    expanded_versions = tuple(sorted(expanded))

    anchor_rank = {version: rank for rank, version in enumerate(anchor_versions, start=1)}
    selected_version_set: set[int] = set()
    selected_characters = 0
    for anchor in anchor_versions:
        window = tuple(
            version
            for version in expanded_versions
            if abs(version - anchor) <= selector_config.window_radius
        )
        additions = tuple(version for version in window if version not in selected_version_set)
        added_characters = sum(len(selectable[version].summary) for version in additions)
        if (
            len(selected_version_set) + len(additions) > selector_config.max_versions
            or selected_characters + added_characters > selector_config.max_characters
        ):
            continue
        selected_version_set.update(additions)
        selected_characters += added_characters
    selected_versions = tuple(sorted(selected_version_set))
    selected_version_set = set(selected_versions)
    selected_anchor_versions = tuple(
        version for version in anchor_versions if version in selected_version_set
    )
    budget_omitted_versions = tuple(sorted(set(expanded_versions) - selected_version_set))

    assessments: list[StateHistoryCandidateAssessment] = []
    for scored in raw:
        assessed_candidate = scored.candidate
        version = assessed_candidate.state_version
        if version in anchor_rank and version in selected_version_set:
            disposition: CandidateDisposition = "anchor"
        elif version in selected_version_set:
            disposition = "adjacent_window"
        elif version in budget_omitted_versions:
            disposition = "budget_omitted"
        elif scored.duplicate:
            disposition = "duplicate_current"
        elif scored.score == 0:
            disposition = "zero_lexical_signal"
        else:
            disposition = "below_anchor_limit"
        assessments.append(
            StateHistoryCandidateAssessment(
                state_version=version,
                effect_digest=assessed_candidate.effect_digest,
                score=scored.score,
                matched_novel_trigger_terms=scored.novel_matches,
                matched_shared_trigger_terms=scored.shared_matches,
                current_similarity=scored.similarity,
                duplicate_current=scored.duplicate,
                rank=rank_by_version.get(version),
                disposition=disposition,
            )
        )

    selected_states = tuple(
        SelectedHistoricalState(
            state_version=version,
            summary=selectable[version].summary,
            effect_digest=selectable[version].effect_digest,
        )
        for version in selected_versions
    )
    provisional = StateHistorySelectionReceipt.model_construct(
        selector_version=SELECTOR_VERSION,
        object_id=object_id,
        query_digest=_digest(
            {
                "object_id": str(object_id),
                "trigger": trigger,
                "current_state": current_state,
                "config": selector_config.model_dump(mode="json"),
            }
        ),
        candidate_set_digest=prepared.candidate_set_digest,
        config=selector_config,
        novel_trigger_terms=tuple(sorted(novel_terms)),
        shared_trigger_terms=tuple(sorted(shared_terms)),
        ignored_common_terms=tuple(sorted(common_terms)),
        candidate_assessments=tuple(assessments),
        anchor_versions=selected_anchor_versions,
        expanded_versions_before_budget=expanded_versions,
        selected_windows=_selection_windows(selected_versions, selected_anchor_versions),
        selected_states=selected_states,
        budget_omitted_versions=budget_omitted_versions,
        selected_character_count=selected_characters,
        receipt_digest="0" * 64,
    )
    return StateHistorySelectionReceipt(
        **provisional.model_dump(exclude={"receipt_digest"}),
        receipt_digest=_receipt_digest(provisional),
    )


def _tokens(value: str) -> frozenset[str]:
    return frozenset(
        token
        for token in (item.casefold() for item in set(_WORD.findall(value)))
        if len(token) >= 2 and token not in _STOP_WORDS
    )


def _normalized(value: str) -> str:
    return " ".join(value.casefold().split())


def _jaccard(left: frozenset[str], right: frozenset[str]) -> float:
    union = left | right
    return 0.0 if not union else len(left & right) / len(union)


def _selection_windows(
    selected_versions: tuple[int, ...],
    anchor_versions: tuple[int, ...],
) -> tuple[StateHistorySelectionWindow, ...]:
    if not selected_versions:
        return ()
    groups: list[list[int]] = [[selected_versions[0]]]
    for version in selected_versions[1:]:
        if version == groups[-1][-1] + 1:
            groups[-1].append(version)
        else:
            groups.append([version])
    return tuple(
        StateHistorySelectionWindow(
            anchor_versions=tuple(sorted(set(group) & set(anchor_versions))),
            state_versions=tuple(group),
        )
        for group in groups
        if set(group) & set(anchor_versions)
    )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _receipt_digest(receipt: StateHistorySelectionReceipt) -> str:
    return _digest(receipt.model_dump(mode="json", exclude={"receipt_digest"}))
