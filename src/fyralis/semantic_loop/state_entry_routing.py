"""Per-signal multi-path selection within an authorized frozen State snapshot."""

from __future__ import annotations

import math
import re
from collections.abc import Collection, Mapping, Sequence
from itertools import zip_longest
from typing import Annotated, Literal

from pydantic import Field

from fyralis.foundation import Contract, EvidenceId, ObjectId
from fyralis.retrieval import rank_fusion_score
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateEntryRecord,
)

NonEmpty = Annotated[str, Field(min_length=1)]
StatePathway = Literal["object", "relationship", "correction", "semantic"]


class AuthorizedStateEntryCandidate(Contract):
    object_id: ObjectId
    entry: ObjectLocalStateEntryRecord


class StateEntryRoutingObjectMetadata(Contract):
    object_id: ObjectId
    name: NonEmpty
    aliases: tuple[NonEmpty, ...] = ()


class StateEntryRoutingSignal(Contract):
    signal_id: NonEmpty
    text: str
    object_ids: tuple[ObjectId, ...] = ()
    corrected_evidence_ids: tuple[EvidenceId, ...] = ()


class StateEntryRoutingMatch(Contract):
    signal_id: NonEmpty
    pathway: StatePathway
    rank: Annotated[int, Field(ge=1)]


class StateEntryRoutingDecision(Contract):
    entry: ObjectLocalStateEntryHandle
    entry_version_id: NonEmpty
    selection: Literal["detailed", "omitted"]
    reason: Literal["hard_required", "ranked_match", "no_match", "budget"]
    matches: tuple[StateEntryRoutingMatch, ...]
    score: Annotated[int, Field(ge=0)]


class StateEntryRoutingResult(Contract):
    detailed_entry_version_ids: tuple[NonEmpty, ...]
    omitted_entry_version_ids: tuple[NonEmpty, ...]
    selected_text_characters: Annotated[int, Field(ge=0)]
    required_over_budget: bool
    decisions: tuple[StateEntryRoutingDecision, ...]


