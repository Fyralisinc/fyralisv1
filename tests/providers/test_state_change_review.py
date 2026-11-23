"""Mechanical staging preserves model choices without a second semantic gate."""

import copy
import json

import pytest

from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import StateChangeReview
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from tests.support.providers_state_change_review import case


@pytest.mark.parametrize("existing", [False, True])
def test_overlapping_new_or_revised_answer_is_immediately_ready(existing):
    request, payload = case("LNS-22 remains in progress.", "LNS-22 is Done.", existing=existing)
    before = copy.deepcopy(request)
    draft = StateChangeReview()
    packet = draft.stage(payload, request)
    assert packet["settled"]
    assert set(packet) == {"settled", "draft_digest", "instructions"}
    assert draft.finish(packet["draft_digest"]) == payload
    assert request == before


def test_comparison_fanout_is_not_rendered_or_required():
    request, payload = case("Shared protocol remains pending.", "Shared protocol passed.")
    owner = request.objects[-1]
    owner = owner.model_copy(
        update={
            "beliefs": tuple(
                owner.beliefs[0].model_copy(
                    update={"belief": ObjectLocalStateEntryHandle(token=f"prior-{i}")}
                )
                for i in range(75)
            )
        }
    )
    request = request.model_copy(update={"objects": (*request.objects[:-1], owner)})
    candidate = payload["source_reviews"][0]["candidates"][0]
    payload["source_reviews"][0]["candidates"] = [
        {**candidate, "question": f"What is shared protocol property {i}?"} for i in range(10)
    ]
    draft = StateChangeReview()
    packet = draft.stage(payload, request)
    assert packet["settled"] and len(json.dumps(packet)) < 400
    assert len(draft.finish(packet["draft_digest"])["source_reviews"][0]["candidates"]) == 10
    assert len(request.objects[-1].beliefs) == 75


def test_amendment_is_exact_idempotent_and_invalidates_old_digest():
    request, payload = case("LNS-22 open.", "LNS-22 done.", existing=True)
    draft = StateChangeReview()
    first = draft.stage(payload, request)
    replacement = {
        **payload["source_reviews"][0]["candidates"][0],
        "current_answer": "LNS-22 done in staging only.",
    }
    edits = [
        {
            "evidence": payload["source_reviews"][0]["evidence"],
            "candidate_index": 0,
            "candidate": replacement,
        }
    ]
    updated = draft.amend(first["draft_digest"], edits)
    assert updated["settled"] and updated["draft_digest"] != first["draft_digest"]
    assert draft.amend(first["draft_digest"], edits) == updated
    with pytest.raises(ValueError, match="stale"):
        draft.finish(first["draft_digest"])
    assert draft.finish(updated["draft_digest"])["source_reviews"][0]["candidates"] == [replacement]


def test_invalid_candidate_never_replaces_valid_proposal():
    request, payload = case("LNS-22 open.", "LNS-22 done.", existing=True)
    draft = StateChangeReview()
    first = draft.stage(payload, request)
    with pytest.raises((ValueError, KeyError)):
        draft.amend(
            first["draft_digest"],
            [
                {
                    "evidence": payload["source_reviews"][0]["evidence"],
                    "candidate_index": 0,
                    "candidate": {"disposition": "state"},
                }
            ],
        )
    assert draft.finish(first["draft_digest"]) == payload


def test_changed_context_preserves_unchanged_proposal_digest():
    request, payload = case("LNS-22 open.", "LNS-22 done.", existing=True)
    draft = StateChangeReview()
    first = draft.stage(payload, request)
    owner = request.objects[-1]
    changed = request.model_copy(
        update={
            "objects": (
                *request.objects[:-1],
                owner.model_copy(
                    update={
                        "beliefs": (
                            owner.beliefs[0].model_copy(update={"statement": "LNS-22 reopened."}),
                        )
                    }
                ),
            )
        }
    )
    fresh = draft.refresh(changed)
    # The digest acknowledges these exact proposed operations. Current context
    # remains an admission input, not another version of the proposed work.
    assert fresh["settled"] and fresh["draft_digest"] == first["draft_digest"]
    assert draft.finish(first["draft_digest"]) == payload
    assert draft.finish(fresh["draft_digest"]) == payload
    with pytest.raises(ValueError, match="stale"):
        draft.finish("0" * len(first["draft_digest"]))


def test_full_restage_replaces_proposal_but_final_cannot_change_operations():
    request, payload = case("LNS-22 open.", "LNS-22 done.", existing=True)
    session = StateReviewSession(lambda: request)
    first = session.stage(payload)
    corrected = copy.deepcopy(payload)
    corrected["source_reviews"][0]["candidates"][0]["current_answer"] = (
        "LNS-22 done only in staging."
    )
    with pytest.raises(ValueError, match="already exists"):
        session.finalize({"result": corrected})
    fresh = session.stage(corrected)
    with pytest.raises(ValueError, match="stale"):
        session.finalize({"result": {"reviewed_draft": first["draft_digest"]}})
    assert session.finalize({"result": {"reviewed_draft": fresh["draft_digest"]}}) == corrected


def test_acknowledgment_protocol_is_removed_and_rejected():
    request, payload = case("LNS-22 open.", "LNS-22 done.")
    session = StateReviewSession(lambda: request)
    first = session.stage(payload)
    with pytest.raises(ValueError, match="unknown State amendment field"):
        session.amend({"digest": first["draft_digest"], "acknowledgements": []})


def test_withdrawal_and_restart_preserve_mechanical_contract():
    request, payload = case("LNS-22 open.", "LNS-22 done.")
    session = StateReviewSession(lambda: request)
    first = session.stage(payload)
    changed = session.amend(
        {
            "digest": first["draft_digest"],
            "replacements": [
                {
                    "evidence": payload["source_reviews"][0]["evidence"],
                    "candidate_index": 0,
                    "candidate": None,
                }
            ],
        }
    )
    assert (
        session.finalize({"result": {"reviewed_draft": changed["draft_digest"]}})["source_reviews"][
            0
        ]["candidates"]
        == []
    )
    session.restart_after_terminal_identity_rejection()
    with pytest.raises(ValueError, match="no State draft"):
        session.finalize({"result": {"reviewed_draft": changed["draft_digest"]}})
    assert session.stage(payload)["settled"]
