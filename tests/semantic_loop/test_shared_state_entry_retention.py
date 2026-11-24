"""Previously delivered State stays addressable while new State is routed."""

import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    PostgresRetrieval,
    RetrievalBudget,
    SearchRequest,
    anchors_from_contexts,
)
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    PriorSearch,
    RunCapability,
    SemanticDisposition,
    SemanticLoop,
    SemanticTurnResponse,
    StateEntryAdd,
    TrustedAdmission,
    UpdateObjectStateCall,
    runtime,
)
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from fyralis.semantic_loop.tools import StateEntryKeep
from fyralis.semantic_loop.types import NoChangeCall
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.observed_states import _seed_connected_observed_states
from tests.support.semantic_loop_runtime_repair_projection import _request


def test_refresh_keeps_delivered_entry_and_new_selection(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    monkeypatch,
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Atlas", "sticky-state-owner")
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))

    def context(item, content):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source="policy",
            item=item,
            content=content,
            attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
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
            PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
            object_state_store=store,
        )

    initial = context("sticky-initial", "Atlas approval is pending. Atlas launch is scheduled.")
    handle = next(o.handle for o in initial.resolved_objects if o.canonical_name == "Atlas")
    formed = loop(
        ScriptedProvider(
            (
                SemanticTurnResponse(
                    calls=(
                        UpdateObjectStateCall(
                            object=handle,
                            add=(
                                StateEntryAdd(
                                    dimension="What is Atlas approval status?",
                                    statement="Atlas approval is pending.",
                                    basis_evidence_handles=initial.trigger.evidence_handles,
                                ),
                                StateEntryAdd(
                                    dimension="What is Atlas launch status?",
                                    statement="Atlas launch is scheduled.",
                                    basis_evidence_handles=initial.trigger.evidence_handles,
                                ),
                            ),
                        ),
                    )
                ),
            )
        )
    ).run(_request(tenant, viewer, initial))
    assert formed.disposition == SemanticDisposition.COMPLETED_WITH_WRITES

    monkeypatch.setattr(runtime, "_OBJECT_STATE_DETAILED_ENTRY_BUDGET", 1)
    first = context("sticky-approval", "Atlas approval remains pending.")
    second = context("sticky-launch", "Atlas launch remains scheduled.")
    reader = loop(ScriptedProvider(()))
    before = reader.preview_identity_turn(_request(tenant, viewer, first))
    after_request = _request(tenant, viewer, second)
    after = reader.preview_identity_turn(after_request)
    before_entries = tuple(e for o in before.object_local_states for e in o.entries)
    after_entries = tuple(e for o in after.object_local_states for e in o.entries)
    assert len(before_entries) == len(after_entries) == 1
    assert before_entries[0].entry != after_entries[0].entry

    # A preview of the same context must not treat its own selected entry as
    # extra capacity and expose another entry before the model sees a prompt.
    same_context = after_request.model_copy(
        update={"retained_state_entry_handles": (after_entries[0].entry,)}
    )
    repeated = reader.preview_identity_turn(same_context)
    assert {e.entry for o in repeated.object_local_states for e in o.entries} == {
        after_entries[0].entry
    }

    retained = after_request.model_copy(
        update={"retained_state_entry_handles": (before_entries[0].entry,)}
    )
    refreshed = reader.preview_identity_turn(retained)
    assert {e.entry for o in refreshed.object_local_states for e in o.entries} == {
        before_entries[0].entry,
        after_entries[0].entry,
    }
    stable = reader.preview_identity_turn(
        after_request.model_copy(
            update={
                "retained_state_entry_handles": (
                    before_entries[0].entry,
                    after_entries[0].entry,
                )
            }
        )
    )
    assert {e.entry for o in stable.object_local_states for e in o.entries} == {
        before_entries[0].entry,
        after_entries[0].entry,
    }

    loads = 0
    original_preview = reader._preview_identity_state

    def load_once(request):
        nonlocal loads
        loads += 1
        return original_preview(request)

    monkeypatch.setattr(reader, "_preview_identity_state", load_once)
    optimized = reader.preview_identity_turn(retained, retain_issued_state_entries=True)
    assert optimized == stable
    assert loads == 1
    # A subsequent callback obtains fresh authorized State, without minting capacity.
    assert reader.preview_identity_turn(retained, retain_issued_state_entries=True) == stable
    assert loads == 2


