"""Per-signal multi-path selection within an authorized frozen State snapshot."""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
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
_EntryInputs = tuple[
    ObjectId, str, str, frozenset[EvidenceId], frozenset[ObjectId], frozenset[ObjectId]
]
_IdentityNames = tuple[tuple[ObjectId, tuple[str, ...]], ...]
_MentionKey = tuple[str, str, tuple[str, ...]]
StatePathway = Literal["object", "relationship", "lexical", "correction", "semantic", "provenance"]
_LEXICAL_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
_STOP_WORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "were",
        "with",
    ]
)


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
    evidence_ids: tuple[EvidenceId, ...] = ()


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


@dataclass(frozen=True)
class _StateEntryIndex:
    """Pure prepared input; its caller owns current authorization and lifetime."""

    inputs: dict[str, _EntryInputs]
    tokens: dict[str, tuple[set[str], set[str]]]
    support: dict[str, tuple[set[EvidenceId], set[ObjectId], set[ObjectId]]]
    owners: dict[ObjectId, set[str]]
    words: dict[str, set[str]]
    evidence: dict[EvidenceId, set[str]]
    relationships: dict[ObjectId, set[str]]


@dataclass(frozen=True)
class _SignalStateScores:
    signal: StateEntryRoutingSignal
    semantic: tuple[str, ...]
    owner: ObjectId | None
    matches: dict[str, tuple[StateEntryRoutingMatch, ...]]
    scores: dict[str, int]
    ranking: tuple[str, ...]
    corrected: frozenset[str]
    identity_names: _IdentityNames = ()
    trace: bool = True


@dataclass(frozen=True)
class _ScoredStateEntries:
    """One operation's authorized candidates and budget-independent relevance scores."""

    versions: dict[str, AuthorizedStateEntryCandidate]
    handles: dict[ObjectLocalStateEntryHandle, str]
    matches: dict[str, tuple[StateEntryRoutingMatch, ...]]
    best_scores: dict[str, int]
    rankings: tuple[tuple[str, ...], ...]
    costs: dict[str, int]
    corrected_entries: frozenset[str]
    requested_owners: tuple[ObjectId, ...]
    index: _StateEntryIndex
    signals: dict[str, _SignalStateScores]
    identity_mentions: dict[_MentionKey, tuple[frozenset[str], frozenset[str]]] = field(
        default_factory=dict
    )
    identity_surfaces: dict[str, frozenset[str]] = field(default_factory=dict)
    trace: bool = True


def route_active_state_entries(
    candidates: Sequence[AuthorizedStateEntryCandidate],
    *,
    signals: Sequence[StateEntryRoutingSignal],
    object_metadata: Sequence[StateEntryRoutingObjectMetadata] = (),
    hard_required_entries: Collection[ObjectLocalStateEntryHandle] = (),
    semantic_entries_by_signal: Mapping[str, Sequence[str]] | None = None,
    max_entries: int,
    max_characters: int,
    requested_owner_scopes: Mapping[str, ObjectId] | None = None,
    trace: bool = True,
) -> StateEntryRoutingResult:
    """Score then fairly pack complete entries within an authorized State view.

    Callers comparing budgets or retained requirements can score once and pack that
    same operation-local result. No preparation here grants or retains read authority.
    """
    if max_entries < 0 or max_characters < 0:
        raise ValueError("State selection budgets must be non-negative")
    scored = _score_active_state_entries(
        candidates,
        signals=signals,
        object_metadata=object_metadata,
        hard_required_entries=hard_required_entries,
        semantic_entries_by_signal=semantic_entries_by_signal,
        requested_owner_scopes=requested_owner_scopes,
        trace=trace,
    )
    return _pack_scored_state_entries(
        scored,
        hard_required_entries=hard_required_entries,
        max_entries=max_entries,
        max_characters=max_characters,
        trace=trace,
    )


