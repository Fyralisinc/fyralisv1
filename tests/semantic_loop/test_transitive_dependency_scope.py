"""Grounded multi-hop reconsideration must reach cycles without following shared sources alone."""

import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    SemanticLoop,
    SemanticTurnResponse,
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.investigations import InvestigationActivation
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    ObjectLocalStateRevisionSupportMode,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.state_discovery import _operation
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_object_states import _start_run
from tests.support.semantic_loop_runtime_loop import _run_request


@pytest.mark.parametrize("contextual_links", [False, True], ids=["grounded", "contextual"])
@pytest.mark.parametrize("cycle,missing_bridge", [(False, False), (True, False), (False, True)])
def test_runtime_reaches_three_hops_but_not_unrelated_shared_evidence(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    cycle,
    missing_bridge,
    contextual_links,
    record_property,
):
    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
    viewer = principal(tenant)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    objects = tuple(
        register_object(object_registry, tenant, name, "transitive-" + name)
        for name in ("Root", "First", "Second", "Third", "Unrelated")
    )
    policy = commit_evidence(
        evidence_ledger,
        tenant,
        source="policy",
        item="relations",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        content="First depends on Root; Second depends on First; Third depends on Second. "
        + ("First also depends on Third. " if cycle else "")
        + "Unrelated has an independent fixed commitment.",
    )
    bind_objects(object_registry, policy, objects, viewer)
    context = _start_run(retrieval, journal, tenant, viewer, policy, "transitive-seed")
    effects = []
    for i in range(1, 5):
        owner = objects[i]
        ids = (owner.object_id,) if i == 4 else (owner.object_id, objects[i - 1].object_id)
        target = store.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            dimension="Current dependency",
            entry_id=f"transitive-{i}",
            entry_version=1,
            entry_version_id=f"transitive-{i}-v1",
            statement=f"{owner.canonical_name} retains its approved condition.",
            basis_evidence_ids=(policy.evidence_id,),
            grounded_object_ids=(owner.object_id,) if contextual_links else ids,
            contextual_object_ids=ids[1:] if contextual_links else (),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        mutations = (mutation,)
        if i == 1 and cycle:
            late = make_object_local_state_entry_mutation(
                operation_ordinal=2,
                operation="add",
                dimension="Third dependency",
                entry_id="transitive-late",
                entry_version=1,
                entry_version_id="transitive-late-v1",
                statement="First also depends on Third.",
                basis_evidence_ids=(policy.evidence_id,),
                grounded_object_ids=(
                    (owner.object_id,)
                    if contextual_links
                    else (owner.object_id, objects[3].object_id)
                ),
                contextual_object_ids=(objects[3].object_id,) if contextual_links else (),
                predecessor_version_id=None,
                close_disposition=None,
                close_reason=None,
            )
            mutations = (*mutations, late)
            ids = (*ids, objects[3].object_id)
        effects.append(
            make_object_local_state_entry_effect(
                effect_ordinal=i,
                object_id=owner.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(policy.evidence_id,),
                grounded_object_ids=(owner.object_id,) if contextual_links else ids,
                entry_mutations=mutations,
                active_entry_version_ids=tuple(m.entry_version_id for m in mutations),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="9" * 64,
                    model_evidence_ids=(policy.evidence_id,),
                    trigger_evidence_ids=(policy.evidence_id,),
                ),
            )
        )
    store.apply_effects(tenant, RunId("transitive-seed"), viewer, tuple(effects))
    change = commit_evidence(
        evidence_ledger,
        tenant,
        source="change",
        item="root",
        content="Root changed now.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(object_registry, change, (objects[0],), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("transitive-change"),
            trigger_evidence_id=change.evidence_id,
        ),
    )

    class Capture:
        request = None
        first_request = None
        first_loads = None

        def deliberate(self, request):
            if self.first_request is None:
                self.first_request = request
                self.first_loads = tuple(full_loads)
            self.request = request
            names = {f"transitive-{i}-v1": objects[i].canonical_name for i in range(1, 5)}
            names["transitive-late-v1"] = "First"
            return SemanticTurnResponse(
                calls=tuple(
                    UpdateObjectStateCall(
                        object=state.object_handle,
                        revise=tuple(
                            StateEntryRevision(
                                entry=entry.entry,
                                support_mode=ObjectLocalStateRevisionSupportMode.EXTEND,
                                statement=(
                                    f"{names[entry.entry_version_id]} updated {entry.dimension} "
                                    "following Root's change."
                                ),
                                basis_evidence_handles=tuple(
                                    dict.fromkeys(
                                        (
                                            *request.context.trigger.evidence_handles,
                                            *entry.supporting_evidence_handles,
                                        )
                                    )
                                ),
                            )
                            for entry in state.entries
                        ),
                    )
                    for state in request.object_local_states
                    if state.write_scope == "affected_existing" and state.entries
                )
            )

    model = Capture()
    errors = []
    deliberate = model.deliberate

    def record_model(request):
        try:
            return deliberate(request)
        except Exception as error:
            errors.append(repr(error))
            raise

    model.deliberate = record_model
    loads = []
    operations = []
    full_loads = []
    discover_referenced = store.discover_referenced_active
    load_states = store.load

    def record_full_load(*args, **kwargs):
        full_loads.append(args[-1])
        return load_states(*args, **kwargs)

    def forbid_partial_load(*args, **kwargs):
        pytest.fail("Traversal must not hydrate partial matching-entry State at each hop")

    def record_load(*args, **kwargs):
        assert _operation.get() is not None
        operations.append(_operation.get())
        result = discover_referenced(*args, **kwargs)
        if missing_bridge:
            if not loads:
                extra = discover_referenced(
                    tenant,
                    viewer,
                    context.snapshot,
                    (objects[2].object_id,),
                    exclude_object_ids=(objects[0].object_id,),
                )
                result = tuple(sorted(set((*result, *extra)), key=str))
            result = tuple(item for item in result if item != objects[2].object_id)
        loads.append((args[-1], result))
        return result

    store.discover_referenced_active = record_load
    store.load_referenced_active = forbid_partial_load
    store.load = record_full_load
    loop = SemanticLoop(
        model,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        object_state_store=store,
    )
    outcome = loop.run(_run_request(tenant, viewer, context))
    assert _operation.get() is None
    assert operations and all(operation is operations[0] for operation in operations)
    assert str(outcome.disposition) == "completed_with_writes", (
        errors,
        [i.code for i in model.request.repair_scope.issues]
        if model.request.repair_scope
        else outcome.error_code,
    )
    request = model.first_request
    assert model.first_loads == (
        (objects[0].object_id,),
        tuple(
            sorted(
                (objects[i].object_id for i in (1, 2, 3) if not missing_bridge or i != 2),
                key=str,
            )
        ),
    )  # All reached owners hydrate together once, after the owner-only fixed point.
    affected = {
        entry.entry_version_id
        for state in request.object_local_states
        if state.write_scope == "affected_existing"
        for entry in state.entries
    }
    expected = {f"transitive-{i}-v1" for i in (1, 2, 3)}
    if cycle:
        expected.add("transitive-late-v1")
    if missing_bridge:
        expected.remove("transitive-2-v1")
    saved = journal.begin_or_load(_run_request(tenant, viewer, context)).object_state_context
    assert saved is not None
    discovered = {
        e.entry_version_id
        for t in saved.targets
        if t.write_scope == "affected_existing" and t.current is not None
        for e in t.current.active_entries
    }
    assert discovered == expected, loads
    assert affected <= expected and "transitive-1-v1" in affected
    assert not request.required_state_review_entry_handles
    assert all(
        entry.entry_version_id != "transitive-4-v1"
        for state in request.object_local_states
        for entry in state.entries
    )
    assert len(loads) == (
        2 if missing_bridge else 4
    )  # Root and each reached owner are expanded once, including the cycle.
    for obj in objects[1:4]:
        if missing_bridge and obj == objects[2]:
            continue
        updated = store.load_version(tenant, viewer, obj.object_id, 2)
        if f"transitive-{objects.index(obj)}-v1" in affected:
            assert updated is not None
            assert any(e.entry_version == 2 for e in updated.active_entries)
            assert all(
                e.entry_version == (2 if e.predecessor_version_id in affected else 1)
                for e in updated.active_entries
            )
        else:
            assert updated is None
    assert store.load_version(tenant, viewer, objects[4].object_id, 2) is None


