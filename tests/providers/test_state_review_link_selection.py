"""Stored relationships nominate bounded review; they do not adjudicate perspectives."""

from fyralis.providers.state_change_review import StateChangeReview
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from tests.providers.test_source_state_review import packet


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


def test_cross_owner_grounded_connection_survives_direct_owner_crowding():
    request, empty = linked_case()
    result = StateChangeReview().stage(empty, request)
    assert len(result["review_items"]) == 7
    assert any(i["belief"] == "stale-entry" for i in result["review_items"])
    assert all(i["candidate_shortlist_truncated"] for i in result["review_items"])
    assert not result["settled"] and not result["proposed_changes"]
    owner = request.objects[-1]
    no_link = owner.beliefs[0].model_copy(update={"grounded_object_handles": ()})
    request = request.model_copy(
        update={
            "objects": (request.objects[0], owner.model_copy(update={"beliefs": (no_link,)})),
        }
    )
    assert not any(
        i["belief"] == "stale-entry"
        for i in StateChangeReview().stage(empty, request)["review_items"]
    )


def test_exact_source_references_keep_priority_over_indirect_link():
    request, empty = linked_case(exact=True)
    result = StateChangeReview().stage(empty, request)
    assert len(result["review_items"]) == 7
    assert all(i["match"] == "exact_source_native_reference" for i in result["review_items"])


def test_nonmatching_grounded_link_does_not_receive_reserved_slot():
    request, empty = linked_case()
    indirect = request.objects[-1]
    target = indirect.beliefs[0].model_copy(
        update={
            "grounded_object_handles": (indirect.object,),
        }
    )
    request = request.model_copy(
        update={
            "objects": (request.objects[0], indirect.model_copy(update={"beliefs": (target,)})),
        }
    )
    assert not any(
        i["belief"] == "stale-entry"
        for i in StateChangeReview().stage(empty, request)["review_items"]
    )


def test_specific_link_beats_broad_cross_object_word_overlap():
    request, empty = linked_case()
    direct, indirect = request.objects
    # An authorized third Object supplies an additional unrelated link; it does not
    # become a participant in the source merely because a broad answer mentions it.
    third = direct.model_copy(
        update={
            "object": indirect.object.model_copy(update={"token": "third-object"}),
            "canonical_name": "Third object",
            "beliefs": (),
        }
    )
    broad = indirect.beliefs[0].model_copy(
        update={
            "belief": ObjectLocalStateEntryHandle(token="broad-entry"),
            "statement": "Shared protocol release verification testing documentation passed.",
            "grounded_object_handles": (direct.object, indirect.object, third.object),
        }
    )
    request = request.model_copy(
        update={
            "objects": (
                direct,
                indirect.model_copy(update={"beliefs": (*indirect.beliefs, broad)}),
                third,
            ),
        }
    )
    result = StateChangeReview().stage(empty, request)
    assert result["review_items"][0]["belief"] == "stale-entry"
    assert len(result["review_items"]) == 7
