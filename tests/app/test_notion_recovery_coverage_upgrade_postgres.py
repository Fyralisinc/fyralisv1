"""Fresh and already-migrated databases must give the new Notion tables the same isolation."""

import hashlib
import json
import os
import uuid
from contextlib import contextmanager
from datetime import timedelta

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.app.database_access import (
    DATABASE_ROLE_NAMES,
    apply_database_access_policy,
    bind_tenant_session,
    inspect_database_access_policy,
)
from fyralis.app.migrations import apply_migrations, load_migration_bundle
from fyralis.connectors.notion import notion_selected_page_resources_v1
from fyralis.connectors.runtime import PostgresAcquisitionState, RawCaptureCommandV3
from tests.connectors.test_notion_governed_acquisition import NOW, _authority, _installation

NEW_PATHS = {
    "connector_runtime/037_notion_capture_staging.sql",
    "connector_runtime/038_notion_resource_coverage.sql",
    "security/022_notion_recovery_coverage_rls.sql",
}
TABLES = ("notion_capture_staging", "notion_resource_coverage_current")


def _pre_upgrade_bundle(tmp_path):
    current = load_migration_bundle()
    root = tmp_path / "before-notion-recovery"
    root.mkdir()
    manifest = {"components": []}
    for component in current.components:
        paths = [path for path in component.migrations if path not in NEW_PATHS]
        manifest["components"].append({"name": component.name, "migrations": paths})
        for relative in paths:
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(current.root.joinpath(relative).read_bytes())
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    result = load_migration_bundle(root)
    assert result.migration_count == 231
    return result


@contextmanager
def _database(initial_bundle):
    """Build the old schema first; the ordinary latest-only fixture cannot prove upgrades."""
    administrator = os.environ.get("FYRALIS_PR1C_ADMIN_URL")
    if administrator is None:
        pytest.skip("set FYRALIS_PR1C_ADMIN_URL to a disposable PostgreSQL 16 administrator")
    suffix = uuid.uuid4().hex[:12]
    database = "fyralis_notion_upgrade_" + suffix
    roles = {
        name: "fyralis_" + name.replace("-", "_") + "_" + suffix for name in DATABASE_ROLE_NAMES
    }
    passwords = {name: uuid.uuid4().hex for name in roles}
    with psycopg.connect(administrator, autocommit=True) as admin:
        for name, role in roles.items():
            admin.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE "
                    "NOREPLICATION NOBYPASSRLS PASSWORD {}"
                ).format(sql.Identifier(role), sql.Literal(passwords[name]))
            )
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    dsn = make_conninfo(administrator, dbname=database)
    try:
        with psycopg.connect(dsn) as admin:
            admin.execute("CREATE EXTENSION vector")
            admin.execute(
                sql.SQL("GRANT CONNECT, CREATE ON DATABASE {} TO {}").format(
                    sql.Identifier(database), sql.Identifier(roles["migrator"])
                )
            )
            admin.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(roles["migrator"])))
            apply_migrations(admin, initial_bundle)
        yield dsn, roles, passwords
    finally:
        with psycopg.connect(administrator, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))
            for role in roles.values():
                admin.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))


