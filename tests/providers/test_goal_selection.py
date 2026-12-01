"""Policy delivery and controlled source replay; no live semantic-quality claim."""

import copy
import hashlib
import json
from datetime import datetime

import pytest

from fyralis.providers.codex_cli import (
    _atomic_joint_prompt,
    _atomic_joint_repair_prompt,
    _atomic_joint_target_prompt,
    _belief_reconciliation_prompt,
    _parse_belief_reconciliation_response,
    _prompt,
)
from fyralis.providers.goal_participation_review import GUIDANCE as PARTICIPATION_GUIDANCE
from fyralis.providers.goal_wire import SELECTION_GUIDANCE
from fyralis.providers.native_joint_wire import expand
from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import reconciliation_request
from fyralis.semantic_loop.belief_reconciliation import compile_reconciliation
from fyralis.semantic_loop.goals import GoalUpdateCall
from fyralis.semantic_loop.tools import UpdateObjectStateCall
from tests.support.goal_selection import CORPUS, cases, source_turn


def test_all_active_goal_producers_receive_the_same_selection_rule():
    turn = source_turn(cases()[0])
    request = reconciliation_request(turn)
    prompts = (
        _prompt(turn),
        _belief_reconciliation_prompt(request),
        _atomic_joint_prompt(
            request,
            [],
            goal_lookup_enabled=True,
            investigation_lookup_enabled=False,
            repair_feedback=None,
        ),
        PARTICIPATION_GUIDANCE,
        _atomic_joint_target_prompt({"targets": [{"kind": "goal_append"}]}),
        _atomic_joint_repair_prompt(
            request,
            {},
            {"code": "canonical_admission_rejected"},
            payload={"editable_rows": {"goal_rows": [{"index": 0}]}},
        ),
    )
    for prompt in prompts:
        assert prompt.count(SELECTION_GUIDANCE) == 1
        assert "their independently achievable" not in prompt
        assert "planning or hardening toward that outcome is not merely routine" not in prompt
        assert "GOAL SELECTION (goal-selection-v3)" in prompt
        assert "Retain source-named parent work" in prompt
        assert "Standing describes the source's intent, not whether a model extracted it" in prompt
        assert "Before ADD, check whether the latest relevant source reports" in prompt
        assert "the same scope just because deployment logs" in prompt
        assert "explicitly cite every prior supporting original" in prompt
        assert "Source reporter/author metadata alone establishes attribution" in prompt
        assert "contextual_objects contains material participants" in prompt


def test_original_sources_are_preserved_and_review_labels_are_not_model_input():
    corpus = json.loads(CORPUS.read_text())
    for source in corpus["sources"]:
        assert hashlib.sha256(source["content"].encode()).hexdigest() == source["content_sha256"]
    for case in cases():
        turn = source_turn(case)
        request = reconciliation_request(turn)
        prompt = _atomic_joint_prompt(
            request,
            [],
            goal_lookup_enabled=False,
            investigation_lookup_enabled=False,
            repair_feedback=None,
        )
        assert case["expected"]["reason"] not in prompt
        assert case["company_reassessment"] not in prompt
        for record in turn.context.visible_evidence:
            original = next(s for s in corpus["sources"] if s["content"] == record.content)
            for field in ("recorded_at", "source_created_at", "source_updated_at"):
                expected = datetime.fromisoformat(original[field]) if original[field] else None
                assert getattr(record, field) == expected
            for field in (
                "source_item_key",
                "source_locator",
                "revision_key",
                "predecessor_revision_key",
            ):
                assert getattr(record, field) == original[field]
        assert request.company_timeline_cutoff == max(
            datetime.fromisoformat(s["recorded_at"])
            for s in corpus["sources"]
            if s["evidence_id"] in case["evidence_ids"]
        )
        assert all(s.source_type == "isolated-source-replay" for s in request.sources)


def test_core_review_checks_false_positives_with_source_time_and_authority():
    from fyralis.providers import goal_participation_review as review

    request = reconciliation_request(source_turn(cases()[4]))
    packet = review.packet(request, {"response": {"goal_updates": []}})
    assert packet["contract"] == review.VERSION
    assert packet["company_timeline_cutoff"] == request.company_timeline_cutoff.isoformat()
    for original, delivered in zip(request.evidence, packet["evidence"], strict=True):
        assert delivered["source_handle"] == original.source_handle.token
        assert delivered["recorded_at"] == original.recorded_at.isoformat()
        assert delivered["content"] == original.content
        source = next(s for s in request.sources if s.handle == original.source_handle)
        descriptor = next(s for s in packet["sources"] if s["handle"] == source.handle.token)
        assert descriptor["authority_notes"] == source.authority_notes
        assert descriptor["freshness_notes"] == source.freshness_notes
    assert "both proposed and omitted pursuits" in review.GUIDANCE
    assert "reported completed work" in review.GUIDANCE
    assert "discarding its useful progress State or other valid Goals" in review.GUIDANCE
    assert "Withdraw an unwarranted selected goal_row" in _atomic_joint_target_prompt(
        {"targets": [{"kind": "goal_row"}]}
    )


