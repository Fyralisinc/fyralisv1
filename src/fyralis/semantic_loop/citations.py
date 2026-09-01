import re

_CITATION = re.compile(r"(?<!\\)⟦([A-Za-z0-9][A-Za-z0-9_.:-]*)⟧")
_ESCAPABLE_CITATION = re.compile(r"(?<!\\)(⟦[A-Za-z0-9][A-Za-z0-9_.:-]*⟧)")


def citation_tokens(value: str) -> tuple[str, ...]:
    """Return unescaped reserved citation tokens in first-occurrence order."""

    return tuple(dict.fromkeys(match.group(1) for match in _CITATION.finditer(value)))


def require_citations(value: str, field: str) -> None:
    if not citation_tokens(value):
        raise ValueError(f"{field} requires at least one issued Evidence citation")


def strip_citations(value: str) -> str:
    """Remove trusted citation markers from model-authored language."""

    stripped = _CITATION.sub("", value)
    stripped = re.sub(r"[ \t]+([,.;:!?])", r"\1", stripped)
    return " ".join(stripped.split())


def escape_reserved_citations(value: str) -> str:
    """Escape citation-shaped source text before presenting it to a model."""

    return _ESCAPABLE_CITATION.sub(r"\\\1", value)
