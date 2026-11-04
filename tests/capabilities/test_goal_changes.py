"""The shared Next/Outcome change fence must use full capability receipt authority."""

import json

import pytest

from fyralis.answering import GoalNextConflict
from fyralis.app.goal_next_acceptance import fence_next, next_change_ids
from fyralis.semantic_loop import state_access_scope_digest
from tests.goals.test_goal_next_maintenance import focus
from tests.goals.test_goal_next_maintenance import maintained as maintained


def test_next_reads_and_acceptance_fence_distinguish_hidden_and_visible_capability_changes(
    maintained, monkeypatch
):
    app, model, viewer, goal = maintained
    assert app.goal_gap_worker.run_once(viewer).next_processed == 1
    run_id = focus(app, viewer, goal).latest_next.run_id
    row = app.goal_next._store.get(viewer, run_id=run_id)
    assert row is not None
    result = app.goal_next._store.released(row)
    before = len(model.requests)
    with app.connect() as connection:
        connection.execute(
            "INSERT INTO semantic_runs.goal_gap_changes "
            "(tenant_id,producer_key,event_kind,access_scope_digest,watch_keys,object_ids) "
            "VALUES(%s,'learning.capability:controlled','learning_capability',%s,%s::jsonb,%s)",
            (
                str(viewer.tenant_id),
                state_access_scope_digest(viewer),
                json.dumps([{"kind": "object", "key": str(goal.owner_object_id)}]),
                [str(goal.owner_object_id)],
            ),
        )
    # No such publication is authorized. Its private/unknown existence must not stale Next.
    with app.connect() as connection:
        assert not next_change_ids(connection, viewer, result, capability_reader=app.capabilities)
    assert app.goal_next.read(viewer, goal.goal_id, row["run_id"]).freshness == "current"
    calls = []

    def authorized(principal, publication_id):
        assert principal == viewer and publication_id == "controlled"
        calls.append(publication_id)

    monkeypatch.setattr(app.capabilities, "authorize_publication", authorized)
    with app.connect() as connection:
        assert next_change_ids(connection, viewer, result, capability_reader=app.capabilities)
    assert app.goal_next.read(viewer, goal.goal_id, row["run_id"]).freshness == "historical"
    with (
        pytest.raises(GoalNextConflict, match="Next input changed"),
        app.connect() as connection,
        connection.transaction(),
    ):
        connection.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
        fence_next(connection, viewer, result, capability_reader=app.capabilities)
    assert calls and len(model.requests) == before
