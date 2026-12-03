"""Search adds real governing State while avoiding prior full-owner hydration."""

import copy
from dataclasses import replace
from types import SimpleNamespace

import pytest

from fyralis.providers import IdentityBatchLookup
from fyralis.semantic_loop import InlineSearchQuestions, RunCapability
from tests.app.test_catalog_state_lookup_flow import _seed_state
from tests.app.test_created_identity_context import _creation_scenario
from tests.app.test_shared_context_reuse import count_preparations, session_for
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object


def test_named_state_lookup_preserves_base_context_and_extends_state_without_owner_reload(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request, bootstrap, owner, _, support = _creation_scenario(connection_factory, tenant)
    other = register_object(app.objects, tenant, "Boreal", "lookup-budget-boreal")
    # Lookup issues independently authorized State metadata; the source packet
    # and its accounting remain exact while the read target grows.
    _seed_state(app, tenant, request.principal, other, support, 7)
    # Make the initial source genuinely independent of Boreal's saved facts.
    # The old source said "baseline", which correctly recalls Boreal baseline
    # facts now that assimilation no longer pre-packs only seeded owners.
    trigger = commit_evidence(
        app.evidence,
        tenant,
        source="independent-scope-root",
        item="incident",
        content="Atlas incident recovery requires action.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(app.objects, trigger, (owner,), request.principal)
    bootstrap = bootstrap.model_copy(update={"trigger_evidence_id": trigger.evidence_id})
    request = request.model_copy(
        update={
            "context": app.retrieval.bootstrap(tenant, request.principal, bootstrap),
        }
    )
    session = session_for(app, request)
    session.runner.identity_selectors = True
    session.runner.sessions = SimpleNamespace(record_lookup=lambda *a: None)
    session.fence = lambda: None  # This read fixture has no workflow lease.
    preparations = count_preparations(app.semantic_loop, monkeypatch)
    first = session.turn()
    previous = session._context_preparation[1]
    original = copy.deepcopy(previous.state)
    assert {t.object_id for t in previous.state.object_state_snapshot.targets} == {owner.object_id}
    loaded = []
    load = app.object_states.load

    def count_load(tenant_id, principal, snapshot, object_ids, **kwargs):
        loaded.append(tuple(object_ids))
        return load(tenant_id, principal, snapshot, object_ids, **kwargs)

    monkeypatch.setattr(app.object_states, "load", count_load)

    def no_bootstrap(*args, **kwargs):
        raise AssertionError("named State lookup rebuilt the base source packet")

    monkeypatch.setattr(app.retrieval, "bootstrap", no_bootstrap)
    result = session.lookup(
        IdentityBatchLookup.model_validate_json('{"sources":[{"source":"S1","names":["Boreal"]}]}')
    )
    assert [c["name"] for c in result["sources"][0]["candidates"]] == ["Boreal"]
    refreshed = session.turn()
    assert refreshed.context.budget_report == first.context.budget_report
    assert refreshed.context.visible_evidence == first.context.visible_evidence
    assert any(item.canonical_name == "Boreal" for item in refreshed.context.resolved_objects)
    assert len(preparations) == 1
    assert loaded and any(other.object_id in ids for ids in loaded)
    assert all(owner.object_id not in ids for ids in loaded)
    assert previous.state == original
    extended = session._context_preparation[1]
    assert extended.request.context == previous.request.context
    assert (
        sum(len(t.current.active_entries) for t in extended.state.object_state_snapshot.targets)
        == 10
    )
    with app.database_scope.publication(repeatable_read=True):
        selected = session.request()
        fresh = app.semantic_loop.prepare_identity_context(selected)
        assert refreshed == fresh.turn
        assert extended.state.object_state_snapshot == fresh.state.object_state_snapshot
        assert extended.request.context.budget_report == selected.context.budget_report
        assert fresh.request.context.budget_report == selected.context.budget_report


def test_search_scope_growth_matches_fresh_and_detects_old_owner_reload(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request, bootstrap, owner, _, _ = _creation_scenario(connection_factory, tenant)
    app = replace(
        app,
        normal_write_capabilities=app.normal_write_capabilities | {RunCapability.SEARCH},
    )
    other = register_object(app.objects, tenant, "Boreal", "scope-boreal")
    source = commit_evidence(
        app.evidence,
        tenant,
        source="scope-discovery",
        item="boreal-protocol",
        content="Boreal ceramic inspection protocol requires receiving approval.",
    )
    bind_objects(app.objects, source, (other,), request.principal)
    _seed_state(app, tenant, request.principal, other, source, 7)
    # Make the initial source genuinely independent of Boreal's saved facts.
    # The old source said "baseline", which correctly recalls Boreal baseline
    # facts now that assimilation no longer pre-packs only seeded owners.
    trigger = commit_evidence(
        app.evidence,
        tenant,
        source="independent-scope-root",
        item="incident",
        content="Atlas incident recovery requires action.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(app.objects, trigger, (owner,), request.principal)
    bootstrap = bootstrap.model_copy(update={"trigger_evidence_id": trigger.evidence_id})
    request = request.model_copy(
        update={
            "context": app.retrieval.bootstrap(tenant, request.principal, bootstrap),
        }
    )
    session = session_for(app, request)
    preparations = count_preparations(app.semantic_loop, monkeypatch)
    first = session.turn()
    previous = session._context_preparation[1]
    assert {target.object_id for target in previous.state.object_state_snapshot.targets} == {
        owner.object_id,
    }
    loaded = []
    load = app.object_states.load

    def count_load(tenant_id, principal, snapshot, object_ids, **kwargs):
        loaded.append(tuple(object_ids))
        return load(tenant_id, principal, snapshot, object_ids, **kwargs)

    monkeypatch.setattr(app.object_states, "load", count_load)
    session.search(
        InlineSearchQuestions(questions=("Boreal ceramic inspection protocol",)),
        initially_visible_evidence_handles=first.model_evidence_handles,
    )
    refreshed = session.turn()
    assert len(preparations) == 1
    assert any(other.object_id in ids for ids in loaded)

    def incremental_work():
        assert all(owner.object_id not in ids for ids in loaded), "prior owner was reloaded"

    incremental_work()
    extended = session._context_preparation[1]
    assert {target.object_id for target in extended.state.object_state_snapshot.targets} == {
        owner.object_id,
        other.object_id,
    }
    assert (
        sum(
            len(target.current.active_entries)
            for target in extended.state.object_state_snapshot.targets
        )
        == 10
    )
    with app.database_scope.publication(repeatable_read=True):
        selected = session.request()
        fresh = app.semantic_loop.prepare_identity_context(selected)
        assert refreshed == fresh.turn
        assert extended.state.object_state_snapshot == fresh.state.object_state_snapshot
        # Restoring the former cold load still has correct output. The work invariant must
        # independently catch it, rather than mistaking fresh/reused equality for efficiency.
        original = app.semantic_loop._load_prepared_state_targets

        def cold(request, ids, previous_snapshot, **kwargs):
            return original(request, ids, None, **kwargs)

        monkeypatch.setattr(app.semantic_loop, "_load_prepared_state_targets", cold)
        loaded.clear()
        mutation_request = selected.model_copy(
            update={
                "retained_state_entry_handles": previous.request.retained_state_entry_handles,
            }
        )
        mutation = app.semantic_loop.advance_identity_context(
            mutation_request,
            replace(previous, transaction=app.database_scope.publication_token),
        )
        assert mutation is not None and mutation.turn == fresh.turn
        with pytest.raises(AssertionError, match="prior owner was reloaded"):
            incremental_work()
