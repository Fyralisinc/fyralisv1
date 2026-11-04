"""Current-intent filters survive native decoding, frozen reads and durable recovery."""

import json

import pytest
from pydantic import ValidationError

from fyralis.providers.goal_wire import lookup_schema, parse_lookup
from fyralis.semantic_loop import NoChangeCall, SemanticTurnResponse
from fyralis.semantic_loop.goal_admission import goal_handle
from fyralis.semantic_loop.goal_lookup import (
    GoalLookupReceipt,
    goal_lookup_result,
    lookup_goal_page,
    merge_goal_lookup,
    verify_goal_lookup,
)
from fyralis.semantic_loop.goals import GoalLookupCall, GoalOperation, goal_digest
from tests.goals.test_goal_lookup_runtime import revocable_support, seeded
from tests.goals.test_goal_runtime import request_for
from tests.providers.test_goal_reconciliation import request as wire_request


def test_optional_filters_preserve_historical_unfiltered_wire_and_digest():
    request = wire_request(existing=True)
    old = {
        "tool": "lookup_goals",
        "owner": request.object_catalog[0].object.model_dump(mode="json"),
        "objects": [],
        "goal": None,
        "cursor": None,
        "limit": 16,
    }
    call = GoalLookupCall.model_validate_json(json.dumps(old))
    assert call.model_dump(mode="json") == old
    assert goal_digest(call.model_dump(mode="json")) == goal_digest(old)
    assert (
        GoalLookupCall.model_validate_json(
            json.dumps({**old, "query": "", "status": None})
        ).model_dump(mode="json")
        == old
    )
    wire = {
        "owner": request.object_catalog[0].object.token,
        "objects": [],
        "goal": None,
        "cursor": None,
        "limit": 16,
    }
    assert parse_lookup(request, wire) == call
    current = parse_lookup(request, {**wire, "status": "active", "query": "verification key"})
    assert current.status == "active" and current.query == "verification key"
    assert "status" not in lookup_schema(request)["required"]
    with pytest.raises(ValidationError, match="history lookup"):
        GoalLookupCall(goal=request.goals[0].handle, status="active")
    with pytest.raises(ValidationError):
        parse_lookup(request, {**wire, "status": "retired"})
    with pytest.raises(ValidationError):
        parse_lookup(request, {**wire, "query": "x" * 513})


def archived(connect, provider):
    app, request = seeded(connect, provider)
    exposure = app.retrieval.expose(request.tenant_id, request.principal, request.context)
    heads = app.goals.load(
        request.tenant_id,
        request.principal,
        request.context.snapshot,
        object_ids=tuple(o.object_id for o in exposure.objects),
    ).goals
    # Convert the first 32 heads into actual invalidated history; keep the final
    # three current. Opaque ordering hides all three behind the normal first page.
    app.journal.begin_or_load(request)
    app.goals.apply(
        request.tenant_id,
        request.semantic_run_id,
        request.principal,
        tuple(
            GoalOperation(
                goal_id=v.goal_id,
                operation="close",
                ordinal=i + 1,
                expected_version=1,
                owner_object_id=v.owner_object_id,
                desired_state=v.desired_state,
                status="closed",
                close_reason="invalidated",
                grounded_object_ids=v.grounded_object_ids,
                operation_evidence_ids=v.supporting_evidence_ids,
                supporting_evidence_ids=v.supporting_evidence_ids,
                reason="Retire extraction, keep history.",
                access_scope_digest=request.context.snapshot.access_scope_digest,
            )
            for i, v in enumerate(heads)
        ),
        expected_publication_sequence=35,
    )
    handles = {o.canonical_name: o.handle for o in request.context.resolved_objects}
    owner = next(o for o in exposure.objects if o.handle == handles["Rook"])
    atlas = next(o for o in exposure.objects if o.handle == handles["Atlas"])
    owner_record = app.objects.get(request.tenant_id, owner.object_id, request.principal)
    atlas_record = app.objects.get(request.tenant_id, atlas.object_id, request.principal)
    request = request_for(
        app, request.tenant_id, request.principal, owner_record, atlas_record, "scoped-current"
    )
    return app, request


