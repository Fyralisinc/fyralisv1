import re

_CITATION = re.compile(r"(?<!\\)⟦([A-Za-z0-9][A-Za-z0-9_.:-]*)⟧")
_ESCAPABLE_CITATION = re.compile(r"(?<!\\)(⟦[A-Za-z0-9][A-Za-z0-9_.:-]*⟧)")


def citation_tokens(value: str) -> tuple[str, ...]:
    """Return unescaped reserved citation tokens in first-occurrence order."""

    return tuple(dict.fromkeys(match.group(1) for match in _CITATION.finditer(value)))


def require_citations(value: str, field: str) -> None:
    if not citation_tokens(value):
        raise ValueError(f"{field} requires at least one issued Evidence citation")


def strip_citations(value: str, *, issued_references: tuple[str, ...] = ()) -> str:
    """Remove trusted citation markers from model-authored language."""

    stripped = _CITATION.sub("", value)
    if issued_references:
        stripped = re.sub(r"\s*\[citations?\](?=[.!?]?$)", "", stripped, flags=re.I)
        reference = "(?:" + "|".join(re.escape(item) for item in issued_references) + ")"
        # Remove only a trailing annotation made entirely of issued references.
        # Keep unknown tokens, substantive parentheticals and quoted source text.
        for opening, closing in (("(", ")"), ("[", "]")):
            stripped = re.sub(
                r"\s*"
                + re.escape(opening)
                + r"(?:(?:State|Citations):\s*)?"
                + reference
                + r"(?:\s*[,;]\s*"
                + reference
                + r")*"
                + re.escape(closing)
                + r"(?=[.!?]?$)",
                "",
                stripped,
            )
    stripped = re.sub(r"[ \t]+([,.;:!?])", r"\1", stripped)
    return " ".join(stripped.split())


def escape_reserved_citations(value: str) -> str:
    """Escape citation-shaped source text before presenting it to a model."""

    return _ESCAPABLE_CITATION.sub(r"\\\1", value)
