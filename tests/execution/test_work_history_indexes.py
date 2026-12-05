"""Historical Work should not determine the cost of a worker page or an assignment reopen."""

import json
from types import SimpleNamespace

import psycopg

from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.product.work_assignments import read_assignment
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_loop import advance_until, install_world


def test_polls_and_goal_assignment_reopen_skip_terminal_work_history(
    goal_company,
    connection_factory,
    monkeypatch,
    tmp_path,
    record_property,
):
    _, host, actor, _, service, initial, _, _ = install_world(goal_company, tmp_path)
    current = advance_until(service, actor, initial.pursuit_id, "execute")
    before = read_assignment(service, actor, initial.pursuit_id)
    assert current.work_id in [job.request.command_id for job in before.jobs]

    with connection_factory() as conn:
        conn.execute(
            """
            INSERT INTO tool_execution.work (tenant_id, principal_id, work_id, intent_json,
                                              frame_json, created_at, updated_at)
            SELECT %s, %s, 'history-' || n, '{}', jsonb_strip_nulls(jsonb_build_object(
                'status', CASE WHEN n<=20000 THEN 'completed' WHEN n>44916 AND n%%3=0 THEN 'queued'
                               ELSE 'waiting' END,
                'request', jsonb_build_object('deadline', '2099-01-01T00:00:00Z',
                    'goal_step', CASE WHEN n%%200=0 THEN jsonb_build_object(
                        'pursuit_id','unrelated-' || n) END,
                    'maintenance', CASE WHEN n>44916 AND n%%3=0 THEN
                        jsonb_build_object('format_version','2') END),
                'wait', CASE WHEN n>20000 AND (n<=44916 OR n%%3<>0) THEN jsonb_build_object(
                    'reason','human_decision','expires_at', CASE WHEN n=44917 THEN
                        '2020-01-01T00:00:00Z' ELSE '2099-01-01T00:00:00Z' END) END))::text,
                '2020-01-01 UTC'::timestamptz + n*interval '1 second',
                '2020-01-01 UTC'::timestamptz + n*interval '1 second'
            FROM generate_series(1,45000) n
            """,
            (actor.tenant_id, actor.principal_id),
        )
        conn.execute("ANALYZE tool_execution.work")

    calls = []
    execute = psycopg.Connection.execute

    def track(conn, query, params=None, **kwargs):
        if isinstance(query, str) and query.startswith(
            (
                "SELECT updated_at,tenant_id,principal_id,work_id",
                "SELECT work_id FROM tool_execution.work WHERE tenant_id",
            )
        ):
            calls.append((query, params))
        return execute(conn, query, params, **kwargs)

    monkeypatch.setattr(psycopg.Connection, "execute", track)
    assert read_assignment(service, actor, initial.pursuit_id) == before
    poll_host = SimpleNamespace(
        connect=connection_factory,
        work=host.work,
        reply_intake=None,
        deferred_intake=None,
        goal_completion=None,
    )
    # Capture the native pages without executing the synthetic queue.
    worker = CompanyWorkInstallation.worker(poll_host, principal=lambda *_: None)
    worker.run_once(limit=8)
    worker.run_once(limit=8)
    assert len(calls) == 5

    metrics = {}
    with connection_factory() as conn:
        for label, (query, params) in zip(
            ("assignment", "conditions", "dispatch", "conditions_after", "dispatch_after"),
            calls,
            strict=True,
        ):
            root = execute(
                conn, "EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) " + query, params
            ).fetchone()[0][0]["Plan"]
            pending = [root]
            nodes = []
            while pending:
                node = pending.pop()
                nodes.append(node)
                pending.extend(node.get("Plans", ()))
            expected_indexes = {
                "assignment": {"work_assignment_pursuit_idx"},
                "conditions": {"work_condition_order"},
                "conditions_after": {"work_condition_order"},
                "dispatch": {"work_ready_order", "work_due_order"},
                "dispatch_after": {"work_ready_order", "work_due_order"},
            }[label]
            assert expected_indexes <= {n.get("Index Name") for n in nodes}, (label, nodes)
            blocks = root["Shared Hit Blocks"] + root["Shared Read Blocks"]
            assert blocks < 100, (label, blocks)
            if label != "assignment":
                assert root["Actual Rows"] == 8
            if label.startswith("dispatch"):
                assert sum(n.get("Rows Removed by Filter", 0) for n in nodes) < 20
            metrics[label] = {"rows": root["Actual Rows"], "blocks": blocks}
    record_property("work_history_indexes", json.dumps(metrics))
