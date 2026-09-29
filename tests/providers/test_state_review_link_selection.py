"""Stored relationships nominate bounded review; they do not adjudicate perspectives."""

import pytest

from fyralis.semantic_loop import StateChangeReview
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from tests.support.providers_source_state_review import packet


def linked_case(*, exact=False):
    request, empty, _ = packet(
        "Shared protocol is pending.",
        "Shared protocol release verification testing documentation passed.",
    )
    direct, indirect = request.objects
    target = indirect.beliefs[0].model_copy(
        update={"grounded_object_handles": (direct.object, indirect.object)}
    )
    decoys = tuple(
        target.model_copy(
            update={
                "belief": ObjectLocalStateEntryHandle(token=f"direct-{i}"),
                "topic": f"Direct protocol verification {i}",
                "statement": "Shared protocol release verification testing documentation passed."
                + (" TEST-22" if exact else ""),
                "grounded_object_handles": (direct.object,),
            }
        )
        for i in range(9)
    )
    evidence = request.evidence[0].model_copy(
        update={
            "bound_object_handles": (direct.object,),
            "content": request.evidence[0].content + (" TEST-22" if exact else ""),
        }
    )
    request = request.model_copy(
        update={
            "objects": (
                direct.model_copy(update={"beliefs": decoys}),
                indirect.model_copy(update={"beliefs": (target,)}),
            ),
            "evidence": (evidence, *request.evidence[1:]),
        }
    )
    return request, empty


@pytest.mark.parametrize("exact", [False, True])
@pytest.mark.parametrize("linked", [False, True])
def test_relationship_context_does_not_create_host_semantic_review_obligations(exact, linked):
    request, empty = linked_case(exact=exact)
    if not linked:
        direct, indirect = request.objects
        request = request.model_copy(
            update={
                "objects": (
                    direct,
                    indirect.model_copy(
                        update={
                            "beliefs": tuple(
                                entry.model_copy(update={"grounded_object_handles": ()})
                                for entry in indirect.beliefs
                            )
                        }
                    ),
                )
            }
        )
    original = request.model_dump(mode="json")
    review = StateChangeReview()
    result = review.stage(empty, request)
    assert result["settled"]
    assert "review_items" not in result
    assert review.finish(result["draft_digest"]) == empty
    assert request.model_dump(mode="json") == original
    assert sum(len(owner.beliefs) for owner in request.objects) == 10
    refreshed = review.refresh(request.model_copy(update={"evidence": ()}))
    assert refreshed["draft_digest"] != result["draft_digest"]
    with pytest.raises(ValueError, match="stale"):
        review.finish(result["draft_digest"])
