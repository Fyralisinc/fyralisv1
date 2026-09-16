"""Shared scenario builders; contains no test cases."""

import copy

from tests.support.providers_state_change_review import case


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
