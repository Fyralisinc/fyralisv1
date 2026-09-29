import pytest

from fyralis.foundation import FrozenClock
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    SemanticDisposition,
    SemanticLoop,
    SemanticTurnResponse,
    StateAddWithdrawal,
    StateEntryAdd,
    StateEntryEpistemicForm,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from tests.support.semantic_loop_runtime_loop import _seed_assimilation
from tests.support.semantic_loop_runtime_repair_projection import _request


@pytest.mark.parametrize("restart", [False, True])
def test_invalid_withdrawal_preserves_original_proposal_and_budget(
    connection_factory, instant, evidence_ledger, object_registry, memory_ledger, tenant, restart
):
    retrieval = PostgresRetrieval(connection_factory)
    context, viewer, handle = _seed_assimilation(
        retrieval, evidence_ledger, object_registry, tenant, run_id="withdrawal-recovery"
    )
    original = UpdateObjectStateCall(
        object=context.resolved_objects[0].handle,
        add=(
            StateEntryAdd(
                dimension="What is the approval status?",
                statement="Atlas is approved.",
                epistemic_form=StateEntryEpistemicForm.QUALIFIED_SYNTHESIS,
                basis_evidence_handles=(handle,),
            ),
        ),
    )
    invalid = original.model_copy(
        update={
            "add": (),
            "withdraw_add": (
                StateAddWithdrawal(
                    dimension="not-an-original-add", reason="Cannot establish this claim."
                ),
            ),
        }
    )
    final = original.model_copy(
        update={
            "add": (
                original.add[0].model_copy(
                    update={"epistemic_form": StateEntryEpistemicForm.ATTRIBUTED_REPORT}
                ),
            )
        }
    )
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))

    class Interrupted(RuntimeError):
        pass

    class Model:
        def __init__(self, resumed=False):
            self.resumed = resumed
            self.calls = 0

        def preflight(self, turn):
            if (
                restart
                and not self.resumed
                and turn.repair_scope
                and len(turn.repair_scope.issues) > 1
            ):
                raise Interrupted()

        def deliberate(self, turn):
            self.calls += 1
            if self.resumed or self.calls == 3:
                assert turn.repair_scope.invalid_calls == (original,)
                assert "repair_add_withdrawal_invalid" in turn.instructions
                assert turn.repair_scope.frozen_siblings == ()
                return SemanticTurnResponse(calls=(final,))
            return SemanticTurnResponse(calls=(original if self.calls == 1 else invalid,))

    class HistoricalAdmission(TrustedAdmission):
        """Replay an old rejection without restoring its retired source heuristic."""

        def bind_object_states(self, calls, context, *args, **kwargs):
            from fyralis.semantic_loop.admission import GroundingAdmissionError

            if original in calls:
                raise GroundingAdmissionError(
                    "object_state_synthesis_requires_independent_sources", ("add_1",)
                )
            return super().bind_object_states(calls, context, *args, **kwargs)

    def loop(model):
        return SemanticLoop(
            model,
            retrieval,
            retrieval,
            HistoricalAdmission(evidence_ledger, object_registry),
            memory_ledger,
            journal,
            object_state_store=store,
        )

    request = _request(tenant, viewer, context)
    request = request.model_copy(
        update={"config": request.config.model_copy(update={"max_semantic_repairs": 4})}
    )
    if restart:
        with pytest.raises(Interrupted):
            loop(Model()).run(request)
        outcome = loop(Model(resumed=True)).run(request)
    else:
        outcome = loop(Model()).run(request)
    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, outcome
    assert outcome.semantic_repairs == 2
    assert outcome.semantic_calls == 3


def test_revision_only_repair_does_not_suggest_add_withdrawal():
    from fyralis.semantic_loop.prompts import _repair_guidance

    guidance = _repair_guidance("object_state_affected_basis_requires_trigger", has_additions=False)
    assert "Do not use withdraw_add" in guidance
    assert "Account for each original ADD" not in guidance
    assert "KEEP" in guidance and "ABSTAIN" in guidance