def _score_active_state_entries(
    candidates: Sequence[AuthorizedStateEntryCandidate],
    *,
    signals: Sequence[StateEntryRoutingSignal],
    object_metadata: Sequence[StateEntryRoutingObjectMetadata] = (),
    hard_required_entries: Collection[ObjectLocalStateEntryHandle] = (),
    semantic_entries_by_signal: Mapping[str, Sequence[str]] | None = None,
    requested_owner_scopes: Mapping[str, ObjectId] | None = None,
    previous: _ScoredStateEntries | None = None,
    trace: bool = True,
) -> _ScoredStateEntries:
    """Compute pathway ranks once; requirements and budgets affect only packing."""
    versions = {item.entry.entry_version_id: item for item in candidates}
    handles = {item.entry.handle: item.entry.entry_version_id for item in candidates}
    if len(versions) != len(candidates) or len(handles) != len(candidates):
        raise ValueError("authorized State-entry candidates must have unique handles and versions")
    if len({signal.signal_id for signal in signals}) != len(signals):
        raise ValueError("State routing signals must have unique identities")
    requested_owner_scopes = requested_owner_scopes or {}
    if requested_owner_scopes and set(requested_owner_scopes) != {
        signal.signal_id for signal in signals
    }:
        raise ValueError("State read scope must cover exactly the requested signals")
    if len({item.object_id for item in object_metadata}) != len(object_metadata):
        raise ValueError("State routing Object metadata must have unique identities")
    if set(hard_required_entries) - handles.keys():
        raise ValueError("hard-required State entries are absent from candidates")
    corrected_entries: set[str] = set()
    semantic_entries_by_signal = semantic_entries_by_signal or {}
    if set(semantic_entries_by_signal) - {signal.signal_id for signal in signals}:
        raise ValueError("semantic routing contains an unknown signal")
    if any(set(values) - versions.keys() for values in semantic_entries_by_signal.values()):
        raise ValueError("semantic routing contains an unauthorized State entry")
    original_candidates = tuple(candidates)
    inputs = {version: _entry_inputs(candidate) for version, candidate in versions.items()}
    reusable = previous is not None and previous.index.inputs == inputs
    index = (
        previous.index
        if reusable and previous is not None
        else _index_state_entries(
            original_candidates,
            previous.index if previous is not None else None,
            inputs=inputs,
        )
    )
    metadata = {
        item.object_id: tuple(
            sorted(set((item.name, *item.aliases)), key=lambda name: (-len(name), name))
        )
        for item in object_metadata
    }
    identity_mentions = previous.identity_mentions.copy() if previous is not None else {}
    identity_surfaces = previous.identity_surfaces.copy() if previous is not None else {}
    matches: dict[str, list[StateEntryRoutingMatch]] = (
        {version: [] for version in versions} if trace else {}
    )
    matched_versions: set[str] = set()
    best_scores = dict.fromkeys(versions, 0)
    per_signal: list[tuple[str, ...]] = []
    signal_scores: dict[str, _SignalStateScores] = {}
    for signal in sorted(signals, key=lambda item: item.signal_id):
        semantic = tuple(semantic_entries_by_signal.get(signal.signal_id, ()))
        read_owner = requested_owner_scopes.get(signal.signal_id)
        # Labels can affect duplicate credit only for identities that already
        # supply this signal's structural routing path. Raw text never changes.
        identity_names = tuple(
            (oid, metadata[oid])
            for oid in sorted(set(signal.object_ids), key=str)
            if oid in metadata and (oid in index.owners or oid in index.relationships)
        )
        old = previous.signals.get(signal.signal_id) if reusable and previous is not None else None
        scored = (
            old
            if old is not None
            and old.signal == signal
            and old.semantic == semantic
            and old.owner == read_owner
            and old.identity_names == identity_names
            and old.trace == trace
            else _score_state_signal(
                signal,
                semantic,
                read_owner,
                versions,
                index,
                identity_names,
                identity_mentions,
                identity_surfaces,
                trace,
            )
        )
        signal_scores[signal.signal_id] = scored
        for version, value in scored.matches.items():
            matches[version].extend(value)
        matched_versions.update(scored.scores)
        for version, score in scored.scores.items():
            best_scores[version] = max(best_scores[version], score)
        corrected_entries.update(scored.corrected)
        per_signal.append(scored.ranking)

    requested_owners = tuple(sorted(set(requested_owner_scopes.values()), key=str))
    if requested_owners:
        # A read's owner is its scope, not merely a relevance hint. Repeated sources
        # for one owner must not buy more turns than another requested subject.
        per_signal = [
            tuple(
                sorted(
                    (
                        version
                        for version in versions
                        if versions[version].object_id == owner and version in matched_versions
                    ),
                    key=lambda version: (-best_scores[version], version),
                )
            )
            for owner in requested_owners
        ]
    costs = {
        version: len(candidate.entry.dimension or "") + len(candidate.entry.statement)
        for version, candidate in versions.items()
    }
    return _ScoredStateEntries(
        versions=versions,
        handles=handles,
        matches={version: tuple(value) for version, value in matches.items()},
        best_scores=best_scores,
        rankings=tuple(per_signal),
        costs=costs,
        corrected_entries=frozenset(corrected_entries),
        requested_owners=requested_owners,
        index=index,
        signals=signal_scores,
        identity_mentions=identity_mentions,
        identity_surfaces=identity_surfaces,
        trace=trace,
    )


