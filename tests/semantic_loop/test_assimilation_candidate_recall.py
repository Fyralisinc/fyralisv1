"""One exact assimilation recall union precedes the sole per-source final selector."""

import fyralis.semantic_loop.object_states as states
from fyralis.semantic_loop.state_entry_routing import (
    AuthorizedStateEntryCandidate,
    StateEntryRoutingSignal,
    route_active_state_entries,
)
from tests.app.test_catalog_state_lookup_flow import _seed_state
from tests.retrieval.conftest import commit_evidence, register_object
from tests.support.app_shared_identity_batch import staged
from tests.support.semantic_loop_state_discovery import answer_snapshot, seed


def test_recall_retains_final_winner_without_seed_or_question_prefix_caps(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, _, viewer = staged(connection_factory, tenant, ())
    root = register_object(app.objects, tenant, "Office Unit", "recall-root")
    needed = register_object(app.objects, tenant, "Orion Service", "recall-needed")
    source = commit_evidence(
        app.evidence,
        tenant,
        source="office",
        item="baseline",
        content="Office baseline controls remain recorded.",
    )
    _, mutations = _seed_state(app, tenant, viewer, root, source, 40)
    seed(
        connection_factory,
        app.evidence,
        app.objects,
        tenant,
        needed,
        "Capacity requires pressure calibration.",
    )
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    store = app.object_states
    loaded, label_reads = [], []
    original = states._active_entry_rows
    original_labels = states.visible_identity_rows

    def labels(cursor, rows, *args, **kwargs):
        label_reads.append(tuple(sorted({row["object_id"] for row in rows})))
        return original_labels(cursor, rows, *args, **kwargs)

    monkeypatch.setattr(states, "visible_identity_rows", labels)

    def rows(*args, **kwargs):
        loaded.append((args[-1], kwargs.get("include_content", True)))
        return original(*args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError("assimilation must not use per-question SQL or packing")

    monkeypatch.setattr(states, "_active_entry_rows", rows)
    monkeypatch.setattr(states, "_lexical_candidate_rows", forbidden)
    monkeypatch.setattr(states.PostgresObjectLocalStateStore, "_pack_lexical_rows", forbidden)
    signals = (StateEntryRoutingSignal(signal_id="first", text="pressure calibration capacity"),)
    result, prepared = store.prepare_assimilation_state(
        tenant,
        viewer,
        snapshot,
        signals,
        direct_object_ids=(root.object_id,),
    )
    target = next(t for t in result.targets if t.object_id == root.object_id)
    assert not target.state_complete and target.current is not None
    assert len(target.current.active_entry_version_ids) == 40
    assert len(target.current.active_entry_conflicts) == 40
    assert not target.current.active_entries
    assert [target.object_id for target in result.targets] == [root.object_id]
    assert label_reads == [(root.object_id,)]
    assert len([versions for versions, content in loaded if not content]) == 1
    body_reads = [versions for versions, content in loaded if content]
    assert body_reads == []  # Nomination carries authorized routing inputs only.
    decision = route_active_state_entries(
        tuple(
            AuthorizedStateEntryCandidate(object_id=e.object_id, entry=e.entry)
            for e in result.discovered_entries
        ),
        signals=signals,
        max_entries=1,
        max_characters=8000,
    )
    assert decision.detailed_entry_version_ids == (f"{needed.object_id}-role-v1",)
    assert not set(m.entry_version_id for m in mutations) & set(decision.detailed_entry_version_ids)
    full, prepared = store.hydrate_assimilation_state(
        tenant,
        viewer,
        snapshot,
        decision.detailed_entry_version_ids,
        previous=prepared,
    )
    assert [versions for versions, content in loaded if content] == [
        (f"{needed.object_id}-role-v1",),
    ]
    selected, prepared = store.materialize_assimilation_state(
        tenant,
        viewer,
        snapshot,
        (needed.object_id,),
        entry_version_ids=decision.detailed_entry_version_ids,
        direct_object_ids=(root.object_id,),
        previous=prepared,
    )
    assert label_reads == [(root.object_id,), (needed.object_id,)]
    assert selected.targets[0].current.active_entries == full
    again_selected, prepared = store.materialize_assimilation_state(
        tenant,
        viewer,
        snapshot,
        (needed.object_id,),
        entry_version_ids=decision.detailed_entry_version_ids,
        direct_object_ids=(root.object_id,),
        previous=prepared,
    )
    assert again_selected == selected
    assert label_reads == [(root.object_id,), (needed.object_id,)]
    assert (
        full
        == store.load(
            tenant,
            viewer,
            snapshot,
            (needed.object_id,),
        )
        .targets[0]
        .current.active_entries
    )
    loaded.clear()
    reused, _ = store.hydrate_assimilation_state(
        tenant,
        viewer,
        snapshot,
        decision.detailed_entry_version_ids,
        previous=prepared,
    )
    assert reused == full and not loaded
    again, _ = store.prepare_assimilation_state(
        tenant,
        viewer,
        snapshot,
        signals,
        direct_object_ids=(root.object_id,),
        previous=prepared,
    )
    assert again == result
    assert again.discovered_entries[0] is result.discovered_entries[0]
    assert not loaded  # Reuse only inside the caller's canonically checked workspace.


def test_selected_load_retains_exact_conflicts_without_untouched_record_hydration(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, _, viewer = staged(connection_factory, tenant, ())
    owner = register_object(app.objects, tenant, "Catalog", "selective-conflicts")
    source = commit_evidence(
        app.evidence,
        tenant,
        source="catalog",
        item="baseline",
        content="Catalog baseline controls remain recorded.",
    )
    _, mutations = _seed_state(app, tenant, viewer, owner, source, 3)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    full = app.object_states.load(tenant, viewer, snapshot, (owner.object_id,)).targets[0]
    record_reads = []
    original = states._entry_record

    def record(row):
        record_reads.append(row["entry_version_id"])
        return original(row)

    monkeypatch.setattr(states, "_entry_record", record)
    partial = app.object_states.load_selected(
        tenant,
        viewer,
        snapshot,
        (owner.object_id,),
        entry_version_ids=(mutations[1].entry_version_id,),
    ).targets[0]
    assert full.state_complete and not partial.state_complete
    assert partial.current.active_entry_version_ids == full.current.active_entry_version_ids
    assert partial.current.active_entry_set_digest == full.current.active_entry_set_digest
    assert partial.current.active_entry_conflicts == full.current.active_entry_conflicts
    assert record_reads == [mutations[1].entry_version_id]
    assert partial.current.active_entries == (full.current.active_entries[1],)
    assert states.object_local_state_statement_digest("  Straße\nACCEPTED ") == (
        states.object_local_state_statement_digest("strasse accepted")
    )


def test_recall_authorizes_before_any_cap_and_preserves_fresh_reused_signal_results(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    from tests.retrieval.conftest import principal

    owners = tuple(
        register_object(object_registry, tenant, name, f"authority-recall-{n}")
        for n, name in enumerate(("Orion", "Vega", "Hidden"))
    )
    evidence = tuple(
        seed(connection_factory, evidence_ledger, object_registry, tenant, owner, text)
        for owner, text in zip(
            owners,
            (
                "Pressure calibration remains required.",
                "Very exact Unicode Straße wording remains supported.",
                "Pressure calibration secret remains unconfirmed.",
            ),
            strict=True,
        )
    )
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    store = states.PostgresObjectLocalStateStore(connection_factory)
    first = (StateEntryRoutingSignal(signal_id="pressure", text="pressure calibration"),)
    before, _ = store.prepare_assimilation_state(
        tenant,
        viewer,
        snapshot,
        first,
        direct_object_ids=(),
    )
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['restricted'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), evidence[2].evidence_id),
        )
    # A changed canonical authority dependency starts fresh. Old entries grant no rights.
    hidden, prepared = store.prepare_assimilation_state(
        tenant,
        viewer,
        snapshot,
        first,
        direct_object_ids=(),
    )
    assert {e.object_id for e in before.discovered_entries} == {
        owners[0].object_id,
        owners[2].object_id,
    }
    assert {e.object_id for e in hidden.discovered_entries} == {owners[0].object_id}
    assert "Hidden" not in hidden.model_dump_json()
    extra = (*first, StateEntryRoutingSignal(signal_id="raw-unicode", text="very STRASSE"))
    advanced, _ = store.prepare_assimilation_state(
        tenant,
        viewer,
        snapshot,
        extra,
        direct_object_ids=(),
        previous=prepared,
    )
    fresh, _ = store.prepare_assimilation_state(
        tenant,
        viewer,
        snapshot,
        extra,
        direct_object_ids=(),
    )
    assert advanced == fresh
    assert {e.object_id for e in advanced.discovered_entries} == {
        owners[0].object_id,
        owners[1].object_id,
    }
    restricted, _ = store.prepare_assimilation_state(
        tenant,
        viewer,
        snapshot,
        extra[1:],
        direct_object_ids=(),
        previous=prepared,
    )
    restricted_fresh, _ = store.prepare_assimilation_state(
        tenant,
        viewer,
        snapshot,
        extra[1:],
        direct_object_ids=(),
    )
    assert restricted == restricted_fresh
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), evidence[2].evidence_id),
        )
    restored, _ = store.prepare_assimilation_state(
        tenant,
        viewer,
        snapshot,
        first,
        direct_object_ids=(),
    )
    assert restored == before


