"""Healthy batches continue through the host pool while an older job stays blocked."""

import json
from contextlib import contextmanager
from datetime import timedelta

import psycopg
import pytest

from fyralis.execution import MaintainedCondition
from fyralis.execution.runner import operation_id
from tests.app.test_database_transactions import host_pools as host_pools
from tests.execution.test_runner import frame
from tests.execution.test_work_scan_progress import _scan_host
from tests.tools.test_dispatch import NOW, P


@pytest.mark.parametrize("blocker", ["condition", "dispatch"])
def test_four_queue_waves_complete_during_persistent_lock_and_cold_scan(
    host_pools,
    postgres_database_url,
    blocker,
    record_property,
    caplog,
):
    pool, _ = host_pools
    blocked = "old-job"

    @contextmanager
    def connect():
        with pool.connection() as conn:
            conn.execute("SET LOCAL lock_timeout='100ms'")
            yield conn

    def observe(actor, work_id):
        if blocker == "condition" and work_id == blocked:
            with connect() as conn:
                conn.execute("SELECT pg_advisory_xact_lock(274301)")

    req = frame(command_id=blocked).request
    if blocker == "condition":
        mandate = MaintainedCondition(
            subject_ids=("report",),
            fresh_for_seconds=300,
            ends_at=NOW + timedelta(hours=1),
            max_repairs=2,
        )
        req = frame(
            command_id=blocked,
            maintenance=mandate,
            checks=tuple(
                c.model_copy(update={"depends_on_resource_ids": frozenset({"report"})})
                for c in req.checks
            ),
        ).request

    work, worker, provider, _ = _scan_host(connect, observe)
    original = work.submit(P, req)
    ledgers = [provider["calls"]]
    waves = (2, 3, 2, 3)
    healthy = []
    visible_faults = 0
    polls = []
    with psycopg.connect(postgres_database_url) as holder:
        if blocker == "condition":
            holder.execute("SELECT pg_advisory_xact_lock(274301)")
        else:
            holder.execute(
                "SELECT work_id FROM tool_execution.work WHERE work_id=%s FOR UPDATE", (blocked,)
            )
        for wave, size in enumerate(waves):
            if wave == 2:
                work, worker, provider, _ = _scan_host(connect, observe)
                ledgers.append(provider["calls"])
                assert work.store.read(P, blocked) == original
            batch = [f"wave-{wave}-item-{i}" for i in range(size)]
            healthy.extend(batch)
            for job in batch:
                work.submit(P, frame(command_id=job).request)
            for count in range(1, 13):
                try:
                    worker.run_once(limit=2)
                except psycopg.errors.LockNotAvailable as exc:
                    assert any(blocked in note for note in exc.__notes__)
                    visible_faults += 1
                if all(work.store.read(P, job).status == "completed" for job in batch):
                    polls.append(count)
                    break
            else:
                pytest.fail(f"{batch} stalled behind {blocker}")
            assert work.store.read(P, blocked) == original
            assert sorted(event for ledger in ledgers for event in ledger) == sorted(
                operation_id(job, "read") for job in healthy
            )
    if blocker == "condition":
        assert any(
            blocked in r.getMessage()
            and r.exc_info
            and isinstance(r.exc_info[1], psycopg.errors.LockNotAvailable)
            for r in caplog.records
        )
    else:
        assert visible_faults
    for _ in range(4):
        worker.run_once(limit=2)
    recovered = work.store.read(P, blocked)
    assert recovered.status == ("waiting" if blocker == "condition" else "completed")
    assert not worker.run_once(limit=2)
    expected = healthy if blocker == "condition" else [*healthy, blocked]
    assert sorted(event for ledger in ledgers for event in ledger) == sorted(
        operation_id(job, "read") for job in expected
    )
    assert not pool.get_stats().get("requests_errors", 0)
    record_property(
        "work_queue_waves",
        json.dumps(
            {
                "sizes": waves,
                "polls": polls,
                "healthy_contacts": len(healthy),
                "blocker_after": recovered.status,
            }
        ),
    )
