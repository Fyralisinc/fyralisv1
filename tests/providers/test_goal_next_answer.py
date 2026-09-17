"""Next is a typed proposal on a read-only answer, never a write tool."""

import json

import pytest
from pydantic import ValidationError

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _call_schema, _parse_transport_response
from fyralis.semantic_loop import GoalNextContext, GoalNextGoalCandidate, SemanticToolName
from tests.providers.test_goal_gap_answer import request as gap_request


def request():
    return gap_request(enabled=False).model_copy(
        update={
            "goal_next_context": GoalNextContext(
                goal_version_id="gv1",
                gap_assessment_id="ga1",
                gap_text="Certificate unissued.",
                related_goals=(
                    GoalNextGoalCandidate(
                        goal_id="g2",
                        version_id="gv2",
                        desired_state="Obtain certificate",
                        status="active",
                    ),
                ),
            )
        }
    )


def raw(kind="action"):
    item = {
        "type": "action",
        "statement": "Request certificate issuance.",
        "intended_effect": "Remove the documented launch barrier.",
        "rationale": "The owner can submit the already prepared application.",
        "constraints": "Recommendation only; submission remains authorized separately.",
        "subject_handles": ["object-1"],
        "state_entry_version_ids": [],
        "capability_entry_version_ids": [],
        "existing_work_state_version_id": None,
        "basis_evidence": ["e1"],
    }
    if kind == "goal":
        item = {
            "type": "goal",
            "desired_state": "Obtain certificate",
            "rationale": "This existing pursuit addresses the barrier.",
            "owner_handle": "object-1",
            "existing_goal_id": "g2",
            "basis_evidence": ["e1"],
        }
    elif kind == "question":
        item = {
            "type": "question",
            "purpose": "factual",
            "question": "When is issuance possible?",
            "rationale": "Timing determines whether the current launch can proceed.",
            "materiality": "The certificate blocks launch.",
            "resolution_need": "Issuer confirmation",
            "focus_objects": ["object-1"],
            "basis_evidence": ["e1"],
            "reviewed_investigation_ids": [],
            "novelty_reason": "No equivalent inquiry supplied.",
            "reuse_investigation_id": None,
        }
    if kind in {"action", "goal"}:
        item.update(
            expectation={
                "parent_effect": "Remove the launch barrier.",
                "observation_basis": "Issuer confirmation and launch readiness.",
                "evaluation_horizon": None,
            },
            no_expectation_reason=None,
        )
    return {
        "calls": [
            {
                "tool": "answer",
                "segments": [
                    {"text": "Atlas is approved.", "factual": True, "citation_handles": ["e1"]}
                ],
                "coverage_statement": "Visible scope.",
                "goal_next": {"status": "ready", "recommendation": item},
            }
        ]
    }


@pytest.mark.parametrize("kind", ["question", "action", "goal"])
def test_typed_next_round_trip_and_context_projection(kind):
    turn = request()
    call = _parse_transport_response(turn, json.dumps(raw(kind)).encode()).calls[0]
    assert call.goal_next.recommendation.type == kind
    assert call.outcome().goal_next == call.goal_next
    assert "goal_next" in _call_schema(turn, SemanticToolName.ANSWER)["required"]
    prompt = CodexCliProvider(CodexCliConfig()).render_prompt(turn)
    assert "goal-next-v7" in prompt and '"gap_assessment_id":"ga1"' in prompt
    assert '"goal_id":"g2"' in prompt


@pytest.mark.parametrize(
    "field,value",
    [
        ("subject_handles", ["invented"]),
        ("basis_evidence", ["invented"]),
        ("state_entry_version_ids", ["invented"]),
        ("capability_entry_version_ids", ["invented"]),
        ("existing_work_state_version_id", "invented"),
    ],
)
def test_reject_unissued_next_references(field, value):
    value_raw = raw()
    value_raw["calls"][0]["goal_next"]["recommendation"][field] = value
    with pytest.raises((ValueError, KeyError, ValidationError)):
        _parse_transport_response(request(), json.dumps(value_raw).encode())


def test_no_next_not_missing_output_and_ordinary_qa_unchanged():
    value = raw()
    value["calls"][0]["goal_next"] = {"status": "no_next", "recommendation": None}
    assert (
        _parse_transport_response(request(), json.dumps(value).encode()).calls[0].goal_next.status
        == "no_next"
    )
    del value["calls"][0]["goal_next"]
    with pytest.raises(ValueError, match="required"):
        _parse_transport_response(request(), json.dumps(value).encode())
    turn = gap_request(enabled=False)
    assert "goal_next" not in _call_schema(turn, SemanticToolName.ANSWER)["properties"]
    assert "goal-next-v7" not in CodexCliProvider(CodexCliConfig()).render_prompt(turn)
    assert _parse_transport_response(turn, json.dumps(value).encode()).calls[0].goal_next is None


def test_closed_or_unissued_goal_cannot_be_reused():
    turn = request()
    context = turn.goal_next_context
    turn = turn.model_copy(
        update={
            "goal_next_context": context.model_copy(
                update={
                    "related_goals": (
                        context.related_goals[0].model_copy(update={"status": "closed"}),
                    )
                }
            )
        }
    )
    with pytest.raises(ValueError, match="goal_not_issued"):
        _parse_transport_response(turn, json.dumps(raw("goal")).encode())