def test_public_question_underfilled_prefix_reports_bounded_recall_without_private_details(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, _, viewer = staged(connection_factory, tenant, ())
    root = register_object(app.objects, tenant, "Opaque Unit", "question-private-prefix")
    needed = register_object(app.objects, tenant, "Public Service", "question-public-needed")
    source = commit_evidence(
        app.evidence,
        tenant,
        source="opaque",
        item="baseline",
        content="Opaque baseline controls remain recorded.",
    )
    _seed_state(app, tenant, viewer, root, source, 5)
    seed(
        connection_factory,
        app.evidence,
        app.objects,
        tenant,
        needed,
        "Capacity requires pressure calibration.",
    )
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['restricted'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), source.evidence_id),
        )
    monkeypatch.setattr(states, "MAX_QUESTION_STATE_ENTRIES", 1)
    result = app.object_states.search(
        tenant,
        viewer,
        snapshot,
        "pressure calibration",
        seed_object_ids=(root.object_id,),
        max_entries=1,
    )
    assert not result.targets
    assert not result.selection_truncated  # No private row is advertised as a known omission.
    assert result.discovery_omissions == ("lexical_candidate_recall_is_bounded",)
    assert "Opaque" not in result.model_dump_json()
    exact, _ = app.object_states.prepare_assimilation_state(
        tenant,
        viewer,
        snapshot,
        (StateEntryRoutingSignal(signal_id="pressure", text="pressure calibration"),),
        direct_object_ids=(),
    )
    assert [e.object_id for e in exact.discovered_entries] == [needed.object_id]


