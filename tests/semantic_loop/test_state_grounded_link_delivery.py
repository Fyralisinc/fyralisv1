from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from fyralis.foundation import EvidenceId, HandleKind, ObjectId, RunHandle
from fyralis.providers.codex_cli import _belief_reconciliation_payload
from fyralis.semantic_loop import RunMode
from fyralis.semantic_loop.belief_reconciliation import _belief_context
from fyralis.semantic_loop.runtime import _object_local_state_contexts
from tests.support.providers_native_belief_search import native_turn
from tests.support.providers_question_review import fixture
from tests.support.semantic_loop_runtime_state_entry_routing import _target


def test_projection_uses_existing_grounded_ids_only_for_issued_objects(instant):
    turn = native_turn()
    anchor = ObjectId("anchor")
    harbor = ObjectId("harbor")
    hidden = ObjectId("unissued-private-object")
    target = _target(
        object_id=anchor,
        canonical_name="Anchor",
        evidence_id=EvidenceId("e"),
        ordinal=0,
        instant=instant,
        write_scope="direct",
        synthesized=False,
    )
    entry = target.current.active_entries[0].model_copy(
        update={
            "grounded_object_ids": (anchor, harbor, hidden),
        }
    )
    target = target.model_copy(
        update={"current": target.current.model_copy(update={"active_entries": (entry,)})}
    )
    harbor_handle = RunHandle(kind=HandleKind.OBJECT, token="issued-harbor")
    state = SimpleNamespace(
        object_state_snapshot=SimpleNamespace(
            targets=(target,), context_objects=(), history_windows=()
        ),
        exposure=SimpleNamespace(
            objects=(SimpleNamespace(object_id=harbor, handle=harbor_handle),)
        ),
        context=turn.context,
    )
    request = SimpleNamespace(
        tenant_id=turn.context.tenant_id, context=turn.context, mode=RunMode.QUESTION
    )
    projected = _object_local_state_contexts(request, state)[0]
    links = projected.entries[0].grounded_object_handles
    assert set(links) == {projected.object_handle, harbor_handle}
    assert all("private" not in h.token for h in links)
    assert _belief_context(projected.entries[0]).grounded_object_handles == links
    # Existing byte interpretation is preserved for archived contexts without the field.
    old = projected.entries[0].model_copy(update={"grounded_object_handles": ()})
    old_json = old.model_dump_json()
    assert "grounded_object_handles" not in old_json
    assert type(old).model_validate_json(old_json).model_dump_json() == old_json


def test_reconciliation_links_require_catalog_membership_and_render_compactly():
    request, _ = fixture()
    owner = request.objects[0]
    from fyralis.semantic_loop.belief_reconciliation import ReconciliationBeliefContext
    from fyralis.semantic_loop.object_states import (
        ObjectLocalStateEntryHandle,
        ObjectLocalStateLifecycle,
    )

    belief = ReconciliationBeliefContext(
        belief=ObjectLocalStateEntryHandle(token="entry"),
        topic="Current status",
        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
        statement="Current status is known.",
        grounded_object_handles=(owner.object,),
    )
    request = request.model_copy(
        update={"objects": (owner.model_copy(update={"beliefs": (belief,)}),)}
    )
    type(request).model_validate_json(request.model_dump_json())
    payload = _belief_reconciliation_payload(request)
    assert payload["objects"][0]["current_beliefs"][0]["grounded_object_handles"] == [
        owner.object.token
    ]
    bad = belief.model_copy(
        update={"grounded_object_handles": (RunHandle(kind=HandleKind.OBJECT, token="forged"),)}
    )
    forged = request.model_copy(update={"objects": (owner.model_copy(update={"beliefs": (bad,)}),)})
    with pytest.raises(ValidationError, match="issued Objects"):
        type(request).model_validate_json(forged.model_dump_json())
    for handles in [
        (owner.object, owner.object),
        (RunHandle(kind=HandleKind.EVIDENCE, token="e"),),
    ]:
        with pytest.raises(ValidationError):
            type(belief).model_validate_json(
                belief.model_copy(update={"grounded_object_handles": handles}).model_dump_json()
            )
