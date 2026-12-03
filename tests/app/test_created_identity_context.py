"""Fresh-creation State reuse retains the ordinary authorized native turn exactly."""

import pytest

import fyralis.semantic_loop.runtime as semantic_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner, _BatchSession
from fyralis.foundation import RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalHandleError
from fyralis.semantic_loop import RunCapability, SemanticRunConflict
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.app.test_catalog_state_lookup_flow import _seed_state
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.semantic_loop.test_object_states import _effect
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.semantic_loop_object_states import _start_run
from tests.support.semantic_loop_runtime_loop import _run_request


def _creation_scenario(connection_factory, tenant):
    app, _, viewer = staged(
        connection_factory,
        tenant,
        (),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    owner = register_object(app.objects, tenant, "Atlas", "creation-atlas")
    source = commit_evidence(
        app.evidence,
        tenant,
        source="creation-signals",
        item="approval",
        content="Atlas observes Baseline. Baseline supplies a gateway.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(app.objects, source, (owner,), viewer)
    support = commit_evidence(
        app.evidence,
        tenant,
        source="creation-support",
        item="baseline",
        content="Atlas retains baseline control.",
    )
    bind_objects(app.objects, support, (owner,), viewer)
    _seed_state(app, tenant, viewer, owner, support, 3)
    bootstrap = BootstrapRequest(
        mode=BootstrapMode.ASSIMILATION,
        scope_id=RunId("created-context"),
        trigger_evidence_id=source.evidence_id,
    )
    context = app.retrieval.bootstrap(tenant, viewer, bootstrap)
    request = _run_request(tenant, viewer, context).model_copy(
        update={
            "capabilities": frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
        }
    )
    return app, request, bootstrap, owner, source, support


def _create_and_refresh(app, previous, bootstrap, owner, source):
    tenant, viewer = previous.request.tenant_id, previous.request.principal
    created = register_object(app.objects, tenant, "Baseline", "creation-baseline")
    bind_objects(app.objects, source, (owner, created), viewer)
    snapshot = previous.request.context.snapshot.model_copy(
        update={
            "object_cutoff_version": app.objects.object_registry_version(tenant),
            "binding_cutoff_sequence": app.objects.binding_watermark(tenant),
        }
    )
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        bootstrap.model_copy(update={"snapshot": snapshot}),
        in_write_transaction=True,
    )
    request = previous.request.model_copy(update={"context": context})
    return request, created


def test_created_identity_reuses_old_state_and_rebuilds_exact_fresh_turn(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request, bootstrap, owner, source, _ = _creation_scenario(connection_factory, tenant)
    loop = app.semantic_loop
    score = semantic_runtime._score_active_state_entries
    routed = []

    def observe_routing(*args, **kwargs):
        result = score(*args, **kwargs)
        routed.append((kwargs["object_metadata"], result))
        return result

    monkeypatch.setattr(semantic_runtime, "_score_active_state_entries", observe_routing)
    with app.database_scope.publication(repeatable_read=True):
        previous = loop.prepare_identity_context(request)
        old_routing = routed[-1][1]
        before = len(routed)
        request, created = _create_and_refresh(app, previous, bootstrap, owner, source)
        fast = loop._prepare_changed_identity_context(request, previous, (created.object_id,))
        assert fast is not None
        assert len(routed) > before
        assert any(item.name == "Baseline" for item in routed[-1][0])
        assert routed[-1][1] != old_routing
        fresh = loop.prepare_identity_context(request)
        assert fast.request == fresh.request
        assert fast.turn == fresh.turn
        assert fast.state.object_state_snapshot == fresh.state.object_state_snapshot
        assert tuple(t.object_id for t in fast.state.object_state_snapshot.targets) == tuple(
            sorted((owner.object_id, created.object_id), key=str)
        )
        assert fast.turn.context.resolved_objects != previous.turn.context.resolved_objects


def test_creation_with_new_binding_to_previously_read_owner_matches_fresh_context(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request, bootstrap, owner, _, support = _creation_scenario(connection_factory, tenant)
    other = register_object(app.objects, tenant, "Boreal", "creation-matched-boreal")
    _seed_state(app, tenant, request.principal, other, support, 7)
    source = commit_evidence(
        app.evidence,
        tenant,
        source="creation-mixed-signals",
        item="gateway",
        content="Atlas observes Baseline. Boreal operates the shared gateway.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(app.objects, source, (owner,), request.principal)
    bootstrap = bootstrap.model_copy(
        update={
            "scope_id": RunId("created-mixed-context"),
            "trigger_evidence_id": source.evidence_id,
            "object_ids": (other.object_id,),
        }
    )
    request = request.model_copy(
        update={
            "semantic_run_id": bootstrap.scope_id,
            "context": app.retrieval.bootstrap(tenant, request.principal, bootstrap),
            "direct_state_object_ids": (other.object_id,),
        }
    )
    loop = app.semantic_loop
    history_reads = []
    load_history = app.object_states.load_history

    def counted_history(*args, **kwargs):
        history_reads.append(args[3].object_id)
        return load_history(*args, **kwargs)

    monkeypatch.setattr(app.object_states, "load_history", counted_history)
    with app.database_scope.publication(repeatable_read=True):
        previous = loop.prepare_identity_context(request)
        assert {t.object_id for t in previous.state.object_state_snapshot.targets} == {
            owner.object_id,
            other.object_id,
        }
        assert history_reads == [owner.object_id]
        assert other.object_id not in previous.state.state_history
        request, created = _create_and_refresh(app, previous, bootstrap, owner, source)
        # A separate match adds source binding to an old, already read owner.
        # Eligibility follows fenced effects/current dependencies, not action names.
        bind_objects(app.objects, source, (owner, created, other), request.principal)
        snapshot = request.context.snapshot.model_copy(
            update={
                "binding_cutoff_sequence": app.objects.binding_watermark(tenant),
            }
        )
        request = request.model_copy(
            update={
                "context": app.retrieval.bootstrap(
                    tenant,
                    request.principal,
                    bootstrap.model_copy(update={"snapshot": snapshot}),
                    in_write_transaction=True,
                ),
            }
        )
        # Additive binding to an already read root advances its actual source
        # needs through the same prepared pool after fresh dependency checks.
        corpus = previous.state.assimilation_preparation
        fast = loop._prepare_changed_identity_context(request, previous, (created.object_id,))
        assert fast is not None
        assert fast.state.assimilation_preparation.rows is corpus.rows
        assert fast.state.assimilation_preparation.words is corpus.words
        # Actual new grounding introduces Boreal history demand once. Name-only
        # selection before identity did not pre-emptively load its old versions.
        assert history_reads.count(other.object_id) == 1
        assert other.object_id in fast.state.state_history
        fresh = loop.prepare_identity_context(request)
        assert fast.request == fresh.request
        assert fast.turn == fresh.turn
        assert fast.state.object_state_snapshot == fresh.state.object_state_snapshot
        assert (
            sum(
                len(t.current.active_entries)
                for t in fast.state.object_state_snapshot.targets
                if t.current
            )
            == 10
        )


def test_created_identity_rejects_rolled_back_preparation_epoch(
    connection_factory,
    tenant,
):
    app, request, bootstrap, owner, source, _ = _creation_scenario(connection_factory, tenant)
    loop = app.semantic_loop
    with app.database_scope.publication(repeatable_read=True):
        previous = loop.prepare_identity_context(request)
        with (
            pytest.raises(RuntimeError, match="creation rollback"),
            app.database_scope.publication(),
        ):
            _create_and_refresh(app, previous, bootstrap, owner, source)
            raise RuntimeError("creation rollback")
        request, created = _create_and_refresh(app, previous, bootstrap, owner, source)
        with pytest.raises(SemanticRunConflict, match="prepared_context_scope_changed"):
            loop._prepare_changed_identity_context(request, previous, (created.object_id,))
        fresh = loop.prepare_identity_context(request)
        assert any(
            t.object_id == created.object_id for t in fresh.state.object_state_snapshot.targets
        )


@pytest.mark.parametrize(
    "change",
    ["owner_name", "same_count_state", "support_withdrawal", "legacy_summary"],
)
def test_created_identity_declines_changed_old_canonical_dependencies(
    connection_factory,
    tenant,
    change,
):
    app, request, bootstrap, owner, source, support = _creation_scenario(connection_factory, tenant)
    loop = app.semantic_loop
    with app.database_scope.publication(repeatable_read=True):
        if change == "legacy_summary":
            with app.database_scope.connect() as connection:
                connection.execute(
                    "UPDATE semantic_runs.object_local_state_effects SET state_contract_version=1, "
                    "summary='Atlas baseline control remains active.', "
                    "active_entry_version_ids=NULL, "
                    "active_entry_set_digest=NULL WHERE tenant_id=%s AND object_id=%s",
                    (str(tenant), str(owner.object_id)),
                )
        previous = loop.prepare_identity_context(request)
        assert previous.state.object_state_snapshot.targets[0].current is not None
        request, created = _create_and_refresh(app, previous, bootstrap, owner, source)
        with app.database_scope.connect() as connection:
            if change == "owner_name":
                connection.execute(
                    "UPDATE objects.objects SET canonical_name='Atlas renamed' "
                    "WHERE tenant_id=%s AND object_id=%s",
                    (str(tenant), str(owner.object_id)),
                )
            elif change == "same_count_state":
                before = connection.execute(
                    "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                ).fetchone()
                connection.execute(
                    "UPDATE semantic_runs.object_local_state_entry_versions "
                    "SET statement='Atlas has a changed baseline control.' WHERE tenant_id=%s",
                    (str(tenant),),
                )
                assert (
                    connection.execute(
                        "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                    ).fetchone()
                    == before
                )
            elif change == "support_withdrawal":
                connection.execute(
                    "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (str(tenant), str(support.evidence_id)),
                )
            else:
                connection.execute(
                    "UPDATE semantic_runs.object_local_state_effects "
                    "SET summary='Atlas baseline control was withdrawn.' "
                    "WHERE tenant_id=%s AND object_id=%s",
                    (str(tenant), str(owner.object_id)),
                )
        if change == "support_withdrawal":
            with pytest.raises(RetrievalHandleError, match="unresolvable issued handle"):
                loop._prepare_changed_identity_context(request, previous, (created.object_id,))
            with pytest.raises(RetrievalHandleError, match="unresolvable issued handle"):
                loop.prepare_identity_context(request)
        else:
            assert (
                loop._prepare_changed_identity_context(
                    request,
                    previous,
                    (created.object_id,),
                )
                is None
            )


@pytest.mark.parametrize("change", ["nonempty_created", "existing_root", "governing_config"])
def test_created_identity_declines_nonempty_owner_or_unproved_governing_change(
    connection_factory,
    tenant,
    change,
):
    app, request, bootstrap, owner, source, _ = _creation_scenario(connection_factory, tenant)
    loop = app.semantic_loop
    with app.database_scope.publication(repeatable_read=True):
        if change == "existing_root":
            existing = register_object(app.objects, tenant, "Orion", "creation-existing-orion")
            request = request.model_copy(
                update={
                    "context": app.retrieval.bootstrap(
                        tenant,
                        request.principal,
                        bootstrap,
                        in_write_transaction=True,
                    ),
                }
            )
        previous = loop.prepare_identity_context(request)
        request, created = _create_and_refresh(app, previous, bootstrap, owner, source)
        created_ids = (created.object_id,)
        if change == "nonempty_created":
            created_ids = (owner.object_id, created.object_id)
        elif change == "existing_root":
            # An admitted pre-existing empty identity is still outside fresh-creation authority.
            request = request.model_copy(
                update={
                    "direct_state_object_ids": (
                        *request.direct_state_object_ids,
                        existing.object_id,
                    ),
                }
            )
        else:
            request = request.model_copy(
                update={
                    "config": request.config.model_copy(update={"max_search_rounds": 1}),
                }
            )
        assert loop._prepare_changed_identity_context(request, previous, created_ids) is None


def test_created_identity_refreshes_authorized_history_windows_and_matches_fresh(
    connection_factory,
    tenant,
):
    app, request, bootstrap, owner, source, support = _creation_scenario(connection_factory, tenant)
    viewer = request.principal
    # Reuse the existing legacy State writer fixture with two different State versions.
    with app.database_scope.connect() as connection:
        connection.execute(
            "UPDATE semantic_runs.object_local_state_effects SET state_contract_version=1, "
            "summary='Atlas baseline control awaited approval.', active_entry_version_ids=NULL, "
            "active_entry_set_digest=NULL WHERE tenant_id=%s AND object_id=%s",
            (str(tenant), str(owner.object_id)),
        )
    current = _start_run(
        app.retrieval,
        app.journal,
        tenant,
        viewer,
        support,
        "creation-history-current",
    )
    target = app.object_states.load(tenant, viewer, current.snapshot, (owner.object_id,)).targets[0]
    app.object_states.apply_effects(
        tenant,
        RunId("creation-history-current"),
        viewer,
        (
            _effect(
                target=target,
                evidence=support,
                access_scope_digest=current.snapshot.access_scope_digest,
                summary="Atlas gateway operations are approved.",
            ),
        ),
    )
    request = request.model_copy(
        update={
            "context": app.retrieval.bootstrap(tenant, viewer, bootstrap),
        }
    )
    loop = app.semantic_loop
    with app.database_scope.publication(repeatable_read=True):
        previous = loop.prepare_identity_context(request)
        assert previous.state.object_state_snapshot.history_windows
        request, created = _create_and_refresh(app, previous, bootstrap, owner, source)
        # Fault only the prior historical row: the current head and target stay identical.
        with app.database_scope.connect() as connection:
            connection.execute(
                "UPDATE semantic_runs.object_local_state_effects "
                "SET summary='Atlas baseline control awaited explicit governance approval.' "
                "WHERE tenant_id=%s AND object_id=%s AND state_version=1",
                (str(tenant), str(owner.object_id)),
            )
        fast = loop._prepare_changed_identity_context(request, previous, (created.object_id,))
        assert fast is not None
        fresh = loop.prepare_identity_context(request)
        assert fast.state.object_state_snapshot.history_windows
        assert (
            fast.state.object_state_snapshot.history_windows
            != previous.state.object_state_snapshot.history_windows
        )
        assert fast.state.object_state_snapshot.history_windows == (
            fresh.state.object_state_snapshot.history_windows
        )
        assert fast.turn == fresh.turn


def test_native_creation_registry_fence_declines_stale_created_receipt_and_publishes(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    existing = register_object(app.objects, tenant, "Existing empty owner", "creation-old-empty")
    apply = _BatchSession.apply
    prepare = _BatchSession.prepare_turn
    stale_results = []
    declined = []

    def stale_created_receipt(session, batch):
        before = session.snapshot.object_cutoff_version
        result = apply(session, batch)
        if result.get("state_ready"):
            for accepted in session.accepted.values():
                if accepted.result is None or not accepted.result.created_object_ids:
                    continue
                with app.database_scope.connect() as connection:
                    row = connection.execute(
                        "SELECT created_registry_version FROM objects.objects "
                        "WHERE tenant_id=%s AND object_id=%s",
                        (str(tenant), str(existing.object_id)),
                    ).fetchone()
                assert row[0] <= before
                stale_results.append((accepted, accepted.result))
                # Fault the in-memory creation receipt at the actual caller boundary.
                # Canonical identity effects, local mappings and durable receipts stay real.
                accepted.result = accepted.result.model_copy(
                    update={
                        "created_object_ids": (existing.object_id,),
                    }
                )
        return result

    def fenced_preparation(session, unchanged_identity=None, *, created_object_ids=()):
        if stale_results:
            assert created_object_ids == ()
            declined.append(True)
            for accepted, result in stale_results:
                accepted.result = result
            stale_results.clear()
        return prepare(session, unchanged_identity, created_object_ids=created_object_ids)

    monkeypatch.setattr(_BatchSession, "apply", stale_created_receipt)
    monkeypatch.setattr(_BatchSession, "prepare_turn", fenced_preparation)
    model = AtomicProposalModel()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    assert declined
    assert not stale_results
    assert result.batch.terminal_outcome.object_state_receipt.updates[0].object_id != (
        existing.object_id
    )
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("creation-fence-readback"))
    assert (
        app.object_states.load(
            tenant,
            viewer,
            snapshot,
            (existing.object_id,),
        )
        .targets[0]
        .current
        is None
    )
    assert runner.run(viewer, ids).replayed
    assert model.calls == 1


def test_creation_declines_removed_source_binding_even_when_global_root_remains(
    connection_factory,
    tenant,
):
    app, request, bootstrap, owner, source, _ = _creation_scenario(connection_factory, tenant)
    request = request.model_copy(update={"direct_state_object_ids": (owner.object_id,)})
    loop = app.semantic_loop
    with app.database_scope.publication(repeatable_read=True):
        previous = loop.prepare_identity_context(request)
        request, created = _create_and_refresh(app, previous, bootstrap, owner, source)
        from fyralis.objects import ContextualBindEvidenceRequest, Mention

        correction = ContextualBindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=source.evidence_id,
            mention=Mention(text="Atlas", start=0, end=5),
            resolver_version="explicit-unresolved-v1",
            principal=request.principal,
            selected_object_ids=(),
            support_evidence_ids=(source.evidence_id,),
            expected_registry_version=app.objects.object_registry_version(tenant),
        )
        current = app.objects.current_binding(correction)
        assert current is not None
        app.objects.bind(
            correction.model_copy(
                update={
                    "expected_current_binding_id": current.binding_id,
                }
            ),
            "remove-old-source-binding",
        )
        snapshot = request.context.snapshot.model_copy(
            update={
                "binding_cutoff_sequence": app.objects.binding_watermark(tenant),
            }
        )
        request = request.model_copy(
            update={
                "context": app.retrieval.bootstrap(
                    tenant,
                    request.principal,
                    bootstrap.model_copy(update={"snapshot": snapshot}),
                    in_write_transaction=True,
                )
            }
        )
        exposure = app.retrieval.expose(tenant, request.principal, request.context)
        assert set(semantic_runtime._object_state_target_ids(request, exposure)) == {
            owner.object_id,
            created.object_id,
        }
        assert (
            loop._prepare_changed_identity_context(
                request,
                previous,
                (created.object_id,),
            )
            is None
        )
        fresh = loop.prepare_identity_context(request)
        target = next(
            t for t in fresh.state.object_state_snapshot.targets if t.object_id == owner.object_id
        )
        assert len(target.current.active_entry_version_ids) == 3
