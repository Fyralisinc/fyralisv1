"""Healthy continuation keeps historical failure payloads outside the control path."""

from unittest.mock import patch

import psycopg
from psycopg.types.json import Jsonb

from tests.app.test_learning_deadline_continuation import (
    PausingQuestionModel,
)
from tests.app.test_learning_deadline_continuation import (
    build as build,
)


def test_ordinary_continuation_preserves_history_without_fetching_it(build, connection_factory):
    model = PausingQuestionModel()
    worker, _, request = build(model)
    paused = worker.run_once(request.principal, max_passes=1, hold_on_failure=True)
    assert paused["status"] == "budget_paused"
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
        resumed = worker.run_once(request.principal, max_passes=1, hold_on_failure=True)
    assert resumed["status"] in {"running", "completed"}, resumed
    assert resumed["processed_through_sequence"] > 0 and model.sessions == 2
    assert reads and all("recovery_history" not in sql and "SELECT *" not in sql for sql in reads)
    assert worker.inspect_job(request.principal, paused["job_id"])["previous_failures"] == history
