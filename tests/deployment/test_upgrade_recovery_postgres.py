from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

import scripts.rehearse_deployment_recovery as recovery
from fyralis.app.database_access import (
    DATABASE_ROLE_NAMES,
    apply_database_access_policy,
    inspect_database_access_policy,
)
from fyralis.app.migrations import apply_migrations, load_migration_bundle
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, TenantId
from scripts.rehearse_deployment_recovery import (
    APPLICATION_SCHEMAS,
    DATABASE_IMAGES_BY_VECTOR_VERSION,
    ArtifactEvidence,
    PostgresConnectionSettings,
    RecoveryReceipt,
    archive_toc,
    build_local_recovery_receipt,
    capture_database_snapshot,
    compare_release_inventories,
    load_artifact_evidence,
    migration_inventory_digest,
    run_restore,
    run_snapshot_backup,
    verified_tool,
    write_receipt_exclusive,
)
from tests.evidence.conftest import candidate, source_descriptor

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "deploy" / "release" / "database-access-v1.json"
PR1B = Path("/dev/shm/fyralis-pr1b.EWJf1m")


@contextmanager
def _recovery_databases() -> Iterator[
    tuple[
        str,
        str,
        dict[str, str],
        dict[str, str],
        str,
        int,
    ]
]:
    admin_url = os.environ.get("FYRALIS_PR1C_ADMIN_URL")
    if admin_url is None:
        pytest.skip("set FYRALIS_PR1C_ADMIN_URL to a disposable PostgreSQL 16 administrator")
    suffix = uuid.uuid4().hex[:12]
    source_database = f"fyralis_recovery_source_{suffix}"
    target_database = f"fyralis_recovery_target_{suffix}"
    roles = {role: f"fyralis_{role.replace('-', '_')}_{suffix}" for role in DATABASE_ROLE_NAMES}
    passwords = {role: uuid.uuid4().hex for role in DATABASE_ROLE_NAMES}
    owned_oids: dict[str, int] = {}
    with psycopg.connect(admin_url, autocommit=True) as admin:
        address = admin.info.host
        port = admin.info.port
        for principal, role in roles.items():
            admin.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE "
                    "NOREPLICATION NOBYPASSRLS PASSWORD {}"
                ).format(sql.Identifier(role), sql.Literal(passwords[principal]))
            )
        for database in (source_database, target_database):
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
            owned_oids[database] = admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (database,)
            ).fetchone()[0]
            database_url = f"{admin_url.rsplit('/', 1)[0]}/{database}"
            with psycopg.connect(database_url, autocommit=True) as connection:
                connection.execute("CREATE EXTENSION vector")
                connection.execute(
                    sql.SQL("GRANT CONNECT, CREATE ON DATABASE {} TO {}").format(
                        sql.Identifier(database), sql.Identifier(roles["migrator"])
                    )
                )
        source_url = f"{admin_url.rsplit('/', 1)[0]}/{source_database}"
        target_url = f"{admin_url.rsplit('/', 1)[0]}/{target_database}"
    try:
        yield source_url, target_url, roles, passwords, address, port
    finally:
        with psycopg.connect(admin_url, autocommit=True) as admin:
            for database in (source_database, target_database):
                current = admin.execute(
                    "SELECT oid FROM pg_database WHERE datname=%s", (database,)
                ).fetchone()
                if current != (owned_oids[database],):
                    raise RuntimeError("Recovery database identity changed; preserve it")
                for _ in range(40):
                    clients = admin.execute(
                        "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (current[0],)
                    ).fetchone()[0]
                    if not clients:
                        break
                    time.sleep(0.05)
                if clients:
                    raise RuntimeError("Recovery database has active clients; preserve it")
                assert admin.execute(
                    "SELECT oid FROM pg_database WHERE datname=%s", (database,)
                ).fetchone() == (owned_oids[database],)
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
                assert (
                    admin.execute(
                        "SELECT oid FROM pg_database WHERE datname=%s", (database,)
                    ).fetchone()
                    is None
                )
            for role in roles.values():
                admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def _artifact(
    inventory_digest: str,
    migration_set_digest: str,
    *,
    current: bool,
) -> ArtifactEvidence:
    marker = "b" if current else "a"
    return ArtifactEvidence(
        manifest_schema_version="fyralis-release-manifest-v1",
        manifest_digest=marker * 64,
        source_revision=marker * 40,
        source_tree_digest=marker * 64,
        wheel_filename="fyralis-0.1.0-py3-none-any.whl",
        wheel_digest=marker * 64,
        image_digest="sha256:" + marker * 64,
        migration_set_digest=migration_set_digest,
        migration_inventory_digest=inventory_digest,
        signature_status="pending_external_oidc",
        database_access_policy_digest=(
            hashlib.sha256(POLICY.read_bytes()).hexdigest() if current else None
        ),
    )


