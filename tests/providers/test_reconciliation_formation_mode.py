"""Normal reconciliation must retain the same authority boundary as admission."""

import pytest

from fyralis.providers.codex_cli import _belief_reconciliation_payload, _compact_object_local_state
from fyralis.providers.identity_wire import ReconciliationDelta
from fyralis.semantic_loop.belief_reconciliation import _belief_context
from fyralis.semantic_loop.types import ObjectLocalStateEntryContext
from tests.support.providers_belief_reconciliation import BELIEF, _request


@pytest.mark.parametrize("mode", ["observed", "synthesized"])
def test_formation_survives_adapter_primary_delta_and_repair(mode):
    lineage = (
        {}
        if mode == "observed"
        else {"entry_version_id": "version-1", "learning_receipt_digest": "a" * 64}
    )
    entry = ObjectLocalStateEntryContext(
        entry=BELIEF,
        dimension="What constrains delivery?",
        statement="Review gates delivery.",
        formation_mode=mode,
        **lineage,
    )
    request = _request()
    owner = request.objects[0].model_copy(update={"beliefs": (_belief_context(entry),)})
    request = request.model_copy(update={"objects": (owner,)})
    packet = _belief_reconciliation_payload(request)
    assert packet["objects"][0]["current_beliefs"][0]["formation_mode"] == mode
    delta = ReconciliationDelta({"objects": []})
    changed = delta.update(packet)
    assert changed["objects"]["upsert"][0]["current_beliefs"][0]["formation_mode"] == mode
    repair = _compact_object_local_state(
        {
            "object_handle": owner.object.model_dump(mode="json"),
            "entries": [entry.model_dump(mode="json")],
        }
    )
    assert ("synthesized" in repair["entries"][0]["status"]) == (mode == "synthesized")
