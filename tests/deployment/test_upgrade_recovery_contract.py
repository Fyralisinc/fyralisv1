from __future__ import annotations

import hashlib
import json
import os
import stat
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

import scripts.rehearse_deployment_recovery as recovery
from fyralis.app.migrations import load_migration_bundle
from fyralis.app.release import build_release_manifest
from scripts.rehearse_deployment_recovery import (
    APPLICATION_SCHEMAS,
    ArtifactEvidence,
    BackupEvidence,
    DatabaseSnapshot,
    PostgresConnectionSettings,
    RecoveryReceipt,
    RestoreEvidence,
    backup_command,
    build_local_recovery_receipt,
    compare_release_inventories,
    create_exclusive_archive,
    load_artifact_evidence,
    migration_inventory_digest,
    restore_command,
    validate_archive_toc,
    write_receipt_exclusive,
)

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "deploy" / "release" / "database-access-v1.json"
INVENTORY = (
    ("evidence", "evidence/001_schema.sql", "a" * 64),
    ("evidence", "evidence/002_ledger.sql", "b" * 64),
)


def _toc() -> bytes:
    return (
        "; strict archive listing\n"
        + "".join(
            f"{index}; 2615 {index} SCHEMA - {schema} owner\n"
            for index, schema in enumerate(APPLICATION_SCHEMAS, start=1)
        )
    ).encode()


def _artifact(*, marker: str = "a", policy_digest: str | None = None) -> ArtifactEvidence:
    return ArtifactEvidence(
        manifest_schema_version="fyralis-release-manifest-v1",
        manifest_digest=marker * 64,
        source_revision=marker * 40,
        source_tree_digest=marker * 64,
        wheel_filename="fyralis-0.1.0-py3-none-any.whl",
        wheel_digest=marker * 64,
        image_digest="sha256:" + marker * 64,
        migration_set_digest="9" * 64,
        migration_inventory_digest=migration_inventory_digest(INVENTORY),
        signature_status="pending_external_oidc",
        database_access_policy_digest=policy_digest,
    )


def _database_snapshot() -> DatabaseSnapshot:
    return DatabaseSnapshot(
        postgres_server_version_num=160015,
        postgres_server_version="16.15",
        vector_version="0.8.6",
        migration_inventory_digest=migration_inventory_digest(INVENTORY),
        schema_digest="c" * 64,
        logical_state_digest="d" * 64,
    )


def _receipt(tmp_path: Path) -> tuple[RecoveryReceipt, Path]:
    dump = tmp_path / "backup.dump"
    dump.write_bytes(b"immutable custom-format fixture")
    previous = _artifact(marker="a")
    current = _artifact(marker="b", policy_digest=hashlib.sha256(POLICY.read_bytes()).hexdigest())
    snapshot = _database_snapshot()
    receipt = RecoveryReceipt(
        run_id="0123456789abcdef0123456789abcdef",
        completed_at="2026-09-03T12:00:00Z",
        previous_artifact=previous,
        current_artifact=current,
        migration_inventory=INVENTORY,
        compatibility="exact_no_schema_delta",
        database_image=(
            "pgvector/pgvector:0.8.6-pg16-bookworm@"
            "sha256:eac621400b7b7ff52493883e41e930e3d104695fea5b68cc0c42370cf7880067"
        ),
        access_policy_schema_version="fyralis-database-access-policy-v1",
        access_policy_digest=hashlib.sha256(POLICY.read_bytes()).hexdigest(),
        source_database=snapshot,
        restored_database=snapshot,
        backup=BackupEvidence(
            archive_filename=dump.name,
            archive_size_bytes=dump.stat().st_size,
            archive_digest=hashlib.sha256(dump.read_bytes()).hexdigest(),
            archive_toc_digest=hashlib.sha256(_toc()).hexdigest(),
            schemas=APPLICATION_SCHEMAS,
            snapshot_mode="repeatable_read_exported_snapshot",
            pg_dump_version="pg_dump (PostgreSQL) 16.15",
            pg_dump_binary_digest="e" * 64,
        ),
        restore=RestoreEvidence(
            pg_restore_version="pg_restore (PostgreSQL) 16.15",
            pg_restore_binary_digest="f" * 64,
        ),
    )
    return receipt, dump


