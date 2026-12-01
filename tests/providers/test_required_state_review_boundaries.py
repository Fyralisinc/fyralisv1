"""Required review choices survive normalization and can be corrected before final admission."""

import copy
import json

import pytest

from fyralis.providers.codex_cli import _parse_belief_reconciliation_response
from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import JointResponsePathError, question_review
from fyralis.semantic_loop.belief_reconciliation import compile_reconciliation
from tests.support.draft_edit_choices import draft_choice
from tests.support.providers_state_change_review import case


def review_case():
    request, historical = case("Still supported answer", "Changed supported answer", existing=True)
    direct = question_review.normalize(historical, request)
    owner = request.objects[-1]
    request = request.model_copy(
        update={
            "required_state_review_entry_handles": (owner.beliefs[0].belief,),
        }
    )
    return request, historical, direct


@pytest.mark.parametrize("wire", ["direct", "historical"])
def test_normalization_rejects_missing_required_review_before_a_settled_draft(wire):
    request, historical, direct = review_case()
    missing = copy.deepcopy(direct if wire == "direct" else historical)
    if wire == "direct":
        missing["response"]["objects"] = []
    else:
        row = missing["source_reviews"][0]
        row["candidates"] = []
        row["no_additional_changes_reason"] = "No new question is necessary."
    with pytest.raises(JointResponsePathError, match="required State review") as caught:
        question_review.normalize(missing, request)
    assert caught.value.path == "/response/objects"


def test_required_review_is_owner_bound_and_does_not_accept_a_moved_decision():
    request, _, direct = review_case()
    direct["response"]["objects"][0]["object"] = request.objects[0].object.token
    with pytest.raises(JointResponsePathError, match="required State review"):
        question_review.normalize(direct, request)


@pytest.mark.parametrize("decision", ["current", "unaffected", "remove"])
def test_each_lawful_required_decision_passes_normalization_parser_and_compiler(decision):
    request, _, direct = review_case()
    owner = direct["response"]["objects"][0]
    belief = owner["beliefs"][0]
    if decision == "unaffected":
        belief.update(
            decision="unaffected",
            stable_question=None,
            current_answer=None,
            inherit_prior_support=False,
            admission_path=None,
            consequence=None,
            basis_evidence_handles=[],
        )
    elif decision == "remove":
        owner["remove"] = [
            {
                "belief": belief["belief"],
                "disposition": "resolved",
                "reason": "The cited source establishes completion.",
                "basis_evidence_handles": belief["basis_evidence_handles"],
            }
        ]
        owner["beliefs"] = []
    normalized = question_review.normalize(direct, request)
    output = _parse_belief_reconciliation_response(
        request, json.dumps({"response": normalized["response"]}).encode()
    )
    assert compile_reconciliation(request, output).calls


def test_missing_review_feedback_supports_explicit_addition_and_same_session_completion():
    request, _, direct = review_case()
    missing = copy.deepcopy(direct)
    missing["response"]["objects"] = []
    session = StateReviewSession(lambda: request)
    feedback = session.stage_issued(missing)
    assert feedback["settled"] is False
    review = feedback["required_state_reviews"][0]
    assert review == {
        "object": request.objects[-1].object.token,
        "belief": request.objects[-1].beliefs[0].belief.token,
        "question": request.objects[-1].beliefs[0].topic,
    }
    fixed = session.amend_issued(
        {
            "additions": [
                {
                    "target": draft_choice(feedback, kind="collection", label="objects"),
                    "value": direct["response"]["objects"][0],
                }
            ]
        }
    )
    assert fixed["settled"] is True
    assert session.finalize({"result": {"done": True}}) == direct
