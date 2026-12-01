from copy import deepcopy

import pytest

from fyralis.semantic_loop.goal_review import GoalReviewSession


def session():
    packet = {
        "goals": [
            {"handle": "G1", "owner": "O1", "standing": "declared", "sources": ["E1"]},
            {"handle": "G2", "owner": "O1", "standing": "declared", "sources": ["E2"]},
        ],
        "sources": [
            {"handle": "E1", "text": "Launch the customer pilot."},
            {"handle": "E2", "text": "Get the same customer pilot live."},
        ],
        "objects": [{"handle": "O1"}],
        "state_entries": [],
    }
    return GoalReviewSession(
        packet,
        search=lambda g, q: {
            "sources": [{"handle": "E3", "text": "Integration is deployed."}],
            "objects": [{"handle": "O2"}],
            "state_entries": [{"handle": "S1"}],
        },
        read=lambda s, o: {"handle": s, "text": "Integration is deployed. Acceptance is pending."},
        authorize=lambda: None,
    )


def proposal():
    return {
        "pairs": [
            {
                "pair": "P1",
                "verdict": "duplicate",
                "reason": "Same owner, pilot and outcome.",
                "missing_evidence": None,
                "support": [
                    {"source": "E1", "quote": "Launch the customer pilot."},
                    {"source": "E2", "quote": "Get the same customer pilot live."},
                ],
            }
        ],
        "connections": [
            {
                "goal": "G1",
                "objects": ["O2"],
                "state_entries": ["S1"],
                "relation": "supports",
                "reason": "Implementation condition only; acceptance remains unknown.",
                "support": [{"source": "E3", "quote": "Acceptance is pending."}],
            }
        ],
    }


def test_missing_connection_search_read_correction_and_acknowledgment():
    review = session()
    draft = proposal()
    assert not review.submit(draft)["acknowledged"]
    review.search_context("G1", "integration")
    assert "delivered original" in review.submit(draft)["error"]
    review.read_source("E3", 0)
    assert review.submit(draft)["acknowledged"]
    result = review.completed_result()
    assert result["result"] == draft
    assert result["canonical_writes"] is False
    assert not review.submit(draft)["acknowledged"]


def test_unknown_source_reports_its_field_then_explicit_correction_acknowledges():
    review = session()
    draft = proposal()
    draft["connections"] = []
    draft["pairs"][0]["support"][0]["source"] = "unissued"
    rejected = review.submit(draft)
    assert not rejected["acknowledged"]
    assert rejected["issues"][0]["path"] == "/pairs/0/support/0/source"
    assert "currently issued" in rejected["issues"][0]["error"]
    draft["pairs"][0]["support"][0]["source"] = "E1"
    assert review.submit(draft)["acknowledged"]
    assert review.completed_result()["result"] == draft


@pytest.mark.parametrize("verdict", ["related", "distinct", "unresolved"])
def test_related_pursuits_and_uncertainty_remain_non_merges(verdict):
    review = session()
    draft = proposal()
    draft["connections"] = []
    draft["pairs"][0]["verdict"] = verdict
    draft["pairs"][0]["missing_evidence"] = (
        "Whether pilot scopes coincide" if verdict == "unresolved" else None
    )
    assert review.submit(draft)["acknowledged"]


def test_owner_standing_support_and_unknown_pair_are_not_silent_repairs():
    for field, value in [("owner", "O2"), ("standing", "inferred"), ("sources", ["E9"])]:
        review = session()
        review._goals["G2"][field] = value
        draft = proposal()
        draft["connections"] = []
        assert not review.submit(draft)["acknowledged"]
        corrected = deepcopy(draft)
        corrected["pairs"][0].update(
            verdict="unresolved", missing_evidence="Resolve pursuit identity."
        )
        assert review.submit(corrected)["acknowledged"]


def test_uncertainty_gap_and_search_budget_can_complete():
    review = session()
    for _ in range(4):
        review.search_context("G1", "integration")
    assert "Four searches" in review.search_context("G1", "again")["error"]
    draft = proposal()
    draft["connections"] = []
    draft["pairs"][0].update(verdict="unresolved", missing_evidence=None)
    assert "missing evidence" in review.submit(draft)["error"]
    draft["pairs"][0]["missing_evidence"] = "Same customer and time horizon need confirmation."
    assert review.submit(draft)["acknowledged"]
