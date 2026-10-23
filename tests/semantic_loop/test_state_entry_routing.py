import re
from datetime import UTC, datetime

import pytest

from fyralis.foundation import EvidenceId, ObjectId
from fyralis.retrieval.fusion import rank_fusion_score
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateEntryRecord,
)
from fyralis.semantic_loop.state_entry_routing import (
    AuthorizedStateEntryCandidate,
    StateEntryRoutingObjectMetadata,
    StateEntryRoutingSignal,
    route_active_state_entries,
)


def _candidate(
    suffix: str,
    *,
    owner: str = "project",
    grounded: tuple[str, ...] = (),
    dimension: str = "approval",
    statement: str = "Approval is pending.",
) -> AuthorizedStateEntryCandidate:
    return AuthorizedStateEntryCandidate(
        object_id=ObjectId(owner),
        entry=ObjectLocalStateEntryRecord(
            handle=ObjectLocalStateEntryHandle(token=suffix),
            entry_id=suffix,
            entry_version=1,
            entry_version_id=f"{suffix}-v1",
            dimension=dimension,
            statement=statement,
            basis_evidence_ids=(EvidenceId(f"evidence-{suffix}"),),
            grounded_object_ids=tuple(ObjectId(item) for item in sorted({owner, *grounded})),
            entry_version_digest="0" * 64,
            created_at=datetime(2026, 9, 1, tzinfo=UTC),
        ),
    )


def _signal(
    identity: str = "one", text: str = "Approval granted.", owner: str = "project"
) -> StateEntryRoutingSignal:
    return StateEntryRoutingSignal(signal_id=identity, text=text, object_ids=(ObjectId(owner),))


def test_agreement_outranks_object_only_without_a_loser_catalog() -> None:
    weak = _candidate("a-weak", dimension="office location", statement="Office is in Toronto.")
    strong = _candidate("z-strong")
    result = route_active_state_entries(
        (weak, strong), signals=(_signal(),), max_entries=1, max_characters=12_000
    )
    assert result.detailed_entry_version_ids == ("z-strong-v1",)
    assert result.omitted_entry_version_ids == ("a-weak-v1",)
    decision = result.decisions[1]
    assert {item.pathway for item in decision.matches} == {"object", "lexical"}
    assert decision.score == rank_fusion_score((1, 1))


def test_factored_names_preserve_overlaps_boundaries_and_unicode_case():
    from fyralis.semantic_loop.state_entry_routing import _name_pattern

    names = sorted({
        "ALPEN", "alpen bridge", "Alpen Bridge Test", "A longer unrelated name",
        "I", "\u0130", "\u0131", "\u017f", "Sodor", "\u212a", "k-name",
        "\u03a3", "\u03c2", "\u1e9e", "ß-name",
        "c++", "C++ bridge", "(Bridge)",
    }, key=lambda name: (-len(name), name))
    original = re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(name) for name in names) + r")(?!\w)", re.I
    )
    factored = _name_pattern(names)
    assert factored is not None and _name_pattern(()) is None
    for text in (
        "ALPEN bridge test and alpen bridge need acceptance; XALPEN stays.",
        "I \u0130 \u0131 i \u017f s SODOR \u212a k-name K-NAME "
        "\u03a3 \u03c3 \u03c2 \u1e9e ß-name \u1e9e-NAME",
        "c++ bridge and C++; (Bridge), X(Bridge)X; A longer unrelated name",
    ):
        assert factored.sub(" ", text) == original.sub(" ", text)


def test_identity_is_not_a_lexical_or_relationship_second_vote() -> None:
    entry = _candidate("one", dimension="Cedar", statement="Project Cedar.")
    result = route_active_state_entries(
        (entry,),
        signals=(_signal(text="Project Cedar, Cedar."),),
        object_metadata=(
            StateEntryRoutingObjectMetadata(
                object_id=ObjectId("project"), name="Project Cedar", aliases=("Cedar",)
            ),
        ),
        max_entries=24,
        max_characters=12_000,
    )
    assert [match.pathway for match in result.decisions[0].matches] == ["object"]


def test_dimension_and_answer_are_one_lexical_family() -> None:
    result = route_active_state_entries(
        (_candidate("one", owner="other"),),
        signals=(_signal(),),
        max_entries=24,
        max_characters=12_000,
    )
    assert len(result.decisions[0].matches) == 1
    assert result.decisions[0].matches[0].pathway == "lexical"
    assert result.detailed_entry_version_ids == ("one-v1",)


