"""Source checks nominate comparison, never decide whose perspective is correct."""

import copy

import pytest

from fyralis.providers.state_change_review import StateChangeReview
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from tests.providers.test_state_change_review import case


def packet(before="LNS-22 is in progress.", source="LNS-22 is Done."):
    request, proposed = case(before, source, existing=True)
    evidence = request.evidence[0].model_copy(
        update={
            "content": source,
            "references": (),
            "bound_object_handles": (request.objects[-1].object,),
        }
    )
    request = request.model_copy(update={"evidence": (evidence, *request.evidence[1:])})
    empty = copy.deepcopy(proposed)
    empty["source_reviews"][0].update(candidates=[], no_additional_changes_reason="No change.")
    return request, empty, proposed


def acknowledge(review, staged, reason):
    return review.amend(
        staged["draft_digest"],
        acknowledgements=[
            {"review_id": item["review_id"], "reason": reason} for item in staged["review_items"]
        ],
    )


def test_no_change_source_nominates_stale_entry_without_fake_write():
    request, empty, _ = packet()
    review = StateChangeReview()
    staged = review.stage(empty, request)
    assert not staged["settled"]
    item = next(i for i in staged["review_items"] if i["belief"] == "stale-entry")
    assert item["review_kind"] == "source_check"
    assert "change_id" not in item and staged["proposed_changes"] == []
    assert item["after"] is None and item["removed_text"] == []
    assert len(staged["evidence"]) == 1
    assert "source_created_at" in staged["evidence"][0]
    with pytest.raises(ValueError, match="unsettled"):
        review.finish(staged["draft_digest"])


@pytest.mark.parametrize(
    "before,source,reason",
    [
        (
            "LNS-22: Sara reports the rollout is unsafe.",
            "LNS-22: Evan reports the rollout is safe.",
            "Different attributed assessments remain unresolved; do not select a winner.",
        ),
        (
            "LNS-22 was in progress on July 1.",
            "LNS-22 is Done on July 8.",
            "Dated historical assertion remains true.",
        ),
    ],
)
def test_acknowledgement_can_preserve_perspective_or_history(before, source, reason):
    request, empty, _ = packet(before, source)
    review = StateChangeReview()
    staged = review.stage(empty, request)
    assert not staged["settled"]
    settled = acknowledge(review, staged, reason)
    assert review.finish(settled["draft_digest"]) == empty
    assert review.stage(empty, request)["settled"]


def test_source_check_can_be_corrected_through_authoritative_amendment():
    request, empty, proposed = packet()
    review = StateChangeReview()
    staged = review.stage(empty, request)
    amended = review.amend(
        staged["draft_digest"],
        replacements=[
            {
                "evidence": empty["source_reviews"][0]["evidence"],
                "candidate_index": 0,
                "candidate": proposed["source_reviews"][0]["candidates"][0],
            }
        ],
    )
    target = [i for i in amended["review_items"] if i["belief"] == "stale-entry"]
    assert len(target) == 1 and target[0]["review_kind"] == "proposed_change"
    settled = acknowledge(review, amended, "Same ticket explicitly completed.")
    assert (
        review.finish(settled["draft_digest"])["source_reviews"][0]["candidates"]
        == proposed["source_reviews"][0]["candidates"]
    )


@pytest.mark.parametrize(
    "change",
    [
        {"write_scope": "visible_support_only"},
        {"write_scope": "referenced_close_only"},
        {"synthesized": True},
    ],
)
def test_source_check_does_not_nominate_unauthorized_or_synthesized_entries(change):
    request, empty, _ = packet()
    owner = request.objects[-1]
    if change.get("synthesized"):
        change = {
            "beliefs": tuple(
                b.model_copy(update={"formation_mode": "synthesized"}) for b in owner.beliefs
            )
        }
    request = request.model_copy(
        update={"objects": (request.objects[0], owner.model_copy(update=change))}
    )
    staged = StateChangeReview().stage(empty, request)
    assert not any(i["belief"] == "stale-entry" for i in staged["review_items"])


