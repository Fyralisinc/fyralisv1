"""Shared source-detail intent for lookup routing, tools and final admission."""

import re
import unicodedata

NATIVE_CONVERSATION_HISTORY = "\n\nNative conversation history ("
EARLIER_SAVED_CONVERSATION = "\n\nEarlier saved conversation ("


def without_conversation_history(question: str) -> str:
    return question.partition(NATIVE_CONVERSATION_HISTORY)[0].partition(
        EARLIER_SAVED_CONVERSATION
    )[0]


def _raw_question(question: str) -> str:
    current = without_conversation_history(question).partition("\n\nReading context (")[0]
    return current.partition("\nSelected pursuit (orientation, not independent Evidence):\n")[0]


def broader_state_requested(question: str) -> bool:
    """An explicit research request, rather than a request for an apology."""
    raw = _raw_question(question)
    if re.match(r"\s*(?:please\s+)?(?:don't|dont|do not|avoid|stop)\b", raw, re.I):
        return False
    return bool(
        re.search(r"\b(?:search|look|check|review|consider|investigate)\b", raw, re.I)
        and re.search(r"\b(?:more|broader|broadly|wider|widely|again|other|all)\b", raw, re.I)
    )


def state_retrieval_question(question: str) -> str:
    """Retain a follow-up's user referents without searching old assistant claims."""
    question = without_conversation_history(question)
    raw = _raw_question(question)
    refers_back = bool(
        re.search(
            r"\b(?:those|these|them|above|earlier|previous|that|this|it)\b",
            raw,
            re.I,
        )
        or re.fullmatch(r"\s*why[?!.\s]*", raw, re.I)
    )
    if (not broader_state_requested(question) and not refers_back) or (
        "\nSelected pursuit (orientation, not independent Evidence):\n" in question
    ):
        return question
    prior_questions = re.findall(r"(?m)^Question: (.+)$", question)
    if not prior_questions:
        return question
    return "\n".join((raw, prior_questions[-1]))


def recent_company_question(question: str) -> bool:
    """Relative-time company overviews need chronological recall, not topical neighbors.

    Topic-specific and explicitly dated comparisons retain their ordinary ranking.
    This is a retrieval hint only; it never establishes an event's importance or truth.
    """
    raw = state_retrieval_question(question)
    raw = _raw_question(raw)
    return bool(
        re.search(r"\b(?:recent|recently|latest|lately|new|now|this week|last week)\b", raw, re.I)
        and (
            (
                re.search(
                    r"\b(?:company|business|organization|organisation|company-wide)\b", raw, re.I
                )
                and re.search(
                    r"\b(?:happened|highlights|developments|updates|news|events|overview)\b"
                    r"|\b(?:most important|most significant|biggest|matters most)\b",
                    raw,
                    re.I,
                )
            )
            or re.search(r"\bwhat(?:'s| is| has)?\s+(?:happened|changed|new)\b", raw, re.I)
        )
    )


def source_references(question: str) -> tuple[str, ...]:
    """The existing exact-source reader accepts up to three user references."""
    references = tuple(
        dict.fromkeys(
            match.group(0).rstrip(".,;") if "://" in match.group(0) else match.group(0).upper()
            for match in re.finditer(
                r'[a-z][a-z0-9+.-]*://[^\s<>"\])]+|(?<![\w-])[A-Z][A-Z0-9]+-\d+(?![\w-])',
                _raw_question(question),
                re.I,
            )
        )
    )
    return references if len(references) <= 3 else ()



def linked_source_question(question: str) -> str | None:
    """Resolve the company record that links to a URL mentioned by the asker."""
    raw = _raw_question(question)
    match = re.search(
        r"\b(?:(slack)\s+)?(messages?|notes?|records?|documents?|issues?)\b"
        r"[^.!?\n]{0,160}?\b(?:links?(?:\s+to)?|references?|cites?)\s+<?"
        r"(https?://[^\s<>\"`\])]+)",
        raw,
        re.I,
    )
    if match is None:
        return None
    reference = match.group(3).rstrip(".,;")
    kind = "messages" if match.group(1) else "sources"
    return f"{kind} linking to <{reference}>"


def explicit_source_read(question: str) -> bool:
    """Preserve strict original reads; an incidental identifier is only a lookup hint."""
    raw = _raw_question(question).strip()
    reference = r"[a-z][a-z0-9+.-]*://[^\s<>]+|[A-Z][A-Z0-9]+-\d+"
    return (
        requires_originals(raw)
        or bool(
            re.match(
                rf"for\s+<?(?:{reference})>?(?:[,.:\s]|$)",
                raw,
                re.I,
            )
        )
        or bool(
            re.fullmatch(
                rf"(?:please\s+)?(?:read|open|fetch|show)\s+<?(?:{reference})>?"
                r"(?:\s+about\s+.+)?\s*",
                raw,
                re.I,
            )
        )
        or bool(re.fullmatch(r"[a-z][a-z0-9+.-]*://[^\s<>]+", raw, re.I))
    )


