"""Frozen Rook failures nominate review; model semantic improvement needs a live gate."""

import copy

import pytest

from fyralis.semantic_loop import StateChangeReview
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
)
from tests.support.providers_question_review import fixture
from tests.support.providers_state_change_review import case


@pytest.mark.parametrize(
    "before,after",
    [
        (
            "Sara is assigned in-progress LNS-22 to align timer and warmup boundaries.",
            "LNS-22 is Done, with timer and warmup alignment committed.",
        ),
        (
            "ANC-44 is merged. ANC-46 acceptance remains open.",
            "ANC-46 accepted 30/30 cases with zero observed duplicates in single-region scope.",
        ),
        (
            "Harbor rollback remains a separate incomplete dependency.",
            "Harbor rollback drill is Done and passed with Grace and Tomas.",
        ),
    ],
)
def test_rook_cross_owner_stale_answers_are_surfaced(before, after):
    request, payload = case(before, after)
    review = StateChangeReview()
    packet = review.stage(payload, request)
    assert not packet["settled"]
    assert any(item["belief"] == "stale-entry" for item in packet["review_items"])
    with pytest.raises(ValueError, match="unsettled"):
        review.finish(packet["draft_digest"])


def test_rationale_removal_is_visible_without_prohibiting_explicit_correction():
    request, payload = case(
        "The fence is selected. Draining callbacks can stall indefinitely. "
        "Periodic cleanup leaves an unsafe interval.",
        "The fence is merged.",
        existing=True,
    )
    review = StateChangeReview()
    packet = review.stage(payload, request)
    removed = " ".join(packet["review_items"][0]["removed_text"])
    assert "stall indefinitely" in removed and "unsafe interval" in removed
    acknowledgements = [
        {
            "review_id": item["review_id"],
            "reason": "The incoming explicit correction supersedes the prior rationale.",
        }
        for item in packet["review_items"]
    ]
    settled = review.amend(packet["draft_digest"], acknowledgements=acknowledgements)
    assert settled["settled"]
    assert review.finish(settled["draft_digest"]) == payload
    assert review.amend(packet["draft_digest"], acknowledgements=acknowledgements) == settled


def test_unaffected_historical_entry_can_be_explained_without_rewrite():
    request, payload = case("LNS-22 was in progress on July 1.", "LNS-22 is Done on July 8.")
    review = StateChangeReview()
    packet = review.stage(payload, request)
    settled = review.amend(
        packet["draft_digest"],
        acknowledgements=[
            {
                "review_id": item["review_id"],
                "reason": "The July 1 historical assertion stays true.",
            }
            for item in packet["review_items"]
        ],
    )
    assert review.finish(settled["draft_digest"]) == payload


def test_safe_new_only_and_no_state_change_need_no_extra_turn():
    request, payload = fixture()
    review = StateChangeReview()
    packet = review.stage(payload, request)
    assert packet["settled"]
    assert review.finish(packet["draft_digest"]) == payload
    payload["source_reviews"][0].update(candidates=[], no_additional_changes_reason="No change.")
    assert StateChangeReview().stage(payload, request)["settled"]


def test_read_only_and_learning_owned_siblings_are_not_writable_review_targets():
    request, payload = case("LNS-22 is in progress.", "LNS-22 is Done.")
    for change in (
        {"write_scope": "visible_support_only"},
        {
            "beliefs": tuple(
                b.model_copy(update={"formation_mode": "synthesized"})
                for b in request.objects[-1].beliefs
            )
        },
    ):
        altered = request.model_copy(
            update={"objects": (request.objects[0], request.objects[-1].model_copy(update=change))}
        )
        assert StateChangeReview().stage(payload, altered)["settled"]


