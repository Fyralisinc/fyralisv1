"""One freshly authorized preparation serves a shared Goal tool operation."""

import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from fyralis.app.shared_identity_batch import _BatchSession
from fyralis.foundation import ObjectId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalStaleSnapshot
from fyralis.semantic_loop.api import PreparedGoalLookupResult
from fyralis.semantic_loop.goals import GoalLookupCall
from tests.goals.test_goal_lookup_runtime import PagesThenWrite, revocable_support, seeded


def _count_preparations(loop):
    original = loop._preview_identity_state
    calls = []

    def prepare(request):
        calls.append(request)
        return original(request)

    loop._preview_identity_state = prepare
    return calls


def _session(app, request):
    exposure = app.retrieval.expose(request.tenant_id, request.principal, request.context)
    sources = tuple(
        item.evidence_id
        for item in exposure.evidence
        if item.handle in request.context.trigger.evidence_handles
    )
    session = _BatchSession(
        SimpleNamespace(app=app, measure=lambda _: nullcontext()),
        request.principal,
        sources,
        "shared-goal-test",
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=request.context.snapshot.scope_id,
            trigger_evidence_ids=sources,
            object_ids=request.direct_state_object_ids,
        ),
        request.context.snapshot,
        {
            "lookups": {},
            "searches": [item.model_dump(mode="json") for item in request.prior_searches],
            "recovery": {
                "goal_lookups": [
                    item.model_dump(mode="json") for item in request.prior_goal_lookups
                ]
            },
        },
        initial_context=request.context,
    )
    session.request = lambda: request.model_copy(
        update={"prior_goal_lookups": session.goal_lookups}
    )
    return session


def test_shared_goal_page_refreshes_from_one_preparation_and_replays_exactly(connection_factory):
    app, request = seeded(connection_factory, PagesThenWrite())
    owner = next(o.handle for o in request.context.resolved_objects if o.canonical_name == "Rook")
    reads = _count_preparations(app.semantic_loop)
    session = _session(app, request)
    saved = []
    session.save_recovery = lambda: saved.append(session.goal_lookups)
    result = session.lookup_goals(GoalLookupCall(owner=owner, limit=20).model_dump(mode="json"))
    assert isinstance(result, PreparedGoalLookupResult)
    assert len(reads) == 1
    assert len(saved) == len(saved[0]) == 1
    assert len(result.result["goals"]) == 20
    assert session._issued_turn_evidence_handles == result.turn.model_evidence_handles
    assert session._issued_lookup_context == (
        request.context.snapshot,
        request.direct_state_object_ids,
        len(request.prior_searches),
    )
    restored = session.request()
    _, independently_refreshed = app.semantic_loop.prepare_identity_turn(restored)
    assert independently_refreshed == result.turn
    assert restored.prior_goal_lookups == saved[0]
    assert len(reads) == 2  # A different tool operation always authorizes again.


def test_visible_goal_support_can_be_read_without_broad_context_refresh(connection_factory):
    app, request = seeded(connection_factory, PagesThenWrite())
    request, revoke = revocable_support(app, request)
    session = _session(app, request)
    turn = session.turn()
    goal = next(item for item in turn.goals if "milestone 00" in item.desired_state)
    support = goal.basis_evidence[0]
    assert support not in session._issued_turn_evidence_handles
    original = app.semantic_loop._preview_identity_state
    app.semantic_loop._preview_identity_state = lambda _: pytest.fail("broad context prepared")
    try:
        assert "milestone 00" in session.read_evidence_contents((support.token,))[support.token]
        with pytest.raises(ValueError, match="issued handles"):
            session.read_evidence_contents(("h_unissued",))
        revoke()
        with pytest.raises(RetrievalStaleSnapshot):
            session.read_evidence_contents((support.token,))
    finally:
        app.semantic_loop._preview_identity_state = original