@pytest.mark.postgres
def test_snapshot_backup_fresh_restore_and_exact_state_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pg_dump_path = shutil.which("pg_dump")
    pg_restore_path = shutil.which("pg_restore")
    if pg_dump_path is None or pg_restore_path is None:
        pytest.skip("PostgreSQL 16 client tools are unavailable")
    pg_dump, pg_dump_version, pg_dump_digest = verified_tool(
        Path(pg_dump_path), expected_name="pg_dump"
    )
    pg_restore, pg_restore_version, pg_restore_digest = verified_tool(
        Path(pg_restore_path), expected_name="pg_restore"
    )

    with _recovery_databases() as (
        source_url,
        target_url,
        roles,
        passwords,
        host,
        port,
    ):
        source_database = source_url.rsplit("/", 1)[1]
        target_database = target_url.rsplit("/", 1)[1]
        migrator_source = PostgresConnectionSettings(
            host=host,
            port=port,
            database=source_database,
            user=roles["migrator"],
            password=passwords["migrator"],
        )
        backup_source = PostgresConnectionSettings(
            host=host,
            port=port,
            database=source_database,
            user=roles["backup"],
            password=passwords["backup"],
        )
        migrator_target = PostgresConnectionSettings(
            host=host,
            port=port,
            database=target_database,
            user=roles["migrator"],
            password=passwords["migrator"],
        )

        with psycopg.connect(**migrator_source.connect_keywords(), autocommit=True) as connection:
            apply_migrations(connection)
        ledger = EvidenceLedger(
            lambda: psycopg.connect(**migrator_source.connect_keywords()),
            clock=FrozenClock(datetime(2026, 9, 3, 12, 0, tzinfo=UTC)),
        )
        tenant = TenantId("tenant-recovery-proof")
        ledger.register_source(source_descriptor(tenant, "recovery-source"))
        append = ledger.append(
            candidate(
                tenant,
                "recovery-source",
                "issue-1",
                "revision-1",
                order=1,
                content="Sanitized recovery proof — café 東京",
            ),
            "recovery-command-1",
        )
        other_tenant = TenantId("tenant-recovery-other")
        ledger.register_source(source_descriptor(other_tenant, "recovery-other"))
        other_append = ledger.append(
            candidate(
                other_tenant,
                "recovery-other",
                "issue-2",
                "revision-2",
                order=1,
                content="Other tenant must also survive backup",
            ),
            "recovery-command-2",
        )

        with psycopg.connect(source_url, autocommit=True) as admin:
            apply_database_access_policy(admin, roles)
            apply_database_access_policy(admin, roles)
            assert inspect_database_access_policy(admin, roles) == ()
            assert admin.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == 2
            assert admin.execute("SELECT count(*) FROM evidence.route_outbox").fetchone()[0] == 2
            admin.execute(
                "INSERT INTO tool_execution.staff_questions "
                "(tenant_id,question_id,owner_id,recipient,case_id,question,required_compartments) "
                "VALUES (%s,'q1','operator','recipient','case','Synthetic private question',ARRAY['restricted']),"
                "(%s,'q2','operator','recipient','case','Other tenant private question',ARRAY['restricted'])",
                (str(tenant), str(other_tenant)),
            )

        # FORCE RLS still filters the table owner; backup is the sole role exception.
        with psycopg.connect(**migrator_source.connect_keywords()) as ordinary:
            ordinary.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (str(tenant),))
            ordinary.execute("SELECT set_config('fyralis.principal_id','operator',true)")
            assert ordinary.execute(
                "SELECT count(*) FROM tool_execution.staff_questions"
            ).fetchone() == (0,)
            ordinary.execute(
                "SELECT set_config('fyralis.staff_compartments','[\"restricted\"]',true)"
            )
            assert ordinary.execute(
                "SELECT tenant_id,question_id FROM tool_execution.staff_questions"
            ).fetchall() == [(str(tenant), "q1")]
            ordinary.execute("SELECT set_config('fyralis.principal_id','outsider',true)")
            assert ordinary.execute(
                "SELECT count(*) FROM tool_execution.staff_questions"
            ).fetchone() == (0,)

        # Ordinary sessions retain tenant isolation; the backup binding is never PUBLIC.
        with psycopg.connect(
            host=host,
            port=port,
            dbname=source_database,
            user=roles["evidence-coordinator"],
            password=passwords["evidence-coordinator"],
        ) as runtime:
            assert runtime.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == 0
            runtime.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (str(tenant),))
            assert runtime.execute("SELECT tenant_id FROM evidence.items").fetchall() == [
                (str(tenant),)
            ]
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                runtime.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(roles["backup"])))

        with psycopg.connect(**backup_source.connect_keywords(), autocommit=True) as backup:
            assert backup.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == 2
            assert backup.execute(
                "SELECT count(*) FROM tool_execution.staff_questions"
            ).fetchone() == (2,)
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                backup.execute("DELETE FROM tool_execution.staff_questions")
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                backup.execute("DELETE FROM evidence.items")

        mutations = (
            ("missing", "DROP POLICY fyralis_backup_read_all ON evidence.items"),
            ("filtered", "ALTER POLICY fyralis_backup_read_all ON evidence.items USING (false)"),
            (
                "audience-public",
                "ALTER POLICY fyralis_staff_question_access ON tool_execution.staff_questions TO PUBLIC",
            ),
            ("public", "ALTER POLICY fyralis_backup_read_all ON evidence.items TO PUBLIC"),
            (
                "other-table",
                "DROP POLICY fyralis_backup_read_all ON connector_runtime.current_gmail_mailbox_state",
            ),
            (
                "restrictive",
                sql.SQL(
                    "CREATE POLICY backup_restrictive ON evidence.items AS RESTRICTIVE "
                    "FOR SELECT TO {} USING (false)"
                ).format(sql.Identifier(roles["backup"])),
            ),
        )
        for name, mutation in mutations:
            with psycopg.connect(source_url, autocommit=True) as admin:
                baseline_schema = recovery.database_schema_digest(admin)
                admin.execute(mutation)
                assert recovery.database_schema_digest(admin) != baseline_schema
                assert any(
                    "row-security" in v for v in inspect_database_access_policy(admin, roles)
                )
            rejected = tmp_path / f"rejected-{name}.dump"
            with pytest.raises(
                RuntimeError, match="complete row-security visibility"
            ) as rejected_request:
                run_snapshot_backup(pg_dump=pg_dump, dump=rejected, source=backup_source)
            assert "administrator" in str(rejected_request.value)
            assert "inspect/reapply" in str(rejected_request.value)
            assert not rejected.exists()
            with psycopg.connect(source_url, autocommit=True) as admin:
                if name == "restrictive":
                    with pytest.raises(RuntimeError, match="row-security"):
                        apply_database_access_policy(admin, roles)
                    admin.execute("DROP POLICY backup_restrictive ON evidence.items")
                apply_database_access_policy(admin, roles)
                assert inspect_database_access_policy(admin, roles) == ()
                assert recovery.database_schema_digest(admin) == baseline_schema

        original_command = recovery.backup_command

        def locked_command(*args, **kwargs):
            with psycopg.connect(source_url, autocommit=True) as admin:
                admin.execute("SET lock_timeout = '100ms'")
                with pytest.raises(psycopg.errors.LockNotAvailable):
                    admin.execute(
                        "ALTER POLICY fyralis_backup_read_all ON evidence.items USING (false)"
                    )
            return original_command(*args, **kwargs)

        monkeypatch.setattr(recovery, "backup_command", locked_command)

        dump = tmp_path / "backup.dump"
        source_snapshot, source_inventory, dump_digest = run_snapshot_backup(
            pg_dump=pg_dump,
            dump=dump,
            source=backup_source,
        )
        toc = archive_toc(pg_restore, dump)

        other_version = "0.8.6" if source_snapshot.vector_version == "0.8.7" else "0.8.7"
        with pytest.raises(RuntimeError, match="fresh restore target does not provide"):
            run_restore(
                pg_restore=pg_restore,
                dump=dump,
                expected_archive_digest=dump_digest,
                target=migrator_target,
                expected_vector_version=other_version,
            )
        run_restore(
            pg_restore=pg_restore,
            dump=dump,
            expected_archive_digest=dump_digest,
            target=migrator_target,
            expected_vector_version=source_snapshot.vector_version,
        )
        with pytest.raises(RuntimeError, match="already contains"):
            run_restore(
                pg_restore=pg_restore,
                dump=dump,
                expected_archive_digest=dump_digest,
                target=migrator_target,
            )

        with psycopg.connect(target_url, autocommit=True) as admin:
            apply_database_access_policy(admin, roles)
            assert inspect_database_access_policy(admin, roles) == ()
        with psycopg.connect(
            host=host,
            port=port,
            dbname=target_database,
            user=roles["backup"],
            password=passwords["backup"],
        ) as restored_backup:
            restored_snapshot, restored_inventory = capture_database_snapshot(restored_backup)
            rows = restored_backup.execute(
                "SELECT evidence_id, content FROM evidence.items"
            ).fetchall()
            assert set(rows) == {
                (str(append.evidence.evidence_id), "Sanitized recovery proof — café 東京"),
                (str(other_append.evidence.evidence_id), "Other tenant must also survive backup"),
            }
            assert (
                restored_backup.execute("SELECT count(*) FROM evidence.route_outbox").fetchone()[0]
                == 2
            )

        assert (
            compare_release_inventories(
                source_inventory,
                source_inventory,
                source_inventory,
                restored_inventory,
            )
            == "exact_no_schema_delta"
        )
        assert source_snapshot == restored_snapshot

        inventory_digest = migration_inventory_digest(source_inventory)
        bundle = load_migration_bundle()
        receipt = build_local_recovery_receipt(
            run_id=uuid.uuid4().hex,
            completed_at="2026-09-03T12:00:00Z",
            previous_artifact=_artifact(
                inventory_digest,
                bundle.migration_set_digest,
                current=False,
            ),
            current_artifact=_artifact(
                inventory_digest,
                bundle.migration_set_digest,
                current=True,
            ),
            migration_inventory=source_inventory,
            source_database=source_snapshot,
            restored_database=restored_snapshot,
            dump=dump,
            schemas=APPLICATION_SCHEMAS,
            pg_dump=pg_dump,
            pg_restore=pg_restore,
            database_image=DATABASE_IMAGES_BY_VECTOR_VERSION[source_snapshot.vector_version],
            access_policy=POLICY,
        )
        assert receipt.backup.pg_dump_version == pg_dump_version
        assert receipt.backup.pg_dump_binary_digest == pg_dump_digest
        assert receipt.restore.pg_restore_version == pg_restore_version
        assert receipt.restore.pg_restore_binary_digest == pg_restore_digest
        assert receipt.backup.archive_toc_digest == hashlib.sha256(toc).hexdigest()
        receipt_path = tmp_path / "recovery-receipt.json"
        write_receipt_exclusive(receipt, receipt_path)
        assert RecoveryReceipt.from_bytes(receipt_path.read_bytes()) == receipt

        tampered = tmp_path / "tampered.dump"
        damaged = bytearray(dump.read_bytes())
        damaged[0] ^= 0xFF
        tampered.write_bytes(damaged)
        with pytest.raises(RuntimeError, match="TOC"):
            archive_toc(pg_restore, tampered)
        with pytest.raises(RuntimeError, match="digest"):
            run_restore(
                pg_restore=pg_restore,
                dump=tampered,
                expected_archive_digest=dump_digest,
                target=migrator_target,
            )


