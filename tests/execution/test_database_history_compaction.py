"""Replay historical payloads through their native readers after a bounded rewrite."""

import json
from datetime import timedelta

import pytest
from psycopg.types.json import Jsonb

from fyralis.answering import PostgresGoalNextStore
from fyralis.execution import PostgresWorkStore, WorkDecision, WorkWait
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.goals.test_goal_next_core import next_core as next_core
from tests.goals.test_goal_next_core import resolve_next
from tests.product.test_goal_work_boundary_recovery import completed_approved_intervention
from tests.support.goal_work_loop import APPLY
from tests.tools.test_dispatch import NOW, P


def test_legacy_work_resumes_after_interrupted_bounded_compaction(
    connection_factory, record_property
):
    from scripts.compact_database_history import compact_history

    wait = WorkWait(
        key="owner",
        reason="human_decision",
        question="Who owns the next review?",
        expires_at=NOW + timedelta(minutes=10),
    )
    work, _, _ = service(connection_factory, [WorkDecision(kind="wait", wait=wait)])
    work_id = "history-compaction"
    submitted = work.submit(P, frame(command_id=work_id).request)
    waiting = work.tick(P, work_id)
    reply = dict(
        command_id="owner",
        expected_version=waiting.version,
        kind="reply",
        wait_key="owner",
        message="Operations",
    )
    replied = work.control(P, work_id, **reply)

    def stored(connection):
        return connection.execute(
            """SELECT version,frame_json FROM tool_execution.work_events
               WHERE tenant_id=%s AND work_id=%s ORDER BY version""",
            (str(P.tenant_id), work_id),
        ).fetchall()

    with connection_factory() as connection:
        for saved in (submitted, waiting):
            connection.execute(
                """UPDATE tool_execution.work_events SET frame_json=%s
                   WHERE tenant_id=%s AND work_id=%s AND version=%s""",
                (saved.model_dump_json(), str(P.tenant_id), work_id, saved.version),
            )
        connection.execute(
            """UPDATE tool_execution.work_commands SET result_json=%s
               WHERE tenant_id=%s AND work_id=%s AND command_id='owner'""",
            (replied.model_dump_json(), str(P.tenant_id), work_id),
        )
        before = stored(connection)
    assert sum("request" in json.loads(raw) for _, raw in before) == 2
    with (
        pytest.raises(RuntimeError, match="interrupted before commit"),
        connection_factory() as connection,
        connection.transaction(),
    ):
        counts = compact_history(connection, str(P.tenant_id), limit=1)
        assert (counts["work_events"], counts["work_commands"]) == (1, 1)
        raise RuntimeError("interrupted before commit")
    with connection_factory() as connection:
        assert stored(connection) == before
        counts = compact_history(connection, str(P.tenant_id), limit=1)
    assert (counts["work_events"], counts["work_commands"]) == (1, 1)
    with connection_factory() as connection:
        assert sum("request" in json.loads(raw) for _, raw in stored(connection)) == 1
        assert compact_history(connection, str(P.tenant_id), limit=1)["work_events"] == 1
        assert not any(compact_history(connection, str(P.tenant_id), limit=1).values())
        after = stored(connection)
    assert len(after) == len(before)
    before_bytes = sum(len(raw.encode()) for _, raw in before)
    after_bytes = sum(len(raw.encode()) for _, raw in after)
    assert after_bytes < before_bytes
    record_property("legacy_work_event_bytes", before_bytes)
    record_property("compacted_work_event_bytes", after_bytes)
    assert {version: work.store.read_event_facts(raw) for version, raw in after} == {
        version: work.store.read_event_facts(raw) for version, raw in before
    }

    cold, _, model = service(connection_factory, [])
    recovered = cold.control_response(P, work_id, **reply)
    assert recovered.acknowledgement.committed_version == replied.version
    assert recovered.work == replied
    stopped = cold.control_response(
        P,
        work_id,
        command_id="stop",
        expected_version=replied.version,
        kind="cancel",
        message="Done",
    )
    assert cold.read(P, work_id) == stopped.work
    assert cold.control_response(P, work_id, **reply).work == stopped.work
    assert not model.contexts


def test_legacy_goal_next_compacts_and_reopens_same_recommendation(
    next_core, connection_factory, record_property
):
    from scripts.compact_database_history import compact_history

    _app, model, reader, goal, _gap, service = next_core
    visible, command = resolve_next(next_core)
    calls = len(model.requests)
    store = PostgresGoalNextStore(connection_factory)
    full = store.released(store.get(reader, run_id=visible.run_id))
    packet = store.original_packet(reader, run_id=visible.run_id)
    assert packet[:2] == (goal.goal_id, goal.version_id) and packet[2]
    key = (str(reader.tenant_id), visible.run_id)
    size_sql = (
        "SELECT pg_column_size(frozen)+pg_column_size(released) "
        "FROM semantic_runs.goal_next_runs WHERE tenant_id=%s AND run_id=%s"
    )
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.goal_next_runs SET frozen=%s,released=%s "
            "WHERE tenant_id=%s AND run_id=%s",
            (Jsonb(full.frozen.model_dump(mode="json")), Jsonb(full.model_dump(mode="json")), *key),
        )
        (legacy_bytes,) = connection.execute(size_sql, key).fetchone()
        assert compact_history(connection, key[0], limit=1)["goal_next"] == 1
        assert compact_history(connection, key[0], limit=1)["goal_next"] == 0
        (compact_bytes,) = connection.execute(size_sql, key).fetchone()
    record_property("legacy_goal_next_bytes", legacy_bytes)
    record_property("compacted_goal_next_bytes", compact_bytes)
    assert compact_bytes < legacy_bytes
    cold = PostgresGoalNextStore(connection_factory)
    assert cold.released(cold.get(reader, run_id=visible.run_id)) == full
    assert cold.original_packet(reader, run_id=visible.run_id) == packet
    replay = service.resolve(reader, goal.goal_id, command)
    assert replay.replayed and replay.answer == visible.answer
    assert replay.proposal_digest == visible.proposal_digest
    assert len(model.requests) == calls