def test_pathway_agreement_cannot_be_borrowed_from_another_signal() -> None:
    entry = _candidate("one")
    result = route_active_state_entries(
        (entry,),
        signals=(
            _signal("one", "Inventory updated."),
            _signal("two", "Approval granted.", "other"),
        ),
        max_entries=24,
        max_characters=12_000,
    )
    assert [(item.signal_id, item.pathway) for item in result.decisions[0].matches] == [
        ("one", "object"),
        ("two", "lexical"),
    ]
    assert result.decisions[0].score == rank_fusion_score((1,))


def test_cross_owner_relationship_is_a_separate_recall_path() -> None:
    related = _candidate("related", owner="council", grounded=("project",))
    result = route_active_state_entries(
        (related,),
        signals=(_signal(text="Launch completed."),),
        max_entries=24,
        max_characters=12_000,
    )
    assert result.detailed_entry_version_ids == ("related-v1",)
    assert [match.pathway for match in result.decisions[0].matches] == ["relationship"]


def test_exact_correction_is_protected_even_without_text_or_object_overlap() -> None:
    entry = _candidate("old", owner="other")
    signal = _signal(text="The previous report was withdrawn.").model_copy(
        update={"corrected_evidence_ids": entry.entry.full_support_evidence_ids}
    )
    result = route_active_state_entries(
        (entry,),
        signals=(signal,),
        max_entries=0,
        max_characters=0,
    )
    assert result.detailed_entry_version_ids == ("old-v1",)
    assert result.required_over_budget
    assert result.decisions[0].reason == "hard_required"
    assert [item.pathway for item in result.decisions[0].matches] == ["correction"]


def test_governing_required_input_survives_nominal_budget() -> None:
    entry = _candidate("required")
    result = route_active_state_entries(
        (entry,),
        signals=(),
        hard_required_entries=(entry.entry.handle,),
        max_entries=0,
        max_characters=0,
    )
    assert result.detailed_entry_version_ids == ("required-v1",)
    assert result.required_over_budget


def test_round_robin_serves_each_signal_before_one_takes_more_slots() -> None:
    candidates = (_candidate("a"), _candidate("b"), _candidate("z", owner="other"))
    signals = (_signal("one", "Changed."), _signal("two", "Changed.", "other"))
    result = route_active_state_entries(
        candidates,
        signals=signals,
        max_entries=2,
        max_characters=12_000,
    )
    assert result.detailed_entry_version_ids == ("a-v1", "z-v1")
    assert result == route_active_state_entries(
        tuple(reversed(candidates)),
        signals=tuple(reversed(signals)),
        max_entries=2,
        max_characters=12_000,
    )


def test_shared_entry_is_sent_once_and_retains_both_match_receipts() -> None:
    result = route_active_state_entries(
        (_candidate("shared"),),
        signals=(_signal("a"), _signal("b")),
        max_entries=24,
        max_characters=12_000,
    )
    assert result.detailed_entry_version_ids == ("shared-v1",)
    assert {match.signal_id for match in result.decisions[0].matches} == {"a", "b"}


def test_no_match_does_not_fill_spare_capacity() -> None:
    result = route_active_state_entries(
        (_candidate("none", owner="other"),),
        signals=(_signal(text="Inventory updated."),),
        max_entries=24,
        max_characters=12_000,
    )
    assert result.detailed_entry_version_ids == ()
    assert result.decisions[0].reason == "no_match"


def test_text_budget_never_truncates_an_entry_and_can_skip_an_oversized_candidate() -> None:
    large = _candidate("a-large", statement="Approval " * 100)
    small = _candidate("b-small")
    limit = len(small.entry.dimension or "") + len(small.entry.statement)
    result = route_active_state_entries(
        (large, small),
        signals=(_signal(),),
        max_entries=24,
        max_characters=limit,
    )
    assert result.detailed_entry_version_ids == ("b-small-v1",)
    assert result.selected_text_characters == limit
    assert result.decisions[0].reason == "budget"


def test_missing_required_and_duplicate_candidates_are_rejected() -> None:
    candidate = _candidate("one")
    with pytest.raises(ValueError, match="absent"):
        route_active_state_entries(
            (candidate,),
            signals=(),
            hard_required_entries=(ObjectLocalStateEntryHandle(token="missing"),),
            max_entries=24,
            max_characters=12_000,
        )
    with pytest.raises(ValueError, match="unique"):
        route_active_state_entries(
            (candidate, candidate),
            signals=(),
            max_entries=24,
            max_characters=12_000,
        )