def test_large_initial_graph_bounds_hydration_but_keeps_direct_retained_and_correction_roots(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    instant,
    monkeypatch,
    record_property,
):
    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
    from fyralis.app import compose_runtime
    from fyralis.providers import ScriptedProvider
    from fyralis.semantic_loop.object_states import ObjectLocalStateSnapshot
    from tests.support.semantic_loop_runtime_state_entry_routing import _target

    app = compose_runtime(connection_factory, ScriptedProvider(()))
    viewer = principal(tenant)
    owners = tuple(
        register_object(object_registry, tenant, f"Owner {i}", f"bounded-graph-{i}")
        for i in range(28)
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="graph-update",
        item="new",
        content="Owner 0 and Owner 1 delivery changed.",
    )
    bind_objects(object_registry, trigger, owners[:2], viewer)
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("bounded-graph"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )
    context = context.model_copy(
        update={
            "trigger": context.trigger.model_copy(
                update={"previous_evidence_handle": context.trigger.evidence_handles[0]}
            )
        }
    )
    targets = tuple(
        _target(
            object_id=owner.object_id,
            canonical_name=owner.canonical_name,
            evidence_id=trigger.evidence_id,
            ordinal=i,
            instant=instant,
            write_scope="direct",
            synthesized=i == 24,
        )
        for i, owner in enumerate(owners)
    )
    by_id = {target.object_id: target for target in targets}
    # A related owner's second entry must arrive in the single final full-State read.
    first = targets[3]
    extra = (
        targets[27]
        .current.active_entries[0]
        .model_copy(update={"grounded_object_ids": (first.object_id,)})
    )
    by_id[first.object_id] = first.model_copy(
        update={
            "current": first.current.model_copy(
                update={"active_entries": (*first.current.active_entries, extra)}
            )
        }
    )
    roots = {owner.object_id for owner in owners[:3]}
    related = {owner.object_id for i, owner in enumerate(owners) if i >= 3 and i != 26}
    loads = []
    visited_exclusions = []

    def load(*args):
        ids = args[-1]
        loads.append(ids)
        return ObjectLocalStateSnapshot(
            access_scope_digest=context.snapshot.access_scope_digest,
            targets=tuple(by_id[key] for key in ids),
        )

    def referenced(*args, exclude_object_ids):
        visited_exclusions.append(set(exclude_object_ids))
        return tuple(sorted(related - set(exclude_object_ids)))

    def retained_owners(*args, governing_object_ids, corrected_evidence_ids):
        assert set(governing_object_ids) == related
        assert corrected_evidence_ids == (trigger.evidence_id,)
        assert set(args[-1]) == {
            targets[23].current.active_entries[0].handle,
            targets[26].current.active_entries[0].handle,
        }
        return tuple(owners[i].object_id for i in (23, 24, 25, 26))

    monkeypatch.setattr(app.object_states, "load", load)
    monkeypatch.setattr(app.object_states, "discover_referenced_active", referenced)
    monkeypatch.setattr(app.object_states, "owners_for_entries", retained_owners)
    monkeypatch.setattr(app.object_states, "load_history", lambda *args: ())
    searches = []

    def search_many(*args, **kwargs):
        searches.append(args[3])
        assert set(kwargs["seed_object_ids"]) == roots
        return tuple(
            ObjectLocalStateSnapshot(
                access_scope_digest=context.snapshot.access_scope_digest,
                targets=tuple(
                    target.model_copy(update={"write_scope": "visible_support_only"})
                    for target in targets[3:23]
                ),
            )
            for _ in args[3]
        )

    monkeypatch.setattr(app.object_states, "search_many", search_many)
    request = _run_request(tenant, viewer, context).model_copy(
        update={
            "direct_state_object_ids": (owners[2].object_id,),
            "retained_state_entry_handles": tuple(
                targets[i].current.active_entries[0].handle for i in (23, 26)
            ),
        }
    )
    snapshot = app.semantic_loop._read_initial_object_state(
        request, app.retrieval.expose(tenant, viewer, context), InvestigationActivation()
    )
    selected = {target.object_id: target for target in snapshot.targets}
    assert len(searches) == 1 and searches[0] == (trigger.candidate.content,)
    assert set(loads[0]) == roots
    assert set(loads[1]) == {owners[i].object_id for i in range(3, 27)}
    assert visited_exclusions == [roots, roots | related]
    assert snapshot.selection_truncated
    assert owners[27].object_id not in selected
    assert all(selected[key].write_scope == "direct" for key in roots)
    assert all(
        selected[owners[i].object_id].write_scope == "affected_existing" for i in range(3, 26)
    )
    assert selected[owners[26].object_id].write_scope == "visible_support_only"
    assert len(selected[owners[3].object_id].current.active_entries) == 2