def test_legacy_goal_action_approval_preserves_exact_receipt(goal_company, tmp_path, monkeypatch):
    from scripts.compact_database_history import compact_history

    historic = {}
    write = PostgresWorkStore._write

    def record(self, connection, principal, old, frame, event, **kwargs):
        saved = write(self, connection, principal, old, frame, event, **kwargs)
        if event == "native_decision":
            historic["wait"], historic["approved"] = old["frame"], saved
        return saved

    monkeypatch.setattr(PostgresWorkStore, "_write", record)
    _, host, principal, _, coordinator, state, _, effects, _ = completed_approved_intervention(
        goal_company, tmp_path
    )
    current = host.work.read_saved(principal, state.work_id)
    action = next(result for result in current.results if result.tool == APPLY)
    receipt = coordinator._approval_receipt(principal, current, action)
    assert receipt is not None
    approval = historic["approved"]
    wait = historic["wait"]
    assert receipt.approval_frame_version == approval.version
    command_id = "consume:" + receipt.decision_id
    with host.connect() as connection:
        connection.execute(
            "UPDATE tool_execution.work_commands SET result_json=%s "
            "WHERE work_id=%s AND command_id=%s",
            (approval.model_dump_json(), state.work_id, command_id),
        )
        connection.execute(
            "UPDATE tool_execution.work_events SET frame_json=%s WHERE work_id=%s AND version=%s",
            (wait.model_dump_json(), state.work_id, wait.version),
        )
    assert coordinator._approval_receipt(principal, current, action) == receipt
    with host.connect() as connection:
        counts = compact_history(connection, str(principal.tenant_id))
        assert (counts["work_commands"], counts["work_events"]) == (1, 1)
        (raw,) = connection.execute(
            "SELECT result_json FROM tool_execution.work_commands "
            "WHERE work_id=%s AND command_id=%s",
            (state.work_id, command_id),
        ).fetchone()
        assert json.loads(raw)["approval_format"] == "basis-v1"
        assert len(raw.encode()) < len(approval.model_dump_json().encode())
    reopened = host.work.read_saved(principal, state.work_id)
    assert coordinator._approval_receipt(principal, reopened, action) == receipt
    assert len(json.loads(effects.read_text())) == 1


def test_unchanged_learning_row_does_not_block_a_later_bounded_rewrite(connection_factory, tenant):
    from fyralis.app.learning_receipts import read_learning_result
    from scripts.compact_database_history import compact_history

    outcome = {"status": "completed", "meanings": ["current"]}
    compatible = {
        "passes": [{"learning_run_id": "first-pass", "learning_pass": outcome}],
        "learning_pass": outcome,
        "seed_outcomes": [],
    }
    distinct_summary = compatible | {"learning_pass": outcome | {"meanings": ["archived"]}}
    originals = [("earlier", distinct_summary), ("later", compatible)]
    with connection_factory() as connection:
        for ordinal, (job_id, receipt) in enumerate(originals, start=1):
            connection.execute(
                """
                INSERT INTO semantic_runs.background_learning_jobs (
                    tenant_id,access_scope_digest,principal_digest,job_id,batch_ids,
                    through_batch_count,observed_through_sequence,snapshot,status,result,
                    created_at,completed_at)
                VALUES (%s,'scope','principal',%s,'{}',%s,0,'{}','completed',%s,now(),now())
                """,
                (str(tenant), job_id, ordinal * 5, Jsonb(receipt)),
            )
        first = compact_history(connection, str(tenant), limit=1)
        assert first["learning_jobs"] == 0 and first["learning_jobs_unchanged"] == 1
        after = first["learning_job_after"]
        assert after == "earlier"
        second = compact_history(connection, str(tenant), limit=1, learning_job_after=after)
        assert second["learning_jobs"] == 1 and second["learning_jobs_unchanged"] == 0
        last = compact_history(
            connection, str(tenant), limit=1, learning_job_after=second["learning_job_after"]
        )
        assert last["learning_jobs"] == 0 and "learning_job_after" not in last
        rows = connection.execute(
            "SELECT job_id,result FROM semantic_runs.background_learning_jobs ORDER BY job_id"
        ).fetchall()
    assert rows[0] == originals[0]
    assert rows[1][1]["result_format"] == "pass_receipts"
    assert [(job_id, read_learning_result(receipt)) for job_id, receipt in rows] == originals
