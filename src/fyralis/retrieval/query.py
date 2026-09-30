"""Deterministic compilation of model-authored information needs.

The compiler extracts only structure it can resolve exactly against the frozen, authorized
Retrieval view.  The original question always survives as the baseline lexical/vector query.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract, HandleKind, RunHandle
from fyralis.retrieval.types import ContextBundle, SearchAnchorSet

COMPILER_VERSION = "deterministic-query-v8"
SUPPORTED_COMPILER_VERSIONS = frozenset({"deterministic-query-v7", COMPILER_VERSION})
_ISO_TIME = r"(\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)"
_ISO_DATE = re.compile(rf"\b(\d{{4}}-\d{{2}}-\d{{2}})(?:[T ]{_ISO_TIME})?\b")
_BETWEEN = re.compile(
    r"\b(?:between\s+(\d{4}-\d{2}-\d{2})\s+and\s+(\d{4}-\d{2}-\d{2})"
    r"|from\s+(\d{4}-\d{2}-\d{2})\s+to\s+(\d{4}-\d{2}-\d{2}))\b",
    re.IGNORECASE,
)
_BEFORE_AFTER = re.compile(
    rf"\b(before|after)\s+(\d{{4}}-\d{{2}}-\d{{2}})(?:[T ]{_ISO_TIME})?\b",
    re.IGNORECASE,
)
_LAST_DAYS = re.compile(r"\b(?:in\s+)?the\s+last\s+(\d{1,3})\s+days?\b", re.IGNORECASE)
_HANDLE = re.compile(r"\b(evidence|object|proposition|source_instance):[A-Za-z0-9_.:-]+\b")
_HINTS: tuple[tuple[QueryHint, tuple[str, ...]], ...]


class ConstraintState(StrEnum):
    ABSENT = "absent"
    RESOLVED_NONEMPTY = "resolved_nonempty"
    RESOLVED_EMPTY = "resolved_empty"
    AMBIGUOUS = "ambiguous"


class TimeRole(StrEnum):
    ANY_EVIDENCE_TIME = "any_evidence_time"
    RECORDED = "recorded_at"
    SOURCE_CREATED = "source_created_at"
    SOURCE_UPDATED = "source_updated_at"


class QueryHint(StrEnum):
    CURRENT = "current"
    HISTORY = "history"
    PROVENANCE = "provenance"
    SOURCE_ACTOR = "source_actor"
    AUTHORITY = "authority"
    REVISION = "revision"
    TEMPORAL = "temporal"


_HINTS = (
    (QueryHint.CURRENT, ("current", "latest", "now")),
    (QueryHint.HISTORY, ("previous", "former", "changed", "history", "historical")),
    (QueryHint.PROVENANCE, ("supports", "evidence", "basis", "why", "because")),
    (QueryHint.SOURCE_ACTOR, ("who said", "according to", "author", "source")),
    (QueryHint.AUTHORITY, ("official", "authoritative", "authority")),
    (QueryHint.REVISION, ("revision", "version", "updated", "changed")),
    (QueryHint.TEMPORAL, ("before", "after", "between", "within", "last")),
)


@dataclass(frozen=True)
class ObjectLexiconEntry:
    object_id: str
    handle: RunHandle
    names: tuple[str, ...]


@dataclass(frozen=True)
class SourceLexiconEntry:
    source_id: str
    handle: RunHandle
    searchable_text: str
    names: tuple[str, ...] = ()


@dataclass(frozen=True)
class ActorLexiconEntry:
    locator: str


class TimeConstraint(Contract):
    role: TimeRole
    start: datetime | None = None
    end: datetime | None = None
    start_inclusive: bool = True
    end_inclusive: bool = True

    @model_validator(mode="after")
    def valid_interval(self) -> TimeConstraint:
        if self.start is None and self.end is None:
            raise ValueError("compiled time constraint requires at least one bound")
        for value in (self.start, self.end):
            if value is not None and value.tzinfo is None:
                raise ValueError("compiled time constraints must be timezone-aware")
        if self.start is not None and self.end is not None and self.start > self.end:
            raise ValueError("compiled time interval cannot be inverted")
        return self


class CompiledQueryFrame(Contract):
    need_id: Annotated[str, Field(pattern=r"^need-[1-4]$")]
    ordinal: Annotated[int, Field(ge=1, le=4)]
    full_text: Annotated[str, Field(min_length=1, max_length=1_000)]
    explicit_evidence_handles: tuple[RunHandle, ...] = ()
    explicit_proposition_handles: tuple[RunHandle, ...] = ()
    hard_object_ids: tuple[str, ...] = ()
    hard_source_ids: tuple[str, ...] = ()
    hard_actor_locators: tuple[str, ...] = ()
    time_constraints: tuple[TimeConstraint, ...] = ()
    soft_object_ids: tuple[str, ...] = ()
    soft_source_ids: tuple[str, ...] = ()
    hints: tuple[QueryHint, ...] = ()
    constraint_state: ConstraintState = ConstraintState.ABSENT
    unresolved: tuple[str, ...] = ()
    compiler_version: str = COMPILER_VERSION
    frame_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def digest_matches_payload(self) -> CompiledQueryFrame:
        payload = self.model_dump(mode="json", exclude={"frame_digest"})
        if self.frame_digest != _digest(payload):
            raise ValueError("compiled query frame digest does not match its payload")
        return self


def anchors_from_contexts(
    context: ContextBundle,
    *additional: ContextBundle,
) -> SearchAnchorSet:
    """Derive trusted Search anchors from already-issued context."""

    contexts = (context, *additional)
    if any(item.snapshot != context.snapshot for item in contexts):
        raise ValueError("Search anchor contexts must share one frozen snapshot")
    objects = {item.handle for value in contexts for item in value.resolved_objects}
    sources = {item.handle for value in contexts for item in value.source_context}
    current = {item.handle for value in contexts for item in value.current_propositions}
    historical = {item.handle for value in contexts for item in value.historical_predecessors}
    evidence = {item.handle for value in contexts for item in value.visible_evidence}
    triggers = {
        handle
        for value in contexts
        for handle in (*value.trigger.evidence_handles, value.trigger.previous_evidence_handle)
        if handle is not None
    }
    shown = {*objects, *sources, *current, *historical, *evidence}
    return SearchAnchorSet(
        mode=context.mode,
        trigger_evidence_handles=tuple(sorted(triggers, key=str)),
        object_handles=tuple(sorted(objects, key=str)),
        source_handles=tuple(sorted(sources, key=str)),
        current_proposition_handles=tuple(sorted(current, key=str)),
        historical_proposition_handles=tuple(sorted(historical, key=str)),
        shown_evidence_handles=tuple(sorted(evidence, key=str)),
        shown_handles=tuple(sorted(shown, key=str)),
    )


def compile_questions(
    questions: tuple[str, ...],
    anchors: SearchAnchorSet,
    *,
    frozen_at: datetime,
    objects: tuple[ObjectLexiconEntry, ...] = (),
    sources: tuple[SourceLexiconEntry, ...] = (),
    actors: tuple[ActorLexiconEntry, ...] = (),
    trusted_hard_object_ids: tuple[str, ...] = (),
    exact_evidence_by_question: dict[str, tuple[RunHandle, ...]] | None = None,
    compiler_version: str = COMPILER_VERSION,
) -> tuple[CompiledQueryFrame, ...]:
    """Compile one-to-four questions without an interpretation-model call."""

    if frozen_at.tzinfo is None:
        raise ValueError("query compilation requires a timezone-aware frozen snapshot")
    if compiler_version not in SUPPORTED_COMPILER_VERSIONS:
        raise ValueError("query compiler version is unavailable")
    return tuple(
        _compile_one(
            question,
            ordinal,
            anchors,
            frozen_at=frozen_at,
            objects=objects,
            sources=sources,
            actors=actors,
            trusted_hard_object_ids=trusted_hard_object_ids,
            exact_evidence=(exact_evidence_by_question or {}).get(question, ()),
            compiler_version=compiler_version,
        )
        for ordinal, question in enumerate(questions, start=1)
    )


def _compile_one(
    question: str,
    ordinal: int,
    anchors: SearchAnchorSet,
    *,
    frozen_at: datetime,
    objects: tuple[ObjectLexiconEntry, ...],
    sources: tuple[SourceLexiconEntry, ...],
    actors: tuple[ActorLexiconEntry, ...],
    trusted_hard_object_ids: tuple[str, ...],
    exact_evidence: tuple[RunHandle, ...] = (),
    compiler_version: str = COMPILER_VERSION,
) -> CompiledQueryFrame:
    issued = {str(handle): handle for handle in anchors.shown_handles}
    explicit_handles: list[RunHandle] = list(exact_evidence)
    unresolved: list[str] = []
    for match in _HANDLE.finditer(question):
        literal = match.group(0)
        handle = issued.get(literal)
        if handle is None:
            unresolved.append(f"unissued_handle:{literal}")
        else:
            explicit_handles.append(handle)

    normalized_question = _normalize(question)
    hard_objects: set[str] = set()
    hard_objects.update(trusted_hard_object_ids)
    named_objects: set[str] = set()
    ambiguous_names: set[str] = set()
    matches_by_span: dict[tuple[int, int, str], set[str]] = {}
    for item in objects:
        for name in item.names:
            normalized_name = _normalize(name)
            if not normalized_name:
                continue
            for match in re.finditer(
                rf"(?<!\w){re.escape(normalized_name)}(?!\w)", normalized_question
            ):
                matches_by_span.setdefault(
                    (match.start(), match.end(), normalized_name), set()
                ).add(item.object_id)
    selected_spans: list[tuple[int, int]] = []
    selected_matches: list[tuple[str, set[str]]] = []
    for (start, end, name), object_ids in sorted(
        matches_by_span.items(),
        key=lambda item: (-(item[0][1] - item[0][0]), item[0][0], item[0][2]),
    ):
        if any(
            start < selected_end and end > selected_start
            for selected_start, selected_end in selected_spans
        ):
            continue
        selected_spans.append((start, end))
        selected_matches.append((name, object_ids))
    for name, object_ids in selected_matches:
        if len(object_ids) == 1:
            named_objects.update(object_ids)
        else:
            ambiguous_names.add(name)
            unresolved.append(f"ambiguous_object:{name}")

    object_by_handle = {item.handle: item.object_id for item in objects}
    source_by_handle = {item.handle: item.source_id for item in sources}
    hard_objects.update(
        object_by_handle[item] for item in explicit_handles if item in object_by_handle
    )
    hard_sources = {
        item.source_id
        for item in sources
        if _contains_phrase(normalized_question, _normalize(item.source_id))
        or _contains_phrase(normalized_question, _normalize(item.searchable_text))
        or any(_contains_phrase(normalized_question, _normalize(name)) for name in item.names)
        or str(item.handle) in question
    }
    hard_sources.update(
        source_by_handle[item] for item in explicit_handles if item in source_by_handle
    )
    hard_actors = {
        item.locator
        for item in actors
        if _contains_phrase(normalized_question, _normalize(item.locator))
    }
    time_constraints, time_unresolved = _parse_time(question, frozen_at)
    unresolved.extend(time_unresolved)
    hints = tuple(
        hint
        for hint, phrases in _HINTS
        if any(_contains_phrase(normalized_question, phrase) for phrase in phrases)
    )

    # The visible catalog resolves names; visibility alone is not query relevance.
    # Unambiguous names guide soft paths. Explicit handles/filters remain hard, and
    # the hard-only path still searches broadly for unbound and differently named sources.
    soft_objects = named_objects - hard_objects
    if compiler_version == "deterministic-query-v7":
        # Resume already frozen work exactly. New snapshots always select v8.
        soft_objects.update(
            object_by_handle[handle]
            for handle in anchors.object_handles
            if handle in object_by_handle and object_by_handle[handle] not in hard_objects
        )
    soft_sources = {
        source_by_handle[handle]
        for handle in anchors.source_handles
        if handle in source_by_handle and source_by_handle[handle] not in hard_sources
    }
    if ambiguous_names:
        state = ConstraintState.AMBIGUOUS
    elif hard_objects or hard_sources or hard_actors or time_constraints or explicit_handles:
        state = ConstraintState.RESOLVED_NONEMPTY
    elif any(item.startswith("unissued_handle:") for item in unresolved):
        state = ConstraintState.RESOLVED_EMPTY
    else:
        state = ConstraintState.ABSENT

    payload = {
        "need_id": f"need-{ordinal}",
        "ordinal": ordinal,
        "full_text": question,
        "explicit_evidence_handles": tuple(
            sorted(
                (item for item in explicit_handles if item.kind == HandleKind.EVIDENCE),
                key=str,
            )
        ),
        "explicit_proposition_handles": tuple(
            sorted(
                (item for item in explicit_handles if item.kind == HandleKind.PROPOSITION),
                key=str,
            )
        ),
        "hard_object_ids": tuple(sorted(hard_objects)),
        "hard_source_ids": tuple(sorted(hard_sources)),
        "hard_actor_locators": tuple(sorted(hard_actors)),
        "time_constraints": time_constraints,
        "soft_object_ids": tuple(sorted(soft_objects)),
        "soft_source_ids": tuple(sorted(soft_sources)),
        "hints": hints,
        "constraint_state": state,
        "unresolved": tuple(sorted(set(unresolved))),
        "compiler_version": compiler_version,
    }
    return CompiledQueryFrame.model_validate(
        {**payload, "frame_digest": _digest(_jsonable(payload))}
    )


def _parse_time(
    question: str,
    frozen_at: datetime,
) -> tuple[tuple[TimeConstraint, ...], tuple[str, ...]]:
    role = _time_role(question)
    explicit_role = role or TimeRole.ANY_EVIDENCE_TIME
    between = _BETWEEN.search(question)
    if between is not None:
        start_text = between.group(1) or between.group(3)
        end_text = between.group(2) or between.group(4)
        start = _date_at_start(start_text, frozen_at)
        end = _date_at_end(end_text, frozen_at)
        return (TimeConstraint(role=explicit_role, start=start, end=end),), ()
    bound = _BEFORE_AFTER.search(question)
    if bound is not None:
        direction, date_text, time_text = bound.groups()
        point = _parse_iso(date_text, time_text, frozen_at)
        if point is None:
            return (), ("unparsed_time",)
        if direction.casefold() == "before":
            return (TimeConstraint(role=explicit_role, end=point, end_inclusive=False),), ()
        return (TimeConstraint(role=explicit_role, start=point, start_inclusive=False),), ()
    relative = _LAST_DAYS.search(question)
    if relative is not None:
        days = int(relative.group(1))
        if not 1 <= days <= 366:
            return (), ("relative_time_out_of_range",)
        return (
            TimeConstraint(
                role=explicit_role,
                start=frozen_at - timedelta(days=days),
                end=frozen_at,
            ),
        ), ()
    iso = _ISO_DATE.search(question)
    if iso is not None:
        if role is None:
            return (), ("semantic_or_event_time_not_hard_filtered",)
        point = _parse_iso(iso.group(1), iso.group(2), frozen_at)
        if point is None:
            return (), ("unparsed_time",)
        return (
            TimeConstraint(
                role=role,
                start=point.replace(hour=0, minute=0, second=0, microsecond=0),
                end=point.replace(hour=23, minute=59, second=59, microsecond=999999),
            ),
        ), ()
    if any(word in _normalize(question).split() for word in ("before", "after", "between")):
        return (), ("ambiguous_time_phrase",)
    return (), ()


def _time_role(question: str) -> TimeRole | None:
    normalized = _normalize(question)
    if any(
        phrase in normalized
        for phrase in (
            "source created",
            "source creation time",
            "source published",
            "publication time",
            "published at",
        )
    ) or re.search(r"\bpublish(?:ed)?\s+(?:before|after|between|from|on|at)\b", normalized):
        return TimeRole.SOURCE_CREATED
    if any(
        phrase in normalized
        for phrase in (
            "source updated",
            "source update time",
            "source modified",
            "last modified at",
            "modified at",
        )
    ) or re.search(r"\b(?:updated|modified)\s+(?:before|after|between|from|on|at)\b", normalized):
        return TimeRole.SOURCE_UPDATED
    if any(
        phrase in normalized
        for phrase in (
            "evidence recorded",
            "recorded at",
            "evidence stored",
            "stored at",
        )
    ) or re.search(r"\b(?:recorded|stored)\s+(?:before|after|between|from|on|at)\b", normalized):
        return TimeRole.RECORDED
    if any(
        phrase in normalized
        for phrase in (
            "evidence time",
            "source time",
        )
    ):
        return TimeRole.ANY_EVIDENCE_TIME
    return None


def _parse_iso(date_text: str, time_text: str | None, frozen_at: datetime) -> datetime | None:
    value = date_text if time_text is None else f"{date_text}T{time_text}"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=frozen_at.tzinfo)
    return parsed


def _date_at_start(value: str, frozen_at: datetime) -> datetime:
    parsed = _parse_iso(value, None, frozen_at)
    if parsed is None:
        raise ValueError("invalid ISO date after compiler grammar match")
    return parsed.replace(hour=0, minute=0, second=0, microsecond=0)


def _date_at_end(value: str, frozen_at: datetime) -> datetime:
    return _date_at_start(value, frozen_at).replace(
        hour=23, minute=59, second=59, microsecond=999999
    )


def _normalize(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _contains_phrase(text: str, phrase: str) -> bool:
    if not phrase:
        return False
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text) is not None


def _jsonable(value: object) -> object:
    if isinstance(value, Contract):
        return value.model_dump(mode="json")
    if isinstance(value, RunHandle):
        return value.model_dump(mode="json")
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    return value


def _digest(value: object) -> str:
    encoded = json.dumps(
        _jsonable(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(encoded).hexdigest()
