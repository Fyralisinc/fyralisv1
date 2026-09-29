"""Initial context carries perspectives; staging does not make semantic judgments."""

import copy

import pytest

from fyralis.semantic_loop import StateChangeReview
from tests.support.providers_source_state_review import packet


@pytest.mark.parametrize(
    "before,source",
    [
        ("LNS-22: Sara reports unsafe.", "LNS-22: Evan reports safe."),
        ("LNS-22 was in progress on July 1.", "LNS-22 is Done on July 8."),
        ("LNS-22 remains pending.", "LNS-22 remains pending."),
    ],
)
def test_model_can_preserve_existing_perspective_without_host_justification(before, source):
    request, empty, _ = packet(before, source)
    original = copy.deepcopy(request)
    draft = StateChangeReview()
    accepted = draft.stage(empty, request)
    assert accepted["settled"]
    assert draft.finish(accepted["draft_digest"]) == empty
    assert request == original
    assert any(b.statement == before for o in request.objects for b in o.beliefs)
    assert any(e.content == source for e in request.evidence)


def test_model_can_revise_its_no_change_judgment():
    request, empty, proposed = packet()
    draft = StateChangeReview()
    first = draft.stage(empty, request)
    changed = draft.stage(proposed, request)
    assert changed["settled"] and changed["draft_digest"] != first["draft_digest"]
    assert draft.finish(changed["draft_digest"]) == proposed
