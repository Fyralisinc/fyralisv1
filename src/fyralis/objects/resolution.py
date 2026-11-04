import re
from dataclasses import dataclass

from fyralis.foundation import ObjectId


@dataclass(frozen=True)
class GroundingCandidate:
    object_id: ObjectId
    names: tuple[str, ...]
    is_person: bool = False


@dataclass(frozen=True)
class GroundingMatch:
    text: str
    start: int
    end: int
    object_ids: tuple[ObjectId, ...]


# Grammatical it/its may refer to a clause, defect or report, not a registered Object.
# Do not infer an identity or an unresolved Object from those words alone. Explicit
# registered names still use exact matching below.
_REFERENCE_PATTERN = re.compile(
    r"(?<!\w)(?:he|she|they|him|her|them|his|hers|their|theirs|former|latter)(?!\w)",
    re.IGNORECASE,
)
_ALWAYS_UNRESOLVED_REFERENCES = frozenset({"former", "latter"})
_PERSON_REFERENCES = frozenset({"he", "she", "him", "her", "his", "hers"})
_SENTENCE_BOUNDARY_PATTERN = re.compile(r"[.!?\n]")


def exact_grounding_matches(
    meaning: str, candidates: tuple[GroundingCandidate, ...]
) -> tuple[GroundingMatch, ...]:
    by_span: dict[tuple[int, int, str], set[ObjectId]] = {}
    for candidate in candidates:
        for name in sorted(set(candidate.names), key=lambda item: (-len(item), item.casefold())):
            if not name.strip():
                continue
            pattern = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.IGNORECASE)
            for match in pattern.finditer(meaning):
                key = (match.start(), match.end(), match.group(0))
                by_span.setdefault(key, set()).add(candidate.object_id)
    all_matches = [
        GroundingMatch(
            text=text,
            start=start,
            end=end,
            object_ids=tuple(sorted(object_ids, key=str)),
        )
        for (start, end, text), object_ids in by_span.items()
    ]
    matches: list[GroundingMatch] = []
    for item in sorted(
        all_matches,
        key=lambda match: (match.start, -(match.end - match.start), match.text.casefold()),
    ):
        if any(item.start < selected.end and selected.start < item.end for selected in matches):
            continue
        matches.append(item)
    occupied = [(item.start, item.end) for item in matches]
    person_ids = {candidate.object_id for candidate in candidates if candidate.is_person}
    for reference in _REFERENCE_PATTERN.finditer(meaning):
        if any(start <= reference.start() and reference.end() <= end for start, end in occupied):
            continue
        normalized = reference.group(0).casefold()
        if normalized not in _ALWAYS_UNRESOLVED_REFERENCES and _has_prior_grounded_name(
            meaning,
            reference.start(),
            matches,
            person_ids if normalized in _PERSON_REFERENCES else None,
        ):
            # The named Objects already carry canonical identity. A local pronoun is grammatical
            # reference, not evidence that the model introduced another Object. We deliberately do
            # not assign the pronoun to one Object or grant any additional identity authority.
            continue
        matches.append(
            GroundingMatch(
                text=reference.group(0),
                start=reference.start(),
                end=reference.end(),
                object_ids=(),
            )
        )
    return tuple(
        sorted(matches, key=lambda item: (item.start, -(item.end - item.start), item.text))
    )


def _has_prior_grounded_name(
    meaning: str,
    reference_start: int,
    matches: list[GroundingMatch],
    required_ids: set[ObjectId] | None = None,
) -> bool:
    sentence_start = 0
    for boundary in _SENTENCE_BOUNDARY_PATTERN.finditer(meaning, 0, reference_start):
        sentence_start = boundary.end()
    return any(
        item.object_ids
        and sentence_start <= item.start
        and item.end <= reference_start
        and (required_ids is None or bool(set(item.object_ids) & required_ids))
        for item in matches
    )


def is_grammatical_reference(text: str) -> bool:
    """A diagnostic category, not an identity or an antecedent assignment."""
    return _REFERENCE_PATTERN.fullmatch(text) is not None