def test_connection_settings_hide_credentials_and_reject_conninfo_injection() -> None:
    connection = PostgresConnectionSettings(
        host="127.0.0.1",
        port=5432,
        database="fyralis_proof",
        user="fyralis_backup",
        password="do-not-log-this",
    )

    assert connection.command_environment() == {
        "PGHOST": "127.0.0.1",
        "PGPORT": "5432",
        "PGDATABASE": "fyralis_proof",
        "PGUSER": "fyralis_backup",
        "PGPASSWORD": "do-not-log-this",
    }
    assert "do-not-log-this" not in repr(connection)

    for field, value in (
        ("host", "host=attacker.invalid"),
        ("host", "--help"),
        ("database", "dbname=postgres"),
        ("database", "postgresql://attacker/database"),
        ("user", "-Uadmin"),
        ("password", "secret\nPGOPTIONS=-c role=admin"),
    ):
        values: dict[str, object] = {
            "host": "localhost",
            "port": 5432,
            "database": "fyralis",
            "user": "fyralis_backup",
            "password": "secret",
        }
        values[field] = value
        with pytest.raises(ValueError, match="PostgreSQL connection"):
            PostgresConnectionSettings(**values)  # type: ignore[arg-type]


def test_backup_and_restore_commands_use_environment_and_standard_streams() -> None:
    assert tuple(recovery.load_database_access_policy()["schemas"]) == APPLICATION_SCHEMAS
    backup = backup_command(
        Path("/usr/lib/postgresql/16/bin/pg_dump"),
        snapshot_id="00000003-0000001B-1",
    )
    restore = restore_command(Path("/usr/lib/postgresql/16/bin/pg_restore"))

    assert backup == [
        "/usr/lib/postgresql/16/bin/pg_dump",
        "--no-password",
        "--format=custom",
        "--enable-row-security",
        "--no-owner",
        "--no-privileges",
        "--strict-names",
        "--snapshot=00000003-0000001B-1",
        *(option for schema in APPLICATION_SCHEMAS for option in ("--schema", schema)),
    ]
    assert restore == [
        "/usr/lib/postgresql/16/bin/pg_restore",
        "--no-password",
        "--exit-on-error",
        "--single-transaction",
        "--no-owner",
        "--no-privileges",
        "--dbname=",
    ]
    serialized = json.dumps([backup, restore])
    assert "postgresql://" not in serialized
    assert "backup.dump" not in serialized


def test_archive_creation_is_exclusive_private_and_never_follows_symlinks(
    tmp_path: Path,
) -> None:
    archive = tmp_path / "backup.dump"
    with create_exclusive_archive(archive) as output:
        output.write(b"custom archive")
    assert stat.S_IMODE(archive.stat().st_mode) == 0o600

    with pytest.raises(FileExistsError):
        create_exclusive_archive(archive)

    target = tmp_path / "target"
    target.write_bytes(b"preserve")
    link = tmp_path / "link.dump"
    link.symlink_to(target)
    with pytest.raises(FileExistsError):
        create_exclusive_archive(link)
    assert target.read_bytes() == b"preserve"


def test_archive_toc_allows_only_the_exact_application_schemas() -> None:
    valid = b""";
1; 2615 1 SCHEMA - evidence owner
2; 1259 2 TABLE evidence items owner
3; 0 2 TABLE DATA evidence items owner
4; 2606 2 CONSTRAINT evidence items items_pkey owner
5; 2620 2 TRIGGER evidence items append_only owner
6; 3256 3 POLICY evidence items fyralis_backup_read_all owner
7; 0 2 ROW SECURITY evidence items owner
8; 0 5 SEQUENCE OWNED BY evidence item_sequence owner
9; 2604 6 DEFAULT evidence items sequence owner
"""
    assert validate_archive_toc(valid, require_all_schemas=False) == ("evidence",)

    with pytest.raises(RuntimeError, match="unapproved schema"):
        validate_archive_toc(
            valid + b"5; 2615 3 SCHEMA - attacker owner\n",
            require_all_schemas=False,
        )
    with pytest.raises(RuntimeError, match="unsupported entry"):
        validate_archive_toc(
            valid + b"6; 0 0 ACL evidence TABLE items owner\n",
            require_all_schemas=False,
        )
    for entry in (
        b"8; 3256 4 POLICY attacker items fyralis_backup_read_all owner\n",
        b"8; 0 4 ROW SECURITY attacker items owner\n",
        b"9; 0 5 SEQUENCE OWNED BY attacker item_sequence owner\n",
        b"10; 2604 6 DEFAULT attacker items sequence owner\n",
    ):
        with pytest.raises(RuntimeError, match="unapproved schema"):
            validate_archive_toc(valid + entry, require_all_schemas=False)