def _entry_inputs(candidate: AuthorizedStateEntryCandidate) -> _EntryInputs:
    entry = candidate.entry
    return (
        candidate.object_id,
        entry.dimension or "",
        entry.statement,
        frozenset(entry.full_support_evidence_ids),
        frozenset(entry.full_support_grounded_object_ids) - {candidate.object_id},
        frozenset(entry.contextual_object_ids) - {candidate.object_id},
    )


def _index_state_entries(
    candidates: tuple[AuthorizedStateEntryCandidate, ...],
    previous: _StateEntryIndex | None = None,
    *,
    inputs: dict[str, _EntryInputs] | None = None,
) -> _StateEntryIndex:
    incoming = (
        inputs
        if inputs is not None
        else {
            candidate.entry.entry_version_id: _entry_inputs(candidate) for candidate in candidates
        }
    )
    # Grow the already checked batch view without reparsing its original text. Any
    # changed old support/content takes the ordinary fresh path. Record order,
    # presentation metadata and newly exposed names are not text dependencies.
    extend = previous is not None and all(
        incoming.get(version) == value for version, value in previous.inputs.items()
    )
    tokens = previous.tokens.copy() if extend and previous is not None else {}
    support = previous.support.copy() if extend and previous is not None else {}
    owners = previous.owners.copy() if extend and previous is not None else {}
    words = previous.words.copy() if extend and previous is not None else {}
    evidence = previous.evidence.copy() if extend and previous is not None else {}
    relationships = previous.relationships.copy() if extend and previous is not None else {}
    changed_owners: set[ObjectId] = set()
    changed_words: set[str] = set()
    changed_evidence: set[EvidenceId] = set()
    changed_relationships: set[ObjectId] = set()
    for candidate in candidates:
        version = candidate.entry.entry_version_id
        if version in tokens:
            continue
        dimension = _tokens(candidate.entry.dimension or "", None)
        statement = _tokens(candidate.entry.statement, None)
        tokens[version] = dimension, statement
        basis = set(candidate.entry.full_support_evidence_ids)
        grounded = set(candidate.entry.full_support_grounded_object_ids) - {candidate.object_id}
        contextual = set(candidate.entry.contextual_object_ids) - {candidate.object_id}
        support[version] = basis, grounded, contextual
        # Copy only a changed posting: failed scope extension must not mutate the
        # prior checkpoint's sets, which are shared through the shallow map copy.
        _add_index_posting(owners, changed_owners, candidate.object_id, version)
        for word in dimension | statement:
            _add_index_posting(words, changed_words, word, version)
        for item in basis:
            _add_index_posting(evidence, changed_evidence, item, version)
        for oid in grounded | contextual:
            _add_index_posting(relationships, changed_relationships, oid, version)
    return _StateEntryIndex(
        incoming,
        tokens,
        support,
        owners,
        words,
        evidence,
        relationships,
    )


def _add_index_posting[PostingKey: str](
    postings: dict[PostingKey, set[str]],
    changed: set[PostingKey],
    key: PostingKey,
    version: str,
) -> None:
    if key not in changed:
        postings[key] = set(postings.get(key, ()))
        changed.add(key)
    postings[key].add(version)


def _matching_state_entries(
    signal: StateEntryRoutingSignal,
    terms: set[str],
    semantic: Collection[str],
    owner: ObjectId | None,
    index: _StateEntryIndex,
) -> set[str]:
    """Recall the exact union of existing pathways before computing their strengths."""
    matched = set(semantic)
    for word in terms:
        matched.update(index.words.get(word, ()))
    for oid in signal.object_ids:
        matched.update(index.owners.get(oid, ()))
        matched.update(index.relationships.get(oid, ()))
    for evidence_id in (*signal.evidence_ids, *signal.corrected_evidence_ids):
        matched.update(index.evidence.get(evidence_id, ()))
    if owner is not None:
        matched.intersection_update(index.owners.get(owner, ()))
    return matched