def test_writer_reads_only_touched_predecessors_and_preserves_untouched_membership(
    connection_factory,
    tenant,
    monkeypatch,
):
    from fyralis.foundation import RunId
    from tests.retrieval.conftest import bind_objects
    from tests.support.semantic_loop_object_states import _start_run

    app, _, viewer = staged(connection_factory, tenant, ())
    owner = register_object(app.objects, tenant, "Register", "writer-compact")
    source = commit_evidence(
        app.evidence,
        tenant,
        source="register",
        item="baseline",
        content="Register baseline controls remain recorded.",
    )
    _seed_state(app, tenant, viewer, owner, source, 3)
    reads = []
    original = states._active_entry_rows

    def entries(*args, **kwargs):
        if kwargs.get("include_content", True):
            reads.append(args[-1])
        return original(*args, **kwargs)

    monkeypatch.setattr(states, "_active_entry_rows", entries)
    for ordinal, operation in enumerate(("add", "revise"), 1):
        evidence = commit_evidence(
            app.evidence,
            tenant,
            source="register-update",
            item=str(ordinal),
            content=f"Register records the supported change {ordinal}.",
        )
        bind_objects(app.objects, evidence, (owner,), viewer)
        run_id = f"writer-compact-{ordinal}"
        context = _start_run(app.retrieval, app.journal, tenant, viewer, evidence, run_id)
        target = app.object_states.load(
            tenant,
            viewer,
            context.snapshot,
            (owner.object_id,),
        ).targets[0]
        prior = target.current
        predecessor = prior.active_entries[0] if operation == "revise" else None
        mutation = states.make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation=operation,
            dimension="Additional control" if predecessor is None else predecessor.dimension,
            entry_id="writer-added" if predecessor is None else predecessor.entry_id,
            entry_version=1 if predecessor is None else predecessor.entry_version + 1,
            entry_version_id=f"writer-compact-result-{ordinal}",
            statement=f"Register records the supported change {ordinal}.",
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(owner.object_id,),
            predecessor_version_id=None if predecessor is None else predecessor.entry_version_id,
            close_disposition=None,
            close_reason=None,
        )
        active = set(prior.active_entry_version_ids) - (
            {predecessor.entry_version_id} if predecessor else set()
        )
        active.add(mutation.entry_version_id)
        effect = states.make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=owner.object_id,
            expected_object_version=target.object_version,
            expected_state_version=prior.state_version,
            expected_prior_effect_digest=prior.effect_digest,
            supporting_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(owner.object_id,),
            entry_mutations=(mutation,),
            active_entry_version_ids=tuple(sorted(active)),
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=states.ObjectLocalStateFormationContext(
                turn_request_digest="9" * 64,
                model_evidence_ids=(evidence.evidence_id,),
                trigger_evidence_ids=(evidence.evidence_id,),
            ),
        )
        reads.clear()
        receipt = app.object_states.apply_effects(tenant, RunId(run_id), viewer, (effect,))
        assert reads == ([] if predecessor is None else [(predecessor.entry_version_id,)])
        assert app.object_states.apply_effects(tenant, RunId(run_id), viewer, (effect,)) == receipt
        fresh = answer_snapshot(connection_factory, tenant, viewer)
        result = app.object_states.load(tenant, viewer, fresh, (owner.object_id,)).targets[0]
        assert set(result.current.active_entry_version_ids) == active
        assert len(result.current.active_entries) == 4