@pytest.mark.postgres
def test_exact_pr1b_artifact_migration_bytes_match_current_when_available() -> None:
    manifest = PR1B / "release-manifest.json"
    wheel = PR1B / "wheel" / "fyralis-0.1.0-py3-none-any.whl"
    if not manifest.is_file() or not wheel.is_file():
        pytest.skip("exact unpublished PR 1B local candidate is unavailable")

    previous, previous_inventory = load_artifact_evidence(manifest, wheel)
    current_bundle = load_migration_bundle()
    current_inventory = tuple(
        sorted(
            (
                component.name,
                migration,
                current_bundle.file_digests[migration],
            )
            for component in current_bundle.components
            for migration in component.migrations
        )
    )

    assert previous.source_revision == "95629bb3abdfd6218c260250fc42995610ed7fb6"
    assert previous.image_digest == (
        "sha256:5fb14490b3093b31cf34619e2a29944e9aa09564b6a0395ca5da403ffdf465f7"
    )
    assert previous.database_access_policy_digest is None
    assert previous_inventory == current_inventory
    assert previous.migration_set_digest == current_bundle.migration_set_digest


@pytest.mark.postgres
def test_snapshot_backup_rejects_unreviewed_objects_before_dump(tmp_path: Path) -> None:
    pg_dump_path = shutil.which("pg_dump")
    if pg_dump_path is None:
        pytest.skip("PostgreSQL 16 client tools are unavailable")
    pg_dump, _version, _digest = verified_tool(Path(pg_dump_path), expected_name="pg_dump")

    with _recovery_databases() as (source_url, _target_url, roles, passwords, host, port):
        source_database = source_url.rsplit("/", 1)[1]
        with psycopg.connect(source_url, autocommit=True) as admin:
            admin.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(roles["migrator"])))
            apply_migrations(admin)
            admin.execute("RESET ROLE")
            apply_database_access_policy(admin, roles)
            assert inspect_database_access_policy(admin, roles) == ()
            admin.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(roles["migrator"])))
            admin.execute("CREATE VIEW evidence.unreviewed_view AS SELECT 1 AS value")
            admin.execute("RESET ROLE")

        with pytest.raises(RuntimeError, match="object inventory is unapproved"):
            run_snapshot_backup(
                pg_dump=pg_dump,
                dump=tmp_path / "must-not-exist.dump",
                source=PostgresConnectionSettings(
                    host=host,
                    port=port,
                    database=source_database,
                    user=roles["backup"],
                    password=passwords["backup"],
                ),
            )

        assert not (tmp_path / "must-not-exist.dump").exists()


