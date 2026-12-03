from types import SimpleNamespace

from fyralis.providers.question_quotes import source_leads


def test_known_unread_facet_survives_the_last_search():
    entry = SimpleNamespace(
        entry_version_id="facet",
        dimension="Who proposed the deployment sequence?",
        statement="Recorded preparation. " * 30
        + "The sequence includes finance and distribution constraints.",
        supporting_evidence_handles=(
            SimpleNamespace(token="read"),
            SimpleNamespace(token="missing"),
        ),
        corroborating_evidence_handles=(),
    )
    request = SimpleNamespace(
        question_state_entry_version_ids=("facet",),
        object_local_states=(SimpleNamespace(entries=(entry,)),),
        remaining_search_rounds=0,
    )
    lead = source_leads(request, {"read"})[0]
    assert lead["unread_original_references"] == ["missing"]
    assert lead["read_original_references"] == ["read"]
    assert "finance and distribution" in lead["excerpt"]
    unread = source_leads(request, set())[0]
    assert unread["question"] == entry.dimension
    assert unread["unread_original_references"] == ["read", "missing"]
    assert unread["excerpt"] == entry.statement
