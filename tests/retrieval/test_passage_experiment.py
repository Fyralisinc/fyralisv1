"""Core gate for an evaluation-only selector; no production contract claimed."""

from itertools import pairwise

from scripts.qualify_retrieval_passages import select_passages


def test_exact_unicode_spans_keep_adjacent_qualification():
    text = (
        "Background café.\n\nOperators approved for launch.\n\n"
        "Only if Security signs off.\n\nUnrelated detail."
    )
    spans = select_passages(text, "Were operators approved for launch?")
    assert spans
    assert all(text[p["start"] : p["end"]] == p["text"] for p in spans)
    assert "Only if Security signs off." in "".join(p["text"] for p in spans)
    assert all(a["end"] < b["start"] for a, b in pairwise(spans))


def test_no_matching_paragraph_returns_no_passage():
    assert select_passages("Database backup status.", "Who approved operator launch?") == []


def test_long_paragraph_is_not_silently_cut():
    text = "Operator decision: " + "retained condition " * 1000
    assert select_passages(text, "Operator decision") == [
        {"start": 0, "end": len(text), "text": text}
    ]
