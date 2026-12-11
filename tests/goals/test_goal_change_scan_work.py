"""Indexed snapshot floor retains late commits and authorized change semantics."""

import pytest

from fyralis.answering import GoalNextConflict, PostgresGoalGapStore
from fyralis.app.goal_next_acceptance import check_next_changes, next_change_ids
from tests.goals.test_goal_gap_worker import insert_change
from tests.goals.test_goal_next_maintenance import focus
from tests.goals.test_goal_next_maintenance import maintained as maintained


def test_snapshot_floor_keeps_in_progress_writer_and_hides_old_or_private_changes(maintained):
    runtime, model, reader, goal = maintained
    runtime.goal_gap_worker.run_once(reader)
    run = focus(runtime, reader, goal).latest_next
    row = runtime.goal_next._store.get(reader, run_id=run.run_id)
    saved = runtime.goal_next._store.released(row)
    calls = len(model.requests)
    with runtime.connect() as history:
        old_id = insert_change(history, goal, "completed-before-snapshot")
    with runtime.connect() as late:
        writer_xid = late.execute("SELECT txid_current()").fetchone()[0]
        snapshot = PostgresGoalGapStore(runtime.connect).capture_change_snapshot()
        frozen = saved.model_copy(
            update={
                "frozen": saved.frozen.model_copy(update={"change_snapshot": snapshot}),
            }
        )
        late_id = insert_change(late, goal, "allocated-before-snapshot-committed-after")
        late.execute(
            "UPDATE semantic_runs.goal_gap_changes SET watch_keys=watch_keys||watch_keys "
            "WHERE tenant_id=%s AND change_id=%s",
            (reader.tenant_id, late_id),
        )
        with runtime.connect() as current:
            assert next_change_ids(current, reader, frozen) == ()
            floor = current.execute(
                "SELECT txid_snapshot_xmin(%s::txid_snapshot)", (snapshot,)
            ).fetchone()[0]
            assert writer_xid >= floor
        late.commit()
    with runtime.connect() as current:
        changes = next_change_ids(current, reader, frozen)
        assert changes == (late_id,) and old_id not in changes
        with pytest.raises(GoalNextConflict, match="input changed"):
            check_next_changes(current, reader, frozen)
    with runtime.connect() as current:
        current.execute(
            "UPDATE semantic_runs.goal_gap_changes SET required_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND change_id=%s",
            (reader.tenant_id, late_id),
        )
    with runtime.connect() as current:
        assert next_change_ids(current, reader, frozen) == ()
    with runtime.connect() as current:
        current.execute(
            "UPDATE semantic_runs.goal_gap_changes SET required_compartments='{}' "
            "WHERE tenant_id=%s AND change_id=%s",
            (reader.tenant_id, late_id),
        )
    with runtime.connect() as current:
        assert next_change_ids(current, reader, frozen) == (late_id,)
    assert len(model.requests) == calls
    with runtime.connect() as history:
        history.execute(
            """
            INSERT INTO semantic_runs.goal_gap_changes (tenant_id,producer_key,watch_keys)
            SELECT tenant_id,'overflow-'||n,watch_keys
            FROM semantic_runs.goal_gap_changes CROSS JOIN generate_series(1,1025) AS n
            WHERE tenant_id=%s AND change_id=%s
            """,
            (reader.tenant_id, late_id),
        )
    with runtime.connect() as current:
        with pytest.raises(GoalNextConflict, match="exceeds its bound"):
            next_change_ids(current, reader, frozen)
        assert current.execute("SELECT 1").fetchone() == (1,)