@pytest.mark.parametrize(
    "refresh", ["different_owner", "private_basis", "unknown_handle", "prior_search"]
)
def test_absent_retained_entries_do_not_abort_authorized_refresh(
    connection_factory, instant, evidence_ledger, object_registry, memory_ledger, tenant, refresh
):
    viewer, _, owners, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        connected=False,
        paired=False,
        owner_count=2,
        compartments=("audit",) if refresh == "private_basis" else (),
    )
    retrieval = PostgresRetrieval(connection_factory)

    def request(name, reader, owner):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source="retention-refresh",
            item=name,
            content=f"{owner.canonical_name} readiness remains under review.",
        )
        bind_objects(object_registry, evidence, (owner,), viewer)
        context = retrieval.bootstrap(
            tenant,
            reader,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(name),
                trigger_evidence_id=evidence.evidence_id,
                budget=RetrievalBudget(max_results=1, max_characters=1_000),
            ),
        )
        return _request(tenant, reader, context)

    reader = SemanticLoop(
        ScriptedProvider((SemanticTurnResponse(calls=(NoChangeCall(reason="No new fact."),)),)),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=store,
        search_replay_resolver=retrieval,
    )
    initial = reader.preview_identity_turn(request("retention-before", viewer, owners[0]))
    retained = tuple(
        entry.entry for owner in initial.object_local_states for entry in owner.entries
    )
    assert retained
    next_viewer = principal(tenant) if refresh == "private_basis" else viewer
    next_owner = owners[0] if refresh == "private_basis" else owners[1]
    refreshed_request = request("retention-after", next_viewer, next_owner)
    baseline = reader.preview_identity_turn(refreshed_request)
    if refresh == "prior_search":
        assert all(o.canonical_name != "Atlas" for o in refreshed_request.context.resolved_objects)
        search_request = SearchRequest(
            questions=("Atlas reviewed through Independent Workflow 1",),
            snapshot=refreshed_request.context.snapshot,
            anchors=anchors_from_contexts(refreshed_request.context),
        )
        found = retrieval.search(tenant, viewer, search_request)
        replay = retrieval.make_search_replay_payload(tenant, viewer, found)
        assert owners[0].object_id in replay.object_ids
        refreshed_request = refreshed_request.model_copy(
            update={
                "capabilities": frozenset({RunCapability.OBJECT_STATE, RunCapability.SEARCH}),
                "prior_searches": (PriorSearch(request=search_request, replay=replay),),
            }
        )
    if refresh == "unknown_handle":
        retained = (ObjectLocalStateEntryHandle(token="olste_never_issued"),)
    refreshed_request = refreshed_request.model_copy(
        update={"retained_state_entry_handles": retained}
    )
    refreshed = reader.preview_identity_turn(refreshed_request)
    assert reader.preview_identity_turn(
        refreshed_request, retain_issued_state_entries=True
    ) == reader.preview_identity_turn(refreshed_request)
    visible = {entry.entry for owner in refreshed.object_local_states for entry in owner.entries}
    if refresh in {"different_owner", "prior_search"}:
        assert set(retained) <= visible
        assert visible > {entry.entry for o in baseline.object_local_states for entry in o.entries}
        assert reader.preview_identity_turn(refreshed_request).object_local_states == (
            refreshed.object_local_states
        )
        if refresh == "different_owner":
            # A previously issued, still authorized entry remains readable, but its
            # owner must not become writable merely because the handle was retained.
            retained_owner = next(
                owner
                for owner in refreshed.object_local_states
                if any(entry.entry in retained for entry in owner.entries)
            )
            assert retained_owner.write_scope == "visible_support_only"
            assert (
                tuple(owner for owner in refreshed.object_local_states if owner != retained_owner)
                == baseline.object_local_states
            )
            support_only_write = SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=retained_owner.object_handle,
                        add=(
                            StateEntryAdd(
                                dimension="Unauthorized addition",
                                statement="A retained read must not grant write authority.",
                                basis_evidence_handles=(
                                    refreshed_request.context.trigger.evidence_handles
                                ),
                            ),
                        ),
                    ),
                )
            )
            support_only_issues = reader.validate_identity_proposal(
                refreshed_request, support_only_write
            )
            assert any(
                "object_state_visible_target_support_only" in issue for issue in support_only_issues
            ), support_only_issues
            wrong_owner = SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=baseline.object_state_target_handles[0],
                        keep=(StateEntryKeep(entry=retained[0], reason="Wrong owner."),),
                    ),
                )
            )
            assert any(
                "object_state_entry_not_issued" in issue
                for issue in reader.validate_identity_proposal(refreshed_request, wrong_owner)
            )
    else:
        assert refreshed.object_local_states == baseline.object_local_states
        assert not set(retained) & visible
        if refresh == "private_basis":
            assert not refreshed.object_local_states
        else:
            assert visible  # Deliver the new authorized owner, rather than an empty fallback.
        invalid = SemanticTurnResponse(
            calls=(
                UpdateObjectStateCall(
                    object=refreshed.object_state_target_handles[0],
                    keep=(StateEntryKeep(entry=retained[0], reason="Previously delivered."),),
                ),
            )
        )
        assert any(
            "object_state_entry_not_issued" in issue
            for issue in reader.validate_identity_proposal(refreshed_request, invalid)
        )
    outcome = reader.run(refreshed_request)
    assert outcome.disposition == SemanticDisposition.COMPLETED_NO_CHANGE
    assert outcome.searches == (1 if refresh == "prior_search" else 0)
    assert reader.run(refreshed_request).replayed