@pytest.mark.parametrize("case", cases(), ids=lambda c: c["name"])
def test_source_decisions_preserve_state_without_requiring_a_goal_per_source(case):
    """Script the adjudicated decisions through the actual compact decoder/compiler."""
    request = reconciliation_request(source_turn(case))
    owner = request.object_catalog[0].object.token
    basis = [e.token for e in request.trigger_evidence_handles]
    statement = " ".join(case["expected"]["must_preserve"])
    goals = []
    if case["expected"]["decision"] == "goal_add":
        goals.append(
            {
                "operation": "add",
                "owner": owner,
                "desired_state": "Pursue Alpen's next funding round."
                if case["name"] == "background_funding"
                else "Establish the bundler security decision and controls before funding signers.",
                "standing": "inferred",
                "grounded_objects": [owner],
                "contextual_objects": [],
                "basis_evidence": basis,
                "reason": case["expected"]["reason"],
            }
        )
    proposal = expand(
        {
            "identity_batch": None,
            "response": {
                "kind": "finalize",
                "objects": [
                    {
                        "object": owner,
                        "beliefs": [
                            {
                                "decision": "current",
                                "stable_question": "What is the source-supported scope and status?",
                                "current_answer": statement,
                                "admission_path": "direct_durable",
                                "consequence": "Preserves work and constraints separately from Goal selection.",
                                "basis_evidence_handles": basis,
                                "contextual_objects": [],
                            }
                        ],
                        "remove": [],
                    }
                ],
                "goal_updates": goals,
                "open_investigations": [],
                "investigation_decisions": [],
            },
        }
    )
    parsed = _parse_belief_reconciliation_response(
        request, json.dumps({"response": proposal["response"]}).encode()
    )
    compiled = compile_reconciliation(request, parsed)
    assert compiled.goal_rejection is None
    states = [call for call in compiled.calls if isinstance(call, UpdateObjectStateCall)]
    assert len(states) == 1
    assert states[0].add[0].statement == statement
    assert states[0].add[0].basis_evidence_handles == request.trigger_evidence_handles
    goals = [call for call in compiled.calls if isinstance(call, GoalUpdateCall)]
    assert len(goals) == int(case["expected"]["decision"] == "goal_add")
    if goals:
        assert goals[0].standing == "inferred"
        assert goals[0].reason == case["expected"]["reason"]


def test_invalidation_wire_mistake_receives_feedback_and_corrects_in_native_staging():
    request = reconciliation_request(source_turn(cases()[-1]))
    # This is a wire correction test, not a judgment that the legitimate audit Goal
    # should be invalidated. No company record is changed by this staged proposal.
    proposal = expand(
        {
            "identity_batch": None,
            "response": {
                "kind": "finalize",
                "objects": [],
                "open_investigations": [],
                "investigation_decisions": [],
                "goal_updates": [
                    {
                        "operation": "close",
                        "goal": request.goals[0].handle.token,
                        "standing": request.goals[0].standing,
                        "close_reason": "invalidated",
                        "basis_evidence": [request.trigger_evidence_handles[0].token],
                        "reason": "Controlled lifecycle correction; original scope and support retained.",
                    }
                ],
            },
        }
    )
    bad = copy.deepcopy(proposal)
    bad["response"]["goal_updates"][0]["grounded_objects"] = [
        request.object_catalog[0].object.token
    ]

    def validate(payload, current):
        parsed = _parse_belief_reconciliation_response(
            current, json.dumps({"response": payload["response"]}).encode()
        )
        rejection = compile_reconciliation(current, parsed).goal_rejection
        return (rejection.error_code,) if rejection else ()

    session = StateReviewSession(lambda: request, validator=validate)
    rejected = session.stage(bad)
    assert not rejected["settled"]
    assert "goal_proposal_invalid" in str(rejected)
    accepted = session.stage(proposal)
    assert accepted["settled"]
    saved = session.finalize({"result": {"reviewed_draft": accepted["draft_digest"]}})
    parsed = _parse_belief_reconciliation_response(
        request, json.dumps({"response": saved["response"]}).encode()
    )
    compiled = compile_reconciliation(request, parsed)
    assert compiled.goal_rejection is None
    assert compiled.calls[0].close_reason == "invalidated"
