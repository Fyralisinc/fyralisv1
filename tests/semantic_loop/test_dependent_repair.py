"""Accountable State repair: preservation, reconsideration, abort and journal reconstruction."""

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateRevisionSupportMode,
)
from fyralis.semantic_loop.runtime import (
    _pending_from_error,
    _recombine_repair,
    _repair_needed,
    _StructuralResponse,
)
from fyralis.semantic_loop.tools import (
    StateEntryEpistemicForm,
    StateEntryKeep,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.types import AbstainCall, SemanticToolName


def proposal():
    return UpdateObjectStateCall(
        object=RunHandle(kind=HandleKind.OBJECT, token="review"),
        revise=(
            StateEntryRevision(
                entry=ObjectLocalStateEntryHandle(token="due-date"),
                support_mode=ObjectLocalStateRevisionSupportMode.EXTEND,
                statement="Review is due two days before launch, now October 18.",
                basis_evidence_handles=(
                    RunHandle(kind=HandleKind.EVIDENCE, token="launch-change"),
                ),
            ),
        ),
    )


def pending():
    return _repair_needed(
        (
            UpdateObjectStateCall(
                object=RunHandle(kind=HandleKind.OBJECT, token="archive"),
                keep=(
                    StateEntryKeep(
                        entry=ObjectLocalStateEntryHandle(token="retention"),
                        reason="Independent retention period.",
                    ),
                ),
            ),
            proposal(),
        ),
        (2,),
        "call_2:object_state_epistemic_overclaim",
        (SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.ABSTAIN),
    ).pending


@pytest.mark.parametrize("restart", [False, True])
def test_repair_must_resolve_proposed_change_even_after_journal_reconstruction(restart):
    repair = pending()
    if restart:
        repair = _pending_from_error(
            repair.original_calls,
            repair.error_code,
            repair.scope.allowed_replacement_tools,
        )
    call = proposal()
    kept = call.model_copy(
        update={
            "revise": (),
            "keep": (
                StateEntryKeep(
                    entry=call.revise[0].entry,
                    reason="Old support still exists.",
                ),
            ),
        }
    )
    for dropped in [(), (kept,)]:
        with pytest.raises(_StructuralResponse, match="repair_state_change_unresolved"):
            _recombine_repair(repair, dropped)
    assessed = kept.model_copy(
        update={
            "keep": (
                kept.keep[0].model_copy(
                    update={
                        "reconsidered_evidence_handles": call.revise[0].basis_evidence_handles,
                        "reason": "The new announcement explicitly leaves this review date fixed.",
                    }
                ),
            )
        }
    )
    assert (
        _recombine_repair(
            repair, (assessed,), trigger_evidence_handles=call.revise[0].basis_evidence_handles
        )[-1]
        == assessed
    )
    assert _recombine_repair(repair, (call,))[-1] == call
    abort = AbstainCall(reason="Cannot yet resolve the dependency.")
    assert _recombine_repair(repair, (abort,)) == (abort,)


@pytest.mark.parametrize("restart", [False, True])
@pytest.mark.parametrize(
    "resolution", ["revise", "keep", "unassessed", "old_evidence", "unissued", "abort"]
)
def test_launch_only_change_resolves_dependency_or_aborts_atomically(
    connection_factory,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    resolution,
    restart,
):
    from fyralis.foundation import RunId
    from fyralis.providers import ScriptedProvider
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
    from fyralis.semantic_loop import (
        PostgresObjectLocalStateStore,
        PostgresRunJournal,
        SemanticDisposition,
        SemanticLoop,
        SemanticPhase,
        SemanticTurnResponse,
        StateEntryAdd,
        TrustedAdmission,
    )
    from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
    from tests.support.semantic_loop_runtime_repair_projection import _request
    from tests.support.semantic_loop_state_discovery import MeaningVectors

    viewer = principal(tenant)
    owners = [
        register_object(object_registry, tenant, name, name.lower())
        for name in ("Launch", "Review", "Archive")
    ]
    initial = commit_evidence(
        evidence_ledger,
        tenant,
        source="policy",
        item="initial",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        content="Launch is October 10. Review is two days before Launch, October 8. "
        "Archive retains audit records for seven years regardless of Launch.",
    )
    bind_objects(object_registry, initial, tuple(owners), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    embeddings = MeaningVectors()
    store = PostgresObjectLocalStateStore(connection_factory, embedding_transport=embeddings)
    journal = PostgresRunJournal(connection_factory)

    def context(evidence, key):
        return retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(key),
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
            evidence_hydrator=retrieval,
        )

    start = context(initial, "dependency-initial")
    handles = {o.canonical_name: o.handle for o in start.resolved_objects}
    statements = {
        "Launch": "Launch is October 10.",
        "Review": "Review is two days before Launch, October 8.",
        "Archive": "Archive retains audit records for seven years regardless of Launch.",
    }
    formed = loop(
        ScriptedProvider(
            (
                SemanticTurnResponse(
                    calls=tuple(
                        UpdateObjectStateCall(
                            object=handles[name],
                            add=(
                                StateEntryAdd(
                                    dimension="schedule" if name != "Archive" else "retention",
                                    statement=text,
                                    basis_evidence_handles=start.trigger.evidence_handles,
                                ),
                            ),
                        )
                        for name, text in statements.items()
                    )
                ),
            )
        )
    ).run(_request(tenant, viewer, start))
    assert formed.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, formed
    change = commit_evidence(
        evidence_ledger,
        tenant,
        source="chat",
        item="launch-delay",
        attributes=(("native_signal_type", "team_chat.events_api.message.event.text"),),
        content="Launch is now October 20."
        + (
            " The Review date is explicitly fixed at October 8 despite the Launch delay."
            if resolution == "keep"
            else ""
        ),
    )
    bind_objects(object_registry, change, (owners[0],), viewer)
    changed = context(change, "dependency-change")

    class Interrupted(RuntimeError):
        pass

    class Model:
        def __init__(self, interrupt=False):
            self.requests = []
            self.interrupt = interrupt

        def preflight(self, request):
            if self.interrupt and request.phase == SemanticPhase.SEMANTIC_REPAIR:
                raise Interrupted("Stop after the rejected proposal is journaled.")

        def deliberate(self, request):
            self.requests.append(request)
            states = {
                e.statement.split()[0]: (s, e)
                for s in request.object_local_states
                for e in s.entries
            }
            if request.phase == SemanticPhase.SEMANTIC_REPAIR:
                assert "object_state_epistemic_overclaim" in request.repair_scope.issues[0].code
                assert len(request.repair_scope.frozen_siblings) == 2
                if resolution == "abort":
                    return SemanticTurnResponse(
                        calls=(AbstainCall(reason="Dependency unresolved."),)
                    )
                state, entry = states["Review"]
                if resolution != "revise":
                    evidence = request.context.trigger.evidence_handles
                    if resolution == "unassessed":
                        evidence = ()
                    if resolution == "old_evidence":
                        evidence = entry.supporting_evidence_handles
                    if resolution == "unissued":
                        evidence = (RunHandle(kind=HandleKind.EVIDENCE, token="not-issued"),)
                    return SemanticTurnResponse(
                        calls=(
                            UpdateObjectStateCall(
                                object=state.object_handle,
                                keep=(
                                    StateEntryKeep(
                                        entry=entry.entry,
                                        reason="The new announcement explicitly fixes Review.",
                                        reconsidered_evidence_handles=evidence,
                                    ),
                                ),
                            ),
                        )
                    )
                call = request.repair_scope.invalid_calls[0]
                return SemanticTurnResponse(
                    calls=(
                        call.model_copy(
                            update={
                                "revise": (
                                    call.revise[0].model_copy(
                                        update={
                                            "epistemic_form": (
                                                StateEntryEpistemicForm.ATTRIBUTED_REPORT
                                            )
                                        }
                                    ),
                                )
                            }
                        ),
                    )
                )
            assert set(states) == {"Launch", "Review", "Archive"}
            calls = []
            for name in ("Launch", "Review", "Archive"):
                state, entry = states[name]
                if name == "Archive":
                    calls.append(
                        UpdateObjectStateCall(
                            object=state.object_handle,
                            keep=(
                                StateEntryKeep(
                                    entry=entry.entry,
                                    reason="Retention is independent of Launch.",
                                    reconsidered_evidence_handles=entry.supporting_evidence_handles,
                                ),
                            ),
                        )
                    )
                else:
                    calls.append(
                        UpdateObjectStateCall(
                            object=state.object_handle,
                            revise=(
                                StateEntryRevision(
                                    entry=entry.entry,
                                    support_mode=ObjectLocalStateRevisionSupportMode.EXTEND,
                                    epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT
                                    if name == "Launch"
                                    else StateEntryEpistemicForm.GOVERNING_FACT,
                                    statement="Launch is October 20."
                                    if name == "Launch"
                                    else "Review is two days before Launch, now October 18.",
                                    basis_evidence_handles=request.context.trigger.evidence_handles,
                                ),
                            ),
                        )
                    )
            return SemanticTurnResponse(calls=tuple(calls))

    model = Model(interrupt=restart)
    run = _request(tenant, viewer, changed)
    earlier_requests = 0
    if restart:
        with pytest.raises(Interrupted):
            loop(model).run(run)
        frozen = journal.begin_or_load(run)
        assert frozen.terminal_outcome is None
        assert frozen.semantic_calls == 1
        assert frozen.object_state_context is not None
        earlier_requests = len(model.requests)
        before_restart = len(embeddings.calls)
        model = Model()
    outcome = loop(model).run(run)
    if restart:
        assert len(embeddings.calls) == before_restart
    assert earlier_requests + len(model.requests) == 2, outcome
    assert (change.candidate.content,) in embeddings.calls
    latest = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("inspect-final"),
            question="Launch",
        ),
    )
    current = store.load(tenant, viewer, latest.snapshot, tuple(o.object_id for o in owners))
    final = {t.canonical_name: t.current for t in current.targets}
    if resolution in {"revise", "keep"}:
        assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, outcome
        assert "October 20" in final["Launch"].active_entries[0].statement
        assert ("October 18" in final["Review"].active_entries[0].statement) == (
            resolution == "revise"
        )
    else:
        assert outcome.disposition != SemanticDisposition.COMPLETED_WITH_WRITES, outcome
        assert final["Launch"].state_version == final["Review"].state_version == 1
    if resolution == "abort":
        assert outcome.disposition == SemanticDisposition.ABSTAINED_NO_WRITE, outcome
    if resolution in {"unassessed", "old_evidence", "unissued"}:
        assert outcome.error_code != "provider_call_failed", outcome
    assert final["Archive"].state_version == 1
    assert final["Archive"].active_entries[0].statement == statements["Archive"]
    before = len(embeddings.calls)
    replay = loop(ScriptedProvider(())).run(run)
    assert replay.replayed
    assert replay.disposition == outcome.disposition
    assert len(embeddings.calls) == before