@pytest.mark.parametrize("roundtrips", [1, 3])
def test_goal_lookup_json_support_does_not_break_later_evidence_reads(
    connection_factory, roundtrips
):
    app, request = seeded(connection_factory, PagesThenWrite())
    session = _session(app, request)
    session.save_recovery = lambda: None
    turn = session.turn()
    trigger = turn.context.trigger.evidence_handles[0].token
    owner = next(o.handle for o in turn.context.resolved_objects if o.canonical_name == "Rook")
    page = session.lookup_goals(GoalLookupCall(owner=owner, limit=20).model_dump(mode="json"))
    wire = page.result
    for _ in range(roundtrips):
        wire = json.loads(json.dumps(wire))
    support = wire["goals"][0]["basis_evidence"][0]
    assert support["kind"] == "evidence"
    assert session.read_evidence_contents((trigger,))[trigger]
    assert session.read_evidence_contents((support["token"],))[support["token"]]


def test_replaced_preview_retains_committed_goal_reads(connection_factory):
    app, request = seeded(connection_factory, PagesThenWrite())
    owner = next(o.handle for o in request.context.resolved_objects if o.canonical_name == "Rook")
    session = _session(app, request)
    session.save_recovery = lambda: None
    session.lookup_goals(GoalLookupCall(owner=owner, limit=20).model_dump(mode="json"))
    committed = session.goal_lookups[0]
    preview = committed.model_copy(
        update={
            "snapshot": committed.snapshot.model_copy(
                update={"object_ids": (ObjectId("rolled-back-preview"),), "owner_object_ids": ()}
            )
        }
    )
    later = committed.model_copy(update={"ordinal": 3})
    session.goal_lookups = (committed, preview.model_copy(update={"ordinal": 2}), later)
    assert session._committed_goal_lookups() == (committed,)


def test_shared_independent_goal_batch_matches_sequential_pages_in_one_preparation(
    connection_factory,
):
    app, request = seeded(connection_factory, PagesThenWrite())
    initial = app.semantic_loop.preview_identity_turn(request)
    handles = {o.canonical_name: o.handle for o in initial.context.resolved_objects}
    calls = (
        GoalLookupCall(owner=handles["Rook"], limit=20),
        GoalLookupCall(objects=(handles["Atlas"],), limit=10),
        GoalLookupCall(goal=initial.goals[0].handle, limit=2),
    )
    expected_results = []
    sequential = request
    for call in calls:
        sequential, _, result = app.semantic_loop.lookup_goals(
            sequential, call.model_dump(mode="json")
        )
        expected_results.append(result.result)
    reads = _count_preparations(app.semantic_loop)
    batched, receipts, result = app.semantic_loop.lookup_goals(
        request, {"queries": [call.model_dump(mode="json") for call in calls]}
    )
    assert len(reads) == 1
    assert result.result == {"results": expected_results}
    assert receipts == sequential.prior_goal_lookups
    assert batched == sequential
    _, expected_turn = app.semantic_loop.prepare_identity_turn(sequential)
    assert result.turn == expected_turn


def test_shared_goal_batch_failure_delivers_and_records_no_partial_receipt(connection_factory):
    app, request = seeded(connection_factory, PagesThenWrite())
    owner = next(o.handle for o in request.context.resolved_objects if o.canonical_name == "Rook")
    session = _session(app, request)
    session.save_recovery = lambda: pytest.fail("failed batch cannot record partial receipts")
    first = GoalLookupCall(owner=owner, limit=20).model_dump(mode="json")
    invalid = GoalLookupCall(owner=owner.model_copy(update={"token": "h_not_issued"}))
    with pytest.raises(ValueError, match="scope_not_issued"):
        session.lookup_goals({"queries": [first, invalid.model_dump(mode="json")]})
    assert session.goal_lookups == ()
    assert session._issued_turn_evidence_handles == ()
    assert session._issued_lookup_context is None
    saved = []
    session.save_recovery = lambda: saved.append(session.goal_lookups)
    assert "remaining_lookups" not in session.lookup_goals(first).result
    assert len(saved[0]) == 1