def test_amendment_replaces_one_authoritative_candidate_and_reopens_changed_effects():
    request, payload = case("LNS-22 is in progress.", "LNS-22 is Done.", existing=True)
    review = StateChangeReview()
    packet = review.stage(payload, request)
    old_digest = packet["draft_digest"]
    replacement = copy.deepcopy(payload["source_reviews"][0]["candidates"][0])
    replacement["current_answer"] = "LNS-22 is Done; timing is aligned and warmup is balanced."
    changed = review.amend(
        old_digest,
        replacements=[
            {
                "evidence": payload["source_reviews"][0]["evidence"],
                "candidate_index": 0,
                "candidate": replacement,
            }
        ],
    )
    assert changed["draft_digest"] != old_digest
    assert not changed["settled"]
    with pytest.raises(ValueError, match="stale"):
        review.finish(old_digest)
    with pytest.raises(ValueError, match="current review item"):
        review.amend(
            changed["draft_digest"],
            acknowledgements=[
                {
                    "review_id": packet["review_items"][0]["review_id"],
                    "reason": "Old acknowledgement",
                }
            ],
        )
    settled = review.amend(
        changed["draft_digest"],
        acknowledgements=[
            {"review_id": item["review_id"], "reason": "Still-supported clauses retained."}
            for item in changed["review_items"]
        ],
    )
    result = review.finish(settled["draft_digest"])
    assert result["source_reviews"][0]["candidates"] == [replacement]
    assert payload["source_reviews"][0]["candidates"][0]["current_answer"] == "LNS-22 is Done."


def test_context_change_invalidates_changed_predecessor_acknowledgement():
    request, payload = case("LNS-22 is in progress.", "LNS-22 is Done.")
    review = StateChangeReview()
    packet = review.stage(payload, request)
    settled = review.amend(
        packet["draft_digest"],
        acknowledgements=[
            {"review_id": item["review_id"], "reason": "Considered."}
            for item in packet["review_items"]
        ],
    )
    owner = request.objects[-1]
    changed_request = request.model_copy(
        update={
            "objects": (
                request.objects[0],
                owner.model_copy(
                    update={
                        "beliefs": (
                            owner.beliefs[0].model_copy(
                                update={"statement": "LNS-22 was reopened."}
                            ),
                        )
                    }
                ),
            )
        }
    )
    refreshed = review.stage(payload, changed_request)
    assert not refreshed["settled"]
    with pytest.raises(ValueError, match="stale"):
        review.finish(settled["draft_digest"])


def test_malformed_candidate_and_unknown_acknowledgment_are_not_committed():
    request, payload = case("LNS-22 is in progress.", "LNS-22 is Done.")
    review = StateChangeReview()
    packet = review.stage(payload, request)
    with pytest.raises(ValueError):
        review.amend(
            packet["draft_digest"],
            replacements=[
                {
                    "evidence": payload["source_reviews"][0]["evidence"],
                    "candidate_index": 0,
                    "candidate": {"disposition": "state"},
                }
            ],
        )
    assert review.stage(payload, request)["draft_digest"] == packet["draft_digest"]
    with pytest.raises(ValueError, match="current review item"):
        review.amend(
            packet["draft_digest"],
            acknowledgements=[{"review_id": "invented", "reason": "Checked"}],
        )


def test_amended_candidate_new_effects_are_not_silently_acknowledged():
    request, payload = case("LNS-22 is in progress.", "LNS-22 is Done.", existing=True)
    review = StateChangeReview()
    packet = review.stage(payload, request)
    acks = [
        {"review_id": item["review_id"], "reason": "Checked."} for item in packet["review_items"]
    ]
    settled = review.amend(packet["draft_digest"], acknowledgements=acks)
    replacement = copy.deepcopy(payload["source_reviews"][0]["candidates"][0])
    replacement["current_answer"] = "LNS-22 reopened for a newly discovered timing failure."
    changed = review.amend(
        settled["draft_digest"],
        replacements=[
            {
                "evidence": payload["source_reviews"][0]["evidence"],
                "candidate_index": 0,
                "candidate": replacement,
            }
        ],
    )
    assert not changed["settled"]
    # Replaying an old acknowledgement must not return a stale successful receipt.
    with pytest.raises(ValueError, match="stale"):
        review.amend(packet["draft_digest"], acknowledgements=acks)


def test_packet_sends_each_source_and_proposal_once_for_multiple_siblings():
    request, payload = case("ANC-46 is open.", "ANC-46 is accepted.")
    owner = request.objects[-1]
    second = owner.beliefs[0].model_copy(
        update={
            "belief": ObjectLocalStateEntryHandle(token="another-entry"),
            "topic": "Dependency",
            "statement": "Harbor is awaiting ANC-46 acceptance.",
        }
    )
    request = request.model_copy(
        update={
            "objects": (
                request.objects[0],
                owner.model_copy(update={"beliefs": (*owner.beliefs, second)}),
            )
        }
    )
    packet = StateChangeReview().stage(payload, request)
    assert len(packet["review_items"]) == 2
    assert len(packet["proposed_changes"]) == 1
    assert len(packet["evidence"]) == 1
    assert all(
        "proposed_change" not in item and "evidence" not in item for item in packet["review_items"]
    )


