"""Learning scheduling work bound at fixed pending load and across an upgrade."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from functools import partial

import psycopg
import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.app.migrations import apply_migrations, load_migration_bundle
from fyralis.foundation import (
    FrozenClock,
    PostgresSessionLocks,
    PrincipalContext,
    PrincipalId,
    TenantId,
)
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import state_access_scope_digest
from fyralis.workflows import workflow_digest

CLOCK = FrozenClock(datetime(2026, 11, 22, tzinfo=UTC))
PENDING = tuple(f"batch:pending-{ordinal}" for ordinal in range(1, 5))
QUEUE_MIGRATION = "workflow_assimilation/009_learning_pending_receipts.sql"


@pytest.fixture
def pending_receipt_migration(empty_postgres_database_url):
    bundle = load_migration_bundle()
    component = next(item for item in bundle.components if item.name == "workflow_assimilation")
    assert component.migrations[-1] == QUEUE_MIGRATION
    legacy = replace(
        bundle,
        components=tuple(
            replace(item, migrations=item.migrations[:-1]) if item is component else item
            for item in bundle.components
        ),
    )
    with psycopg.connect(empty_postgres_database_url) as connection:
        apply_migrations(connection, legacy)
    return bundle


def _seed_history(connect, principal, history):
    tenant = str(principal.tenant_id)
    scope, digest = state_access_scope_digest(principal), workflow_digest(principal)
    now = CLOCK.now()
    with connect() as connection:
        connection.execute(
            """INSERT INTO workflow_assimilation.batches (
                   tenant_id,batch_id,workflow_id,policy_id,target_size,member_digest,
                   principal_digest,config_digest,status,current_attempt,semantic_run_id,
                   terminal_outcome,created_at,updated_at,completed_at)
               SELECT %s,id,'w-'||id,'fixed-count',20,repeat('a',64),%s,repeat('b',64),
                      'complete',1,'s-'||id,'{"disposition":"completed"}',%s,%s,%s
               FROM (SELECT 'old-'||n AS id FROM generate_series(1,%s::int) AS n
                     UNION ALL SELECT 'pending-'||n FROM generate_series(1,4) AS n) seeded""",
            (tenant, digest, now, now, now, history),
        )
        connection.execute(
            """INSERT INTO workflow_assimilation.jobs (
                   tenant_id,event_id,workflow_id,evidence_id,event_digest,principal_digest,
                   config_digest,status,current_attempt,semantic_run_id,terminal_outcome,
                   created_at,updated_at,completed_at)
               SELECT %s,event_id,'w-'||event_id,'e-'||event_id,repeat('a',64),%s,repeat('b',64),
                      'complete',1,'s-'||event_id,'{"disposition":"completed"}',%s,%s,%s
               FROM (VALUES ('legacy-grouped'),('legacy-consumed')) AS seeded(event_id)""",
            (tenant, digest, now, now, now),
        )
        connection.execute(
            """INSERT INTO workflow_assimilation.batch_members (
                   tenant_id,batch_id,ordinal,event_id,evidence_id,event_digest,routed_at)
               VALUES (%s,'old-1',1,'legacy-grouped','e-legacy-grouped',repeat('a',64),%s)""",
            (tenant, now),
        )
        connection.execute(
            """INSERT INTO semantic_runs.background_learning_jobs (
                   tenant_id,access_scope_digest,principal_digest,job_id,batch_ids,
                   through_batch_count,observed_through_sequence,snapshot,status,result,
                   created_at,completed_at)
               SELECT %s,%s,%s,'j-'||n,
                      ARRAY(SELECT 'batch:old-'||i FROM generate_series(n-4,n) AS i) ||
                          CASE WHEN n=5 THEN ARRAY['single:legacy-consumed'] ELSE '{}' END,
                      n+1,0,'{}',CASE WHEN n=5 THEN 'failed' ELSE 'completed' END,
                      '{"processed_through_sequence":0}',%s,%s
               FROM generate_series(5,%s::int,5) AS n""",
            (tenant, scope, digest, now, now, history),
        )


def _rows_visited(plan):
    if "Relation Name" in plan or plan["Node Type"] == "ProjectSet":
        rows = plan["Actual Rows"] + plan.get("Rows Removed by Filter", 0)
        rows += plan.get("Rows Removed by Index Recheck", 0)
        visited = rows * plan["Actual Loops"]
    else:
        visited = 0
    return visited + sum(_rows_visited(child) for child in plan.get("Plans", ()))


def _poll(postgres_database_url, connect, principal):
    statements = []

    class Observe(psycopg.Cursor):
        def execute(self, query, params=None, **kwargs):
            if isinstance(query, str):
                statement = " ".join(query.upper().split())
                if statement.startswith(("SELECT", "WITH")) and " FROM " in statement:
                    statements.append((query, params))
            return super().execute(query, params, **kwargs)

    class UnavailableLoop:
        contacts = 0

        def __getattr__(self, name):
            self.contacts += 1
            raise AssertionError(f"idle Learning poll invoked {name}")

    loop = UnavailableLoop()
    with ConnectionPool(
        postgres_database_url,
        min_size=1,
        max_size=1,
        timeout=2,
        kwargs={"cursor_factory": Observe},
    ) as pool:
        worker = BackgroundLearningWorker(
            pool.connection,
            loop,
            PostgresRetrieval(pool.connection),
            clock=CLOCK,
            session_locks=PostgresSessionLocks(connect),
        )
        assert worker.run_once(principal) == {"status": "not_due"}
    assert loop.contacts == 0
    plans = []
    receipt_ids = []
    with connect() as connection:
        connection.execute("SET TRANSACTION READ ONLY")
        for query, arguments in statements:
            plan = connection.execute(
                "EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) " + query, arguments
            ).fetchone()[0][0]
            plans.append(plan)
            cursor = connection.execute(query, arguments)
            if [column.name for column in cursor.description] == ["batch_id"]:
                receipt_ids.extend(item[0] for item in cursor)
    assert tuple(receipt_ids) == PENDING
    return {
        "eligible_ids": receipt_ids,
        "status": "not_due",
        "model_contacts": loop.contacts,
        "database_rows_visited": sum(_rows_visited(plan["Plan"]) for plan in plans),
        "database_shared_blocks": sum(
            plan["Plan"]["Shared Hit Blocks"] + plan["Plan"]["Shared Read Blocks"] for plan in plans
        ),
        "plans": plans,
    }


@pytest.mark.postgres
def test_idle_learning_poll_database_work_is_bounded_with_retained_history(
    empty_postgres_database_url, pending_receipt_migration, tmp_path
):
    connect = partial(psycopg.connect, empty_postgres_database_url)
    principals = {
        count: PrincipalContext(
            tenant_id=TenantId(f"learning-idle-scale-{count}"),
            principal_id=PrincipalId("worker"),
            policy_version=1,
        )
        for count in (1000, 50_000)
    }
    for count, principal in principals.items():
        _seed_history(connect, principal, count)
    with connect() as connection:
        apply_migrations(connection, pending_receipt_migration)
        connection.execute("ANALYZE")
    receipt = {
        count: _poll(empty_postgres_database_url, connect, principal)
        for count, principal in principals.items()
    }
    (tmp_path / "learning-idle-capacity.json").write_text(json.dumps(receipt, indent=2))
    visited = {count: result["database_rows_visited"] for count, result in receipt.items()}
    assert max(visited.values()) <= 32, visited