def test_shared_goal_delivery_waits_for_durable_receipt_and_does_not_cache_failed_state(
    connection_factory,
):
    app, request = seeded(connection_factory, PagesThenWrite())
    owner = next(o.handle for o in request.context.resolved_objects if o.canonical_name == "Rook")
    session = _session(app, request)
    reads = _count_preparations(app.semantic_loop)

    def fail_save():
        raise RuntimeError("receipt storage unavailable")

    session.save_recovery = fail_save
    query = GoalLookupCall(owner=owner, limit=20).model_dump(mode="json")
    with pytest.raises(RuntimeError, match="receipt storage unavailable"):
        session.lookup_goals(query)
    assert session.goal_lookups == ()
    assert session.retained_state_entry_handles == []
    assert session._issued_turn_evidence_handles == ()
    assert session._issued_lookup_context is None
    session.save_recovery = lambda: None
    session.lookup_goals(query)
    assert len(reads) == 2
    assert len(session.goal_lookups) == 1


def test_shared_goal_next_operation_reauthorizes_previously_read_support(connection_factory):
    app, request = seeded(connection_factory, PagesThenWrite())
    request, revoke = revocable_support(app, request)
    owner = next(o.handle for o in request.context.resolved_objects if o.canonical_name == "Rook")
    query = GoalLookupCall(owner=owner, limit=20).model_dump(mode="json")
    request, _, _ = app.semantic_loop.lookup_goals(request, query)
    revoke()
    with pytest.raises(RetrievalStaleSnapshot, match="entitlement version changed"):
        app.semantic_loop.lookup_goals(request, query)


@pytest.mark.parametrize("payload", [{"queries": []}, {"queries": [{}], "owner": None}])
def test_shared_goal_batch_rejects_invalid_envelope_before_preparation(payload):
    from fyralis.semantic_loop.runtime import SemanticLoop

    loop = SimpleNamespace(
        _preview_identity_state=lambda _: pytest.fail("invalid envelope"),
        check_goal_lookup=SemanticLoop.check_goal_lookup,
    )
    with pytest.raises(ValueError, match="requires_nonempty"):
        SemanticLoop.prepare_goal_lookup(loop, SimpleNamespace(prior_goal_lookups=()), payload)


def test_shared_goal_queries_can_exceed_eight_and_recover(connection_factory):
    app, request = seeded(connection_factory, PagesThenWrite())
    owner = next(o.handle for o in request.context.resolved_objects if o.canonical_name == "Rook")
    query = GoalLookupCall(owner=owner, limit=1).model_dump(mode="json")
    first, receipts, _ = app.semantic_loop.lookup_goals(request, {"queries": [query] * 8})
    assert len(receipts) == 8
    second, receipts2, result = app.semantic_loop.lookup_goals(first, query)
    assert len(second.prior_goal_lookups) == 9 and receipts2[0].ordinal == 9
    assert "remaining_lookups" not in result.result
    second = type(second).model_validate_json(second.model_dump_json())
    _, restored = app.semantic_loop.prepare_identity_turn(second)
    assert restored == result.turn


def test_nine_independent_goal_queries_share_one_preparation(connection_factory):
    app, request = seeded(connection_factory, PagesThenWrite())
    owner = next(o.handle for o in request.context.resolved_objects if o.canonical_name == "Rook")
    query = GoalLookupCall(owner=owner, limit=1).model_dump(mode="json")
    reads = _count_preparations(app.semantic_loop)
    updated, receipts, result = app.semantic_loop.lookup_goals(request, {"queries": [query] * 9})
    assert len(reads) == 1
    assert len(result.result["results"]) == 9
    assert [receipt.ordinal for receipt in receipts] == list(range(1, 10))
    assert updated.prior_goal_lookups == receipts
    updated = type(updated).model_validate_json(updated.model_dump_json())
    _, restored = app.semantic_loop.prepare_identity_turn(updated)
    assert restored == result.turn


