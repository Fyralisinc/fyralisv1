"""Retired reviewer must not add a provider call; ordinary admission/replay still work."""

import pytest

from fyralis.foundation import FrozenClock, HandleKind, RunHandle, RunId
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    ObjectLocalStateRevisionSupportMode,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryKeep,
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


@pytest.mark.parametrize("invalid_first", [False, True])
def test_direct_admission_has_no_reviewer_and_replays(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    invalid_first,
):
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    project = register_object(object_registry, tenant, "Project A", "coherence-project")
    orbit = register_object(object_registry, tenant, "Orbit", "coherence-orbit")
    statement = "Project A uses Orbit's gateway independently of deployment dates."
    orbit_before = "Orbit deployment target is January 31."
    orbit_after = "Orbit deployment target is February 14."
    dimension = "gateway dependency"
    orbit_dimension = "deployment target"
    trigger = orbit_after

    def context(content, item, objects):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
            source="coherence",
            item=item,
            content=content,
        )
        bind_objects(object_registry, evidence, objects, viewer)
        return retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId("coherence-" + item),
                trigger_evidence_id=evidence.evidence_id,
            ),
        )

    initial = context(statement + " " + orbit_before, "initial", (project, orbit))
    handles = {o.canonical_name: o.handle for o in initial.resolved_objects}
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))

    def run_request(context):
        return SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=context.snapshot.scope_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
            config=SemanticExecutionConfig(
                prompt_version=STATE_ONLY_PROMPT_VERSION,
                protocol_version=STATE_ONLY_PROTOCOL_VERSION,
                max_search_rounds=0,
            ),
        )

    def loop(provider, run_journal=journal):
        return SemanticLoop(
            provider,
            retrieval,
            retrieval,
            TrustedAdmission(evidence_ledger, object_registry),
            memory_ledger,
            run_journal,
            object_state_store=store,
            evidence_hydrator=retrieval,
        )

    seed = SemanticTurnResponse(
        calls=tuple(
            UpdateObjectStateCall(
                object=handles[name],
                add=(
                    StateEntryAdd(
                        dimension=dimension if name == "Project A" else orbit_dimension,
                        statement=text,
                        basis_evidence_handles=initial.trigger.evidence_handles,
                    ),
                ),
            )
            for name, text in (
                ("Project A", statement),
                ("Orbit", orbit_before),
            )
        )
    )
    assert (
        loop(ScriptedProvider((seed,))).run(run_request(initial)).disposition
        == SemanticDisposition.COMPLETED_WITH_WRITES
    )
    changed = context(
        trigger,
        "reschedule",
        (orbit,),
    )
    request = run_request(changed)
    turns = []

    class Provider:
        def deliberate(self, turn):
            turns.append(turn)
            assert turn.coherence_review is None
            assert all(t.value != "review_state_coherence" for t in turn.allowed_tools)
            orbit_view = next(
                v
                for v in turn.object_local_states
                if v.object_handle
                == next(
                    o.handle for o in turn.context.resolved_objects if o.canonical_name == "Orbit"
                )
            )
            calls = [
                UpdateObjectStateCall(
                    object=orbit_view.object_handle,
                    revise=(
                        StateEntryRevision(
                            entry=orbit_view.entries[0].entry,
                            statement=orbit_after,
                            support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                            basis_evidence_handles=(
                                RunHandle(kind=HandleKind.EVIDENCE, token="invalid"),
                            )
                            if invalid_first and len(turns) == 1
                            else turn.context.trigger.evidence_handles,
                        ),
                    ),
                )
            ]
            if turn.repair_scope is None:
                calls.extend(
                    UpdateObjectStateCall(
                        object=v.object_handle,
                        keep=tuple(
                            StateEntryKeep(entry=e.entry, reason="Independent dependency remains.")
                            for e in v.entries
                        ),
                    )
                    for v in turn.object_local_states
                    if v.object_handle != orbit_view.object_handle
                )
            return SemanticTurnResponse(calls=tuple(calls))

    outcome = loop(Provider()).run(request)
    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert len(turns) == (2 if invalid_first else 1)
    assert store.load_version(tenant, viewer, orbit.object_id, 2) is not None
    assert store.load_version(tenant, viewer, project.object_id, 2) is None
    assert loop(ScriptedProvider(())).run(request).replayed
