"""Required lineage review must not silently select the legacy State interface."""

import pytest

from fyralis.semantic_loop import ObjectLocalStateContext, ObjectLocalStateEntryContext
from fyralis.semantic_loop.belief_reconciliation import (
    BeliefReconciliationOutput,
    ReconciledBelief,
    ReconciledObject,
    ReconciliationSemanticModel,
)
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from fyralis.semantic_loop.types import NoChangeCall, SemanticPhase, SemanticTurnResponse
from tests.support.providers_native_belief_search import native_turn


@pytest.mark.parametrize("inline", [False, True])
@pytest.mark.parametrize("reviewed", [False, True])
def test_required_review_selects_reconciliation_and_still_rejects_omission(inline, reviewed):
    turn = native_turn()
    entry = ObjectLocalStateEntryHandle(token="required-entry")
    owner = turn.object_state_target_handles[0]
    turn = turn.model_copy(
        update={
            "required_state_review_entry_handles": (entry,),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=owner,
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=entry,
                            dimension="Implementation status",
                            statement="In progress.",
                        ),
                    ),
                ),
            ),
        }
    )

    class Reconciler:
        called = False

        def supports_inline_search(self, request):
            return True

        def reconcile_beliefs(self, request):
            self.called = True
            assert request.required_state_review_entry_handles == (entry,)
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=owner,
                        beliefs=(
                            ReconciledBelief(
                                belief=entry,
                                topic="Implementation status",
                                lifecycle=None,
                                statement="Merged.",
                                basis_evidence_handles=request.trigger_evidence_handles,
                            ),
                        ),
                    ),
                )
                if reviewed
                else (),
                no_change_evidence_handles=() if reviewed else request.trigger_evidence_handles,
            )

        def reconcile_beliefs_with_search(self, request, search, current):
            from fyralis.semantic_loop.belief_reconciliation import reconciliation_request

            assert current() is turn
            return self.reconcile_beliefs(reconciliation_request(request))

    class Fallback:
        def deliberate(self, request):
            raise AssertionError("Required review incorrectly selected legacy output")

        def supports_inline_search(self, request):
            return True

        def deliberate_with_search(self, *args):
            raise AssertionError("Required review incorrectly selected legacy native output")

    reconciler = Reconciler()
    model = ReconciliationSemanticModel(reconciler, Fallback())
    invoke = (
        (lambda: model.deliberate_with_search(turn, lambda _: None, lambda: turn))
        if inline
        else (lambda: model.deliberate(turn))
    )
    if reviewed:
        result = invoke()
        assert result.calls[0].revise[0].entry == entry
    else:
        with pytest.raises(ValueError, match="required State review decision is missing"):
            invoke()
    assert reconciler.called


def test_semantic_repair_keeps_original_call_interface():
    turn = native_turn().model_copy(update={"phase": SemanticPhase.SEMANTIC_REPAIR})

    class Reconciler:
        def reconcile_beliefs(self, request):
            raise AssertionError("Repair must preserve its original call scope")

    class Fallback:
        def deliberate(self, request):
            return SemanticTurnResponse(calls=(NoChangeCall(reason="Repair control."),))

    result = ReconciliationSemanticModel(Reconciler(), Fallback()).deliberate(turn)
    assert result.calls == (NoChangeCall(reason="Repair control."),)