def test_removal_needs_review_and_full_previous_meaning_is_shown():
    request, payload = case("The fence must advance the committed prefix.", "Superseded.")
    payload["source_reviews"][0].update(candidates=[], no_additional_changes_reason="Removed.")
    payload["response"]["objects"] = [
        {
            "object": request.objects[-1].object.token,
            "beliefs": [],
            "remove": [
                {
                    "belief": "stale-entry",
                    "disposition": "superseded",
                    "reason": "Explicit correction.",
                    "basis_evidence_handles": [request.trigger_evidence_handles[0].token],
                }
            ],
        }
    ]
    owner = request.objects[-1].model_copy(update={"write_scope": "referenced_close_only"})
    request = request.model_copy(update={"objects": (request.objects[0], owner)})
    packet = StateChangeReview().stage(payload, request)
    assert not packet["settled"]
    assert packet["review_items"][0]["removed_text"] == [owner.beliefs[0].statement]


@pytest.mark.parametrize("settled", [False, True])
def test_staged_draft_cannot_be_overwritten_by_final_or_stage(settled):
    from fyralis.providers.state_review_session import StateReviewSession

    request, payload = case("LNS-22 is in progress.", "LNS-22 is Done.", existing=True)
    session = StateReviewSession(lambda: request)
    packet = session.stage(payload)
    if settled:
        packet = session.amend(
            {
                "digest": packet["draft_digest"],
                "acknowledgements": [
                    {"review_id": item["review_id"], "reason": "Explicitly corrected."}
                    for item in packet["review_items"]
                ],
            }
        )
    assert session.stage(payload)["draft_digest"] == packet["draft_digest"]
    replacement = copy.deepcopy(payload)
    replacement["source_reviews"][0].update(
        candidates=[], no_additional_changes_reason="No change."
    )
    with pytest.raises(ValueError, match="already exists"):
        session.finalize({"result": replacement})
    with pytest.raises(ValueError, match="already exists"):
        session.stage(replacement)
    assert session.stage(payload)["settled"] is settled
    # Explicit withdrawal remains possible through the authoritative amendment interface.
    amended = session.amend(
        {
            "digest": packet["draft_digest"],
            "replacements": [
                {
                    "evidence": payload["source_reviews"][0]["evidence"],
                    "candidate_index": 0,
                    "candidate": None,
                }
            ],
        }
    )
    result = session.finalize({"result": {"reviewed_draft": amended["draft_digest"]}})
    assert result["source_reviews"][0]["candidates"] == []


def test_direct_terminal_eligibility_check_does_not_stage_identity_repair_payload():
    from fyralis.providers.state_review_session import StateReviewSession

    request, payload = fixture()
    session = StateReviewSession(lambda: request)
    assert session.finalize({"result": payload}) == payload
    corrected = copy.deepcopy(payload)
    corrected["source_reviews"][0]["candidates"][0]["current_answer"] += " Corrected."
    assert session.finalize({"result": corrected}) == corrected


def test_terminal_identity_restart_discards_acknowledgements_but_requires_fresh_review():
    from fyralis.providers.state_review_session import StateReviewSession

    request, payload = case("LNS-22 is in progress.", "LNS-22 is Done.", existing=True)
    session = StateReviewSession(lambda: request)
    packet = session.stage(payload)
    settled = session.amend(
        {
            "digest": packet["draft_digest"],
            "acknowledgements": [
                {"review_id": item["review_id"], "reason": "Explicit correction."}
                for item in packet["review_items"]
            ],
        }
    )
    assert settled["settled"]
    bound_stage = session.tools["stage"]
    session.restart_after_terminal_identity_rejection()
    with pytest.raises(ValueError, match="no State draft"):
        session.finalize({"result": {"reviewed_draft": settled["draft_digest"]}})
    with pytest.raises(ValueError, match="unsettled"):
        session.finalize({"result": payload})
    packet = bound_stage(payload)
    assert packet["review_items"] and not packet["settled"]
    with pytest.raises(ValueError, match="unsettled"):
        session.finalize({"result": {"reviewed_draft": packet["draft_digest"]}})