def test_readable_foreign_head_candidate_survives_local_mutation_head_choice(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    from fyralis.foundation import RunId
    from fyralis.retrieval import PostgresRetrieval
    from fyralis.semantic_loop import PostgresRunJournal
    from tests.retrieval.conftest import bind_objects, principal
    from tests.support.semantic_loop_object_states import _start_run

    owner = register_object(object_registry, tenant, "Multi Scope", "multiple-heads")
    first_viewer = principal(tenant, "engineering")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Pressure calibration remains required.",
        viewer=first_viewer,
        entry_id="foreign",
    )
    viewer = principal(tenant, "engineering", "operations")
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="local-head",
        item="baseline",
        content="Multi Scope retains an office register.",
    )
    bind_objects(object_registry, source, (owner,), viewer)
    context = _start_run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory),
        tenant,
        viewer,
        source,
        "local-head",
    )
    mutation = states.make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="Office register",
        entry_id="local",
        entry_version=1,
        entry_version_id="local-v1",
        statement="The office register remains.",
        basis_evidence_ids=(source.evidence_id,),
        grounded_object_ids=(owner.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    store = states.PostgresObjectLocalStateStore(connection_factory)
    store.apply_effects(
        tenant,
        RunId("local-head"),
        viewer,
        (
            states.make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=owner.object_id,
                expected_object_version=owner.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(source.evidence_id,),
                grounded_object_ids=(owner.object_id,),
                entry_mutations=(mutation,),
                active_entry_version_ids=(mutation.entry_version_id,),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=states.ObjectLocalStateFormationContext(
                    turn_request_digest="9" * 64,
                    model_evidence_ids=(source.evidence_id,),
                    trigger_evidence_ids=(source.evidence_id,),
                ),
            ),
        ),
    )
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    signals = (StateEntryRoutingSignal(signal_id="pressure", text="pressure calibration"),)
    result, _ = store.prepare_assimilation_state(
        tenant,
        viewer,
        snapshot,
        signals,
        direct_object_ids=(owner.object_id,),
    )
    target = result.targets[0]
    assert target.write_scope == "direct"
    assert target.current.active_entry_version_ids == ("local-v1",)
    assert not target.current.active_entries
    assert [hit.entry.entry_version_id for hit in result.discovered_entries] == ["foreign-v1"]
    assert route_active_state_entries(
        tuple(
            AuthorizedStateEntryCandidate(object_id=hit.object_id, entry=hit.entry)
            for hit in result.discovered_entries
        ),
        signals=signals,
        max_entries=1,
        max_characters=8000,
    ).detailed_entry_version_ids == ("foreign-v1",)
    # Read authority does not smuggle foreign membership into the local mutation base.
    assert {item.entry_version_id for item in target.current.active_entry_conflicts} == {"local-v1"}

    # The actual runtime cannot put two differently scoped heads under one mutable
    # owner wire context. It preserves the foreign discovery and declares that limit.
    from fyralis.retrieval import BootstrapMode, BootstrapRequest
    from fyralis.semantic_loop import (
        RunCapability,
        RunMode,
        SemanticRunRequest,
        reconciliation_request,
    )
    from fyralis.semantic_loop.runtime import _materialized_state_snapshot

    app, _, _ = staged(connection_factory, tenant, ())
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET attributes=attributes || %s::jsonb WHERE tenant_id=%s",
            ('[["native_signal_type","architecture_decisions.adr.decision"]]', str(tenant)),
        )
    current_context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("foreign-runtime-coverage"),
            trigger_evidence_id=source.evidence_id,
        ),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=current_context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=current_context,
        direct_state_object_ids=(owner.object_id,),
    )
    prepared = app.semantic_loop.prepare_identity_context(request)
    limit = "additional_authorized_state_scopes_not_in_current_mutation_head"
    assert limit in prepared.turn.state_discovery_omissions
    assert limit in reconciliation_request(prepared.turn).state_discovery_omissions
    assert "foreign-v1" in {
        hit.entry.entry_version_id
        for hit in prepared.state.object_state_snapshot.discovered_entries
    }
    assert all(
        entry.entry_version_id != "foreign-v1"
        for obj in prepared.turn.object_local_states
        for entry in obj.entries
    )
    durable = _materialized_state_snapshot(prepared.state)
    assert limit in durable.discovery_omissions
    assert all(hit.entry.entry_version_id != "foreign-v1" for hit in durable.discovered_entries)


