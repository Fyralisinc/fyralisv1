"""Routine native inspection is a control projection, not a failure archive read."""

from unittest.mock import patch

import psycopg
from psycopg.types.json import Jsonb

from tests.app.test_learning_deadline_continuation import PausingQuestionModel
from tests.app.test_learning_deadline_continuation import build as build


def test_compact_inspection_preserves_full_operator_history_and_native_continuation(
    build,
    connection_factory,
):
    model = PausingQuestionModel()
    worker, _, request = build(model)
    paused = worker.run_once(request.principal, max_passes=1, hold_on_failure=True)
    history = [{"status": "failed", "original_evidence": "x" * 500_000}]
    with connection_factory() as c:
        c.execute(
            "UPDATE semantic_runs.background_learning_jobs SET recovery_history=%s "
            "WHERE tenant_id=%s AND job_id=%s",
            (Jsonb(history), str(request.tenant_id), paused["job_id"]),
        )
    reads = []

    class Cursor(psycopg.Cursor):
        def execute(self, query, *args, **kwargs):
            text = str(query)
            if "SELECT" in text and "semantic_runs.background_learning_jobs" in text:
                reads.append(text)
            return super().execute(query, *args, **kwargs)

    def connect():
        c = connection_factory()
        c.cursor_factory = Cursor
        return c

    with patch.object(worker, "_connect", side_effect=connect):
        control = worker.inspect_job(request.principal, paused["job_id"], include_history=False)
    assert control["resumable"] and control["status"] == "budget_paused"
    assert "previous_failures" not in control
    assert reads and all("recovery_history" not in sql and "SELECT *" not in sql for sql in reads)
    full = worker.inspect_job(request.principal, paused["job_id"])
    assert full["previous_failures"] == history
    assert {k: v for k, v in full.items() if k != "previous_failures"} == control
    resumed = worker.run_once(request.principal, max_passes=1, hold_on_failure=True)
    assert resumed["status"] in {"running", "completed"} and model.sessions == 2
    assert worker.inspect_job(request.principal, paused["job_id"])["previous_failures"] == history
