"""Native cache/Goal reads with synthetic company data and zero model decisions."""

import copy
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

import fyralis.semantic_loop.runtime as semantic_runtime
from fyralis.app.shared_identity_batch import _BatchSession
from fyralis.foundation import RunId, SourceInstanceId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalStaleSnapshot
from fyralis.semantic_loop import (
    InlineSearchQuestions,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.goals import GoalLookupCall
from tests.goals.test_goal_lookup_runtime import PagesThenWrite, revocable_support, seeded
from tests.retrieval.conftest import register_object
from tests.support.retrieval_document_retrieval import _entitlement, _ledger


def session_for(app, request):
    exposure = app.retrieval.expose(request.tenant_id, request.principal, request.context)
    sources = tuple(
        item.evidence_id
        for item in exposure.evidence
        if item.handle in request.context.trigger.evidence_handles
    )
    runner = SimpleNamespace(
        app=app,
        config=request.config,
        identity_selectors=False,
        execution_mode="native",
        sessions=SimpleNamespace(record_search=lambda *a: None),
    )
    session = _BatchSession(
        runner,
        request.principal,
        sources,
        "native-context-reuse",
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=request.semantic_run_id,
            trigger_evidence_ids=sources,
            object_ids=request.direct_state_object_ids,
        ),
        request.context.snapshot,
        {"lookups": {}, "searches": [], "recovery": {}},
        initial_context=request.context,
    )
    # Isolate cache advancement from batch setup. Atomic native publication tests
    # separately exercise the real batch/session persistence and cold replay.
    session.save_recovery = lambda: None
    return session


def count_preparations(loop, monkeypatch):
    original = loop._preview_identity_state
    calls = []

    def counted(request):
        calls.append(request)
        return original(request)

    monkeypatch.setattr(loop, "_preview_identity_state", counted)
    return calls


def owner_query(turn, **kwargs):
    owner = next(o.handle for o in turn.context.resolved_objects if o.canonical_name == "Rook")
    return GoalLookupCall(owner=owner, limit=20, **kwargs).model_dump(mode="json")


def test_unchanged_shared_turns_reuse_preparation_and_match_fresh_context(
    connection_factory,
    monkeypatch,
):
    model = PagesThenWrite()
    app, request = seeded(connection_factory, model)
    session = session_for(app, request)
    reads = count_preparations(app.semantic_loop, monkeypatch)
    first = session.turn()
    assert session.turn() == first
    assert len(reads) == 1
    fresh = app.semantic_loop.preview_identity_turn(
        session.request(), retain_issued_state_entries=True
    )
    assert fresh == first
    assert session.turn() == fresh
    assert len(reads) == 2  # Only the explicitly fresh parity oracle adds a build.
    assert model.requests == []


def test_goal_pages_and_refresh_reuse_state_without_mutating_cached_input(
    connection_factory,
    monkeypatch,
):
    model = PagesThenWrite()
    app, request = seeded(connection_factory, model)
    session = session_for(app, request)
    reads = count_preparations(app.semantic_loop, monkeypatch)
    first = session.turn()
    before = session._context_preparation[1]
    original = copy.deepcopy(before.state)
    with monkeypatch.context() as patch:
        patch.setattr(
            semantic_runtime,
            "_object_local_state_contexts",
            lambda *a, **k: pytest.fail("unchanged State was reranked for a Goal-only read"),
        )
        page = session.lookup_goals(owner_query(first))
        assert len(page["goals"]) == 20 and page["next_cursor"]
        second = session.lookup_goals(owner_query(first, cursor=page["next_cursor"]))
        refreshed = session.turn()
    assert second["goals"] and second["next_cursor"] is None
    assert before.state == original
    assert len(session.goal_lookups) == 2 and len(reads) == 1
    fresh = app.semantic_loop.preview_identity_turn(
        session.request(), retain_issued_state_entries=True
    )
    assert refreshed == fresh
    assert len(reads) == 2
    assert model.requests == []


