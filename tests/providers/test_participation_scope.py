"""Source-shaped decisions prove contracts and retention, not model semantic quality."""

import copy
import hashlib
import json
from pathlib import Path

import jsonschema
import pytest

from fyralis.providers import goal_participation_review as review

FIXTURE = Path(__file__).parent / "fixtures/goal_selection/alpen-participation-scope-v12.json"


def captured_case():
    case = json.loads(FIXTURE.read_text())
    inputs = {
        "contract": review.VERSION,
        "trigger_evidence": [
            s["captured_handle"] for s in case["sources"].values() if s["scope"] == "trigger"
        ],
        "evidence": [
            {"handle": s["captured_handle"], "content": s["content"]}
            for s in case["sources"].values()
        ],
        "current_goals": list(case["goals"].values()),
        "proposal": {"response": {"goal_updates": []}},
    }
    gaps = [
        {
            "goal_index": 0,
            "goal": case["goals"][g["goal"]]["handle"],
            "evidence": case["sources"][g["source"]]["captured_handle"],
            "quote": g["quote"],
            "reason": g["reason"],
            "pursuit_support": [
                {
                    "evidence": case["sources"][case["goal_basis_source"][g["goal"]]][
                        "captured_handle"
                    ],
                    "quote": case["sources"][case["goal_basis_source"][g["goal"]]]["content"],
                }
            ],
        }
        for g in case["role_gaps"]
    ]
    historical = case["historical_observation"]
    observation = {
        "evidence": case["sources"][historical["source"]]["captured_handle"],
        "quote": historical["quote"],
        "reason": historical["reason"],
    }
    return case, inputs, gaps, observation


def test_captured_two_vk_role_gaps_remain_actionable_without_a_false_active_goal():
    case, inputs, gaps, observation = captured_case()
    for source in case["sources"].values():
        assert hashlib.sha256(source["content"].encode()).hexdigest() == source["excerpt_sha256"]
    result = {
        "complete": False,
        "reviewed_evidence": inputs["trigger_evidence"],
        "gaps": gaps,
        "observations": [observation],
    }
    jsonschema.validate(result, review.schema(inputs))
    feedback = review.feedback(inputs, result)
    (target,) = feedback["targets"]
    assert target["kind"] == "goal_appends" and target["max_items"] == 1
    assert set(target["goals"]) == {case["goals"]["vk"]["handle"]}
    assert len(feedback["gaps"]) == 2
    assert all(g["goal"] is not None for g in feedback["gaps"])
    # Observation is durable review context, never a repair target or Goal writer.
    decoded = review.ParticipationReview.model_validate_json(json.dumps(result))
    assert decoded.observations[0].quote == observation["quote"]
    assert len(result["observations"]) == 1