@pytest.mark.postgres
def test_schema_digest_includes_sequence_definition() -> None:
    with _recovery_databases() as (source_url, _target_url, roles, _passwords, _host, _port):
        with psycopg.connect(source_url, autocommit=True) as admin:
            admin.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(roles["migrator"])))
            apply_migrations(admin)
            admin.execute("RESET ROLE")
            original, _inventory = capture_database_snapshot(admin)
            admin.execute(
                "ALTER SEQUENCE "
                "semantic_runs.object_local_state_entry_versions_learning_sequence_seq "
                "INCREMENT BY 7"
            )
            changed, _inventory = capture_database_snapshot(admin)

        assert changed.schema_digest != original.schema_digest
        assert changed.logical_state_digest == original.logical_state_digest


@pytest.mark.postgres
@pytest.mark.parametrize("profile", ["github-228", "collaboration-245"])
def test_deployed_migration_prefix_upgrades_and_restores_synthetic_evidence(
    tmp_path: Path, profile: str
) -> None:
    """Rehearse verified SQL prefixes, not copies of live data or historical runtime images."""
    spec = json.loads(
        (ROOT / "tests/deployment/fixtures/ingestion-deployed-prefixes-20261203.json").read_text()
    )["profiles"][profile]
    current = load_migration_bundle()
    baseline = tmp_path / "baseline-migrations"
    baseline.mkdir()
    manifest = []
    inventory = []
    for component in current.components:
        paths = component.migrations[: spec["component_prefix_counts"][component.name]]
        manifest.append({"name": component.name, "migrations": list(paths)})
        for relative in paths:
            data = current.root.joinpath(*relative.split("/")).read_bytes()
            assert hashlib.sha256(data).hexdigest() == current.file_digests[relative]
            target = baseline / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            inventory.append((component.name, relative, current.file_digests[relative]))
    assert len(inventory) == spec["migration_count"]
    assert migration_inventory_digest(tuple(sorted(inventory))) == spec["inventory_digest"]
    (baseline / "manifest.json").write_text(json.dumps({"components": manifest}))
    previous = load_migration_bundle(baseline)
    with _recovery_databases() as (source_url, target_url, roles, passwords, host, port):
        source = PostgresConnectionSettings(
            host=host,
            port=port,
            database=source_url.rsplit("/", 1)[1],
            user=roles["migrator"],
            password=passwords["migrator"],
        )
        target = PostgresConnectionSettings(
            host=host,
            port=port,
            database=target_url.rsplit("/", 1)[1],
            user=roles["migrator"],
            password=passwords["migrator"],
        )
        with psycopg.connect(**source.connect_keywords(), autocommit=True) as connection:
            apply_migrations(connection, bundle=previous)
        ledger = EvidenceLedger(
            lambda: psycopg.connect(**source.connect_keywords()),
            clock=FrozenClock(datetime(2026, 9, 3, 12, tzinfo=UTC)),
        )
        tenant = TenantId("tenant-prefix-proof")
        ledger.register_source(source_descriptor(tenant, "prefix-source"))
        append = ledger.append(
            candidate(
                tenant,
                "prefix-source",
                "item-1",
                "revision-1",
                order=1,
                content="Synthetic pre-upgrade Evidence",
            ),
            "prefix-command",
        )
        with psycopg.connect(source_url, autocommit=True) as admin:
            before = {
                table: admin.execute(
                    sql.SQL(
                        "SELECT to_jsonb(snapshot_row)::text FROM {} AS snapshot_row ORDER BY to_jsonb(snapshot_row)::text"
                    ).format(sql.Identifier("evidence", table))
                ).fetchall()
                for table in ("items", "route_outbox")
            }
            with pytest.raises(RuntimeError, match="inventory"):
                apply_database_access_policy(admin, roles)
        with psycopg.connect(**source.connect_keywords(), autocommit=True) as connection:
            apply_migrations(connection, bundle=current)
            apply_migrations(connection, bundle=current)
        with psycopg.connect(source_url, autocommit=True) as admin:
            for table, rows in before.items():
                assert len(rows) == 1
                after = admin.execute(
                    sql.SQL(
                        "SELECT to_jsonb(snapshot_row)::text FROM {} AS snapshot_row ORDER BY to_jsonb(snapshot_row)::text"
                    ).format(sql.Identifier("evidence", table))
                ).fetchall()
                assert len(after) == len(rows)
                for (old_json,), (new_json,) in zip(rows, after, strict=True):
                    old, new = json.loads(old_json), json.loads(new_json)
                    added = {"content_search_document"} if table == "items" else set()
                    assert set(new) - set(old) == added
                    assert {key: new[key] for key in old} == old
            assert admin.execute(
                "SELECT bool_and(content_search_document = to_tsvector('simple'::regconfig, content)) "
                "FROM evidence.items"
            ).fetchone() == (True,)
            apply_database_access_policy(admin, roles)
            assert inspect_database_access_policy(admin, roles) == ()
        backup_source = PostgresConnectionSettings(
            host=host,
            port=port,
            database=source.database,
            user=roles["backup"],
            password=passwords["backup"],
        )
        pg_dump, _, _ = verified_tool(
            Path(shutil.which("pg_dump") or "/missing/pg_dump"), expected_name="pg_dump"
        )
        pg_restore, _, _ = verified_tool(
            Path(shutil.which("pg_restore") or "/missing/pg_restore"), expected_name="pg_restore"
        )
        dump = tmp_path / "upgraded.dump"
        snapshot, upgraded_inventory, digest = run_snapshot_backup(
            pg_dump=pg_dump, dump=dump, source=backup_source
        )
        assert len(upgraded_inventory) == current.migration_count
        run_restore(
            pg_restore=pg_restore,
            dump=dump,
            expected_archive_digest=digest,
            target=target,
            expected_vector_version=snapshot.vector_version,
        )
        with psycopg.connect(target_url, autocommit=True) as admin:
            apply_database_access_policy(admin, roles)
            assert inspect_database_access_policy(admin, roles) == ()
            assert admin.execute("SELECT evidence_id,content FROM evidence.items").fetchall() == [
                (str(append.evidence.evidence_id), "Synthetic pre-upgrade Evidence")
            ]
        # Match the source's inspected observer/search_path for exact schema rendering.
        with psycopg.connect(
            host=host,
            port=port,
            dbname=target.database,
            user=roles["backup"],
            password=passwords["backup"],
        ) as reader:
            restored, restored_inventory = capture_database_snapshot(reader)
            assert restored == snapshot and restored_inventory == upgraded_inventory
        (tmp_path / "prefix-result.json").write_text(
            json.dumps(
                {
                    "profile": profile,
                    "baseline_inventory_digest": spec["inventory_digest"],
                    "upgraded_migration_count": len(upgraded_inventory),
                    "upgraded_migration_digest": snapshot.migration_inventory_digest,
                    "archive_sha256": digest,
                    "existing_evidence_and_outbox_fields_unchanged": True,
                    "generated_search_document_verified": True,
                    "restored_snapshot_equal": True,
                    "scope": "synthetic prefix upgrade only; no live-data or old-runtime qualification",
                },
                indent=2,
            )
            + "\n"
        )