def test_compatible_search_advances_without_rebuilding_initial_state(
    connection_factory,
    monkeypatch,
):
    model = PagesThenWrite()
    app, request = seeded(connection_factory, model)
    session = session_for(app, request)
    reads = count_preparations(app.semantic_loop, monkeypatch)
    first = session.turn()
    session.lookup_goals(owner_query(first))
    retained = session.retained_state_entry_handles.copy()
    receipts = session.goal_lookups
    session.search(
        InlineSearchQuestions(questions=("Atlas launch declaration",)),
        initially_visible_evidence_handles=first.model_evidence_handles,
    )
    refreshed = session.turn()
    assert len(refreshed.search_results) == 1
    assert len(reads) == 1
    assert session.goal_lookups == receipts
    assert session.retained_state_entry_handles == retained
    restored = session.request()
    assert restored.prior_searches == tuple(session.searches)
    assert restored.prior_goal_lookups == receipts
    assert restored.principal == request.principal
    assert restored.config == request.config
    assert refreshed == app.semantic_loop.preview_identity_turn(
        restored, retain_issued_state_entries=True
    )
    assert len(reads) == 2  # Only the explicit fresh parity oracle prepares again.
    assert model.requests == []


def test_changed_context_recipe_preserves_search_goal_state_and_current_coverage(
    connection_factory,
    monkeypatch,
):
    model = PagesThenWrite()
    app, request = seeded(connection_factory, model)
    with app.semantic_loop.conversation(request) as conversation:
        turn = conversation.turn.request
        atlas = next(o.handle for o in turn.context.resolved_objects if o.canonical_name == "Atlas")
        conversation.accept(
            SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=atlas,
                        add=(
                            StateEntryAdd(
                                dimension="legal approval",
                                statement="Atlas legal approval is complete.",
                                basis_evidence_handles=turn.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        )
        assert conversation.turn is None
        assert conversation.outcome.object_state_receipt is not None
    source = (
        app.retrieval.expose(request.tenant_id, request.principal, request.context)
        .evidence[0]
        .evidence_id
    )
    context = app.retrieval.bootstrap(
        request.tenant_id,
        request.principal,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("changed-context-recipe"),
            trigger_evidence_id=source,
        ),
    )
    request = request.model_copy(
        update={
            "context": context,
            "semantic_run_id": context.snapshot.scope_id,
        }
    )
    session = session_for(app, request)
    reads = count_preparations(app.semantic_loop, monkeypatch)
    first = session.turn()
    assert session.retained_state_entry_handles
    session.lookup_goals(owner_query(first))
    session.search(
        InlineSearchQuestions(questions=("Atlas launch declaration",)),
        initially_visible_evidence_handles=first.model_evidence_handles,
    )
    session.turn()
    baseline = session.request()
    retained = session.retained_state_entry_handles.copy()
    goal_scope = session._context_preparation[1].state.goal_snapshot.object_ids
    before = len(reads)
    # Reordering unchanged records preserves the recipe's meaning, but its exact
    # current order must match a fresh projection, including after Search/Goal reads.
    session._bootstrap_context = session._bootstrap_context.model_copy(
        update={"resolved_objects": tuple(reversed(session._bootstrap_context.resolved_objects))}
    )
    assert session.request() != baseline
    refreshed = session.turn()
    current = session.request()
    assert len(reads) == before
    assert current.prior_searches == baseline.prior_searches
    assert current.prior_goal_lookups == baseline.prior_goal_lookups
    assert current.context.retrieval_coverage == baseline.context.retrieval_coverage
    assert session.retained_state_entry_handles == retained
    assert session._context_preparation[1].state.goal_snapshot.object_ids == goal_scope
    assert refreshed == app.semantic_loop.preview_identity_turn(
        current, retain_issued_state_entries=True
    )
    assert model.requests == []


@pytest.mark.parametrize(
    "changed_field",
    ["visible_evidence", "resolved_objects", "source_context"],
)
def test_same_member_metadata_change_rebuilds_and_matches_fresh_turn(
    connection_factory,
    monkeypatch,
    changed_field,
):
    app, request = seeded(connection_factory, PagesThenWrite())
    session = session_for(app, request)
    reads = count_preparations(app.semantic_loop, monkeypatch)
    first = session.turn()
    before = session._context_preparation
    old = getattr(session._bootstrap_context, changed_field)
    if changed_field == "visible_evidence":
        metadata = {"quality_flags": (*old[0].quality_flags, "changed fixture metadata")}
    elif changed_field == "resolved_objects":
        metadata = {"aliases": (*old[0].aliases, "Changed fixture alias")}
    else:
        metadata = {"authority_notes": "Changed fixture source authority notes"}
    session._bootstrap_context = session._bootstrap_context.model_copy(
        update={
            changed_field: (old[0].model_copy(update=metadata), *old[1:]),
        }
    )
    refreshed = session.turn()
    assert len(reads) == 2
    assert refreshed != first
    assert session._context_preparation is not before
    assert refreshed == app.semantic_loop.preview_identity_turn(
        session.request(),
        retain_issued_state_entries=True,
    )
    assert len(reads) == 3  # Only the explicit fresh parity oracle adds this build.


def test_same_count_canonical_edit_forces_fresh_preparation(connection_factory, monkeypatch):
    app, request = seeded(connection_factory, PagesThenWrite())
    session = session_for(app, request)
    reads = count_preparations(app.semantic_loop, monkeypatch)
    session.turn()
    with connection_factory() as connection:
        before = connection.execute("SELECT count(*) FROM objects.objects").fetchone()
        connection.execute(
            "UPDATE objects.objects SET canonical_name='Atlas revised in the synthetic fixture' "
            "WHERE canonical_name='Atlas'"
        )
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone() == before
    refreshed = session.turn()
    assert len(reads) == 2
    assert refreshed == app.semantic_loop.preview_identity_turn(
        session.request(), retain_issued_state_entries=True
    )


@pytest.mark.parametrize("new_effective_root", [False, True])
def test_explicit_read_reuses_loaded_owner_and_extends_a_new_effective_root(
    connection_factory,
    monkeypatch,
    new_effective_root,
):
    app, request = seeded(connection_factory, PagesThenWrite())
    with app.semantic_loop.conversation(request) as conversation:
        turn = conversation.turn.request
        atlas = next(o.handle for o in turn.context.resolved_objects if o.canonical_name == "Atlas")
        conversation.accept(
            SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=atlas,
                        add=(
                            StateEntryAdd(
                                dimension="legal approval",
                                statement="Atlas legal approval is complete.",
                                basis_evidence_handles=turn.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        )
        assert conversation.outcome.object_state_receipt is not None
    other = register_object(app.objects, request.tenant_id, "Other factory", "other-read-root")
    exposure = app.retrieval.expose(request.tenant_id, request.principal, request.context)
    source = exposure.evidence[0].evidence_id
    atlas_id = next(item.object_id for item in exposure.objects if item.handle == atlas)
    context = app.retrieval.bootstrap(
        request.tenant_id,
        request.principal,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("explicit-read-reuse"),
            trigger_evidence_id=source,
        ),
    )
    request = request.model_copy(
        update={
            "context": context,
            "semantic_run_id": context.snapshot.scope_id,
        }
    )
    calls = count_preparations(app.semantic_loop, monkeypatch)
    with app.database_scope.publication(repeatable_read=True):
        before = app.semantic_loop.prepare_identity_context(request)
        owner = other.object_id if new_effective_root else atlas_id
        selected = before.request.model_copy(
            update={
                "direct_state_object_ids": (owner,),
                "state_read_selections": ((source, owner),),
            }
        )
        reused = app.semantic_loop.advance_identity_context(selected, before)
        assert len(calls) == 1
        assert reused is not None and reused.turn != before.turn
        if not new_effective_root:
            read = next(
                o for o in reused.turn.object_local_states if o.state_entry_count is not None
            )
            assert read.state_entry_count == 1 and len(read.entries) == 1
            assert read.entries[0].statement == "Atlas legal approval is complete."
        fresh = app.semantic_loop.prepare_identity_context(selected)
        assert len(calls) == 2
        assert reused.turn == fresh.turn
        assert reused.state.object_state_snapshot == fresh.state.object_state_snapshot
        if new_effective_root:
            read = next(
                o for o in reused.turn.object_local_states if o.state_entry_count is not None
            )
            assert read.state_entry_count == 0 and read.entries == ()


def test_source_revocation_denies_cached_goal_receipt_and_restoration_recovers(
    connection_factory,
    monkeypatch,
):
    app, request = seeded(connection_factory, PagesThenWrite())
    request, revoke = revocable_support(app, request)
    session = session_for(app, request)
    reads = count_preparations(app.semantic_loop, monkeypatch)
    first = session.turn()
    page = session.lookup_goals(owner_query(first))
    assert any("milestone 00" in goal["desired_state"] for goal in page["goals"])
    old_cache = session._context_preparation
    old_delivery = session._delivered_turn
    revoke()
    with pytest.raises(RetrievalStaleSnapshot, match="entitlement version changed"):
        session.turn()
    assert session._context_preparation is old_cache
    assert session._delivered_turn is old_delivery
    _ledger(app.goals._connect, request.tenant_id).append_document_entitlement(
        request.tenant_id,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement(
            str(request.principal.principal_id),
            observed_at=datetime(2026, 9, 18, tzinfo=UTC),
        ),
        "restore-native-cache-support",
    )
    # Restoring access does not make an old authority snapshot current. An explicit
    # coordinator refresh renews its authority watermark, preserving knowledge cutoffs.
    with pytest.raises(RetrievalStaleSnapshot, match="entitlement version changed"):
        session.turn()
    current = app.retrieval.freeze_snapshot(
        request.tenant_id, request.principal, request.semantic_run_id
    )
    session.snapshot = session.snapshot.model_copy(
        update={
            "document_entitlement_version": current.document_entitlement_version,
        }
    )
    recovered = session.turn()
    assert len(reads) == 2
    assert any("milestone 00" in goal.desired_state for goal in recovered.goals)
    assert recovered == app.semantic_loop.preview_identity_turn(
        session.request(), retain_issued_state_entries=True
    )


@pytest.mark.parametrize("failure", ["preparation", "save", "commit"])
def test_failed_preparation_or_save_never_advances_goal_coverage_or_delivery(
    connection_factory,
    monkeypatch,
    failure,
):
    app, request = seeded(connection_factory, PagesThenWrite())
    session = session_for(app, request)
    # Query scope was delivered in the original bootstrap; this does not require
    # a preliminary cache fill and lets every failure prove the cold boundary.
    query = owner_query(request)

    def fail(*args, **kwargs):
        raise RuntimeError("injected cache operation failure")

    publication = app.database_scope.publication

    @contextmanager
    def fail_commit(**kwargs):
        with publication(**kwargs):
            yield
            raise RuntimeError("injected cache operation failure")

    with monkeypatch.context() as patch:
        if failure == "preparation":
            patch.setattr(app.semantic_loop, "_preview_identity_state", fail)
        elif failure == "save":
            patch.setattr(session, "save_recovery", fail)
        else:
            patch.setattr(app.database_scope, "publication", fail_commit)
        with pytest.raises(RuntimeError, match="injected cache operation failure"):
            session.lookup_goals(query)
    assert session._context_preparation is None
    assert session._delivered_turn is None
    assert session.goal_lookups == ()
    assert session.retained_state_entry_handles == []
    assert session._issued_source_references == set()
    corrected = session.lookup_goals(query)
    assert len(corrected["goals"]) == 20
    assert len(session.goal_lookups) == 1
    assert session.turn() == app.semantic_loop.preview_identity_turn(
        session.request(), retain_issued_state_entries=True
    )