@pytest.mark.postgres
@pytest.mark.parametrize("incremental", [False, True], ids=["fresh", "upgrade-from-231"])
def test_notion_new_tables_fresh_and_incremental_tenant_and_role_isolation(tmp_path, incremental):
    current = load_migration_bundle()
    initial = _pre_upgrade_bundle(tmp_path) if incremental else current
    with _database(initial) as (dsn, roles, passwords):
        with psycopg.connect(dsn) as admin:
            before = set(
                admin.execute(
                    "SELECT component,migration_id,checksum "
                    "FROM fyralis_migrations.applied_migrations"
                ).fetchall()
            )
            if incremental:
                assert len(before) == 231
                assert admin.execute(
                    "SELECT to_regclass('connector_runtime.notion_capture_staging')"
                ).fetchone() == (None,)
            admin.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(roles["migrator"])))
            apply_migrations(admin, current)
            admin.execute("RESET ROLE")
            after = set(
                admin.execute(
                    "SELECT component,migration_id,checksum "
                    "FROM fyralis_migrations.applied_migrations"
                ).fetchall()
            )
            assert before <= after and len(after) == 234
            if incremental:
                assert {row[1] for row in after - before} == NEW_PATHS
            apply_database_access_policy(admin, roles)
            assert inspect_database_access_policy(admin, roles) == ()
            for table in TABLES:
                assert admin.execute(
                    "SELECT relrowsecurity FROM pg_class WHERE oid=%s::regclass",
                    ("connector_runtime." + table,),
                ).fetchone() == (True,)
                assert admin.execute(
                    "SELECT count(*) FROM pg_policies WHERE schemaname='connector_runtime' "
                    "AND tablename=%s AND policyname='fyralis_tenant_isolation'",
                    (table,),
                ).fetchone() == (1,)

        def connect(role="source-runtime", tenant="tenant-synthetic"):
            connection = psycopg.connect(dsn, user=roles[role], password=passwords[role])
            bind_tenant_session(connection, tenant)
            assert connection.execute("SELECT current_user").fetchone() == (roles[role],)
            return connection

        authority = _authority()
        installation = _installation(authority)
        state = PostgresAcquisitionState(connect)
        state.register_installation(installation, now=NOW)
        resource = notion_selected_page_resources_v1(installation, authority=authority)[0]
        state.register_resource(resource, now=NOW)
        lease = state.acquire_next_lease(
            installation, owner_id="upgrade-proof", now=NOW, ttl=timedelta(minutes=5)
        )
        command = RawCaptureCommandV3(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            capture_id="a" * 32,
            captured_at=NOW,
            ingress_kind="notion_poll",
            resource_kind="notion_page_metadata",
            resource_id=resource.resource_id,
            stream_name="fyralis.v1.raw.notion",
        )
        state.prepare_capture(
            installation,
            lease,
            resource,
            command,
            page_digest=hashlib.sha256(b"{}").hexdigest(),
            staged_response=b"{}",
            cursor_after=None,
            cycle_complete=True,
            next_eligible_at=NOW + timedelta(minutes=5),
            now=NOW,
        )
        # This deliberately tests storage/RLS, not canonical publication or the verified status API.
        coverage_insert = (
            "INSERT INTO connector_runtime.notion_resource_coverage_current "
            "(tenant_id,source_instance_id,connector_installation_id,installation_generation,"
            "resource_id,authority_digest,observation_capture_id,observed_at,"
            "observation_digest,outcome,issues) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'supported','[]')"
        )
        coverage_values = (
            command.tenant_id,
            command.source_instance_id,
            command.connector_installation_id,
            command.installation_generation,
            "page/page-alpha",
            "b" * 64,
            command.capture_id,
            NOW,
            "c" * 64,
        )
        with connect("notion-aggregate") as connection:
            connection.execute(coverage_insert, coverage_values)
        for table in TABLES:
            query = sql.SQL("SELECT count(*) FROM connector_runtime.{}").format(
                sql.Identifier(table)
            )
            with connect() as connection:
                assert connection.execute(query).fetchone() == (1,)
            with connect(tenant="tenant-foreign") as connection:
                assert connection.execute(query).fetchone() == (0,)
            writer = "source-runtime" if table == "notion_capture_staging" else "notion-aggregate"
            with connect(writer, tenant="tenant-foreign") as connection:  # noqa: SIM117
                with pytest.raises(psycopg.errors.InsufficientPrivilege), connection.transaction():
                    # RLS must reject before uniqueness/FK rules can disclose a foreign row.
                    if table == "notion_resource_coverage_current":
                        connection.execute(coverage_insert, coverage_values)
                    else:
                        connection.execute(
                            "INSERT INTO connector_runtime.notion_capture_staging "
                            "(tenant_id,source_instance_id,connector_installation_id,"
                            "installation_generation,capture_id,page_digest,response_body) "
                            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                            (
                                command.tenant_id,
                                command.source_instance_id,
                                command.connector_installation_id,
                                command.installation_generation,
                                command.capture_id,
                                hashlib.sha256(b"{}").hexdigest(),
                                b"{}",
                            ),
                        )
            with connect("grafana-runtime") as connection:  # noqa: SIM117
                with pytest.raises(psycopg.errors.InsufficientPrivilege), connection.transaction():
                    connection.execute(query)
        with connect() as connection:  # noqa: SIM117
            with pytest.raises(psycopg.errors.InsufficientPrivilege), connection.transaction():
                connection.execute("DELETE FROM connector_runtime.notion_resource_coverage_current")
