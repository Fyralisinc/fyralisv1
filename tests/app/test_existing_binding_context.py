"""Existing-subject binding changes reuse pure work, never old read authority."""

from dataclasses import replace

import pytest

import fyralis.semantic_loop.runtime as runtime
from fyralis.foundation import RunId
from fyralis.objects import ContextualBindEvidenceRequest, Mention
from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalHandleError
from fyralis.semantic_loop import SemanticRunConflict
from tests.app.test_catalog_state_lookup_flow import _seed_state
from tests.app.test_created_identity_context import _creation_scenario
from tests.app.test_exact_state_question_recovery import QUESTION, _seed
from tests.app.test_shared_context_reuse import count_preparations, session_for
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.semantic_loop.test_object_states import _effect
from tests.support.semantic_loop_object_states import _start_run


def _existing_scenario(connection_factory, tenant):
    app, request, _, owner, source, support = _creation_scenario(connection_factory, tenant)
    viewer = request.principal
    other = register_object(app.objects, tenant, "Boreal", "existing-binding-boreal")
    source = commit_evidence(
        app.evidence,
        tenant,
        source="existing-binding-signals",
        item="gateway",
        content="Atlas observes baseline control. Boreal supplies the gateway.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(app.objects, source, (owner,), viewer)
    other_support = commit_evidence(
        app.evidence,
        tenant,
        source="existing-binding-support",
        item="boreal",
        content="Boreal retains baseline control pending gateway approval.",
    )
    bind_objects(app.objects, other_support, (other,), viewer)
    _seed_state(app, tenant, viewer, other, other_support, 3)
    # Two real historical heads per selected owner, with no new identity at publication.
    for subject, basis in ((owner, support), (other, other_support)):
        with app.database_scope.connect() as connection:
            connection.execute(
                "UPDATE semantic_runs.object_local_state_effects SET state_contract_version=1, "
                "summary=%s, active_entry_version_ids=NULL, active_entry_set_digest=NULL "
                "WHERE tenant_id=%s AND object_id=%s",
                (
                    f"{subject.canonical_name} baseline control awaited gateway approval.",
                    str(tenant),
                    str(subject.object_id),
                ),
            )
        run_id = "existing-binding-current-" + subject.canonical_name
        current = _start_run(app.retrieval, app.journal, tenant, viewer, basis, run_id)
        target = app.object_states.load(
            tenant,
            viewer,
            current.snapshot,
            (subject.object_id,),
        ).targets[0]
        app.object_states.apply_effects(
            tenant,
            RunId(run_id),
            viewer,
            (
                _effect(
                    target=target,
                    evidence=basis,
                    access_scope_digest=current.snapshot.access_scope_digest,
                    summary=f"{subject.canonical_name} gateway operations are approved.",
                ),
            ),
        )
    bootstrap = BootstrapRequest(
        mode=BootstrapMode.ASSIMILATION,
        scope_id=RunId("existing-binding-context"),
        trigger_evidence_ids=(source.evidence_id, other_support.evidence_id),
        object_ids=(other.object_id,),
    )
    context = app.retrieval.bootstrap(tenant, viewer, bootstrap)
    request = request.model_copy(
        update={
            "context": context,
            "semantic_run_id": context.snapshot.scope_id,
            "direct_state_object_ids": (other.object_id,),
        }
    )
    return app, request, bootstrap, owner, other, source, support


def _match_and_refresh(app, previous, bootstrap, owner, other, source):
    bind_objects(app.objects, source, (owner, other), previous.request.principal)
    snapshot = previous.request.context.snapshot.model_copy(
        update={
            "object_cutoff_version": app.objects.object_registry_version(
                previous.request.tenant_id
            ),
            "binding_cutoff_sequence": app.objects.binding_watermark(previous.request.tenant_id),
        }
    )
    return previous.request.model_copy(
        update={
            "context": app.retrieval.bootstrap(
                previous.request.tenant_id,
                previous.request.principal,
                bootstrap.model_copy(update={"snapshot": snapshot}),
                in_write_transaction=True,
            )
        }
    )


@pytest.mark.parametrize(
    "historical_change",
    [False, True],
    ids=["unchanged", "same-count-history"],
)
def test_existing_binding_reuses_history_derivatives_and_matches_fresh_turn(
    connection_factory,
    tenant,
    monkeypatch,
    historical_change,
):
    app, request, bootstrap, owner, other, source, _ = _existing_scenario(
        connection_factory,
        tenant,
    )
    loop = app.semantic_loop
    text_preparations = []
    prepare_text = runtime._prepare_state_history_text

    def observe_text(*args, **kwargs):
        result = prepare_text(*args, **kwargs)
        text_preparations.append(result)
        return result

    monkeypatch.setattr(runtime, "_prepare_state_history_text", observe_text)
    with app.database_scope.publication(repeatable_read=True):
        previous = loop.prepare_identity_context(request)
        assert set(previous.state.state_history) == {owner.object_id, other.object_id}
        assert all(value.text is not None for value in previous.state.state_history.values())
        before = len(text_preparations)
        request = _match_and_refresh(app, previous, bootstrap, owner, other, source)
        if historical_change:
            with app.database_scope.connect() as connection:
                count = connection.execute(
                    "SELECT count(*) FROM semantic_runs.object_local_state_effects"
                ).fetchone()
                connection.execute(
                    "UPDATE semantic_runs.object_local_state_effects SET summary=%s "
                    "WHERE tenant_id=%s AND object_id=%s AND state_version=1",
                    (
                        "Atlas baseline control awaited explicit governance approval.",
                        str(tenant),
                        str(owner.object_id),
                    ),
                )
                assert (
                    connection.execute(
                        "SELECT count(*) FROM semantic_runs.object_local_state_effects"
                    ).fetchone()
                    == count
                )
        fast = loop._prepare_changed_identity_context(request, previous)
        assert fast is not None, "an additive match to selected existing roots rebuilt cold State"
        assert len(text_preparations) - before == int(historical_change)
        assert (
            fast.state.state_history[other.object_id].text
            is previous.state.state_history[other.object_id].text
        )
        if historical_change:
            assert fast.state.state_history[owner.object_id].candidates != (
                previous.state.state_history[owner.object_id].candidates
            )
        else:
            assert (
                fast.state.state_history[owner.object_id].text
                is previous.state.state_history[owner.object_id].text
            )
        fresh = loop.prepare_identity_context(request)
        assert fast.request == fresh.request
        assert fast.turn == fresh.turn
        assert fast.state.object_state_snapshot == fresh.state.object_state_snapshot


@pytest.mark.parametrize(
    "change",
    ["support_withdrawal", "source_binding_removed", "new_root", "registry_change"],
)
def test_existing_binding_rechecks_rights_and_declines_unproved_scope(
    connection_factory,
    tenant,
    change,
):
    app, request, bootstrap, owner, other, source, support = _existing_scenario(
        connection_factory,
        tenant,
    )
    loop = app.semantic_loop
    outsider = None
    if change == "new_root":
        outsider = register_object(app.objects, tenant, "Orion", "existing-binding-outsider")
        request = request.model_copy(
            update={
                "context": app.retrieval.bootstrap(
                    tenant,
                    request.principal,
                    bootstrap,
                )
            }
        )
    with app.database_scope.publication(repeatable_read=True):
        previous = loop.prepare_identity_context(request)
        if change == "registry_change":
            register_object(app.objects, tenant, "Orion", "existing-binding-unproved-registry")
        request = _match_and_refresh(app, previous, bootstrap, owner, other, source)
        if change == "support_withdrawal":
            with app.database_scope.connect() as connection:
                connection.execute(
                    "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (str(tenant), str(support.evidence_id)),
                )
            with pytest.raises(RetrievalHandleError, match="unresolvable issued handle"):
                loop._prepare_changed_identity_context(request, previous)
            with pytest.raises(RetrievalHandleError, match="unresolvable issued handle"):
                loop.prepare_identity_context(request)
            return
        if change == "new_root":
            assert outsider is not None
            request = request.model_copy(
                update={
                    "direct_state_object_ids": (
                        *request.direct_state_object_ids,
                        outsider.object_id,
                    ),
                }
            )
        elif change == "source_binding_removed":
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
                "existing-binding-remove-source-owner",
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
        assert loop._prepare_changed_identity_context(request, previous) is None


def test_existing_binding_rejects_preparation_after_failed_publication_epoch(
    connection_factory,
    tenant,
):
    app, request, bootstrap, owner, other, source, _ = _existing_scenario(
        connection_factory,
        tenant,
    )
    loop = app.semantic_loop
    with app.database_scope.publication(repeatable_read=True):
        previous = loop.prepare_identity_context(request)
        with (
            pytest.raises(RuntimeError, match="binding rollback"),
            app.database_scope.publication(),
        ):
            _match_and_refresh(app, previous, bootstrap, owner, other, source)
            raise RuntimeError("binding rollback")
        request = _match_and_refresh(app, previous, bootstrap, owner, other, source)
        with pytest.raises(SemanticRunConflict, match="prepared_context_scope_changed"):
            loop._prepare_changed_identity_context(request, previous)
        assert loop.prepare_identity_context(request).turn


@pytest.mark.parametrize("withdraw", [False, True], ids=["authorized", "withdrawn-support"])
def test_exact_question_retention_hydrates_new_entry_without_cold_preparation(
    connection_factory,
    tenant,
    monkeypatch,
    withdraw,
):
    app, request, bootstrap, _, _, _ = _creation_scenario(connection_factory, tenant)
    # This separately seeded owner has 35 entries, exceeding the delivered 32-entry bound.
    selected = register_object(app.objects, tenant, "Bridge", "retained-question-bridge")
    original = commit_evidence(
        app.evidence,
        tenant,
        source="retained-question",
        item="original",
        content="Bridge retains baseline controls and the financing archive.",
    )
    bind_objects(app.objects, original, (selected,), request.principal)
    entries = _seed(app, tenant, request.principal, selected, original, siblings=34)
    question = entries[-1]
    context = app.retrieval.bootstrap(
        tenant,
        request.principal,
        bootstrap.model_copy(
            update={
                "object_ids": (selected.object_id,),
            }
        ),
    )
    request = request.model_copy(
        update={
            "context": context,
            "direct_state_object_ids": (selected.object_id,),
        }
    )
    loop = app.semantic_loop
    cold = count_preparations(loop, monkeypatch)
    session = session_for(app, request)
    previous = session.turn()
    delivered = {
        entry.entry.token for value in previous.object_local_states for entry in value.entries
    }
    assert question.entry_id not in delivered
    matches = app.object_states.lookup_answers(
        tenant,
        request.principal,
        request.context.snapshot,
        QUESTION,
        object_ids=(selected.object_id,),
    )
    assert [match.entry.entry_id for match in matches] == [question.entry_id]
    # This is the exact host bookkeeping performed after the authorized lookup.
    session.retained_state_entry_handles.append(question.entry_id)
    if withdraw:
        with app.database_scope.connect() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(original.evidence_id)),
            )
        before = session._context_preparation
        # The frozen packet already contains this support reference. Revocation
        # invalidates that exact issued fact, so the native session must fail closed.
        with pytest.raises(RetrievalHandleError, match="unresolvable issued handle"):
            session.turn()
        assert session._context_preparation is before
        assert question.entry_id in session.retained_state_entry_handles
        assert not app.object_states.lookup_answers(
            tenant,
            request.principal,
            request.context.snapshot,
            QUESTION,
            object_ids=(selected.object_id,),
        )
        with app.database_scope.connect() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments='{}'::text[] "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(original.evidence_id)),
            )
        restored = session.turn()
        assert question.entry_id in {
            entry.entry.token for value in restored.object_local_states for entry in value.entries
        }
        return
    fast = session.turn()
    assert len(cold) == 1, "retaining a freshly authorized question rebuilt cold State"
    delivered = [entry for value in fast.object_local_states for entry in value.entries]
    assert (
        next(entry for entry in delivered if entry.entry.token == question.entry_id).statement
        == question.statement
    )
    prepared = session._context_preparation[1]
    with app.database_scope.publication(repeatable_read=True):
        fresh = loop.prepare_identity_context(session.request())
        assert prepared.turn == fresh.turn
        assert prepared.state.object_state_snapshot == fresh.state.object_state_snapshot
        removed = prepared.request.model_copy(
            update={
                "retained_state_entry_handles": tuple(
                    handle
                    for handle in prepared.request.retained_state_entry_handles
                    if handle.token != question.entry_id
                )
            }
        )
        assert (
            loop.advance_identity_context(
                removed,
                replace(
                    prepared,
                    transaction=app.database_scope.publication_token,
                ),
            )
            is None
        )
