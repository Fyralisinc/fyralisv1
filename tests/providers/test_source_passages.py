"""The host locates explicit mentions without a model-authored quote coordinate."""

import pytest

from fyralis.providers.source_passages import (
    PassageLocationError,
    issue_passages,
    locate_supported_surface,
    locate_surface,
)


def test_passage_locator_maps_one_same_word_mention_to_raw_source() -> None:
    source = "Circle, agreed to help.\n\nFluid depends on Circle."
    passages = issue_passages("S4", source)
    assert [item.handle for item in passages] == ["S4/P1"]
    assert locate_surface(source, passages[0], "fluid") == (25, 30)
    with pytest.raises(PassageLocationError, match="ambiguous"):
        locate_surface(source, passages[0], "Circle")
    assert source[slice(*locate_surface(source, passages[0], "Circle", occurrence=2))] == ("Circle")


def test_unique_source_support_excerpt_disambiguates_repeated_mention() -> None:
    source = "Agora may sign.\n\nLater, Agora signed the term sheet."
    passage = issue_passages("S1", source)[0]
    assert locate_surface(source, passage, "Agora", support_quotes=("Later, Agora signed",)) == (
        source.rindex("Agora"),
        source.rindex("Agora") + 5,
    )
    with pytest.raises(PassageLocationError, match="ambiguous"):
        locate_surface(source, passage, "Agora", support_quotes=("Agora",))
    with pytest.raises(PassageLocationError, match="ambiguous"):
        locate_surface(source, passage, "Agora", support_quotes=("Agora maybe signed",))
    with pytest.raises(PassageLocationError, match="ambiguous"):
        locate_surface(source, passage, "Agora", support_quotes=(source,))
    with pytest.raises(PassageLocationError, match="ambiguous"):
        locate_surface(
            source,
            passage,
            "Agora",
            support_quotes=(
                "Agora may sign.",
                "Later, Agora signed",
            ),
        )


def test_exact_support_can_select_an_adjacent_issued_passage() -> None:
    source = "Agora discussed. " + "x" * 128 + "\n\nNick Vanek's perspective mattered."
    first, second = issue_passages("S2", source, target_size=128)
    assert locate_supported_surface(
        source, (first, second), "Nick Vanek", ("Nick Vanek's perspective",)
    ) == (source.index("Nick Vanek"), source.index("Nick Vanek") + 10)
    assert (
        locate_supported_surface(source, (first,), "Nick Vanek", ("Nick Vanek's perspective",))
        is None
    )
    assert (
        locate_supported_surface(
            source, (first, second), "Nick Vanek", ("Nick Varek's perspective",)
        )
        is None
    )


def test_support_cannot_choose_repeated_or_conflicting_mentions() -> None:
    source = "Agora agreed.\n\nAgora agreed.\n\nAgora denied."
    passages = issue_passages("S2", source)
    assert locate_supported_surface(source, passages, "Agora", ("Agora agreed.",)) is None
    distinct = "Agora maybe agreed.\n\nAgora denied."
    distinct_passages = issue_passages("S2", distinct)
    with pytest.raises(PassageLocationError, match="conflicting"):
        locate_supported_surface(
            distinct,
            distinct_passages,
            "Agora",
            ("Agora maybe agreed.", "Agora denied."),
        )


def test_passage_locator_rejects_wrong_source_revision_or_changed_word() -> None:
    source = "Agora signed.\n\nAgora may sign later."
    passage = issue_passages("S1", source)[0]
    with pytest.raises(PassageLocationError, match="absent"):
        locate_surface(source, passage, "Agoria")
    with pytest.raises(PassageLocationError, match="revision"):
        locate_surface(source + " changed", passage, "Agora")


def test_passage_locator_preserves_unicode_raw_offsets_and_whole_tokens() -> None:
    source = "Café with OL, not OLED."
    passage = issue_passages("S2", source)[0]
    assert source[slice(*locate_surface(source, passage, "Cafe\u0301"))] == "Café"
    assert source[slice(*locate_surface(source, passage, "ol"))] == "OL"
    with pytest.raises(PassageLocationError, match="absent"):
        locate_surface(source, passage, "LED")


def test_passage_index_splits_long_sources_without_losing_characters() -> None:
    source = "alpha " * 1000
    passages = issue_passages("S3", source, target_size=256)
    assert len(passages) > 1
    assert "".join(source[p.start : p.end] for p in passages) == source
    assert len({p.handle for p in passages}) == len(passages)