def test_prepared_goal_pages_match_fresh_pages_without_rebuilding_state(connection_factory):
    app, request = seeded(connection_factory, PagesThenWrite())
    owner = next(o.handle for o in request.context.resolved_objects if o.canonical_name == "Rook")
    query = GoalLookupCall(owner=owner, limit=20).model_dump(mode="json")
    with app.database_scope.publication(repeatable_read=True):
        prepared = app.semantic_loop.prepare_identity_context(request)
        reads = _count_preparations(app.semantic_loop)
        original_receipts = prepared.state.goal_lookups
        updated, receipts, result = app.semantic_loop.prepare_goal_lookup(
            prepared.request, query, prepared=prepared
        )
        assert reads == []
        assert prepared.state.goal_lookups == original_receipts
        assert len(receipts) == 1 and len(result.result["goals"]) == 20
        fresh_request, fresh_receipts, fresh = app.semantic_loop.lookup_goals(
            prepared.request, query
        )
        assert updated.request == fresh_request
        assert receipts == fresh_receipts and result == fresh
        cursor = result.result["next_cursor"]
        next_query = GoalLookupCall(owner=owner, cursor=cursor, limit=20).model_dump(mode="json")
        before = len(reads)
        updated2, _, page2 = app.semantic_loop.prepare_goal_lookup(
            updated.request, next_query, prepared=updated
        )
        assert len(reads) == before
        assert updated2.request.prior_goal_lookups[:1] == receipts
        assert page2.result["goals"]
    with pytest.raises(ValueError, match="prepared_context_scope_changed"):
        app.semantic_loop.prepare_goal_lookup(updated2.request, query, prepared=updated2)


def test_staged_provider_retains_its_separate_model_round_allowance(connection_factory):
    from fyralis.semantic_loop import RunCapability, SemanticRunRequest

    app, request = seeded(connection_factory, PagesThenWrite())
    owner = next(o.handle for o in request.context.resolved_objects if o.canonical_name == "Rook")
    call = GoalLookupCall(owner=owner, limit=1)
    state = app.semantic_loop._preview_identity_state(request)
    state.goal_lookups = tuple(SimpleNamespace(attempt_number=i, call=call) for i in range(8))
    with pytest.raises(ValueError, match="goal_lookup_budget_exhausted"):
        app.semantic_loop._lookup_goals(request, None, state, 9, call)
    # Removing a count guard must not remove the capability boundary on restored input.
    first, _, _ = app.semantic_loop.lookup_goals(request, call.model_dump(mode="json"))
    raw = first.model_dump(mode="json")
    raw["capabilities"] = [c for c in raw["capabilities"] if c != RunCapability.GOAL.value]
    with pytest.raises(ValueError, match="requires Goal capability"):
        SemanticRunRequest.model_validate_json(json.dumps(raw))


def test_goal_reads_before_resolution_reuse_state_across_operations(
    connection_factory, monkeypatch
):
    import fyralis.semantic_loop.runtime as runtime

    app, request = seeded(connection_factory, PagesThenWrite())
    session = _session(app, request)
    session.save_recovery = lambda: None
    reads = _count_preparations(app.semantic_loop)
    first = session.turn()
    owner = next(o.handle for o in first.context.resolved_objects if o.canonical_name == "Rook")
    query = GoalLookupCall(owner=owner, limit=20).model_dump(mode="json")
    original = session._prepared_context
    before = original.state.goal_lookups
    # This proves the expensive selector is absent, independently of timing noise.
    with monkeypatch.context() as patch:
        patch.setattr(
            runtime, "_object_local_state_contexts", lambda *a, **k: pytest.fail("rerank")
        )
        page = session.lookup_goals(query)
        continued = session.lookup_goals({"cursor": page.result["next_cursor"]})
    assert len(reads) == 1
    assert original.state.goal_lookups == before == ()
    assert session._prepared_context.state.similarity_vectors is original.state.similarity_vectors
    fresh = app.semantic_loop.prepare_identity_context(session.request())
    assert continued.turn == fresh.turn
    assert session.turn() == fresh.turn
    assert len(reads) == 2  # Only the explicit fresh parity oracle rebuilt State.


def test_unresolved_cached_context_invalidates_on_same_count_change(connection_factory):
    app, request = seeded(connection_factory, PagesThenWrite())
    session = _session(app, request)
    session.save_recovery = lambda: None
    reads = _count_preparations(app.semantic_loop)
    session.turn()
    session.turn()
    assert len(reads) == 1
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET content=content WHERE tenant_id=%s",
            (str(request.tenant_id),),
        )
    session.turn()
    assert len(reads) == 2


def test_unresolved_cached_context_rechecks_revoked_access(connection_factory):
    app, request = seeded(connection_factory, PagesThenWrite())
    request, revoke = revocable_support(app, request)
    session = _session(app, request)
    session.save_recovery = lambda: None
    session.turn()
    revoke()
    with pytest.raises(RetrievalStaleSnapshot, match="entitlement version changed"):
        session.lookup_goals(
            GoalLookupCall(owner=request.context.resolved_objects[0].handle, limit=1).model_dump(
                mode="json"
            )
        )