def _score_state_signal(
    signal: StateEntryRoutingSignal,
    semantic: tuple[str, ...],
    owner: ObjectId | None,
    versions: Mapping[str, AuthorizedStateEntryCandidate],
    index: _StateEntryIndex,
    identity_names: _IdentityNames = (),
    identity_mentions: dict[_MentionKey, tuple[frozenset[str], frozenset[str]]] | None = None,
    identity_surfaces: dict[str, frozenset[str]] | None = None,
    trace: bool = True,
) -> _SignalStateScores:
    semantic_positions: dict[str, int] = {}
    for position, version in enumerate(semantic):
        semantic_positions.setdefault(version, position)
    objects = set(signal.object_ids)
    corrected = set(signal.corrected_evidence_ids)
    evidence = set(signal.evidence_ids)
    terms = _tokens(signal.text, None)
    mentions = identity_mentions if identity_mentions is not None else {}
    surfaces = identity_surfaces if identity_surfaces is not None else {}
    patterns = {oid: _name_pattern(names) for oid, names in identity_names}
    names_by_object = dict(identity_names)
    source_names = {
        oid: _identity_surface_terms(signal.text, pattern, surfaces)
        for oid, pattern in patterns.items()
    }
    paths: dict[StatePathway, dict[str, tuple[int, int]]] = {
        "object": {},
        "relationship": {},
        "lexical": {},
        "correction": {},
        "semantic": {},
        "provenance": {},
    }
    for version in _matching_state_entries(signal, terms, semantic, owner, index):
        candidate = versions[version]
        support, grounded, contextual = index.support[version]
        overlap = evidence & support
        if overlap:
            paths["provenance"][version] = (len(overlap), 0)
        if version in semantic_positions:
            paths["semantic"][version] = (-semantic_positions[version], 0)
        if candidate.object_id in objects:
            paths["object"][version] = (1, 0)
        if grounded & objects or contextual & objects:
            paths["relationship"][version] = (
                2 * len(grounded & objects) + len(contextual & objects),
                len(grounded & objects),
            )
        dimension, statement = index.tokens[version]
        dimension_overlap, statement_overlap = len(dimension & terms), len(statement & terms)
        if (dimension_overlap or statement_overlap) and _independent_lexical_overlap(
            candidate,
            terms,
            dimension,
            statement,
            objects & ({candidate.object_id} | grounded | contextual),
            names_by_object,
            patterns,
            source_names,
            mentions,
            surfaces,
        ):
            paths["lexical"][version] = (
                dimension_overlap + statement_overlap,
                dimension_overlap,
            )
        if corrected & support:
            paths["correction"][version] = (1, 0)
    matches: dict[str, list[StateEntryRoutingMatch]] = {}
    ranks: dict[str, list[int]] = {}
    for pathway, strengths in paths.items():
        dense_ranks = {
            strength: rank
            for rank, strength in enumerate(sorted(set(strengths.values()), reverse=True), 1)
        }
        for version, strength in strengths.items():
            rank = dense_ranks[strength]
            ranks.setdefault(version, []).append(rank)
            if trace:
                matches.setdefault(version, []).append(
                    StateEntryRoutingMatch(signal_id=signal.signal_id, pathway=pathway, rank=rank)
                )
    scores = {
        version: rank_fusion_score(values, exact=version in paths["correction"])
        for version, values in ranks.items()
    }
    return _SignalStateScores(
        signal,
        semantic,
        owner,
        {version: tuple(value) for version, value in matches.items()},
        scores,
        tuple(sorted(scores, key=lambda version: (-scores[version], version))),
        frozenset(paths["correction"]),
        identity_names,
        trace,
    )


def _identity_surface_terms(
    text: str,
    pattern: re.Pattern[str] | None,
    surfaces: dict[str, frozenset[str]] | None = None,
) -> frozenset[str]:
    if pattern is None:
        return frozenset()
    prepared = surfaces if surfaces is not None else {}
    terms: set[str] = set()
    for match in pattern.finditer(text):
        surface = match.group()
        if surface not in prepared:
            prepared[surface] = frozenset(_tokens(surface, None))
        terms.update(prepared[surface])
    return frozenset(terms)


