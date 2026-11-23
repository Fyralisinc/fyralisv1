"""Actual native reviewer short choices; canonical callbacks and receipts remain exact."""


import pytest

from fyralis.providers import goal_participation_review as review
from fyralis.providers.assimilation_handles import AssimilationHandles, AssimilationReferenceError

AUDIT = "goal:dd11105cf5ab5b5f70d98b54"
SECOND = "goal:07593bcf2266f10dc178b02f"
WORDS = "Robin requested audit fixes."


def packet():
    return {
        "contract": review.VERSION,
        "trigger_evidence": ["E1"],
        "evidence": [{"handle": "E1", "content": WORDS}],
        "proposal": {"response": {"goal_updates": []}},
        "current_goals": [
            {"handle": AUDIT, "basis_evidence": ["E1"], "close_reason": None},
        ],
    }


def finding(goal="R1", source="E1"):
    return {
        "complete": False,
        "reviewed_evidence": ["E1"],
        "gaps": [
            {
                "goal_index": 0,
                "goal": goal,
                "evidence": source,
                "quote": WORDS,
                "reason": "Retain this bounded audit role.",
                "pursuit_support": [{"evidence": source, "quote": WORDS}],
            }
        ],
        "observations": [],
    }


def test_restored_goal_map_is_append_only_exact_and_does_not_rewrite_source_prose():
    references = AssimilationHandles(goal_only=True)
    original = packet()
    original["evidence"][0]["content"] += " Literal source text " + AUDIT
    original["current_goals"][0]["superseded_by"] = SECOND
    encoded = references.issue(original)
    assert encoded["current_goals"][0]["handle"] == "R1"
    assert encoded["current_goals"][0]["superseded_by"] == "R2"
    assert encoded["evidence"] == original["evidence"]
    assert references.decode(encoded) == original
    assert references.issue({"goals": [SECOND, AUDIT]}) == {"goals": ["R2", "R1"]}
    assert references.schema({"enum": [AUDIT, SECOND]}) == {"enum": ["R1", "R2"]}
    assert references.decode({"goal": AUDIT}) == {"goal": AUDIT}
    with pytest.raises(AssimilationReferenceError) as error:
        references.decode({"gaps": [{"goal": "R999"}]})
    assert error.value.feedback["path"] == "/gaps/0/goal"
    assert references.display({"goal": "goal:unissued"}) == {"goal": "goal:unissued"}
    assert references.issue({"goal": SECOND}) == {"goal": "R2"}






def test_cold_review_rebuilds_choices_from_current_context_without_persisting_aliases():
    first = AssimilationHandles(goal_only=True)
    first.issue(packet())
    assert first.decode(finding())["gaps"][0]["goal"] == AUDIT
    fresh = AssimilationHandles(goal_only=True)
    changed = packet()
    changed["current_goals"].insert(
        0, {"handle": SECOND, "basis_evidence": ["E1"], "close_reason": None}
    )
    assert [g["handle"] for g in fresh.issue(changed)["current_goals"]] == ["R1", "R2"]
    assert fresh.decode(finding("R2"))["gaps"][0]["goal"] == AUDIT
    assert first.decode(finding("R1"))["gaps"][0]["goal"] == AUDIT