def test_document_delta_keeps_search_coverage_and_catalog_scope(connection_factory):
    from fyralis.foundation import HandleKind, ObjectId
    from fyralis.retrieval import make_run_handle
    from fyralis.retrieval.types import ContextObject, ExposedObject

    app, request = seeded(connection_factory, PagesThenWrite())
    with app.database_scope.publication(repeatable_read=True):
        prepared = app.semantic_loop.prepare_identity_context(request)
        # Search support hydration can expose an Object after the last catalog
        # expansion, and attach coverage limitations. Neither is a fresh Goal query.
        extra = ExposedObject(
            object_id=ObjectId("support-only"),
            handle=make_run_handle(
                request.tenant_id, request.context.snapshot, HandleKind.OBJECT, "support-only"
            ),
        )
        prepared.state.exposure = prepared.state.exposure.model_copy(
            update={"objects": (*prepared.state.exposure.objects, extra)}
        )
        coverage = prepared.state.context.retrieval_coverage.model_copy(
            update={
                "omissions": ("State discovery: historical_evidence_budget",),
                "truncated": True,
            }
        )
        prepared.state.context = prepared.state.context.model_copy(
            update={
                "retrieval_coverage": coverage,
                "resolved_objects": (
                    *prepared.state.context.resolved_objects,
                    ContextObject(
                        handle=extra.handle,
                        kind="project",
                        canonical_name="Support only",
                        aliases=(),
                    ),
                ),
            }
        )
        old_scope = prepared.state.goal_snapshot.object_ids
        # A document can redeliver existing Objects in a different order.
        updated_request = prepared.request.model_copy(
            update={
                "context": prepared.request.context.model_copy(
                    update={
                        "resolved_objects": tuple(
                            reversed(prepared.request.context.resolved_objects)
                        ),
                    }
                ),
            }
        )
        assert updated_request.context != prepared.request.context
        updated = app.semantic_loop.advance_identity_context(updated_request, prepared)
        assert updated is not None
        assert updated.state.context.retrieval_coverage == coverage
        assert updated.state.goal_snapshot.object_ids == old_scope
        _, receipts, _ = app.semantic_loop.prepare_goal_lookup(
            updated.request,
            GoalLookupCall(goal=updated.turn.goals[0].handle, limit=1).model_dump(mode="json"),
            prepared=updated,
        )
        assert receipts[0].snapshot.object_ids == old_scope


@pytest.mark.parametrize("payload", [{"queries": []}, {"cursor": "unissued-cursor"}])
def test_bad_goal_input_precedes_even_cached_preparation(payload):
    from fyralis.semantic_loop import SemanticLoop

    session = SimpleNamespace(
        runner=SimpleNamespace(measure=lambda _: nullcontext()),
        fence=lambda: None,
        app=SimpleNamespace(
            semantic_loop=SimpleNamespace(check_goal_lookup=SemanticLoop.check_goal_lookup)
        ),
        goal_lookups=(),
    )
    # This fake has no preparation/database methods: touching one is a test failure.
    with pytest.raises(ValueError, match=r"requires_nonempty|cursor_not_issued"):
        _BatchSession.lookup_goals(session, payload)


def test_context_transaction_failure_does_not_advance_delivery(connection_factory, monkeypatch):
    from contextlib import contextmanager

    app, request = seeded(connection_factory, PagesThenWrite())
    session = _session(app, request)
    session.save_recovery = lambda: None
    publication = app.database_scope.publication

    @contextmanager
    def fail_commit(**kwargs):
        with publication(**kwargs):
            yield
            raise RuntimeError("transaction completion failed")

    with monkeypatch.context() as patch:
        patch.setattr(app.database_scope, "publication", fail_commit)
        with pytest.raises(RuntimeError, match="transaction completion failed"):
            session.turn()
    assert session._context_preparation is None
    assert session._delivered_turn is None
    assert session._issued_turn_evidence_handles == ()
    assert session.retained_state_entry_handles == []
    session.turn()
    assert session._context_preparation is not None
