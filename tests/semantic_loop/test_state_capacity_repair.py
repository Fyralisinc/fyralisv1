"""Growing Object State, actionable repair and interrupted journal recovery."""

import pytest
from pydantic import ValidationError

from fyralis.foundation import FrozenClock, RunId
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    AbstainCall,
    ObjectLocalStateRevisionSupportMode,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    SemanticDisposition,
    SemanticLoop,
    SemanticPhase,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryKeep,
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.prompts import _repair_diagnostic_guidance
from fyralis.semantic_loop.runtime import _validation_error_code
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_runtime_repair_projection import _request


@pytest.mark.parametrize("voluntary_keep", [False, True])
@pytest.mark.parametrize("abort", [False, True])
@pytest.mark.parametrize("restart", [False, True])
def test_large_state_is_persisted_and_read_then_repair_is_actionable(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    abort,
    restart,
    voluntary_keep,
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Atlas", "large-state-owner")
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    statements = tuple(
        f"Atlas operating condition {i}: " + "bounded observations remain applicable. " * 37
        for i in range(6)
    )

    def context(item, content):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source="policy",
            item=item,
            attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
            content=content,
        )
        bind_objects(object_registry, evidence, (owner,), viewer)
        return retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(item),
                trigger_evidence_id=evidence.evidence_id,
            ),
        )

    def loop(model):
        return SemanticLoop(
            model,
            retrieval,
            retrieval,
            TrustedAdmission(evidence_ledger, object_registry),
            memory_ledger,
            journal,
            object_state_store=store,
        )

    initial = context("large-state-initial", "\n".join(statements))
    first = _request(tenant, viewer, initial)
    formed = loop(
        ScriptedProvider(
            (
                SemanticTurnResponse(
                    calls=(
                        UpdateObjectStateCall(
                            object=initial.resolved_objects[0].handle,
                            add=tuple(
                                StateEntryAdd(
                                    dimension=f"operating condition {i}",
                                    statement=statement,
                                    basis_evidence_handles=initial.trigger.evidence_handles,
                                )
                                for i, statement in enumerate(statements)
                            ),
                        ),
                    )
                ),
            )
        )
    ).run(first)
    assert formed.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, formed
    saved = store.load_version(tenant, viewer, owner.object_id, 1)
    assert saved is not None and len(saved.summary) > 8_000
    assert {entry.statement for entry in saved.active_entries} == {s.strip() for s in statements}
    assert loop(ScriptedProvider(())).run(first).replayed

    changed = context("large-state-change", "Atlas operating condition 0 now requires approval.")
    request = _request(tenant, viewer, changed)

    class Interrupted(RuntimeError):
        pass

    class Model:
        def __init__(self, interrupt=False):
            self.interrupt = interrupt
            self.requests = []
            self.errors = []

        def preflight(self, turn):
            if self.interrupt and turn.phase == SemanticPhase.SEMANTIC_REPAIR:
                raise Interrupted("Stop after journaled rejection")

        def deliberate(self, turn):
            try:
                return self.answer(turn)
            except Exception as error:
                self.errors.append(repr(error))
                raise

        def answer(self, turn):
            self.requests.append(turn)
            state = next(
                s
                for s in turn.object_local_states
                if any(e.dimension == "operating condition 0" for e in s.entries)
            )
            entry = next(e for e in state.entries if e.dimension == "operating condition 0")
            assert turn.required_state_review_entry_handles == ()
            repair = turn.phase == SemanticPhase.SEMANTIC_REPAIR
            if repair:
                code = turn.repair_scope.issues[0].code
                assert "call_1:invalid_object_state_update[" in code
                assert "revision changes neither statement nor participants" in code
                guidance = _repair_diagnostic_guidance(code)
                assert "revision changes neither statement nor participants" in guidance
                assert "ABSTAIN terminates the whole proposal" in guidance
                if abort:
                    return SemanticTurnResponse(
                        calls=(AbstainCall(reason="No supported correction is available."),)
                    )
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=state.object_handle,
                        revise=(
                            StateEntryRevision(
                                entry=entry.entry,
                                support_mode=ObjectLocalStateRevisionSupportMode.EXTEND,
                                statement=(
                                    entry.statement + " Approval is now required."
                                    if repair
                                    else entry.statement
                                ),
                                basis_evidence_handles=changed.trigger.evidence_handles,
                            ),
                        ),
                        keep=tuple(
                            StateEntryKeep(entry=e.entry, reason="Other conditions unchanged.")
                            for e in state.entries
                            if voluntary_keep and e.entry != entry.entry
                        ),
                    ),
                )
            )

    if restart:
        with pytest.raises(Interrupted):
            loop(Model(interrupt=True)).run(request)
    model = Model()
    outcome = loop(model).run(request)
    assert not model.errors, model.errors
    assert outcome.disposition == (
        SemanticDisposition.ABSTAINED_NO_WRITE
        if abort
        else SemanticDisposition.COMPLETED_WITH_WRITES
    ), outcome
    assert outcome.semantic_repairs == 1
    if restart:
        assert model.requests[0].phase == SemanticPhase.SEMANTIC_REPAIR
    assert loop(ScriptedProvider(())).run(request).replayed
    current = store.load_version(tenant, viewer, owner.object_id, 1 if abort else 2)
    assert len(current.summary) > 8_000
    assert len(current.active_entries) == 6
    if abort:
        assert store.load_version(tenant, viewer, owner.object_id, 2) is None
    else:
        assert any(
            e.statement.endswith("Approval is now required.") for e in current.active_entries
        )


def test_validation_diagnostic_keeps_field_and_limit_without_dumping_rejected_input():
    with pytest.raises(ValidationError) as caught:
        StateEntryAdd.model_validate(
            {"dimension": "scope", "statement": "SECRET" * 400, "basis_evidence_handles": []}
        )
    code = _validation_error_code("invalid_object_state_update", caught.value)
    assert "statement:" not in code  # Statement length is intentionally unbounded.
    assert "basis_evidence_handles:" in code
    assert "SECRET" not in code and "https://" not in code
    assert "\n" not in code and ";" not in code
