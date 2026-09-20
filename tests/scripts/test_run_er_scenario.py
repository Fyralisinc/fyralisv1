import pytest

from scripts.run_er_scenario import parse_scenario


def test_parse_source_labelled_scenario() -> None:
    records = parse_scenario(
        "Slack: <@U100> approved Atlas.\n"
        "Jira: ATLAS-42 is ready.\n"
        "Document brief-a: Maya Chen approved Atlas."
    )

    assert [(item.source_type, item.source_label) for item in records] == [
        ("slack", "default"),
        ("jira", "default"),
        ("document", "brief-a"),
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