def route_active_state_entries(
    candidates: Sequence[AuthorizedStateEntryCandidate],
    *,
    signals: Sequence[StateEntryRoutingSignal],
    hard_required_entries: Collection[ObjectLocalStateEntryHandle] = (),
    semantic_similarities: Mapping[str, Mapping[str, float]] | None = None,
    max_entries: int,
    max_characters: int,
) -> StateEntryRoutingResult:
    """Fuse per-signal pathway ranks, then fairly pack full entries, never a loser catalog.

    Characters count dimension/answer text, not the complete provider prompt. Exact correction
    targets and caller-protected governing inputs survive nominal overflow; the caller's full
    rendered-prompt guard remains independent. Omission changes exposure, not stored State.
    """

    if max_entries < 0 or max_characters < 0:
        raise ValueError("State selection budgets must be non-negative")
    versions = {item.entry.entry_version_id: item for item in candidates}
    handles = {item.entry.handle: item.entry.entry_version_id for item in candidates}
    if len(versions) != len(candidates) or len(handles) != len(candidates):
        raise ValueError("authorized State-entry candidates must have unique handles and versions")
    if len({signal.signal_id for signal in signals}) != len(signals):
        raise ValueError("State routing signals must have unique identities")
    if set(hard_required_entries) - handles.keys():
        raise ValueError("hard-required State entries are absent from candidates")
    required = {handles[handle] for handle in hard_required_entries}
    semantic_similarities = semantic_similarities or {}
    if set(semantic_similarities) - {signal.signal_id for signal in signals}:
        raise ValueError("semantic scores contain an unknown signal")
    for similarities in semantic_similarities.values():
        if set(similarities) - versions.keys():
            raise ValueError("semantic scores contain an unknown State entry")
        if any(not math.isfinite(score) or not -1 <= score <= 1 for score in similarities.values()):
            raise ValueError("semantic scores must be finite cosine similarities")
    matches: dict[str, list[StateEntryRoutingMatch]] = {version: [] for version in versions}
    best_scores = dict.fromkeys(versions, 0)
    per_signal: list[tuple[str, ...]] = []
    for signal in sorted(signals, key=lambda item: item.signal_id):
        objects = set(signal.object_ids)
        corrected = set(signal.corrected_evidence_ids)
        paths: dict[StatePathway, dict[str, tuple[float, float]]] = {
            "object": {},
            "relationship": {},
            "correction": {},
            "semantic": {},
        }
        for version, candidate in versions.items():
            similarity = semantic_similarities.get(signal.signal_id, {}).get(version)
            if similarity is not None and similarity > 0:
                paths["semantic"][version] = (similarity, 0)
            if candidate.object_id in objects:
                paths["object"][version] = (1, 0)
            # The owner's presence must not count a second time as a relationship.
            related = set(candidate.entry.full_support_grounded_object_ids) - {candidate.object_id}
            if related & objects:
                paths["relationship"][version] = (len(related & objects), 0)
            if corrected & set(candidate.entry.full_support_evidence_ids):
                paths["correction"][version] = (1, 0)
                required.add(version)
        ranks: dict[str, list[int]] = {}
        for pathway, strengths in paths.items():
            dense_ranks = {
                strength: index
                for index, strength in enumerate(sorted(set(strengths.values()), reverse=True), 1)
            }
            for version, strength in strengths.items():
                rank = dense_ranks[strength]
                ranks.setdefault(version, []).append(rank)
                matches[version].append(
                    StateEntryRoutingMatch(signal_id=signal.signal_id, pathway=pathway, rank=rank)
                )
        scores = {
            version: rank_fusion_score(values, exact=version in paths["correction"])
            for version, values in ranks.items()
        }
        for version, score in scores.items():
            best_scores[version] = max(best_scores[version], score)
        per_signal.append(tuple(sorted(scores, key=lambda version: (-scores[version], version))))

    costs = {
        version: len(candidate.entry.dimension or "") + len(candidate.entry.statement)
        for version, candidate in versions.items()
    }
    selected = sorted(required)
    selected_set = set(selected)
    characters = sum(costs[version] for version in selected)
    required_over_budget = len(selected) > max_entries or characters > max_characters
    # One signal's broad neighborhood must not consume the entire batch before another is served.
    for row in zip_longest(*per_signal):
        for version in row:
            if version is None or version in selected_set:
                continue
            if len(selected) >= max_entries or characters + costs[version] > max_characters:
                continue
            selected.append(version)
            selected_set.add(version)
            characters += costs[version]
    decisions = tuple(
        StateEntryRoutingDecision(
            entry=versions[version].entry.handle,
            entry_version_id=version,
            selection="detailed" if version in selected_set else "omitted",
            reason=(
                "hard_required"
                if version in required
                else "ranked_match"
                if version in selected_set
                else "no_match"
                if not matches[version]
                else "budget"
            ),
            matches=tuple(matches[version]),
            score=best_scores[version],
        )
        for version in sorted(versions)
    )
    return StateEntryRoutingResult(
        detailed_entry_version_ids=tuple(selected),
        omitted_entry_version_ids=tuple(sorted(versions.keys() - selected_set)),
        selected_text_characters=characters,
        required_over_budget=required_over_budget,
        decisions=decisions,
    )


def state_similarity_inputs(
    candidates: Sequence[AuthorizedStateEntryCandidate],
    signals: Sequence[StateEntryRoutingSignal],
    metadata: Sequence[StateEntryRoutingObjectMetadata],
) -> tuple[dict[str, str], dict[str, str]]:
    """Remove exact identity labels so they do not manufacture a second relevance vote."""
    names = sorted(
        {name for item in metadata for name in (item.name, *item.aliases) if name.strip()},
        key=lambda name: (-len(name), name),
    )
    pattern = (
        re.compile(r"(?<!\w)(?:" + "|".join(re.escape(name) for name in names) + r")(?!\w)", re.I)
        if names
        else None
    )

    def text(value: str) -> str:
        return " ".join((pattern.sub(" ", value) if pattern else value).split())

    entries = {
        item.entry.entry_version_id: text(f"{item.entry.dimension or ''}\n{item.entry.statement}")
        for item in candidates
    }
    queries = {signal.signal_id: text(signal.text) for signal in signals}
    return (
        {key: value for key, value in entries.items() if any(char.isalnum() for char in value)},
        {key: value for key, value in queries.items() if any(char.isalnum() for char in value)},
    )