def test_light_candidate_hydration_rejects_withdrawn_support_then_succeeds_after_restore(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    import pytest

    from tests.retrieval.conftest import principal

    owner = register_object(object_registry, tenant, "Hydration", "hydrate-authority")
    evidence = seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Pressure calibration remains required.",
    )
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    store = states.PostgresObjectLocalStateStore(connection_factory)
    light, prepared = store.prepare_assimilation_state(
        tenant,
        viewer,
        snapshot,
        (StateEntryRoutingSignal(signal_id="pressure", text="pressure calibration"),),
        direct_object_ids=(),
    )
    selected = tuple(hit.entry.entry_version_id for hit in light.discovered_entries)
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), evidence.evidence_id),
        )
    with pytest.raises(states.ObjectLocalStateConflict, match="no longer readable"):
        store.hydrate_assimilation_state(tenant, viewer, snapshot, selected, previous=prepared)
    assert not prepared.full_entries
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), evidence.evidence_id),
        )
    actual, hydrated = store.hydrate_assimilation_state(
        tenant,
        viewer,
        snapshot,
        selected,
        previous=prepared,
    )
    assert tuple(entry.entry_version_id for entry in actual) == selected
    assert set(hydrated.full_entries) == set(selected) and not prepared.full_entries
    assert (
        actual
        == store.load(
            tenant,
            viewer,
            snapshot,
            (owner.object_id,),
        )
        .targets[0]
        .current.active_entries
    )


