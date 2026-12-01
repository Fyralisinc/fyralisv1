"""Back up the quiesced local qualification database and restore only to a fresh database."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tarfile
import uuid
from pathlib import Path

import psycopg
from psycopg import sql

from scripts.rehearse_deployment_recovery import (
    database_schema_digest,
    logical_database_digest,
)

ROOT = Path("/home/sarthak/.local/share/fyralis-qualification/recovery-20261114")
ADMIN = "postgresql://postgres@127.0.0.1:55439/postgres"
SOURCE = "postgresql://postgres@127.0.0.1:55439/fyralis_github_local"


def main() -> None:
    os.umask(0o077)
    run = ROOT / uuid.uuid4().hex[:12]
    run.mkdir(mode=0o700)
    dump = run / "database.dump"
    archive = run / "state-and-github-credentials.tar"
    target = "fyralis_github_restore_" + run.name
    with psycopg.connect(SOURCE) as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        snapshot = connection.execute("SELECT pg_export_snapshot()").fetchone()
        assert snapshot is not None
        source_logical = logical_database_digest(connection)
        source_schema = database_schema_digest(connection)
        version = connection.execute(
            "SELECT extversion FROM pg_extension WHERE extname='vector'"
        ).fetchone()
        assert version is not None
        with dump.open("xb") as output:
            subprocess.run(
                [
                    "pg_dump",
                    "--format=custom",
                    "--no-owner",
                    "--no-privileges",
                    "--snapshot=" + str(snapshot[0]),
                    "--dbname=" + SOURCE,
                ],
                stdout=output,
                check=True,
            )
    with archive.open("xb") as output:
        subprocess.run(
            [
                "/home/sarthak/.local/share/fyralis-qualification/bin/kubectl",
                "--kubeconfig",
                "/home/sarthak/.local/share/fyralis-qualification/kubeconfig",
                "-n",
                "fyralis-github",
                "exec",
                "deployment/github-onboarding",
                "-c",
                "fyralis",
                "--",
                "tar",
                "-chf",
                "-",
                "-C",
                "/state",
                ".",
                "-C",
                "/var/run/secrets/fyralis/github",
                "private-key.pem",
                "webhook-secret",
                "registration.json",
            ],
            stdout=output,
            check=True,
        )
    restored_files = run / "restored-state"
    restored_files.mkdir(mode=0o700)
    with tarfile.open(archive) as bundle:
        bundle.extractall(restored_files, filter="data")
    assert (restored_files / "active/generation-2/github-installation.json").is_file()
    assert (restored_files / "private-key.pem").read_bytes().startswith(b"-----BEGIN")
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target)))
    restored_dsn = ADMIN.rsplit("/", 1)[0] + "/" + target
    subprocess.run(
        [
            "pg_restore",
            "--exit-on-error",
            "--single-transaction",
            "--no-owner",
            "--no-privileges",
            "--dbname=" + restored_dsn,
            str(dump),
        ],
        check=True,
    )
    with psycopg.connect(restored_dsn) as restored:
        restored.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        assert logical_database_digest(restored) == source_logical
        assert database_schema_digest(restored) == source_schema
        states = restored.execute(
            "SELECT installation_generation,snapshot->>'state' "
            "FROM connector_runtime.source_connection_snapshots ORDER BY installation_generation"
        ).fetchall()
        assert states == [(1, "disconnected"), (2, "healthy")]
    result = {
        "scope": "actual_local_database_and_files_not_release_certification",
        "restore_database": target,
        "backup_directory": str(run),
        "pgvector_version": version[0],
        "database_archive_sha256": hashlib.sha256(dump.read_bytes()).hexdigest(),
        "files_archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "logical_database_digest": source_logical,
        "schema_digest": source_schema,
        "logical_and_schema_restore_match": True,
        "state_and_credential_files_restored": True,
        "states": states,
        "transport_restore_included": False,
        "production_grants_reapplied": False,
    }
    (run / "receipt.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
