"""Every Goal lookup entry point meters real native reads, including bounded replay."""

from datetime import UTC, datetime, timedelta

import pytest

from fyralis.foundation.pursuit_allowance import PursuitAllowance, PursuitDispatchDenied
from fyralis.providers.pursuit_dispatch import PursuitDispatch, pursuit_dispatch
from fyralis.semantic_loop import (
    GoalLookupCall,
    NoChangeCall,
    SemanticDisposition,
    SemanticTurnResponse,
)
from tests.goals.test_goal_runtime import prepare, request_for


def metered_scope(tool_limit=1):
    reserved = {"model": set(), "tool": set()}

    def reserve(key, kind):
        if key not in reserved[kind] and kind == "tool" and len(reserved[kind]) >= tool_limit:
            raise PursuitDispatchDenied("Native tool cap reached", reason="tool_limit")
        reserved[kind].add(key)

    scope = PursuitDispatch(
        "synthetic-goal-lookup",
        reserve,
        lambda *args, **kwargs: None,
        lambda: PursuitAllowance(
            model_limit=20,
            tool_limit=tool_limit,
            deadline=datetime.now(UTC) + timedelta(minutes=5),
            model_calls=len(reserved["model"]),
            tool_calls=len(reserved["tool"]),
        ),
        True,
    )
    return scope, reserved


class LookupThenDone:
    def __init__(self, *, second_owner=None):
        self.requests = []
        self.second_owner = second_owner

    def deliberate(self, request):
        self.requests.append(request)
        owners = {item.canonical_name: item.handle for item in request.context.resolved_objects}
        count = len(request.goal_lookup_results)
        if count == 0 or (count == 1 and self.second_owner is not None):
            owner = "Rook" if count == 0 else self.second_owner
            return SemanticTurnResponse(calls=(GoalLookupCall(owner=owners[owner]),))
        return SemanticTurnResponse(calls=(NoChangeCall(reason="Native Goal read complete."),))


def test_shared_goal_lookup_uses_validated_payload_identity_and_native_cap(
    connection_factory, monkeypatch
):
    app, tenant, viewer, owner, atlas = prepare(connection_factory, LookupThenDone())
    request = request_for(app, tenant, viewer, owner, atlas, "shared-meter")
    owners = {item.canonical_name: item.handle for item in request.context.resolved_objects}
    reads = []
    load_page = app.goals.load_page

    def read(*args, **kwargs):
        reads.append(kwargs)
        return load_page(*args, **kwargs)

    monkeypatch.setattr(app.goals, "load_page", read)
    scope, reserved = metered_scope()
    payload = GoalLookupCall(owner=owners["Rook"]).model_dump(mode="json")
    with pursuit_dispatch(scope):
        first = app.semantic_loop.lookup_goals(request, payload)
        repeated = app.semantic_loop.lookup_goals(request, payload)
        assert first == repeated and first[1]["complete"]
        assert len(reserved["tool"]) == 1
        before = len(reads)
        with pytest.raises(PursuitDispatchDenied) as stopped:
            app.semantic_loop.lookup_goals(
                request, GoalLookupCall(owner=owners["Atlas"]).model_dump(mode="json")
            )
        assert stopped.value.reason == "tool_limit" and len(reads) == before
    assert not reserved["model"]


def test_journaled_goal_lookup_is_metered_and_terminal_replay_is_free(connection_factory):
    model = LookupThenDone()
    app, tenant, viewer, owner, atlas = prepare(connection_factory, model)
    request = request_for(app, tenant, viewer, owner, atlas, "journal-meter")
    scope, reserved = metered_scope()
    with pursuit_dispatch(scope):
        result = app.semantic_loop.run(request)
        assert result.disposition == SemanticDisposition.COMPLETED_NO_CHANGE, result.error_code
        assert len(reserved["tool"]) == 1 and len(reserved["model"]) == 2
        replay = app.semantic_loop.run(request)
        assert replay.replayed and len(model.requests) == 2
        assert len(reserved["tool"]) == 1 and len(reserved["model"]) == 2


def test_journaled_goal_lookup_denial_keeps_native_reason_and_first_receipt(connection_factory):
    model = LookupThenDone(second_owner="Atlas")
    app, tenant, viewer, owner, atlas = prepare(connection_factory, model)
    request = request_for(app, tenant, viewer, owner, atlas, "journal-cap")
    scope, reserved = metered_scope()
    with pursuit_dispatch(scope), pytest.raises(PursuitDispatchDenied) as stopped:
        app.semantic_loop.run(request)
    assert stopped.value.reason == "tool_limit"
    assert len(reserved["tool"]) == 1 and len(model.requests) == 2
    with connection_factory() as conn:
        row = conn.execute(
            "SELECT goal_lookups FROM semantic_runs.runs WHERE tenant_id=%s AND semantic_run_id=%s",
            (str(tenant), str(request.semantic_run_id)),
        ).fetchone()
    assert len(row[0]) == 1
