import pytest
from pydantic import ValidationError

from fyralis.foundation import ObjectId
from fyralis.semantic_loop.state_history import (
    StateHistoryCandidate,
    StateHistorySelectorConfig,
    select_same_object_state_history,
)


def _candidate(version: int, summary: str, *, object_id: str = "atlas") -> StateHistoryCandidate:
    return StateHistoryCandidate(
        object_id=ObjectId(object_id),
        state_version=version,
        summary=summary,
        effect_digest=f"{version:064x}",
    )


def test_same_object_selector_expands_ranked_anchors_into_one_replayable_window() -> None:
    candidates = (
        _candidate(4, "Atlas completed a routine support review."),
        _candidate(5, "Atlas production depended on Selene security clearance."),
        _candidate(6, "Selene granted security clearance and Atlas scheduled production."),
        _candidate(7, "Atlas completed production launch."),
        _candidate(8, "Atlas began expansion planning after launch."),
    )

    first = select_same_object_state_history(
        object_id=ObjectId("atlas"),
        trigger="Atlas expansion is active now that production has launched.",
        current_state="Atlas is live and entering expansion planning.",
        candidates=candidates,
    )
    replay = select_same_object_state_history(
        object_id=ObjectId("atlas"),
        trigger="Atlas expansion is active now that production has launched.",
        current_state="Atlas is live and entering expansion planning.",
        candidates=candidates,
    )

    assert first == replay
    assert first.anchor_versions == (7, 6)
    assert tuple(item.state_version for item in first.selected_states) == (5, 6, 7, 8)
    assert first.selected_windows[0].anchor_versions == (6, 7)
    assert first.selected_windows[0].state_versions == (5, 6, 7, 8)
    assert first.selected_character_count == sum(
        len(item.summary) for item in first.selected_states
    )
    assert first.receipt_digest != "0" * 64


def test_same_object_selector_suppresses_duplicate_current_and_zero_signal_history(
    monkeypatch,
) -> None:
    from fyralis.semantic_loop import state_history

    normalized = state_history._normalized
    calls = []

    def count(value):
        calls.append(value)
        return normalized(value)

    monkeypatch.setattr(state_history, "_normalized", count)
    receipt = select_same_object_state_history(
        object_id=ObjectId("atlas"),
        trigger="Atlas confirms the Friday versus Monday schedule conflict remains open.",
        current_state=(
            "Atlas still has a Friday customer request versus a Monday feasible delivery plan."
        ),
        candidates=(
            _candidate(9, "Atlas completed a routine staffing review."),
            _candidate(
                10,
                "Atlas still has a Friday customer request versus a Monday feasible delivery plan.",
            ),
            _candidate(11, "Atlas opened an unrelated internal rehearsal checklist."),
        ),
    )

    assert receipt.anchor_versions == ()
    assert receipt.selected_states == ()
    dispositions = {item.state_version: item.disposition for item in receipt.candidate_assessments}
    assert dispositions == {
        9: "zero_lexical_signal",
        10: "duplicate_current",
        11: "zero_lexical_signal",
    }
    assert len(calls) == 3  # Current once, plus only the two non-duplicate candidates.


def test_same_object_selector_keeps_distinguishing_terms_with_one_candidate() -> None:
    receipt = select_same_object_state_history(
        object_id=ObjectId("atlas"),
        trigger="Atlas needs the historical Selene clearance dependency.",
        current_state="Atlas is preparing its expansion plan.",
        candidates=(_candidate(1, "Atlas production depended on Selene security clearance."),),
    )

    assert receipt.anchor_versions == (1,)
    assert tuple(item.state_version for item in receipt.selected_states) == (1,)
    assert receipt.ignored_common_terms == ("atlas",)
    assert receipt.candidate_assessments[0].matched_novel_trigger_terms == (
        "clearance",
        "selene",
    )


def test_same_object_selector_enforces_object_and_budget_boundaries() -> None:
    with pytest.raises(ValueError, match="touched Object"):
        select_same_object_state_history(
            object_id=ObjectId("atlas"),
            trigger="Atlas launch changed.",
            current_state="Atlas is current.",
            candidates=(_candidate(1, "Borealis launch changed.", object_id="borealis"),),
        )

    with pytest.raises(ValidationError, match="less than or equal to 8000"):
        StateHistorySelectorConfig(max_characters=8_001)

    receipt = select_same_object_state_history(
        object_id=ObjectId("atlas"),
        trigger="Atlas needs the rareword history.",
        current_state="Atlas has a current overview.",
        candidates=(
            _candidate(1, "Brief adjacent context."),
            _candidate(2, "Rareword historical anchor whose summary exceeds the whole budget."),
        ),
        config=StateHistorySelectorConfig(max_characters=60),
    )
    assert receipt.selected_states == ()
    assert receipt.selected_windows == ()
    assert receipt.anchor_versions == ()
    assert receipt.budget_omitted_versions == (1, 2)
    assert all(item.disposition == "budget_omitted" for item in receipt.candidate_assessments)
