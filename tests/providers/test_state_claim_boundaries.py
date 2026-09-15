"""Scripted transport checks, not proof that a model obeys the semantic policy."""

import copy

import pytest

from fyralis.providers.state_change_review import StateChangeReview
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from tests.providers.test_state_change_review import case


def settle(review, packet):
    receipt = review.amend(
        packet["draft_digest"],
        acknowledgements=[
            {"review_id": row["review_id"], "reason": "Scripted semantic judgment for this test."}
            for row in packet["review_items"]
        ],
    )
    return review.finish(receipt["draft_digest"])


@pytest.mark.parametrize(
    "source,answer",
    [
        (
            "ARC-8 is Done; the corrected result is recorded.",
            "ARC-8 is Done. Retention of its original output remains required; "
            "fulfillment is not confirmed by the completion report.",
        ),
        (
            "ARC-8 is Done; the original output was retained in the archive.",
            "ARC-8 is Done, and the original output was retained in the archive.",
        ),
    ],
)
def test_review_preserves_exact_instruction_and_source_for_both_modality_judgments(source, answer):
    before = "ARC-8 is In Progress. Retain its original output."
    request, payload = case(before, "ARC-8 is Done.", existing=True)
    request = request.model_copy(
        update={
            "evidence": tuple(e.model_copy(update={"content": source}) for e in request.evidence)
        }
    )
    original = copy.deepcopy(request)
    review = StateChangeReview()
    packet = review.stage(payload, request)
    assert packet["review_items"][0]["before"] == before
    assert "Retain its original output." in " ".join(packet["review_items"][0]["removed_text"])
    assert packet["evidence"][0]["content"] == source
    candidate = copy.deepcopy(payload["source_reviews"][0]["candidates"][0])
    candidate["current_answer"] = answer
    packet = review.amend(
        packet["draft_digest"],
        replacements=[
            {
                "evidence": payload["source_reviews"][0]["evidence"],
                "candidate_index": 0,
                "candidate": candidate,
            }
        ],
    )
    result = settle(review, packet)
    assert result["source_reviews"][0]["candidates"] == [candidate]
    assert request == original  # Neither review nor amendment rewrites historical context.


@pytest.mark.parametrize(
    "acceptance_answer",
    [
        "ARC-8 accepted in single-region scope with zero duplicates and committed-prefix progress. "
        "No multi-region conclusion is established.",
        "ARC-8 acceptance was withdrawn after a single-region duplicate; "
        "implementation remains merged.",
    ],
)
def test_implementation_and_acceptance_can_change_separately_with_scope_preserved(
    acceptance_answer,
):
    request, payload = case(
        "ARC-8 implementation is unmerged.",
        "ARC-8 implementation is merged.",
        question="What is the ARC-8 implementation status?",
        existing=True,
    )
    owner = request.objects[-1]
    implementation = owner.beliefs[0]
    acceptance = implementation.model_copy(
        update={
            "belief": ObjectLocalStateEntryHandle(token="acceptance-entry"),
            "topic": "What is the ARC-8 acceptance outcome?",
            "statement": "ARC-8 acceptance is pending in single-region scope; "
            "success requires zero duplicates and committed-prefix progress.",
        }
    )
    request = request.model_copy(
        update={
            "objects": (
                request.objects[0],
                owner.model_copy(update={"beliefs": (implementation, acceptance)}),
            )
        }
    )
    original = copy.deepcopy(request)
    review = StateChangeReview()
    packet = review.stage(payload, request)
    assert {r["belief"] for r in packet["review_items"]} == {"stale-entry", "acceptance-entry"}
    merged = settle(review, packet)
    assert len(merged["source_reviews"][0]["candidates"]) == 1
    assert request == original
    # Feed the first resulting answer forward; acceptance has not been rewritten by merge.
    implementation = implementation.model_copy(
        update={
            "statement": merged["source_reviews"][0]["candidates"][0]["current_answer"],
        }
    )
    request = request.model_copy(
        update={
            "objects": (
                request.objects[0],
                owner.model_copy(update={"beliefs": (implementation, acceptance)}),
            )
        }
    )
    candidate = payload["source_reviews"][0]["candidates"][0]
    candidate.update(
        belief="acceptance-entry",
        current_answer=acceptance_answer,
    )
    review = StateChangeReview()
    accepted = settle(review, review.stage(payload, request))
    changes = accepted["source_reviews"][0]["candidates"]
    assert len(changes) == 1 and changes[0]["belief"] == "acceptance-entry"
    assert changes[0]["current_answer"] == candidate["current_answer"]
    assert request.objects[-1].beliefs[0].statement == "ARC-8 implementation is merged."
