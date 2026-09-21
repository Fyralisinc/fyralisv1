import pytest

from scripts.run_er_scenario import parse_scenario, parse_scenario_document


def test_parse_source_labelled_scenario() -> None:
    records = parse_scenario(
        "Slack: <@U100> approved Atlas.\n\n"
        "Jira: ATLAS-42 is ready.\n\n"
        "Document brief-a: Maya Chen approved Atlas."
    )

    assert [(item.source_type, item.source_instance) for item in records] == [
        ("slack", "slack"),
        ("jira", "jira"),
        ("document", "documents"),
    ]


def test_parse_unlabelled_paragraph_as_document() -> None:
    records = parse_scenario("Maya Chen approved Atlas.\n\nAtlas launches Friday.")
    assert [item.source_type for item in records] == ["document", "document"]
    assert [item.content for item in records] == [
        "Maya Chen approved Atlas.",
        "Atlas launches Friday.",
    ]


def test_parse_rejects_empty_input() -> None:
    with pytest.raises(ValueError, match="at least one"):
        parse_scenario("  \n")


def test_parse_realistic_headers_and_excludes_evaluation_context() -> None:
    parsed = parse_scenario_document(
        "Slack #atlas-launch: Maya approved Atlas.\n\n"
        "Jira ATLAS-42: Status: Ready.\n\n"
        "GitHub repository atlas-api, PR #17: Maya approved.\n\n"
        "Document atlas-launch-brief.md: Status: Current.\n\n"
        "Known people include Maya Chen, also referred to as Maya.\n\n"
        "Potential relationships include Maya Chen = Maya."
    )

    assert [item.source_type for item in parsed.records] == [
        "slack",
        "jira",
        "github",
        "document",
    ]
    assert parsed.records[1].content.startswith("ATLAS-42.")
    assert parsed.records[2].source_instance == "github"
    assert parsed.records[3].source_item == "atlas-launch-brief-md"
    assert "Potential relationships" in parsed.evaluation_context


def test_parse_retains_non_equivalence_notes_outside_evidence() -> None:
    context = (
        "Known people include Maya Chen.\n\n"
        "Potential non-equivalences include Stripe != Production Stripe; "
        "Atlas API != Atlas Risk Engine."
    )
    parsed = parse_scenario_document(f"Slack #atlas: Maya approved Atlas.\n\n{context}")

    assert len(parsed.records) == 1
    assert "Potential non-equivalences" in parsed.evaluation_context