def test_mixed_release_compatibility_is_exact_and_fails_closed_on_any_delta() -> None:
    digest = migration_inventory_digest(INVENTORY)

    assert compare_release_inventories(INVENTORY, INVENTORY, INVENTORY, INVENTORY) == (
        "exact_no_schema_delta"
    )
    assert digest == migration_inventory_digest(tuple(reversed(INVENTORY)))

    changed = (INVENTORY[0], (INVENTORY[1][0], INVENTORY[1][1], "c" * 64))
    for values, message in (
        ((INVENTORY[:1], INVENTORY, INVENTORY, INVENTORY), "reviewed schema delta"),
        ((INVENTORY, changed, INVENTORY, INVENTORY), "reviewed schema delta"),
        ((INVENTORY, INVENTORY, INVENTORY[:1], INVENTORY), "source database"),
        ((INVENTORY, INVENTORY, INVENTORY, changed), "restored database"),
    ):
        with pytest.raises(RuntimeError, match=message):
            compare_release_inventories(*values)

    duplicate = (INVENTORY[0], INVENTORY[0])
    with pytest.raises(RuntimeError, match="duplicate"):
        migration_inventory_digest(duplicate)


def test_artifact_evidence_is_derived_from_exact_manifest_and_wheel(tmp_path: Path) -> None:
    wheel = tmp_path / "fyralis-0.1.0-py3-none-any.whl"
    bundle = load_migration_bundle()
    with zipfile.ZipFile(wheel, "w") as archive:
        for relative in ("manifest.json", *bundle.migration_paths):
            archive.writestr(
                f"fyralis/migrations/{relative}",
                bundle.root.joinpath(*relative.split("/")).read_bytes(),
            )
        archive.writestr("fyralis/release/database-access-v1.json", POLICY.read_bytes())
    manifest = build_release_manifest(
        source_revision="a" * 40,
        source_tree_digest="b" * 64,
        uv_lock_digest="c" * 64,
        wheel_filename=wheel.name,
        wheel_digest=hashlib.sha256(wheel.read_bytes()).hexdigest(),
        image_digest="sha256:" + "d" * 64,
        sbom_digest="e" * 64,
        scan_report_digest="f" * 64,
        scan_database_built_at="2026-09-03T00:00:00Z",
    )
    manifest_path = tmp_path / "release-manifest.json"
    manifest_path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")

    evidence, inventory = load_artifact_evidence(manifest_path, wheel)

    assert evidence.manifest_schema_version == "fyralis-release-manifest-v1"
    assert evidence.wheel_digest == hashlib.sha256(wheel.read_bytes()).hexdigest()
    assert evidence.database_access_policy_digest == hashlib.sha256(POLICY.read_bytes()).hexdigest()
    assert evidence.migration_set_digest == bundle.migration_set_digest
    assert inventory == tuple(
        sorted(
            (component.name, migration, bundle.file_digests[migration])
            for component in bundle.components
            for migration in component.migrations
        )
    )

    wheel.write_bytes(wheel.read_bytes() + b"tampered")
    with pytest.raises(RuntimeError, match="wheel digest"):
        load_artifact_evidence(manifest_path, wheel)


def test_pr_1b_style_artifact_without_access_policy_remains_valid_n_minus_one(
    tmp_path: Path,
) -> None:
    wheel = tmp_path / "fyralis-0.1.0-py3-none-any.whl"
    bundle = load_migration_bundle()
    with zipfile.ZipFile(wheel, "w") as archive:
        for relative in ("manifest.json", *bundle.migration_paths):
            archive.writestr(
                f"fyralis/migrations/{relative}",
                bundle.root.joinpath(*relative.split("/")).read_bytes(),
            )
    manifest = build_release_manifest(
        source_revision="a" * 40,
        source_tree_digest="b" * 64,
        uv_lock_digest="c" * 64,
        wheel_filename=wheel.name,
        wheel_digest=hashlib.sha256(wheel.read_bytes()).hexdigest(),
        image_digest="sha256:" + "d" * 64,
        sbom_digest="e" * 64,
        scan_report_digest="f" * 64,
        scan_database_built_at="2026-09-03T00:00:00Z",
    )
    manifest_path = tmp_path / "release-manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    evidence, inventory = load_artifact_evidence(manifest_path, wheel)

    assert evidence.database_access_policy_digest is None
    assert migration_inventory_digest(inventory) == evidence.migration_inventory_digest


