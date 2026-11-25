"""Current references bind before evidence semantics, including the actual native callback."""

import copy

import pytest

from fyralis.providers import goal_participation_review as review

AUDIT = "goal:dd11105cf5ab5b5f70d98b54"
TYPO = "goal:dd11105cf5ab5f70d98b54"


def inputs():
    return {
        "contract": review.VERSION,
        "trigger_evidence": ["E1"],
        "evidence": [{"handle": "E1", "content": "Robin requested audit fixes."}],
        "proposal": {"response": {"goal_updates": []}},
        "current_goals": [
            {"handle": AUDIT, "basis_evidence": ["E1"], "close_reason": None},
            {"handle": "goal-other", "basis_evidence": ["E1"], "close_reason": None},
        ],
    }


def submission():
    return {
        "complete": False,
        "reviewed_evidence": ["E1"],
        "gaps": [
            {
                "goal_index": 0,
                "goal": AUDIT,
                "evidence": "E1",
                "quote": "Robin requested audit fixes.",
                "reason": "Retain the bounded audit role.",
                "pursuit_support": [{"evidence": "E1", "quote": "Robin requested audit fixes."}],
            }
        ],
        "observations": [],
    }


def test_actual_audit_typo_identifies_the_second_gap_before_valid_basis_semantics():
    current, value = inputs(), submission()
    value["gaps"].append(copy.deepcopy(value["gaps"][0]))
    value["gaps"][1]["goal"] = TYPO
    with pytest.raises(ValueError, match=r"/gaps/1/goal:.*currently issued Goal") as error:
        review.feedback(current, value)
    assert AUDIT in str(error.value) and "issued basis" not in str(error.value)
    value["gaps"][1]["goal"] = AUDIT
    assert review.feedback(current, value)["targets"][0]["goals"] == [AUDIT]


def test_valid_goal_on_the_wrong_selected_row_precedes_quote_or_basis_feedback():
    current, value = inputs(), submission()
    current["proposal"]["response"]["goal_updates"] = [{"operation": "revise", "goal": AUDIT}]
    value["gaps"][0]["goal"] = "goal-other"
    value["gaps"][0]["quote"] = "Not delivered."
    value["gaps"][0]["pursuit_support"] = []
    with pytest.raises(ValueError, match=r"/gaps/0/goal: must match.*goal_updates/0/goal"):
        review.feedback(current, value)
    value = submission()
    assert review.feedback(current, value)["targets"] == [
        {"path": "/response/goal_updates/0", "kind": "goal_row"}
    ]


@pytest.mark.parametrize("field", ["evidence", "pursuit_support"])
def test_unknown_evidence_identifies_its_reference_field_before_quote_semantics(field):
    current, value = inputs(), submission()
    if field == "evidence":
        value["gaps"][0]["evidence"] = "unavailable-private-source"
        path = "/gaps/0/evidence"
    else:
        value["gaps"][0][field][0]["evidence"] = "unavailable-private-source"
        path = "/gaps/0/pursuit_support/0/evidence"
    with pytest.raises(ValueError) as error:
        review.feedback(current, value)
    assert str(error.value).startswith(path + ": use a currently issued Evidence handle")
    assert "unavailable-private-source" not in str(error.value)
    value = submission()
    value["gaps"][0]["quote"] = "Not delivered."
    with pytest.raises(ValueError, match=r"delivered original Evidence: /gaps/0/quote"):
        review.feedback(current, value)