def test_disjoint_source_needs_no_check_even_with_same_owner():
    request, empty, _ = packet(source="Annual holiday calendar published.")
    assert StateChangeReview().stage(empty, request)["settled"]


def test_meaningful_cross_owner_dependency_does_not_require_source_owner_binding():
    request, empty, _ = packet(
        "The replay acceptance matrix remains pending.", "The replay acceptance matrix passed."
    )
    staged = StateChangeReview().stage(empty, request)
    assert any(i["match"] == "grounded_object_and_lexical_overlap" for i in staged["review_items"])
    evidence = request.evidence[0].model_copy(update={"bound_object_handles": ()})
    request = request.model_copy(update={"evidence": (evidence, *request.evidence[1:])})
    unbound = StateChangeReview().stage(empty, request)
    assert any(
        i["belief"] == "stale-entry" and i["match"] == "possible_lexical_overlap"
        for i in unbound["review_items"]
    )


def test_source_checks_bounded_and_refreshed_context_invalidates_acknowledgement():
    request, empty, _ = packet()
    owner = request.objects[-1]
    owner = owner.model_copy(
        update={
            "beliefs": tuple(
                owner.beliefs[0].model_copy(
                    update={
                        "belief": ObjectLocalStateEntryHandle(token=f"entry_{i:02}"),
                    }
                )
                for i in range(10)
            )
        }
    )
    request = request.model_copy(update={"objects": (owner,)})
    review = StateChangeReview()
    staged = review.stage(empty, request)
    assert len(staged["review_items"]) == 7
    assert all(i["candidate_shortlist_truncated"] for i in staged["review_items"])
    settled = acknowledge(review, staged, "Preserve independently attributed observations.")
    changed = owner.model_copy(
        update={
            "beliefs": (
                owner.beliefs[0].model_copy(update={"statement": "LNS-22 reopened."}),
                *owner.beliefs[1:],
            )
        }
    )
    refreshed = review.refresh(request.model_copy(update={"objects": (changed,)}))
    assert len(refreshed["review_items"]) == 1
    with pytest.raises(ValueError, match="stale"):
        review.finish(settled["draft_digest"])


def test_source_packet_preserves_issued_prior_attribution_and_two_perspectives():
    from fyralis.foundation import HandleKind, RunHandle

    request, empty, _ = packet(
        "Sara reports LNS-22 rollout is unsafe.",
        "Evan reports LNS-22 rollout is safe.",
    )
    old_source = request.evidence[0].model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="prior-report"),
            "content": "Sara reports LNS-22 rollout is unsafe.",
            "author_object_handle": request.objects[-1].object,
        }
    )
    owner = request.objects[-1]
    first = owner.beliefs[0].model_copy(update={"basis_evidence_handles": (old_source.handle,)})
    second = first.model_copy(
        update={
            "belief": ObjectLocalStateEntryHandle(token="second-perspective"),
            "statement": "Evan reports LNS-22 rollout is safe.",
            "basis_evidence_handles": (request.evidence[0].handle,),
        }
    )
    request = request.model_copy(
        update={
            "objects": (owner.model_copy(update={"beliefs": (first, second)}),),
            "evidence": (*request.evidence, old_source),
        }
    )
    review = StateChangeReview()
    staged = review.stage(empty, request)
    assert {i["belief"] for i in staged["review_items"]} == {"stale-entry", "second-perspective"}
    assert len(staged["evidence"]) == 2
    prior = next(e for e in staged["evidence"] if e["handle"] == "prior-report")
    assert prior["author_object_handle"]["token"] == owner.object.token
    settled = acknowledge(
        review, staged, "Preserve both attributed reports; they are different perspectives."
    )
    assert review.finish(settled["draft_digest"]) == empty
    changed = old_source.model_copy(
        update={"content": "Sara retracts her LNS-22 safety assessment."}
    )
    refreshed = review.refresh(
        request.model_copy(update={"evidence": (*request.evidence[:-1], changed)})
    )
    assert not refreshed["settled"]