def test_artifact_loader_inspects_the_same_wheel_bytes_it_hashes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wheel = tmp_path / "fyralis-0.1.0-py3-none-any.whl"
    bundle = load_migration_bundle()
    with zipfile.ZipFile(wheel, "w") as archive:
        for relative in ("manifest.json", *bundle.migration_paths):
            archive.writestr(
                f"fyralis/migrations/{relative}",
                bundle.root.joinpath(*relative.split("/")).read_bytes(),
            )
    original_wheel = wheel.read_bytes()
    manifest = build_release_manifest(
        source_revision="a" * 40,
        source_tree_digest="b" * 64,
        uv_lock_digest="c" * 64,
        wheel_filename=wheel.name,
        wheel_digest=hashlib.sha256(original_wheel).hexdigest(),
        image_digest="sha256:" + "d" * 64,
        sbom_digest="e" * 64,
        scan_report_digest="f" * 64,
        scan_database_built_at="2026-09-03T00:00:00Z",
    )
    manifest_path = tmp_path / "release-manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    original_reader = recovery._regular_file_bytes

    def swap_after_read(path: Path, *, context: str) -> bytes:
        content = original_reader(path, context=context)
        if path == wheel:
            path.write_bytes(b"replacement after captured read")
        return content

    monkeypatch.setattr(recovery, "_regular_file_bytes", swap_after_read)

    evidence, inventory = load_artifact_evidence(manifest_path, wheel)

    assert evidence.wheel_digest == hashlib.sha256(original_wheel).hexdigest()
    assert inventory == tuple(
        sorted(
            (component.name, migration, bundle.file_digests[migration])
            for component in bundle.components
            for migration in component.migrations
        )
    )
    assert wheel.read_bytes() == b"replacement after captured read"


def test_recovery_receipt_is_derived_canonical_strict_and_dump_bound(tmp_path: Path) -> None:
    receipt, dump = _receipt(tmp_path)

    encoded = receipt.canonical_bytes()
    assert encoded.endswith(b"\n")
    assert RecoveryReceipt.from_bytes(encoded) == receipt
    receipt.verify_dump(dump)
    assert b"application_result" not in encoded
    assert b"archive_restore_result" not in encoded
    assert b"do-not-log-this" not in encoded

    dump.write_bytes(b"tampered")
    with pytest.raises(RuntimeError, match="digest"):
        receipt.verify_dump(dump)


