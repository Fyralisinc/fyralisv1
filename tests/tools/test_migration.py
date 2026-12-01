"""Upgrade the preserved source baseline; a failed extension must roll back atomically."""

import json
import os
import shutil
import uuid
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.app.migrations import apply_migrations, load_migration_bundle


def test_selected_baseline_upgrade_rollback_and_replay_preserve_saved_native_requests(tmp_path):
    admin = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    name = "fyralis_tool_upgrade_" + uuid.uuid4().hex[:12]
    source = Path("migrations")
    old = tmp_path / "old"
    old.mkdir()
    manifest = Path("tests/tools/fixtures/baseline-migrations-20261023.json").read_bytes()
    (old / "manifest.json").write_bytes(manifest)
    for component in json.loads(manifest)["components"]:
        for relative in component["migrations"]:
            target = old / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / relative, target)
    fault = tmp_path / "fault"
    shutil.copytree(source, fault)
    bad = fault / "tool_execution/002_qualification_fault.sql"
    bad.write_text("CREATE TABLE tool_execution.must_rollback (id int); SELECT 1/0;")
    fm = json.loads((fault / "manifest.json").read_text())
    next(c for c in fm["components"] if c["name"] == "tool_execution")["migrations"].append(
        "tool_execution/002_qualification_fault.sql"
    )
    (fault / "manifest.json").write_text(json.dumps(fm))
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = conn.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
    try:
        with psycopg.connect(make_conninfo(admin, dbname=name)) as conn:
            apply_migrations(conn, load_migration_bundle(old))
            conn.commit()
            conn.execute(
                "INSERT INTO semantic_runs.product_ask_requests "
                "(tenant_id,request_id,principal_digest,body_digest,question_request,status) "
                "VALUES ('fixture','saved-original',%s,%s,'{}','failed')",
                ("a" * 64, "b" * 64),
            )
            conn.commit()
            original = conn.execute(
                "SELECT row_to_json(r)::text FROM semantic_runs.product_ask_requests r"
            ).fetchall()
            before = conn.execute(
                "SELECT component,migration_id,checksum "
                "FROM fyralis_migrations.applied_migrations ORDER BY 1,2"
            ).fetchall()
            conn.commit()
            try:
                apply_migrations(conn, load_migration_bundle(fault))
            except psycopg.errors.DivisionByZero:
                pass
            else:
                raise AssertionError("Faulted migration unexpectedly committed")
            assert conn.execute("SELECT to_regclass('tool_execution.actions')").fetchone() == (
                None,
            )
            assert (
                conn.execute(
                    "SELECT component,migration_id,checksum "
                    "FROM fyralis_migrations.applied_migrations ORDER BY 1,2"
                ).fetchall()
                == before
            )
            # Apply the previous committed inbox schema and populate it before the scan upgrade.
            previous = json.loads((source / "manifest.json").read_text())
            scan = "tool_execution/015_provider_inbox_scan.sql"
            next(c for c in previous["components"] if c["name"] == "tool_execution")[
                "migrations"
            ].remove(scan)
            (fault / "manifest.json").write_text(json.dumps(previous))
            (fault / scan).unlink()
            bad.unlink()
            apply_migrations(conn, load_migration_bundle(fault))
            conn.execute(
                "INSERT INTO tool_execution.provider_event_inbox "
                "(tenant_id,connection_id,native_event_id,principal_id,payload_json,status,received_at) "
                "VALUES ('fixture','provider','saved-reply','actor',%s,'pending','2026-11-20T00:00:00Z')",
                ('{"receipt":"original"}',),
            )
            conn.commit()
            (old_inbox,) = conn.execute(
                "SELECT to_jsonb(inbox) FROM tool_execution.provider_event_inbox inbox"
            ).fetchone()
            apply_migrations(conn, load_migration_bundle(source))
            assert conn.execute(
                "SELECT to_jsonb(inbox)-'last_scanned_at', last_scanned_at "
                "FROM tool_execution.provider_event_inbox inbox"
            ).fetchone() == (old_inbox, None)
            assert conn.execute(
                "SELECT to_regclass('tool_execution.actions') IS NOT NULL"
            ).fetchone() == (True,)
            assert (
                conn.execute(
                    "SELECT row_to_json(r)::text FROM semantic_runs.product_ask_requests r"
                ).fetchall()
                == original
            )
            after = conn.execute(
                "SELECT component,migration_id,checksum "
                "FROM fyralis_migrations.applied_migrations ORDER BY 1,2"
            ).fetchall()
            assert set(before) <= set(after)
            apply_migrations(conn, load_migration_bundle(source))
            assert (
                conn.execute(
                    "SELECT component,migration_id,checksum "
                    "FROM fyralis_migrations.applied_migrations ORDER BY 1,2"
                ).fetchall()
                == after
            )
    finally:
        with psycopg.connect(admin, autocommit=True) as conn:
            assert conn.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (name,)
            ).fetchone() == (oid,)
            assert conn.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (oid,)
            ).fetchone() == (0,)
            conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
            assert (
                conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone()
                is None
            )
