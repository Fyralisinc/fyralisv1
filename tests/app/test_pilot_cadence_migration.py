"""The configurable-cadence upgrade preserves real pre-105 scheduling receipts."""

import hashlib
import json
import shutil
from pathlib import Path
from unittest.mock import Mock

import psycopg
import pytest
from psycopg.types.json import Jsonb

from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.app.migrations import load_migration_bundle
from fyralis.foundation import RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import state_access_scope_digest
from fyralis.workflows import workflow_digest
from scripts import migrate
from scripts.serve_company_preview import assert_preview_schema
from tests.retrieval.conftest import principal as make_principal

PREFIX_CHECK = "background_learning_jobs_through_batch_count_check"
HISTORICAL_SQL = {
    "semantic_runs/034_background_learning.sql": "b1fcc43a2a396fa2bbcb10acc237739204fc20cf18d879fc22171525c4062009",
    "semantic_runs/104_learning_execution_profile.sql": "5c3d776c7544e62557141646f682a0d2e93d7f7cad75eb270f7cd39555cf8ad0",
}


def test_cadence_upgrade_preserves_old_jobs_checksums_and_other_constraints(
    request,
    tmp_path,
    monkeypatch,
    tenant,
    instant,
):
    current_root = Path(__file__).resolve().parents[2] / "migrations"
    current_bundle = load_migration_bundle(current_root)
    old_manifest = json.loads((current_root / "manifest.json").read_text())
    semantic = next(c for c in old_manifest["components"] if c["name"] == "semantic_runs")
    extension = "semantic_runs/105_configured_learning_cadence.sql"
    cutoff = semantic["migrations"].index(extension)
    upgrade_paths = set(semantic["migrations"][cutoff:])
    semantic["migrations"] = semantic["migrations"][:cutoff]
    assert semantic["migrations"][-1] == "semantic_runs/104_learning_execution_profile.sql"
    # These later security migrations depend on the consolidated media schema.
    security = next(c for c in old_manifest["components"] if c["name"] == "security")
    reconciliation = "security/023_pilot_consolidation_rls.sql"
    security_cutoff = security["migrations"].index(reconciliation)
    upgrade_paths.update(security["migrations"][security_cutoff:])
    security["migrations"] = security["migrations"][:security_cutoff]
    old_root = tmp_path / "pre-105-migrations"
    old_root.mkdir()
    for component in old_manifest["components"]:
        for relative in component["migrations"]:
            destination = old_root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(current_root / relative, destination)
    (old_root / "manifest.json").write_text(json.dumps(old_manifest, indent=2) + "\n")
    old_bundle = load_migration_bundle(old_root)
    assert current_bundle.file_digests.keys() - old_bundle.file_digests.keys() == upgrade_paths
    for relative, checksum in HISTORICAL_SQL.items():
        assert (
            old_bundle.file_digests[relative] == current_bundle.file_digests[relative] == (checksum)
        )
    # Delay fixture acquisition so the existing empty-DB creator really executes
    # the preserved104 bundle. Its ordinary exact-OID/no-client teardown remains owner.
    monkeypatch.setattr(migrate, "MIGRATIONS", old_root)
    database_url = request.getfixturevalue("postgres_database_url")
    connect = request.getfixturevalue("connection_factory")
    principal = make_principal(tenant)
    retrieval = PostgresRetrieval(connect)
    job_id = RunId("pre-105-completed-learning")
    snapshot = retrieval.freeze_snapshot(tenant, principal, job_id)
    # Restore the legacy scheduler's completed record before upgrading. The current
    # State pipeline requires authority helpers that did not exist in this database.
    with connect() as connection:
        historical = connection.execute(
            """INSERT INTO semantic_runs.background_learning_jobs
               (tenant_id, access_scope_digest, principal_digest, job_id, batch_ids,
                through_batch_count, observed_through_sequence, snapshot, status, result,
                created_at, completed_at)
               VALUES (%s,%s,%s,%s,%s,5,64,%s,'completed',%s,%s,%s) RETURNING result""",
            (
                str(tenant),
                state_access_scope_digest(principal),
                workflow_digest(principal),
                str(job_id),
                [f"legacy-batch-{i}" for i in range(1, 6)],
                Jsonb(snapshot.model_dump(mode="json")),
                Jsonb(
                    {
                        "status": "completed",
                        "job_id": str(job_id),
                        "through_batch_count": 5,
                        "processed_through_sequence": 64,
                    }
                ),
                instant,
                instant,
            ),
        ).fetchone()[0]
    assert historical["status"] == "completed" and historical["through_batch_count"] == 5

    def jobs(connection):
        return connection.execute(
            "SELECT row_to_json(job)::text FROM semantic_runs.background_learning_jobs job "
            "ORDER BY tenant_id,job_id"
        ).fetchall()

    def receipts(connection):
        return connection.execute(
            "SELECT row_to_json(receipt)::text FROM fyralis_migrations.applied_migrations "
            "receipt ORDER BY component,migration_id"
        ).fetchall()

    def constraints(connection):
        return {
            name: (definition, validated)
            for name, definition, validated in connection.execute(
                "SELECT conname,pg_get_constraintdef(oid,true),convalidated FROM pg_constraint "
                "WHERE conrelid='semantic_runs.background_learning_jobs'::regclass "
                "ORDER BY conname"
            )
        }

    monkeypatch.setattr(migrate, "MIGRATIONS", current_root)
    with psycopg.connect(database_url) as connection:
        before_jobs = jobs(connection)
        before_receipts = receipts(connection)
        before_constraints = constraints(connection)
        assert len(before_jobs) == 1
        assert "through_batch_count >= 5" in before_constraints[PREFIX_CHECK][0]
        with pytest.raises(RuntimeError, match=r"schema|migration"):
            assert_preview_schema(connection)
        connection.commit()
        migrate.apply_migrations(connection)
        assert_preview_schema(connection)
        after_receipts = receipts(connection)
        after_constraints = constraints(connection)
        assert jobs(connection) == before_jobs
        assert set(before_receipts) < set(after_receipts)
        assert {
            json.loads(row)["migration_id"] for (row,) in set(after_receipts) - set(before_receipts)
        } == upgrade_paths
        assert connection.execute(
            "SELECT count(*) FROM fyralis_migrations.applied_migrations "
            "WHERE component='semantic_runs' AND migration_id=%s",
            (extension,),
        ).fetchone() == (1,)
        assert after_constraints[PREFIX_CHECK] == (
            before_constraints[PREFIX_CHECK][0].replace(">= 5", ">= 1"),
            True,
        )
        assert {
            name: value for name, value in before_constraints.items() if name != PREFIX_CHECK
        } == {name: value for name, value in after_constraints.items() if name != PREFIX_CHECK}
        connection.commit()
        migrate.apply_migrations(connection)
        assert receipts(connection) == after_receipts
        assert jobs(connection) == before_jobs
        assert constraints(connection) == after_constraints
        for invalid in (0, -1):
            with (
                pytest.raises(psycopg.errors.CheckViolation) as rejected,
                connection.transaction(),
            ):
                connection.execute(
                    "UPDATE semantic_runs.background_learning_jobs "
                    "SET through_batch_count=%s WHERE tenant_id=%s AND job_id=%s",
                    (invalid, str(principal.tenant_id), historical["job_id"]),
                )
            assert rejected.value.diag.constraint_name == PREFIX_CHECK
            assert jobs(connection) == before_jobs
    loop = Mock()
    worker = BackgroundLearningWorker(connect, loop, retrieval)
    assert worker.run_once(principal) == {"status": "not_due"}
    assert not loop.mock_calls
    with connect() as connection:
        assert jobs(connection) == before_jobs
    for relative, checksum in HISTORICAL_SQL.items():
        assert hashlib.sha256((current_root / relative).read_bytes()).hexdigest() == checksum