def test_supporting_historical_scope_cannot_demand_a_new_active_goal_and_can_be_corrected():
    _, inputs, gaps, observation = captured_case()
    mistaken = {
        "complete": False,
        "reviewed_evidence": inputs["trigger_evidence"],
        "gaps": [*gaps, {"goal_index": 0, "goal": None, "pursuit_support": [], **observation}],
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(mistaken, review.schema(inputs))
    with pytest.raises(ValueError, match="trigger-grounded current intent"):
        review.feedback(inputs, mistaken)
    corrected = mistaken | {"gaps": gaps, "observations": [observation]}
    jsonschema.validate(corrected, review.schema(inputs))
    assert review.feedback(inputs, corrected)["targets"][0]["max_items"] == 1


def test_complete_proposal_retains_roles_and_historical_observation_without_new_goal():
    case, inputs, _, observation = captured_case()
    rows = []
    for key, goal in case["goals"].items():
        participants = {
            person for gap in case["role_gaps"] if gap["goal"] == key for person in gap["people"]
        }
        if not participants:
            continue
        rows.append(
            {
                "operation": "revise",
                "goal": goal["handle"],
                "owner": None,
                "desired_state": goal["desired_state"],
                "standing": goal["standing"],
                "grounded_objects": goal["grounded_objects"],
                "contextual_objects": goal["contextual_objects"] + sorted(participants),
            }
        )
    inputs["proposal"]["response"]["goal_updates"] = rows
    result = {
        "complete": True,
        "reviewed_evidence": inputs["trigger_evidence"],
        "gaps": [],
        "observations": [observation],
    }
    jsonschema.validate(result, review.schema(inputs))
    assert review.feedback(inputs, result) is None
    assert len(rows) == 1 and rows[0]["goal"] == case["goals"]["vk"]["handle"]
    assert "signoff was requested rather than granted" in case["rejected_scope_transfer"]["reason"]
    assert "does not establish delivery" in case["role_gaps"][0]["reason"]
    # The same historic content can be a trigger without becoming an ongoing pursuit.
    # Meaning is an explicit reviewer decision, never a host keyword classifier.
    inputs["trigger_evidence"].append(observation["evidence"])
    result["reviewed_evidence"] = inputs["trigger_evidence"]
    jsonschema.validate(result, review.schema(inputs))
    assert review.feedback(inputs, result) is None


@pytest.mark.parametrize("close_reason", [None, "achieved", "abandoned"])
def test_supporting_source_can_still_require_a_participant_on_an_issued_valid_goal(close_reason):
    _, inputs, gaps, _ = captured_case()
    gap = gaps[-1]
    goal = next(g for g in inputs["current_goals"] if g["handle"] == gap["goal"])
    goal["close_reason"] = close_reason
    goal["status"] = "closed" if close_reason else "active"
    inputs["trigger_evidence"].remove(gap["evidence"])
    result = {
        "complete": False,
        "reviewed_evidence": inputs["trigger_evidence"],
        "gaps": [gap],
    }
    jsonschema.validate(result, review.schema(inputs))
    assert review.feedback(inputs, result)["targets"][0]["goals"] == [gap["goal"]]


def test_warranted_new_active_pursuit_still_has_an_expressible_trigger_bound_target():
    _, inputs, _, _ = captured_case()
    inputs["evidence"].append(
        {"handle": "new-trigger", "content": "We will pursue launch approval."}
    )
    inputs["trigger_evidence"].append("new-trigger")
    result = {
        "complete": False,
        "reviewed_evidence": inputs["trigger_evidence"],
        "gaps": [
            {
                "goal_index": 0,
                "goal": None,
                "evidence": "new-trigger",
                "quote": "We will pursue launch approval.",
                "reason": "The source states a new current pursuit, distinct from issued Goals.",
                "pursuit_support": [],
            }
        ],
    }
    jsonschema.validate(result, review.schema(inputs))
    assert review.feedback(inputs, result)["targets"][0]["goals"] == [None]


def test_observations_are_bounded_source_backed_and_old_reviews_decode_without_them():
    _, inputs, gaps, observation = captured_case()
    legacy = {"complete": False, "reviewed_evidence": inputs["trigger_evidence"], "gaps": gaps}
    assert review.ParticipationReview.model_validate_json(json.dumps(legacy)).observations == ()
    malformed = copy.deepcopy(legacy)
    malformed["gaps"][0]["quote"] = "not delivered gap text"
    malformed["observations"] = [
        observation | {"quote": "not delivered observation"},
        observation | {"evidence": "unissued"},
    ]
    with pytest.raises(ValueError) as rejection:
        review.feedback(inputs, malformed)
    assert "/observations/1/evidence" in str(rejection.value)
    assert "currently issued Evidence" in str(rejection.value)
    malformed["observations"][1] = observation | {"quote": "another undelivered observation"}
    with pytest.raises(ValueError) as rejection:
        review.feedback(inputs, malformed)
    for path in ("/gaps/0/quote", "/observations/0/quote", "/observations/1/quote"):
        assert path in str(rejection.value)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(legacy | {"observations": [observation] * 17}, review.schema(inputs))


def test_shared_pursuit_context_preserves_native_lineage_and_basis_for_both_consumers():
    from fyralis.providers.codex_cli import _native_joint_payload
    from tests.providers.test_goal_reconciliation import request

    issued = request(existing=True)
    evidence = issued.evidence[0].model_copy(
        update={
            "source_item_key": "slack:channel:parent:reply",
            "parent_item_id": "parent",
            "surface": "slack.reply",
        }
    )
    issued = issued.model_copy(update={"evidence": (evidence, *issued.evidence[1:])})
    shared = review.context(issued)
    packet = review.packet(issued, {"response": {"goal_updates": []}})
    assert packet["current_goals"] == shared["current_goals"]
    assert packet["current_goals"][0]["basis_evidence"] == [
        handle.token for handle in issued.goals[0].basis_evidence
    ]
    assert packet["evidence"][0]["parent_item_id"] == "parent"
    assert packet["evidence"][0]["source_item_key"] == "slack:channel:parent:reply"
    # Actual author projection, not a separately reproduced helper contract.
    authored = _native_joint_payload(issued)
    assert authored["goals"] == shared["current_goals"]
    assert authored["participation_context"]["source_lineage"] == shared["source_lineage"]
    assert "current_goals" not in authored["participation_context"]
    assert authored["participation_context"]["pursuit_sources"][0]["visible_basis_evidence"] == [
        issued.evidence[0].handle.token
    ]


def test_existing_pursuit_gap_requires_its_delivered_original_basis_or_stays_uncertain():
    case, inputs, gaps, _ = captured_case()
    current = {
        "complete": False,
        "reviewed_evidence": inputs["trigger_evidence"],
        "gaps": [gaps[0]],
    }
    missing = copy.deepcopy(current)
    missing["gaps"][0].pop("pursuit_support")
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(missing, review.schema(inputs))
    with pytest.raises(ValueError, match="issued basis"):
        review.feedback(inputs, missing)
    unrelated = copy.deepcopy(current)
    fee_parent = case["sources"]["fee_parent"]
    unrelated["gaps"][0]["pursuit_support"] = [
        {
            "evidence": fee_parent["captured_handle"],
            "quote": fee_parent["content"],
        }
    ]
    with pytest.raises(ValueError, match="issued basis"):
        review.feedback(inputs, unrelated)
    unavailable = copy.deepcopy(inputs)
    goal_basis = current["gaps"][0]["pursuit_support"][0]["evidence"]
    unavailable["evidence"] = [e for e in inputs["evidence"] if e["handle"] != goal_basis]
    with pytest.raises(
        ValueError, match=r"/gaps/0/pursuit_support/0/evidence:.*Goal-basis original"
    ):
        review.feedback(unavailable, current)
    # Retain scope uncertainty without a made-up transfer when acquisition cannot resolve it.
    observation = {
        "evidence": fee_parent["captured_handle"],
        "quote": fee_parent["content"],
        "reason": "Miner payments do not establish roles in user EE-basefee design.",
    }
    assert (
        review.feedback(
            inputs,
            {
                "complete": True,
                "reviewed_evidence": inputs["trigger_evidence"],
                "gaps": [],
                "observations": [observation],
            },
        )
        is None
    )
    assert review.feedback(inputs, current)["targets"][0]["goals"] == [
        case["goals"]["vk"]["handle"]
    ]
