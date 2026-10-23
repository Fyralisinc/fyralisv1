"""Next is a typed proposal on a read-only answer, never a write tool."""

import json

import pytest
from pydantic import ValidationError

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _call_schema, _parse_transport_response
from fyralis.providers.wire_references import IssuedReferenceError
from fyralis.semantic_loop import (
    GoalNextConditionCandidate,
    GoalNextContext,
    GoalNextGoalCandidate,
    SemanticToolName,
)
from tests.providers.test_goal_gap_answer import request as gap_request


def request():
    return gap_request(enabled=False).model_copy(
        update={
            "goal_next_context": GoalNextContext(
                goal_version_id="gv1",
                gap_assessment_id="ga1",
                gap_text="Certificate unissued.",
                gap_conditions=(
                    GoalNextConditionCandidate(
                        condition_id="ga1:condition:1",
                        label="Certificate issued",
                        status="unsatisfied",
                    ),
                ),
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
        "existing_work_status": None,
        "basis_evidence": ["e1"],
        "target_condition_ids": ["ga1:condition:1"],
    }
    if kind == "goal":
        item = {
            "type": "goal",
            "desired_state": "Obtain certificate",
            "rationale": "This existing pursuit addresses the barrier.",
            "owner_handle": "object-1",
            "existing_goal_id": "g2",
            "basis_evidence": ["e1"],
            "target_condition_ids": ["ga1:condition:1"],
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
    assert "goal-next-v12" in prompt and '"gap_assessment_id":"ga1"' in prompt
    assert "Goal wording, State and prior Gap dates may be mistaken" in prompt
    assert "Every recommendation basis_evidence handle must also be a citation_handle" in prompt
    assert "MUST be type question and set that" in prompt
    assert '"goal_id":"g2"' in prompt


@pytest.mark.parametrize(
    "field,value",
    [
        ("subject_handles", ["invented"]),
        ("basis_evidence", ["invented"]),
        ("state_entry_version_ids", ["invented"]),
        ("capability_entry_version_ids", ["invented"]),
        ("existing_work_state_version_id", "invented"),
        ("target_condition_ids", ["invented"]),
    ],
)
def test_reject_unissued_next_references(field, value):
    value_raw = raw()
    value_raw["calls"][0]["goal_next"]["recommendation"][field] = value
    with pytest.raises((ValueError, ValidationError)):
        _parse_transport_response(request(), json.dumps(value_raw).encode())


@pytest.mark.parametrize(
    "kind,field,value",
    [
        ("action", "basis_evidence", ["stale-prior-question"]),
        ("action", "subject_handles", ["stale-prior-question"]),
        ("question", "focus_objects", ["stale-prior-question"]),
        ("goal", "owner_handle", "stale-prior-question"),
    ],
)
def test_stale_nested_next_reference_is_actionable_and_correctable(kind, field, value):
    output = raw(kind)
    output["calls"][0]["goal_next"]["recommendation"][field] = value
    with pytest.raises(IssuedReferenceError, match=field) as failure:
        _parse_transport_response(request(), json.dumps(output).encode())
    issue = failure.value
    assert issue.field == "goal_next.recommendation." + field
    assert issue.kind == ("Evidence" if field == "basis_evidence" else "Object")
    assert issue.eligible == (("e1",) if field == "basis_evidence" else ("object-1",))
    corrected = _parse_transport_response(request(), json.dumps(raw(kind)).encode())
    assert corrected.calls[0].goal_next.recommendation.type == kind


def test_reject_read_only_status_inquiry_labeled_as_action():
    value = raw()
    item = value["calls"][0]["goal_next"]["recommendation"]
    item.update(
        statement="Establish the current status of approval and shipment.",
        intended_effect="Resolve which milestone is actually next and whether approval blocks it.",
        rationale="The visible record does not establish the current completion status.",
        constraints="Treat this as a read-only status determination.",
    )
    with pytest.raises(ValueError, match="goal_next_action_is_read_only_inquiry"):
        _parse_transport_response(request(), json.dumps(value).encode())


def test_allow_execution_action_with_post_action_verification():
    value = raw()
    item = value["calls"][0]["goal_next"]["recommendation"]
    item.update(
        statement="Submit the prepared certificate application and verify the issuer receipt.",
        intended_effect="Start the established issuance process and retain its receipt.",
        rationale="The prepared application and submission route are already documented.",
        constraints="Submission remains separately authorized.",
    )
    parsed = _parse_transport_response(request(), json.dumps(value).encode())
    assert parsed.calls[0].goal_next.recommendation.type == "action"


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
    assert "goal-next-v12" not in CodexCliProvider(CodexCliConfig()).render_prompt(turn)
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


def test_owner_choice_native_wire_uses_only_issued_authority_and_declared_options():
    from fyralis.semantic_loop import GoalNextDecisionAuthority

    turn = request()
    turn = turn.model_copy(
        update={
            "goal_next_context": turn.goal_next_context.model_copy(
                update={
                    "decision_authorities": (
                        GoalNextDecisionAuthority(
                            authority_binding_id="approval-1", version=2, required_scope="approval"
                        ),
                    ),
                }
            )
        }
    )
    value = raw("question")
    item = value["calls"][0]["goal_next"]["recommendation"]
    item.update(
        purpose="owner_choice",
        decision_request={
            "authority_binding_id": "approval-1",
            "required_scope": "approval",
            "options": [{"option_id": "wait", "description": "Wait for confirmation."}],
            "constraints": [],
        },
    )
    parsed = _parse_transport_response(turn, json.dumps(value).encode())
    assert parsed.calls[0].goal_next.recommendation.decision_request.options[0].option_id == "wait"
    prompt = CodexCliProvider(CodexCliConfig()).render_prompt(turn)
    assert '"authority_binding_id":"approval-1"' in prompt
    assert "only a later authorized human choice commits it" in prompt
    item["decision_request"]["authority_binding_id"] = "invented"
    with pytest.raises(ValueError, match="authority_not_issued"):
        _parse_transport_response(turn, json.dumps(value).encode())