def first_person_question(question: str) -> bool:
    addressed = re.sub(r"\b(?:tell|show|give)\s+me\b", "", _raw_question(question), flags=re.I)
    return bool(re.search(r"\b(?:I|me|my)\b", addressed, re.I))


def comparison_question(question: str) -> bool:
    raw = _raw_question(state_retrieval_question(question))
    return bool(
        re.search(
            r"\b(?:compare|comparison|comparing|differ|different|difference|differences)\b"
            r"|\b(?:what|how)\b[^.?!]*\bchanged\b|\bchanges\s+between\b",
            raw,
            re.I,
        )
    )


def explicit_month_days(text: str) -> frozenset[tuple[int, int]]:
    """Soft discovery hints only. Source-time constraints still use native Retrieval."""
    months = {
        name: index
        for index, name in enumerate(
            ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1
        )
    }
    values = {
        (months[month[:3].casefold()], int(day))
        for month, day in re.findall(
            r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})\b",
            text,
            re.I,
        )
        if 1 <= int(day) <= 31
    }
    values.update(
        (int(month), int(day)) for month, day in re.findall(r"\b\d{4}-(\d{2})-(\d{2})\b", text)
    )
    return frozenset(values)


def quotation_requested(question: str) -> bool:
    return bool(
        re.search(
            r"\b(?:quote|quotation|verbatim|exact wording|exact words|word[ -]for[ -]word)\b",
            _raw_question(question),
            re.I,
        )
    )


def exact_quotation(text: str, passages: tuple[str, ...]) -> bool:
    """Typography/whitespace normalization only; never semantic paraphrase matching."""

    def normalize(value: str) -> str:
        value = unicodedata.normalize("NFKC", value)
        return " ".join(value.translate(str.maketrans("\u2019\u2018“”", "''\"\"")).split())

    return any(normalize(text) in normalize(passage) for passage in passages)


def quoted_passages(text: str) -> tuple[str, ...]:
    return tuple(
        part
        for part in (
            *re.findall(r'["“]([^"”\n]{12,})["”]', text),
            *re.findall(r"(?m)^>\s*(.{12,})$", text),
        )
        if part.strip()
    )


def requires_originals(question: str) -> bool:
    # Goal reading appends trusted orientation and history guidance to the user's question.
    # Classify the user's request, not that internal guidance, when deciding whether Search
    # must be the first model action.
    raw_question = _raw_question(question)
    question = " ".join(raw_question.casefold().split())
    words = set(re.findall(r"[a-z]+", question))
    if quotation_requested(question):
        return True
    if "originals" in words:
        return True
    if "original" in words and words & {
        "record",
        "records",
        "source",
        "sources",
        "report",
        "reports",
        "ticket",
        "tickets",
        "description",
        "descriptions",
        "comment",
        "comments",
        "passage",
        "passages",
        "statement",
        "statements",
        "text",
        "wording",
    }:
        return True
    # Company histories and comparisons use qualified State. Only an explicit
    # source-checking operation requires reading raw originals.
    if words & {"description", "descriptions"} and words & {"comment", "comments"}:
        return True
    if re.fullmatch(r"(?:please\s+)?compare\s+(?:the\s+)?sources[.?!]?", question):
        return True
    if re.search(
        r"\b(?:verify|validate|check|challenge)\b[^.?!]*"
        r"\b(?:sources?|evidence|citations?|claims?|provenance)\b",
        question,
    ) or re.search(
        r"\b(?:sources?|records?|reports?|citations?)\b[^.?!]*"
        r"\b(?:contradict|disagree|misquote|accurate|accurately)\b",
        question,
    ):
        return True
    if (
        words & {"source", "sources", "evidence", "citation", "citations"}
        and words & {"claim", "claims", "answer", "answers"}
        and words & {"support", "supports", "supported", "reflect", "reflects"}
    ):
        return True
    # An audit can be the company's work, rather than an instruction to inspect
    # original sources. Require explicit source-audit intent instead of matching
    # the substring in a project name or in "auditor".
    if re.search(
        r"\baudit(?:ing)?\s+(?:of\s+)?"
        r"(?:(?:the|this|that|these|those|our|your|my)\s+)?"
        r"(?:cited\s+)?"
        r"(?:evidence|sources?|records?|citations?|claims?|answers?|provenance)\b",
        question,
    ):
        return True
    return any(
        phrase in question
        for phrase in (
            "exact wording",
            "exact words",
            "quote",
            "verbatim",
            "source comparison",
            "source audit",
            "evidence audit",
            "audit trail",
            "what did the source",
            "what does the source",
            "source say",
            "source report",
        )
    )
