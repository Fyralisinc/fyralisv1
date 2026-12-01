"""Current draft acknowledgment obeys newly issued obligations without another author."""

import copy

import pytest

from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import question_review
from tests.support.draft_edit_choices import draft_choice
from tests.support.providers_state_change_review import case


def empty_proposal(wire):
    request, historical = case("Supported current answer", "Revised answer", existing=True)
    if wire == "historical":
        payload = copy.deepcopy(historical)
        payload["source_reviews"][0].update(
            candidates=[], no_additional_changes_reason="The source adds no new State."
        )
    else:
        payload = question_review.normalize(historical, request)
    payload["response"]["objects"] = []
    owner = request.objects[-1]
    required = request.model_copy(
        update={
            "required_state_review_entry_handles": (owner.beliefs[0].belief,),
        }
    )
    return request, required, payload


def required_keep(request):
    owner = request.objects[-1]
    return {
        "object": owner.object.token,
        "beliefs": [
            {
                "belief": owner.beliefs[0].belief.token,
                "decision": "unaffected",
                "stable_question": None,
                "current_answer": None,
                "inherit_prior_support": False,
                "admission_path": None,
                "consequence": None,
                "basis_evidence_handles": [],
                "contextual_objects": [],
            }
        ],
        "remove": [],
    }


@pytest.mark.parametrize("wire", ["direct", "historical"])
def test_failed_terminal_after_new_review_retains_actionable_pending_correction(wire):
    initial, required, proposal = empty_proposal(wire)
    current = [initial]
    saved = []
    session = StateReviewSession(lambda: current[0], checkpoint=saved.append)
    assert session.stage_issued(proposal)["settled"]
    current[0] = required
    with pytest.raises(ValueError, match=r"pending|required"):
        session.finalize({"result": {"done": True}})
    view = session.read_issued({})
    assert view["feedback"]["settled"] is False
    assert saved[-1]["feedback"]["settled"] is False
    review = view["feedback"]["required_state_reviews"][0]
    assert review == {
        "object": required.objects[-1].object.token,
        "belief": required.objects[-1].beliefs[0].belief.token,
        "question": required.objects[-1].beliefs[0].topic,
    }
    accepted = session.amend_issued(
        {
            "additions": [
                {
                    "target": draft_choice(view, kind="collection", label="objects"),
                    "value": required_keep(required),
                }
            ]
        }
    )
    assert accepted["settled"]
    final = session.finalize({"result": {"done": True}})
    assert not question_review.missing_required_reviews(
        question_review.normalize(final, required), required
    )


def test_read_refreshes_a_real_context_change_and_explicit_revalidation_recovers():
    request, proposal = case("Supported answer", "Refined answer", existing=True)
    current = [request]
    validations = []
    saved = []

    def validate(_candidate, context):
        validations.append(context)
        return ("current writer scope is unavailable",) if context.protocol_issue_codes else ()

    session = StateReviewSession(lambda: current[0], validator=validate, checkpoint=saved.append)
    assert session.stage_issued(proposal)["settled"]
    current[0] = request.model_copy(update={"protocol_issue_codes": ("writer_scope_changed",)})
    view = session.read_issued({})
    assert view["feedback"]["settled"] is False
    assert "current writer scope" in str(view["feedback"])
    assert saved[-1]["feedback"]["settled"] is False
    with pytest.raises(ValueError, match="pending"):
        session.finalize({"result": {"done": True}})
    current[0] = request
    assert session.amend_issued({"updates": []})["settled"]
    assert session.finalize({"result": {"done": True}}) == proposal
    assert validations == [
        request,
        request.model_copy(
            update={
                "protocol_issue_codes": ("writer_scope_changed",),
            }
        ),
        request,
    ]


def test_unchanged_context_read_and_terminal_do_not_repeat_validation():
    request, proposal = case("Supported answer", "Refined answer", existing=True)
    validations = []
    session = StateReviewSession(
        lambda: request,
        validator=lambda _payload, context: validations.append(context) or (),
    )
    first = session.stage_issued(proposal)
    assert first["settled"]
    assert session.read_issued({})["feedback"]["settled"]
    assert session.finalize({"result": {"done": True}}) == proposal
    assert validations == [request]


def test_authored_pending_work_cannot_inherit_live_context_retry_permission():
    request, proposal = case("Supported answer", "Refined answer", existing=True)
    current = [request]
    session = StateReviewSession(
        lambda: current[0],
        validator=lambda _p, context: (
            ("writer scope unavailable",) if context.protocol_issue_codes else ()
        ),
    )
    assert session.stage_issued(proposal)["settled"]
    current[0] = request.model_copy(update={"protocol_issue_codes": ("scope_changed",)})
    assert not session.read_issued({})["feedback"]["settled"]
    assert not session.amend_issued({"updates": []})["settled"]
    current[0] = request
    with pytest.raises(ValueError, match="pending"):
        session.finalize({"result": {"done": True}})
    assert session.amend_issued({"updates": []})["settled"]
    assert session.finalize({"result": {"done": True}}) == proposal


def test_cold_checkpoint_cannot_restore_ephemeral_context_retry_approval():
    request, proposal = case("Supported answer", "Refined answer", existing=True)
    current, saved = [request], []

    def validate(_p, context):
        return ("writer scope unavailable",) if context.protocol_issue_codes else ()

    session = StateReviewSession(lambda: current[0], validator=validate, checkpoint=saved.append)
    assert session.stage_issued(proposal)["settled"]
    current[0] = request.model_copy(update={"protocol_issue_codes": ("scope_changed",)})
    assert not session.read_issued({})["feedback"]["settled"]
    current[0] = request
    recovered = StateReviewSession(lambda: current[0], validator=validate, restored=saved[-1])
    with pytest.raises(ValueError, match="pending"):
        recovered.finalize({"result": {"done": True}})
    assert recovered.amend_issued({"updates": []})["settled"]
    assert recovered.finalize({"result": {"done": True}}) == proposal
