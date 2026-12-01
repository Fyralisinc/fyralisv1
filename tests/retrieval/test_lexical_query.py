from fyralis.retrieval.execution import _lexical_websearch_query
from fyralis.retrieval.postgres import _bootstrap_lexical_text


def _terms(query: str) -> tuple[str, ...]:
    return tuple(item.strip('"') for item in query.split(" OR ") if item)


def test_lexical_query_preserves_terms_without_opaque_envelope_noise() -> None:
    value = " ".join(
        (
            "slack channel user message thread timestamp source metadata content",
            "C09123ABCDE U08123ABCDE 3390a3e2 c33f47aa 85cbf25f Alpen",
            "unilateral withdrawals bitcoin rollup compatibility release",
            *(f"ordinaryterm{index}" for index in range(100)),
        )
    )

    terms = _terms(_lexical_websearch_query(value))

    assert terms
    assert not {"slack", "channel", "user", "message", "thread", "source"} & set(terms)
    assert not {"c09123abcde", "u08123abcde", "3390a3e2", "c33f47aa", "85cbf25f"} & set(terms)
    assert {"unilateral", "withdrawals", "compatibility"} <= set(terms)


def test_lexical_query_is_deterministic_and_keeps_short_business_terms_when_capacity_allows() -> (
    None
):
    value = "Alpen REL 24 ZK rollup Bitcoin Alpen"

    first = _lexical_websearch_query(value)

    assert first == _lexical_websearch_query(value)
    assert set(_terms(first)) == {"alpen", "rel", "24", "zk", "rollup", "bitcoin"}


def test_long_question_preserves_short_subjects_and_issue_keys():
    terms = _terms(
        _lexical_websearch_query(
            "Find implementation architecture compatibility decisions connecting Fluid and Koshi "
            "to PropAMM RFQ KOSHI-112 despite consequential infrastructure replacement discussions"
        )
    )
    assert {"fluid", "koshi", "propamm", "rfq", "112"} <= set(terms)


def test_automatic_bootstrap_bounds_a_long_batch_and_keeps_late_named_subjects():
    filler = " ".join(
        f"ordinary{chr(first)}{chr(second)}"
        for first in range(97, 107)
        for second in range(97, 107)
    )
    query = f"EarlyProject {filler} Fluid Koshi PropAMM LaterProject"

    selected = _terms(_lexical_websearch_query(_bootstrap_lexical_text(query)))

    assert len(selected) == 24
    assert {"earlyproject", "fluid", "koshi", "propamm", "laterproject"} <= set(selected)
    assert _bootstrap_lexical_text(query) == _bootstrap_lexical_text(query)
    assert _bootstrap_lexical_text("Fluid Koshi PropAMM") == "Fluid Koshi PropAMM"