def _independent_lexical_overlap(
    candidate: AuthorizedStateEntryCandidate,
    query: set[str],
    dimension: set[str],
    statement: set[str],
    structural_ids: set[ObjectId],
    names: Mapping[ObjectId, tuple[str, ...]],
    patterns: Mapping[ObjectId, re.Pattern[str] | None],
    source_names: Mapping[ObjectId, frozenset[str]],
    mentions: dict[_MentionKey, tuple[frozenset[str], frozenset[str]]],
    surfaces: dict[str, frozenset[str]],
) -> bool:
    """Remove duplicate credit, never text or a candidate's only relevance path.

    Only exact label surfaces of the same already-matching structural identity
    can explain away shared words. A label elsewhere, a synonym or a bare catalog
    nomination cannot erase this pair's lexical evidence.
    """
    dimension_overlap, statement_overlap = dimension & query, statement & query
    for oid in structural_ids & names.keys():
        key = (candidate.entry.dimension or "", candidate.entry.statement, names[oid])
        known = mentions.get(key)
        if known is None:
            known = (
                _identity_surface_terms(key[0], patterns[oid], surfaces),
                _identity_surface_terms(key[1], patterns[oid], surfaces),
            )
            mentions[key] = known
        dimension_overlap -= known[0] & source_names[oid]
        statement_overlap -= known[1] & source_names[oid]
    return bool(dimension_overlap or statement_overlap)


def _pack_scored_state_entries(
    scored: _ScoredStateEntries,
    *,
    hard_required_entries: Collection[ObjectLocalStateEntryHandle] = (),
    max_entries: int,
    max_characters: int,
    trace: bool = True,
) -> StateEntryRoutingResult:
    """Apply one selection policy; runtime can omit unused diagnostic receipts."""
    if max_entries < 0 or max_characters < 0:
        raise ValueError("State selection budgets must be non-negative")
    if trace and not scored.trace:
        raise ValueError("full State routing receipts require diagnostic scoring")
    if set(hard_required_entries) - scored.handles.keys():
        raise ValueError("hard-required State entries are absent from candidates")
    versions, matches, best_scores = scored.versions, scored.matches, scored.best_scores
    costs, per_signal = scored.costs, scored.rankings
    required = {scored.handles[handle] for handle in hard_required_entries}
    required.update(scored.corrected_entries)
    selected = sorted(required)
    selected_set = set(selected)
    characters = sum(costs[version] for version in selected)
    required_over_budget = len(selected) > max_entries or characters > max_characters
    if scored.requested_owners:
        # Give each requested owner one useful complete account within its fair
        # share before a long broad answer consumes the common envelope. Unused
        # space returns to the ordinary round-robin below; no limits are raised.
        share = max(0, max_characters - characters) // len(scored.requested_owners)
        for ranking in per_signal:
            if len(selected) >= max_entries:
                break
            for version in ranking:
                if version in selected_set:
                    break
                if costs[version] > share or len(selected) >= max_entries:
                    continue
                selected.append(version)
                selected_set.add(version)
                characters += costs[version]
                break
    # One signal's broad neighborhood must not consume the entire batch before another is served.
    for row in zip_longest(*per_signal):
        if len(selected) >= max_entries:
            break
        for version in row:
            if version is None or version in selected_set:
                continue
            if len(selected) >= max_entries or characters + costs[version] > max_characters:
                continue
            selected.append(version)
            selected_set.add(version)
            characters += costs[version]
    decisions = (
        tuple(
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
        if trace
        else ()
    )
    return StateEntryRoutingResult(
        detailed_entry_version_ids=tuple(selected),
        omitted_entry_version_ids=tuple(sorted(versions.keys() - selected_set)) if trace else (),
        selected_text_characters=characters,
        required_over_budget=required_over_budget,
        decisions=decisions,
    )


def _name_pattern(names: Sequence[str]) -> re.Pattern[str] | None:
    """Factor the same ordered aliases by their regex-equivalent first character.

    A broad company catalog otherwise tries thousands of aliases at each word. Keep
    longest-first order within each group and use the regex engine's Unicode case rules.
    """
    groups: list[tuple[re.Pattern[str], str, list[str]]] = []
    for name in names:
        for initial, _, suffixes in groups:
            if initial.fullmatch(name[0]):
                suffixes.append(re.escape(name[1:]))
                break
        else:
            prefix = re.escape(name[0])
            groups.append((re.compile(prefix, re.I), prefix, [re.escape(name[1:])]))
    if not groups:
        return None
    alternatives = "|".join(
        prefix + "(?:" + "|".join(suffixes) + ")" for _, prefix, suffixes in groups
    )
    return re.compile(r"(?<!\w)(?:" + alternatives + r")(?!\w)", re.I)


def _tokens(value: str, names: re.Pattern[str] | None) -> set[str]:
    if names is not None:
        value = names.sub(" ", value)
    return {
        token
        for token in _LEXICAL_TOKEN.findall(value.casefold())
        if len(token) > 1 and token not in _STOP_WORDS
    }