def test_passage_locator_uses_displayed_markdown_and_preserves_raw_label_offsets() -> None:
    source = "See [Morpho Midnight](https://example.test/morpho-midnight) and OL."
    passage = issue_passages("S4", source)[0]
    left, right = locate_surface(source, passage, "morpho midnight")
    assert source[left:right] == "Morpho Midnight"
    with pytest.raises(PassageLocationError, match="absent"):
        locate_surface(source, passage, "example.test")


def test_passage_locator_rejects_wrong_speaker_passage() -> None:
    source = "Alice: Circle agreed. " + "A" * 110 + "\n\nBob: Fluid agreed."
    first, second = issue_passages("S5", source, target_size=128)
    assert first.handle != second.handle
    with pytest.raises(PassageLocationError, match="absent"):
        locate_surface(source, second, "Circle")


def test_only_delivered_source_range_gets_selectors() -> None:
    source = "Earlier hidden name.\n\nDelivered Circle decision.\n\nLater hidden name."
    start = source.index("Delivered")
    end = source.index("\n\nLater")
    (passage,) = issue_passages("S6", source, start=start, end=end)
    assert (passage.start, passage.end) == (start, end)
    assert source[slice(*locate_surface(source, passage, "Circle"))] == "Circle"
    with pytest.raises(PassageLocationError, match="absent"):
        locate_surface(source, passage, "hidden")


def test_duplicate_jira_smart_link_renders_as_one_source_mention() -> None:
    url = "https://alpenlabs.atlassian.net/browse/STR-1449"
    source = f"Blocked by [{url}|{url}|smart-link]."
    passage = issue_passages("S7", source)[0]
    start, end = locate_surface(source, passage, "STR-1449")
    assert (start, end) == (source.index("STR-1449"), source.index("STR-1449") + 8)


def test_ambiguous_surface_issues_source_bound_choices_without_position_counting():
    source = "Circle may join. " + "Earlier discussion. " * 5 + "\n\nLater, Circle signed."
    passage = issue_passages("S4", source)[0]
    with pytest.raises(PassageLocationError, match="ambiguous") as failure:
        locate_surface(source, passage, "Circle")
    choices = failure.value.choices
    assert len(choices) == 2 and not failure.value.choices_truncated
    chosen = next(c for c in choices if "Later" in c["context"])
    assert set(chosen) == {"choice", "text", "context"}
    assert "occurrence" not in chosen and "start" not in chosen
    assert locate_surface(source, passage, "Circle", choice=chosen["choice"]) == (
        source.rindex("Circle"),
        source.rindex("Circle") + len("Circle"),
    )
    # Identical replay/reconstructed passage resolves the identical raw source span.
    rebuilt = issue_passages("S4", source)[0]
    assert locate_surface(source, rebuilt, "circle", choice=chosen["choice"]) == (
        source.rindex("Circle"),
        source.rindex("Circle") + len("Circle"),
    )
    with pytest.raises(PassageLocationError, match="not issued"):
        locate_surface(source, passage, "Later", choice=chosen["choice"])
    with pytest.raises(PassageLocationError, match="not issued"):
        locate_surface(source, issue_passages("S9", source)[0], "Circle", choice=chosen["choice"])
    with pytest.raises(PassageLocationError, match="revision"):
        locate_surface(source + " changed", passage, "Circle", choice=chosen["choice"])
    with pytest.raises(PassageLocationError, match="not issued"):
        locate_surface(
            source + " changed",
            issue_passages("S4", source + " changed")[0],
            "Circle",
            choice=chosen["choice"],
        )
    with pytest.raises(PassageLocationError, match="without a legacy occurrence"):
        locate_surface(source, passage, "Circle", choice=chosen["choice"], occurrence=2)


def test_explicit_choice_wins_over_conflicting_support_hint_and_bounded_choices_are_honest():
    source = " ".join(f"Circle report {i}." for i in range(12))
    passage = issue_passages("S1", source)[0]
    with pytest.raises(PassageLocationError) as failure:
        locate_surface(source, passage, "Circle")
    assert failure.value.total_matches == 12 and failure.value.choices_truncated
    assert len(failure.value.choices) == 8
    chosen = failure.value.choices[0]["choice"]
    assert locate_surface(
        source, passage, "Circle", choice=chosen, support_quotes=("Circle report 7.",)
    ) == (0, 6)
    # A meaningful unique source excerpt selects a later unlisted mention, without counting.
    assert locate_surface(source, passage, "Circle", support_quotes=("Circle report 11.",)) == (
        source.index("Circle report 11."),
        source.index("Circle report 11.") + 6,
    )