def test_selected_read_refreshes_prior_context_aliases_and_current_rights_without_entry_bodies(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
):
    import pytest

    from fyralis.objects import AddAliasRequest
    from tests.retrieval.conftest import principal

    owner = register_object(object_registry, tenant, "Atlas", "context-identity")
    object_registry.add_alias(
        AddAliasRequest(
            tenant_id=tenant,
            object_id=owner.object_id,
            alias="Stable alias",
        ),
        "stable-context-alias",
    )
    support = commit_evidence(
        evidence_ledger,
        tenant,
        source="alias-support",
        item="stable",
        content="Atlas uses Stable alias.",
    )
    with connection_factory() as c:
        c.execute(
            "INSERT INTO objects.identity_alias_support VALUES (%s,%s,%s,%s)",
            (str(tenant), owner.object_id, "stable alias", [support.evidence_id]),
        )
    viewer = principal(tenant)
    frozen = answer_snapshot(connection_factory, tenant, viewer)
    object_registry.add_alias(
        AddAliasRequest(
            tenant_id=tenant,
            object_id=owner.object_id,
            alias="Future alias",
        ),
        "future-context-alias",
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("identity metadata refresh must not hydrate State entries")

    monkeypatch.setattr(states, "_active_entry_rows", forbidden)
    store = states.PostgresObjectLocalStateStore(connection_factory)

    def read(snapshot):
        return store.load_selected(
            tenant,
            viewer,
            snapshot,
            (),
            entry_version_ids=(),
            context_object_ids=(owner.object_id,),
        ).context_objects

    old = read(frozen)
    assert len(old) == 1 and old[0].aliases == ("Stable alias",)
    fresh = answer_snapshot(connection_factory, tenant, viewer)
    assert read(fresh)[0].aliases == ("Future alias", "Stable alias")
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), support.evidence_id),
        )
    assert read(frozen)[0].aliases == ()  # Current support still governs the old alias.
    with connection_factory() as c:
        c.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(tenant), owner.object_id, [support.evidence_id]),
        )
    with pytest.raises(states.ObjectLocalStateConflict, match="outside the frozen"):
        read(frozen)
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), support.evidence_id),
        )
    assert read(frozen) == old


def test_frozen_context_identity_ignores_later_inaccessible_correction_during_selected_hydration(
    connection_factory,
    tenant,
):
    from psycopg.rows import dict_row

    from fyralis.objects import CorrectIdentityRequest, ObjectKind

    app, _, viewer = staged(connection_factory, tenant, ())
    owner = register_object(app.objects, tenant, "Catalog", "cutoff-owner")
    origin = register_object(
        app.objects, tenant, "Origin Engineer", "cutoff-origin", kind=ObjectKind.PERSON
    )
    target = register_object(
        app.objects, tenant, "Later Engineer", "cutoff-target", kind=ObjectKind.PERSON
    )
    basis = commit_evidence(
        app.evidence,
        tenant,
        source="cutoff-record",
        item="1",
        content=("Catalog retains the baseline control recorded by Origin Engineer."),
    )
    _seed_state(app, tenant, viewer, owner, basis, 1, participants=(origin,))
    with connection_factory() as c:
        c.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(tenant), origin.object_id, [basis.evidence_id]),
        )
    frozen = answer_snapshot(connection_factory, tenant, viewer)
    mapping = commit_evidence(
        app.evidence,
        tenant,
        source="cutoff-correction",
        item="2",
        content="Origin Engineer is Later Engineer.",
    )
    app.objects.merge(
        CorrectIdentityRequest(
            tenant_id=tenant,
            principal=viewer,
            source_object_id=origin.object_id,
            target_object_id=target.object_id,
            expected_object_registry_version=app.objects.object_registry_version(tenant),
            evidence_id=mapping.evidence_id,
            quote=mapping.candidate.content,
            reason="Later supported identity correction",
        ),
        "later-context-correction",
    )
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), mapping.evidence_id),
        )
    # Registry advancement must not backdate evidence supporting a later merge.
    frozen = frozen.model_copy(
        update={
            "object_cutoff_version": app.objects.object_registry_version(tenant),
        }
    )
    light, prepared = app.object_states.prepare_assimilation_state(
        tenant,
        viewer,
        frozen,
        (StateEntryRoutingSignal(signal_id="control", text="baseline control"),),
        direct_object_ids=(owner.object_id,),
    )
    projected = next(
        hit.entry for hit in light.discovered_entries if hit.object_id == owner.object_id
    )
    assert projected.contextual_object_ids == (origin.object_id,)
    full, _ = app.object_states.hydrate_assimilation_state(
        tenant,
        viewer,
        frozen,
        (projected.entry_version_id,),
        previous=prepared,
    )
    assert full[0].contextual_object_ids == projected.contextual_object_ids
    # Current reads continue to honor the inaccessible current correction path.
    with connection_factory() as c, c.cursor(row_factory=dict_row) as cursor:
        current = states._visible_entry_records_current(
            cursor,
            tenant,
            viewer,
            (projected.entry_version_id,),
        )
    assert current[0].contextual_object_ids == ()