def test_filtered_cursor_receipt_and_scoped_completeness_survive_cold_decode(connection_factory):
    app, request = archived(connection_factory, object())
    exposure = app.retrieval.expose(request.tenant_id, request.principal, request.context)
    catalog = app.goals.load(
        request.tenant_id,
        request.principal,
        request.context.snapshot,
        object_ids=tuple(o.object_id for o in exposure.objects),
    )
    owner = next(o.handle for o in request.context.resolved_objects if o.canonical_name == "Rook")
    first = lookup_goal_page(
        app.goals,
        request,
        exposure,
        catalog,
        (),
        GoalLookupCall(owner=owner, status="active", query="milestone", limit=2),
        1,
    )
    assert len(first.snapshot.goals) == 2 and first.next_cursor
    first = GoalLookupReceipt.model_validate_json(first.model_dump_json())
    verify_goal_lookup(app.goals, request, first)
    second = lookup_goal_page(
        app.goals,
        request,
        exposure,
        catalog,
        (first,),
        GoalLookupCall(cursor=first.next_cursor, query="unrelated", status="closed", limit=32),
        2,
    )
    assert second.call.status == "active" and second.call.query == "milestone"
    assert second.call.limit == 2 and len(second.snapshot.goals) == 1 and second.complete
    assert all(v.status == "active" for v in (*first.snapshot.goals, *second.snapshot.goals))
    result = goal_lookup_result(second, request, exposure)
    assert result["filters"] == {"query": "milestone", "status": "active"}
    assert result["complete"]
    assert not merge_goal_lookup(catalog, first).complete
    historical = lookup_goal_page(
        app.goals,
        request,
        exposure,
        catalog,
        (),
        GoalLookupCall(owner=owner, status="closed", query="milestone 00"),
        1,
    )
    assert (
        len(historical.snapshot.goals) == 1
        and historical.snapshot.goals[0].close_reason == "invalidated"
    )
    exact = lookup_goal_page(
        app.goals,
        request,
        exposure,
        catalog,
        (),
        GoalLookupCall(goal=goal_handle(historical.snapshot.goals[0])),
        1,
    )
    assert [v.status for v in exact.history] == ["closed", "active"]


@pytest.mark.parametrize("interrupt", [False, True])
def test_filtered_runtime_lookup_is_journaled_and_cold_replayed(connection_factory, interrupt):
    class Reader:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            if not turn.goal_lookup_results:
                owner = next(
                    o.handle for o in turn.context.resolved_objects if o.canonical_name == "Rook"
                )
                return SemanticTurnResponse(
                    calls=(
                        GoalLookupCall(owner=owner, query="milestone 34", status="active", limit=1),
                    )
                )
            assert turn.goal_lookup_results[-1]["filters"] == {
                "query": "milestone 34",
                "status": "active",
            }
            assert turn.goal_lookup_results[-1]["complete"]
            assert any(g.desired_state.endswith("34.") for g in turn.goals)
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="Relevant current counterpart found."),)
            )

    model = Reader()
    app, request = archived(connection_factory, model)
    if interrupt:
        original_record = app.journal.record_goal_lookup

        def stop(*args, **kwargs):
            original_record(*args, **kwargs)
            app.journal.record_goal_lookup = original_record
            raise RuntimeError("interrupt after filtered Goal lookup")

        app.journal.record_goal_lookup = stop
        with pytest.raises(RuntimeError, match="interrupt after filtered"):
            app.semantic_loop.run(request)
    result = app.semantic_loop.run(request)
    assert result.goal_receipt is None
    before = model.calls
    replay = app.semantic_loop.run(request)
    assert replay.replayed and model.calls == before


def test_filtered_receipt_reauthorization_rejects_withdrawn_original(connection_factory):
    app, request = seeded(connection_factory, object())
    request, revoke = revocable_support(app, request)
    exposure = app.retrieval.expose(request.tenant_id, request.principal, request.context)
    catalog = app.goals.load(
        request.tenant_id,
        request.principal,
        request.context.snapshot,
        object_ids=tuple(o.object_id for o in exposure.objects),
    )
    owner = next(o.handle for o in request.context.resolved_objects if o.canonical_name == "Rook")
    receipt = lookup_goal_page(
        app.goals,
        request,
        exposure,
        catalog,
        (),
        GoalLookupCall(owner=owner, status="active", query="milestone 00"),
        1,
    )
    assert len(receipt.snapshot.goals) == 1 and receipt.complete
    verify_goal_lookup(app.goals, request, receipt)
    revoke()
    from fyralis.semantic_loop.goals import GoalStoreConflict

    with pytest.raises(GoalStoreConflict, match="access_changed"):
        verify_goal_lookup(app.goals, request, receipt)
