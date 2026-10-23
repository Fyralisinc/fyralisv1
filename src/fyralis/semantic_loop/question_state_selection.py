"""Exact question subjects prioritize a read neighborhood without defining scope."""

import re
from collections.abc import Mapping

from fyralis.foundation import ObjectId


def question_state_focus(
    question: str,
    names: Mapping[ObjectId, tuple[str, ...]],
) -> tuple[frozenset[ObjectId], re.Pattern[str] | None]:
    """Keep longest explicit name occurrences, collisions and complete issue keys.

    Callers supply authorized names only. These are soft relevance hints, not an
    identity decision or an exhaustive scope. Independently repeated names survive.
    """
    matches: list[tuple[int, int, ObjectId, str]] = []
    for object_id, aliases in names.items():
        for alias in aliases:
            for match in re.finditer(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", question, re.I):
                matches.append((match.start(), match.end(), object_id, alias))
    retained: list[tuple[int, int, ObjectId, str]] = []
    for span in sorted(matches, key=lambda item: (-(item[1] - item[0]), item[0], str(item[2]))):
        if any(
            start <= span[0] and span[1] <= end and (start, end) != (span[0], span[1])
            for start, end, _, _ in retained
        ):
            continue
        retained.append(span)
    subjects = frozenset(item[2] for item in retained)
    identifiers = re.findall(r"\b[a-z][a-z0-9]*-\d+\b", question, re.I)
    phrases = tuple(dict.fromkeys([item[3] for item in retained] + identifiers))
    pattern = (
        re.compile(
            "|".join(r"(?<![\w-])" + re.escape(phrase) + r"(?![\w-])" for phrase in phrases),
            re.I,
        )
        if phrases
        else None
    )
    return subjects, pattern
