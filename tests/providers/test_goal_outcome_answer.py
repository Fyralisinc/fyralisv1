import json

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _call_schema, _parse_transport_response
from fyralis.semantic_loop import SemanticToolName
from fyralis.semantic_loop.goal_outcomes import GoalExpectationDraft, GoalOutcomeContext
from tests.providers.test_goal_gap_answer import request


def turn():
    return request(enabled=False).model_copy(
        update={
            "goal_outcome_context": GoalOutcomeContext(
                expectation_id="x1",
                parent_goal_version_id="g1",
                basis_gap_assessment_id="a1",
                chosen_next="Deploy",
                immediate_effect="Faster deployment",
                expectation=GoalExpectationDraft(
                    parent_effect="Better conversion", observation_basis="Comparable cohort"
                ),
                predicted_at="2026-09-16",
                accepted_at="2026-09-16",
            )
        }
    )


def payload():
    return {
        "calls": [
            {
                "tool": "answer",
                "segments": [
                    {
                        "text": "The record describes completion.",
                        "factual": True,
                        "citation_handles": ["e1"],
                    }
                ],
                "coverage_statement": "Visible evidence.",
                "goal_outcome": {
                    "execution_outcome": "completed",
                    "execution_summary": "Completed.",
                    "execution_basis": ["e1"],
                    "immediate_effect": {
                        "status": "supported",
                        "summary": "Faster.",
                        "basis_evidence": ["e1"],
                    },
                    "parent_effect": {
                        "status": "not_supported",
                        "summary": "No improvement.",
                        "basis_evidence": ["e1"],
                    },
                    "observation_sufficiency": "Completed comparable cohort.",
                    "concurrent_changes": "No observed change.",
                    "disposition": "settle",
                    "disposition_reason": "Adequate observations.",
                },
            }
        ]
    }


def test_wire_roundtrip_and_ordinary_qa_is_unchanged():
    value = _parse_transport_response(turn(), json.dumps(payload()).encode()).calls[0]
    assert value.outcome().goal_outcome.parent_effect.status == "not_supported"
    assert "goal_outcome" in _call_schema(turn(), SemanticToolName.ANSWER)["required"]
    assert "goal-outcome-v1" in CodexCliProvider(CodexCliConfig()).render_prompt(turn())
    assert (
        "goal_outcome"
        not in _call_schema(request(enabled=False), SemanticToolName.ANSWER)["properties"]
    )


@pytest.mark.parametrize("defect", ["unissued", "unsupported", "untested", "disabled", "missing"])
def test_bad_outcomes_are_rejected(defect):
    raw, context = payload(), turn()
    detail = raw["calls"][0]["goal_outcome"]
    if defect == "unissued":
        detail["execution_basis"] = ["invented"]
    elif defect == "unsupported":
        detail["parent_effect"]["basis_evidence"] = []
    elif defect == "untested":
        detail["immediate_effect"]["status"] = "not_supported"
    elif defect == "disabled":
        context = request(enabled=False)
    else:
        del raw["calls"][0]["goal_outcome"]
    with pytest.raises((ValueError, KeyError)):
        _parse_transport_response(context, json.dumps(raw).encode())


@pytest.mark.parametrize(
    "metadata",
    [
        {},
        {"existing_work_state_version_id": "old-work-version"},
        {"existing_work_status": None, "target_condition_ids": []},
        {
            "existing_work_state_version_id": "work-version",
            "existing_work_status": "moving",
            "target_condition_ids": ["condition-1"],
        },
    ],
)
def test_legacy_next_decode_keeps_digest_fields_absent(metadata):
    from fyralis.answering import GoalNextAcceptance
    from fyralis.semantic_loop import GoalNextAction, goal_digest

    original = {
        "type": "action",
        "statement": "Deploy",
        "intended_effect": "Reduce delay",
        "rationale": "Approved route",
        "constraints": "Recommendation only",
        "subject_handles": [],
        "state_entry_version_ids": [],
        "capability_entry_version_ids": [],
        "existing_work_state_version_id": None,
        "basis_evidence": ["h_evidence_123"],
    }
    # Use a real issued handle, while keeping the old shape free of expectation fields.
    from tests.providers.test_goal_gap_answer import request as gap_request

    original["basis_evidence"] = [
        gap_request(enabled=False).model_evidence_handles[0].model_dump(mode="json")
    ]
    original.update(metadata)
    old = GoalNextAction.model_validate_json(json.dumps(original))
    assert old.model_dump(mode="json") == original
    assert goal_digest(old) == goal_digest(original)
    from fyralis.semantic_loop import GoalNextAnswer, validate_goal_next
    from tests.providers.test_goal_next_answer import request

    details = GoalNextAnswer(status="ready", recommendation=old)
    assert details.model_dump(mode="json")["recommendation"] == original
    if (
        original["existing_work_state_version_id"] is not None
        and "existing_work_status" not in original
    ):
        with pytest.raises(ValueError, match="reference and status"):
            validate_goal_next(details, request())
    accepted = GoalNextAcceptance(command_id="old-accept", status="recommendation_only")
    assert "expectation_id" not in accepted.model_dump(mode="json")
    assert "no_expectation_reason" not in accepted.model_dump(mode="json")


@pytest.mark.parametrize("conditions", [None, [], ["condition-1"]])
def test_goal_next_goal_retains_absent_and_explicit_condition_metadata(conditions):
    from fyralis.semantic_loop import GoalNextGoal, goal_digest
    from tests.providers.test_goal_next_answer import request

    turn = request()
    original = {
        "type": "goal",
        "desired_state": "Obtain the certificate.",
        "rationale": "An issued source establishes the dependency.",
        "owner_handle": turn.context.resolved_objects[0].handle.model_dump(mode="json"),
        "existing_goal_id": None,
        "basis_evidence": [turn.model_evidence_handles[0].model_dump(mode="json")],
    }
    if conditions is not None:
        original["target_condition_ids"] = conditions
    decoded = GoalNextGoal.model_validate_json(json.dumps(original))
    assert decoded.model_dump(mode="json") == original
    assert goal_digest(decoded) == goal_digest(original)
