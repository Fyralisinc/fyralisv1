"""Normal reconciliation must retain the same authority boundary as admission."""

import pytest

from fyralis.providers.codex_cli import _belief_reconciliation_payload, _compact_object_local_state
from fyralis.providers.identity_wire import ReconciliationDelta
from fyralis.semantic_loop.belief_reconciliation import _belief_context
from fyralis.semantic_loop.object_states import CapabilityAssessment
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
        capability=(
            CapabilityAssessment(strength="strong", confidence="medium")
            if mode == "synthesized"
            else None
        ),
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
    assert ("synthesized" in repair["entries"][0].get("status", "writable_observed_state")) == (
        mode == "synthesized"
    )

    for value in (
        packet["objects"][0]["current_beliefs"][0],
        changed["objects"]["upsert"][0]["current_beliefs"][0],
        repair["entries"][0],
    ):
        if mode == "synthesized":
            assert value["capability"] == {"strength": "strong", "confidence": "medium"}
        else:
            assert "capability" not in value
    catalog = _compact_object_local_state(
        {
            "object_handle": owner.object.model_dump(mode="json"),
            "entries": [
                entry.model_copy(update={"presentation": "catalog"}).model_dump(mode="json")
            ],
        },
        read_only=True,
    )
    assert catalog["entries"][0].get("capability") == repair["entries"][0].get("capability")
