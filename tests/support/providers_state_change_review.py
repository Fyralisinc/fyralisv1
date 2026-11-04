"""Shared scenario builders; contains no test cases."""

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop.belief_reconciliation import ReconciliationBeliefContext
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
)
from tests.support.providers_question_review import fixture


def case(before, after, question="Current acceptance", *, existing=False):
    request, payload = fixture()
    owner = request.objects[0]
    belief = ReconciliationBeliefContext(
        belief=ObjectLocalStateEntryHandle(token="stale-entry"),
        topic=question,
        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
        statement=before,
    )
    old_owner = owner.model_copy(
        update={
            "object": RunHandle(kind=HandleKind.OBJECT, token="other"),
            "canonical_name": "Sara",
            "beliefs": (belief,),
        }
    )
    request = request.model_copy(update={"objects": (owner, old_owner)})
    candidate = payload["source_reviews"][0]["candidates"][0]
    candidate.update(current_answer=after, question=question)
    if existing:
        candidate.update(
            belief=belief.belief.token,
            object=old_owner.object.token,
            question=None,
            admission_path="existing_consequence",
        )
    return request, payload