def test_recovery_receipt_rejects_unknown_duplicate_noncanonical_and_conflicting_state(
    tmp_path: Path,
) -> None:
    receipt, _dump = _receipt(tmp_path)
    value = receipt.as_dict()

    unknown = dict(value, unexpected=True)
    with pytest.raises(ValueError, match="fields"):
        RecoveryReceipt.from_bytes(json.dumps(unknown).encode())

    duplicate = receipt.canonical_bytes().replace(
        b'{"access_policy":',
        b'{"schema_version":"duplicate","access_policy":',
        1,
    )
    with pytest.raises(ValueError, match="duplicate JSON field"):
        RecoveryReceipt.from_bytes(duplicate)

    noncanonical = json.dumps(value, indent=2).encode()
    with pytest.raises(ValueError, match="canonical"):
        RecoveryReceipt.from_bytes(noncanonical)

    changed_restore = receipt.as_dict()
    assert isinstance(changed_restore["restored_database"], dict)
    changed_restore["restored_database"]["logical_state_digest"] = "0" * 64
    changed_bytes = (
        json.dumps(changed_restore, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    with pytest.raises(ValueError, match="logical state"):
        RecoveryReceipt.from_bytes(changed_bytes)

    with pytest.raises(ValueError, match="UTC"):
        replace(receipt, completed_at="2026-09-03T12:00:00+01:00")


def test_backup_evidence_rejects_boolean_or_untyped_archive_size(tmp_path: Path) -> None:
    receipt, _dump = _receipt(tmp_path)
    raw = receipt.backup.as_dict()

    for invalid in (True, "24"):
        raw["archive_size_bytes"] = invalid
        with pytest.raises(ValueError, match="archive size"):
            BackupEvidence.from_dict(raw)


def test_historical_schema_receipt_remains_readable_but_cannot_issue_current_backup(
    tmp_path: Path,
) -> None:
    receipt, _dump = _receipt(tmp_path)
    historical = replace(
        receipt, backup=replace(receipt.backup, schemas=recovery.LEGACY_APPLICATION_SCHEMAS)
    )
    assert RecoveryReceipt.from_bytes(historical.canonical_bytes()) == historical
    with pytest.raises(ValueError, match="exact application schema"):
        backup_command(
            Path("/usr/lib/postgresql/16/bin/pg_dump"),
            snapshot_id="00000003-0000001B-1",
            schemas=recovery.LEGACY_APPLICATION_SCHEMAS,
        )
    historical_toc = b"".join(
        f"{i}; 2615 {i} SCHEMA - {schema} owner\n".encode()
        for i, schema in enumerate(recovery.LEGACY_APPLICATION_SCHEMAS, 1)
    )
    with pytest.raises(RuntimeError, match="exact application schemas"):
        validate_archive_toc(historical_toc)


@pytest.mark.parametrize("version", ["0.8.6", "0.8.7"])
def test_recovery_receipt_binds_source_target_and_exact_image_version(
    tmp_path: Path, version: str
) -> None:
    receipt, _dump = _receipt(tmp_path)
    snapshot = replace(receipt.source_database, vector_version=version)
    corrected = replace(
        receipt,
        source_database=snapshot,
        restored_database=snapshot,
        database_image=recovery.DATABASE_IMAGES_BY_VECTOR_VERSION[version],
    )
    assert RecoveryReceipt.from_bytes(corrected.canonical_bytes()) == corrected
    other = "0.8.6" if version == "0.8.7" else "0.8.7"
    with pytest.raises(ValueError, match="image does not match"):
        replace(corrected, database_image=recovery.DATABASE_IMAGES_BY_VECTOR_VERSION[other])
    with pytest.raises(ValueError, match="runtime capabilities differ"):
        replace(corrected, restored_database=replace(snapshot, vector_version=other))
    with pytest.raises(ValueError, match="pinned pgvector"):
        replace(snapshot, vector_version="0.8.8")


def test_receipt_builder_derives_toc_and_tool_identity_from_the_dump(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dump = tmp_path / "backup.dump"
    dump.write_bytes(b"captured archive bytes")
    observed: list[tuple[Path, bytes]] = []

    def fake_toc(path: Path, content: bytes) -> bytes:
        observed.append((path, content))
        return _toc()

    def fake_tool(path: Path, *, expected_name: str) -> tuple[Path, str, str]:
        marker = {"pg_dump": "e", "pg_restore": "f"}[expected_name]
        return path, f"{expected_name} (PostgreSQL) 16.15", marker * 64

    monkeypatch.setattr(recovery, "_archive_toc_bytes", fake_toc)
    monkeypatch.setattr(recovery, "verified_tool", fake_tool)
    snapshot = _database_snapshot()

    receipt = build_local_recovery_receipt(
        run_id="0123456789abcdef0123456789abcdef",
        completed_at="2026-09-03T12:00:00Z",
        previous_artifact=_artifact(marker="a"),
        current_artifact=_artifact(
            marker="b",
            policy_digest=hashlib.sha256(POLICY.read_bytes()).hexdigest(),
        ),
        migration_inventory=INVENTORY,
        source_database=snapshot,
        restored_database=snapshot,
        dump=dump,
        schemas=APPLICATION_SCHEMAS,
        pg_dump=Path("/tools/pg_dump"),
        pg_restore=Path("/tools/pg_restore"),
        database_image=(
            "pgvector/pgvector:0.8.6-pg16-bookworm@"
            "sha256:eac621400b7b7ff52493883e41e930e3d104695fea5b68cc0c42370cf7880067"
        ),
        access_policy=POLICY,
    )

    assert observed == [(Path("/tools/pg_restore"), b"captured archive bytes")]
    assert receipt.backup.archive_toc_digest == hashlib.sha256(_toc()).hexdigest()


def test_receipt_write_is_exclusive_and_self_verifying(tmp_path: Path) -> None:
    receipt, _dump = _receipt(tmp_path)
    output = tmp_path / "recovery-receipt.json"

    write_receipt_exclusive(receipt, output)

    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert RecoveryReceipt.from_bytes(output.read_bytes()) == receipt
    with pytest.raises(FileExistsError):
        write_receipt_exclusive(receipt, output)


def test_environment_scrubbing_does_not_inherit_libpq_control_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PGOPTIONS", "-c role=postgres")
    monkeypatch.setenv("PGSERVICE", "host=attacker.invalid")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "must-not-reach-pg-tools")
    monkeypatch.setenv("GITHUB_TOKEN", "must-not-reach-pg-tools")
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-reach-pg-tools")
    connection = PostgresConnectionSettings(
        host="localhost",
        port=5432,
        database="fyralis",
        user="backup",
        password="secret",
    )

    environment = connection.subprocess_environment({"PATH": os.environ.get("PATH", "")})

    assert "PGOPTIONS" not in environment
    assert "PGSERVICE" not in environment
    assert "AWS_SECRET_ACCESS_KEY" not in environment
    assert "GITHUB_TOKEN" not in environment
    assert "OPENAI_API_KEY" not in environment
    assert environment["PGDATABASE"] == "fyralis"
