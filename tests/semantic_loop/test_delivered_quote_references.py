"""Issued snippets and delivered quotation support are separate reference facts."""

from fyralis.semantic_loop.delivered_quotes import normalize_delivered_quotes


def test_unissued_source_is_distinct_from_issued_unread_or_nonmatching_original():
    value = [
        {"source": source, "quote": "Proof is pending."}
        for source in ("unknown", "issued-unread", "issued-partial", "issued-original")
    ]
    normalized, issues = normalize_delivered_quotes(
        value,
        {
            "issued-unread": [],
            "issued-partial": ["Orientation only."],
            "issued-original": ["Proof is pending."],
        },
    )
    assert [issue["path"] for issue in issues] == ["/0/source", "/1/quote", "/2/quote"]
    assert "currently issued" in issues[0]["error"]
    assert all("delivered original" in issue["error"] for issue in issues[1:])
    assert normalized == value
    corrected, issues = normalize_delivered_quotes(
        {"source": "issued-original", "quote": "proof is pending."},
        {"issued-original": ["Proof is pending."]},
    )
    assert issues == [] and corrected["quote"] == "Proof is pending."
