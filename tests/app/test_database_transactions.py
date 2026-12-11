"""Native PostgreSQL transaction and host-pool regressions."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import timedelta
from threading import Barrier
from time import monotonic, sleep

import pytest
from psycopg.conninfo import conninfo_to_dict
from psycopg.errors import RaiseException
from psycopg_pool import ConnectionPool

from fyralis.app import compose_runtime
from fyralis.execution import PostgresWorkStore
from fyralis.foundation import FrozenClock, PostgresSessionLocks, RunId, TenantId
from fyralis.workflows.batch_store import PostgresAssimilationBatches
from scripts.serve_company_preview import open_company_pools
from tests.capabilities.test_inquiry_loop import NoModel
from tests.execution.test_runner import frame
from tests.retrieval.conftest import principal


def test_idle_learning_does_not_change_work_transaction_mode(
    postgres_database_url,
    connection_factory,
    tenant,
    instant,
):
    with connection_factory() as connection:
        connection.execute("""
            CREATE FUNCTION public.cut_work_event() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'interrupted before Work event';
            END $$;
            CREATE TRIGGER cut_work_event BEFORE INSERT ON tool_execution.work_events
            FOR EACH ROW EXECUTE FUNCTION public.cut_work_event();
        """)

    viewer = principal(tenant)
    with ConnectionPool(postgres_database_url, min_size=2, max_size=2, timeout=2) as pool:
        pool.wait()
        runtime = compose_runtime(
            pool.connection,
            NoModel(),
            clock=FrozenClock(instant),
            scientific_learning_model=NoModel(),
        )
        assert runtime.learning_worker is not None
        assert runtime.learning_worker.run_once(viewer)["status"] == "not_due"
        store = PostgresWorkStore(pool.connection)
        failed_requests = []
        # Exercise both backend sessions regardless of the order the pool returns them.
        for index in range(2):
            first, second = pool.getconn(), pool.getconn()
            choices = (first, second)
            selected, held = sorted(choices, key=lambda item: item.info.backend_pid)
            if index:
                selected, held = held, selected
            pool.putconn(selected)
            request = frame(command_id=f"pool-atomicity-{index}").request
            try:
                with pytest.raises(RaiseException, match="interrupted before Work event"):
                    store.submit(viewer, request)
            finally:
                pool.putconn(held)
            failed_requests.append(request)
        with connection_factory() as connection:
            assert connection.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (0,)
            assert connection.execute(
                "SELECT count(*) FROM tool_execution.work_events"
            ).fetchone() == (0,)
            connection.execute("DROP TRIGGER cut_work_event ON tool_execution.work_events")
        for request in failed_requests:
            created = store.submit(viewer, request)
            assert store.read(viewer, request.command_id) == created
            assert store.submit(viewer, request) == created
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT count(*) FROM tool_execution.work_events"
            ).fetchone() == (2,)


def test_owned_snapshot_and_publication_use_one_checkout(
    postgres_database_url,
    connection_factory,
    tenant,
    instant,
):
    clock = FrozenClock(instant)
    leases = PostgresAssimilationBatches(connection_factory, clock=clock)
    assert leases.claim_tenant(tenant, "test-worker", instant + timedelta(minutes=1))
    with ConnectionPool(postgres_database_url, min_size=1, max_size=1, timeout=1) as pool:
        pool.wait()
        runtime = compose_runtime(pool.connection, NoModel(), clock=clock)
        scope = runtime.database_scope
        with scope.owned(str(tenant), "test-worker"):
            run_id = RunId("owned-snapshot")
            snapshot = runtime.retrieval.freeze_snapshot(tenant, principal(tenant), run_id)
            assert snapshot.scope_id == run_id
            with scope.publication(repeatable_read=True), scope.connect() as connection:
                assert connection.execute("SHOW transaction_isolation").fetchone() == (
                    "repeatable read",
                )
        assert pool.get_stats().get("requests_errors", 0) == 0


@pytest.fixture
def host_pools(postgres_database_url, monkeypatch):
    params = conninfo_to_dict(postgres_database_url)
    for key, env in (("host", "PGHOST"), ("port", "PGPORT"), ("user", "PGUSER")):
        if key in params:
            monkeypatch.setenv(env, params[key])
    if "password" in params:
        monkeypatch.setenv("PGPASSWORD", params["password"])
    pool, lock_pool = open_company_pools(params["dbname"], "pilot-pool-regression")
    try:
        yield pool, lock_pool
    finally:
        lock_pool.close()
        pool.close()


def test_owned_snapshots_progress_at_actual_host_pool_capacity(
    host_pools,
    connection_factory,
    instant,
):
    pool, lock_pool = host_pools
    capacity = pool.max_size
    clock = FrozenClock(instant)
    locks = PostgresSessionLocks(lock_pool.connection)
    leases = PostgresAssimilationBatches(connection_factory, clock=clock)
    runtime = compose_runtime(pool.connection, NoModel(), clock=clock, session_locks=locks)
    tenants = tuple(TenantId(f"pool-{index}") for index in range(capacity))
    for tenant in tenants:
        assert leases.claim_tenant(tenant, "worker", instant + timedelta(minutes=1))
    ready = Barrier(capacity + 1, timeout=10)

    def owned_read(tenant):
        with locks.try_lock(f"outer:{tenant}") as acquired:
            assert acquired
            with locks.try_lock(f"nested:{tenant}") as nested:
                assert nested
                ready.wait()
                with runtime.database_scope.owned(str(tenant), "worker"):
                    return runtime.retrieval.freeze_snapshot(
                        tenant,
                        principal(tenant),
                        RunId(str(tenant)),
                    ).scope_id

    with ThreadPoolExecutor(max_workers=capacity) as executor:
        with ExitStack() as held:
            for _ in tenants:
                held.enter_context(pool.connection())
            assert pool.get_stats()["pool_available"] == 0
            pending = [executor.submit(owned_read, tenant) for tenant in tenants]
            ready.wait()
            deadline = monotonic() + 5
            while pool.get_stats()["requests_waiting"] < capacity:
                assert monotonic() < deadline, pool.get_stats()
                sleep(0.005)
        assert [task.result(timeout=10) for task in pending] == list(tenants)
    assert pool.get_stats().get("requests_errors", 0) == 0
    assert lock_pool.get_stats()["pool_size"] == 0


@pytest.fixture
def pooled_goal_company(host_pools, tmp_path, tenant, instant):
    from tests.execution.test_goal_completion import goal_company

    pool, _ = host_pools
    return goal_company.__wrapped__(pool.connection, tmp_path, tenant, instant)


def test_goal_work_handoff_and_closure_recover_through_host_pool(
    pooled_goal_company,
    host_pools,
    connection_factory,
    tmp_path,
    monkeypatch,
    record_testsuite_property,
):
    from tests.retrieval.conftest import commit_evidence
    from tests.support.goal_work_loop import advance_until, install_world

    runtime, host, viewer, goal, service, initial, _, _ = install_world(
        pooled_goal_company, tmp_path
    )
    advance_until(service, viewer, initial.pursuit_id, "handoff")
    prepare = host.work.prepare_command
    issued = []

    def lose_ack(*args):
        issued.append(prepare(*args))
        raise RuntimeError("Lost native Work admission response")

    with monkeypatch.context() as patch:
        patch.setattr(host.work, "prepare_command", lose_ack)
        stopped = service.advance_pursuit(viewer, initial.pursuit_id)
    assert stopped.status == "needs_attention" and len(issued) == 1
    service.control_pursuit(
        viewer,
        initial.pursuit_id,
        command_id="continue-original",
        expected_version=stopped.version,
        kind="resume",
    )
    observed = advance_until(service, viewer, initial.pursuit_id, "observe")
    assert observed.work_id == issued[0].request.command_id
    assert host.work.read(viewer, observed.work_id).status == "completed"

    measurement = commit_evidence(
        runtime.evidence,
        viewer.tenant_id,
        source="synthetic-crm",
        item="current-measurement",
        content="Synthetic CRM original: conversion=26%; population=100; target exceeded.",
    )
    service.supply_pursuit_sources(
        viewer,
        initial.pursuit_id,
        command_id="measurement",
        evidence_ids=(measurement.evidence_id,),
    )
    advance_until(service, viewer, initial.pursuit_id, "close")
    pool, _ = host_pools
    prepare_context = runtime.retrieval.context_for_evidence
    prepared = []

    def exact_context(tenant_id, principal, scope_id, original_id):
        assert not runtime.database_scope.in_publication
        context = prepare_context(tenant_id, principal, scope_id, original_id)
        assert context.trigger.evidence_handles == tuple(e.handle for e in context.visible_evidence)
        assert len(context.visible_evidence) == 1 and not context.current_propositions
        prepared.append(original_id)
        return context

    reauthorize = runtime.goal_gaps.reauthorize_assessment
    owners = []

    def check_on_original_transaction(*args, connection=None, **kwargs):
        if connection is None:
            return reauthorize(*args, **kwargs)
        assert runtime.database_scope.in_publication
        from psycopg.errors import LockNotAvailable

        with pytest.raises(LockNotAvailable), connection_factory() as competing_writer:
            competing_writer.execute(
                "SELECT 1 FROM evidence.source_items WHERE tenant_id=%s AND source_instance_id=%s "
                "AND source_item_key=%s FOR UPDATE NOWAIT",
                (viewer.tenant_id, "synthetic-crm", "current-measurement"),
            )
        with ExitStack() as occupied:
            for _ in range(pool.max_size - 1):
                occupied.enter_context(pool.connection(timeout=3))
            with runtime.database_scope.connect() as borrowed:
                assert borrowed is connection and pool.get_stats()["pool_available"] == 0
            with host.connect() as host_reader:
                assert host_reader is connection
            assert host.work.read_saved(viewer, observed.work_id).status == "completed"
            owners.append(connection.info.backend_pid)
            return reauthorize(*args, connection=connection, **kwargs)

    write = service.pursuits._write
    writes = []

    def rollback_first_publication(connection, old, new, command_id, kind, payload=None):
        saved = write(connection, old, new, command_id, kind, payload)
        if kind == "achieved":
            writes.append((command_id, saved.closure_version, payload))
            if len(writes) == 1:
                connection.execute(
                    "DO $$ BEGIN RAISE EXCEPTION 'abort after both writes' "
                    "USING ERRCODE = '40001'; END $$"
                )
        return saved

    close = service._close_pursuit

    def lose_closure_ack(*args):
        assert close(*args).status == "achieved"
        raise RuntimeError("simulated lost closure acknowledgement")

    with monkeypatch.context() as patch:
        patch.setattr(runtime.retrieval, "context_for_evidence", exact_context)
        patch.setattr(runtime.goal_gaps, "reauthorize_assessment", check_on_original_transaction)
        patch.setattr(service.pursuits, "_write", rollback_first_publication)
        patch.setattr(service, "_close_pursuit", lose_closure_ack)
        closed = service.advance_pursuit(viewer, initial.pursuit_id)
    assert closed.status == "achieved", closed.message
    assert len(writes) == len(owners) == 2 and writes[0] == writes[1]
    assert prepared == [measurement.evidence_id]
    assert closed.pursuit_id == initial.pursuit_id
    original = runtime.goal_gaps.read_goal(viewer, goal.goal_id)
    assert original.status == "closed" and original.close_reason == "achieved"
    assert closed.closure_version == original.version_id
    assert service.read_pursuit(viewer, initial.pursuit_id) == closed
    from psycopg.types.json import Jsonb

    from fyralis.execution.goal_pursuit_store import GoalPursuitStore
    from fyralis.semantic_loop import PostgresGoalStore

    cold = GoalPursuitStore(pool.connection, host.clock)
    key, version, payload = writes[-1]
    assert set(payload) == {"semantic_run_id", "closure_version", "assessment_id"}
    assert version == payload["closure_version"] == original.version_id
    journal = PostgresGoalStore(pool.connection).receipt_for_run(
        viewer.tenant_id, viewer, RunId(payload["semantic_run_id"])
    )
    assert journal is not None and journal.versions == (original,)
    assert measurement.evidence_id in original.operation_evidence_ids
    legacy = {"assessment_id": closed.assessment_id, "receipt": journal.model_dump(mode="json")}
    assert cold.receipt(viewer, closed.pursuit_id, key, "achieved") == legacy
    with pool.connection() as connection:
        compact_bytes, legacy_bytes = connection.execute(
            "SELECT pg_column_size(payload),pg_column_size(%s::jsonb) "
            "FROM tool_execution.goal_pursuit_events WHERE pursuit_id=%s AND command_id=%s AND kind='achieved'",
            (Jsonb(legacy), closed.pursuit_id, key),
        ).fetchone()
        assert compact_bytes < legacy_bytes
        record_testsuite_property("compact_event_bytes", compact_bytes)
        record_testsuite_property("legacy_event_bytes", legacy_bytes)
        record_testsuite_property("pool_capacity", pool.max_size)
        record_testsuite_property("original", measurement.evidence_id)
        assert connection.execute(
            "SELECT count(*) FROM tool_execution.goal_pursuit_events "
            "WHERE pursuit_id=%s AND kind='achieved'",
            (closed.pursuit_id,),
        ).fetchone() == (1,)
        assert (
            connection.execute(
                "UPDATE tool_execution.goal_pursuit_events SET payload=%s "
                "WHERE pursuit_id=%s AND command_id=%s AND kind='achieved'",
                (Jsonb(legacy), closed.pursuit_id, key),
            ).rowcount
            == 1
        )
    assert cold.receipt(viewer, closed.pursuit_id, key, "achieved") == legacy
    assert cold.read(viewer, closed.pursuit_id) == closed
    with host.connect() as connection:
        assert connection.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (1,)
