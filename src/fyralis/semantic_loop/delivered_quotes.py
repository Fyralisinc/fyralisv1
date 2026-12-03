"""Resolve only provable initial-case formatting to an issued original quotation."""

from collections.abc import Mapping, Sequence
from typing import Any


def resolve_delivered_quote(quote: str, texts: Sequence[str]) -> str | None:
    if not quote.strip():
        return None
    if any(quote in text for text in texts):
        return quote
    # No whitespace, punctuation, word, source or read-range inference. Return
    # actual delivered wording, never the model's independently spelled variant.
    candidates = {
        initial + quote[1:]
        for initial in (quote[:1].lower(), quote[:1].upper())
        if len(initial) == 1 and any(initial + quote[1:] in text for text in texts)
    }
    return next(iter(candidates)) if len(candidates) == 1 else None


def normalize_delivered_quotes(
    value: Any, delivered: Mapping[str, Sequence[str]], *, path: str = ""
) -> tuple[Any, list[dict[str, str]]]:
    """Copy typed review JSON, returning every invalid citation path together."""
    issues: list[dict[str, str]] = []
    if isinstance(value, list):
        items = []
        for index, item in enumerate(value):
            normalized, errors = normalize_delivered_quotes(item, delivered, path=f"{path}/{index}")
            items.append(normalized)
            issues.extend(errors)
        return items, issues
    if not isinstance(value, dict):
        return value, issues
    result: dict[str, Any] = {}
    for key, item in value.items():
        result[key], errors = normalize_delivered_quotes(item, delivered, path=f"{path}/{key}")
        issues.extend(errors)
    if isinstance(value.get("source"), str) and isinstance(value.get("quote"), str):
        if value["source"] not in delivered:
            issues.append(
                {
                    "path": path + "/source",
                    "source": value["source"],
                    "error": "Use a currently issued source handle from this review's "
                    "current source catalog",
                }
            )
            return result, issues
        exact = resolve_delivered_quote(value["quote"], delivered[value["source"]])
        if exact is None:
            issues.append(
                {
                    "path": path + "/quote",
                    "source": value["source"],
                    "error": "Quote must appear in delivered original text from an issued source; "
                    "read or correct it",
                }
            )
        else:
            result["quote"] = exact
    return result, issues
