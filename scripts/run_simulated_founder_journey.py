"""Run one isolated synthetic company through the actual native founder application."""

import argparse
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg
from psycopg import sql

from scripts.migrate import apply_migrations
from tests.support.simulated_founder_journey import PassingPreflight, run


def restore_check(base, name):
    """Restore only this owned synthetic DB; retire the completed restore after exact OID checks."""
    target = name + "_restore"
    archive = base / "synthetic-backup.dump"
    subprocess.run(["pg_dump", "-Fc", "-d", name, "-f", str(archive)], check=True)
    with psycopg.connect(dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (target,)).fetchone()[0]
    owned = {
        "source": name,
        "database": target,
        "oid": oid,
        "purpose": "synthetic restore rehearsal",
    }
    (base / "restore-owned.json").write_text(json.dumps(owned, indent=2) + "\n")
    subprocess.run(["pg_restore", "--no-owner", "-d", target, str(archive)], check=True)
    cold = json.loads((base / "cold-input.json").read_text())
    cold["dsn"] = "dbname=" + target
    path = base / "restore-input.json"
    path.write_text(json.dumps(cold, indent=2) + "\n")
    result = subprocess.run(
        [sys.executable, "-m", "tests.support.simulated_founder_cold", str(path)],
        text=True,
        capture_output=True,
        timeout=60,
    )
    (base / "restore-result.log").write_text(result.stdout + result.stderr)
    assert result.returncode == 0, result.stdout + result.stderr
    with psycopg.connect(dbname="postgres", autocommit=True) as admin:
        row = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (target,)).fetchone()
        clients = admin.execute(
            "SELECT pid,application_name FROM pg_stat_activity WHERE datname=%s", (target,)
        ).fetchall()
        assert row == (oid,) and clients == [], (row, clients)
        admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(target)))
        assert (
            admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (target,)).fetchone()
            is None
        )
    archive.unlink()  # Compact native/model receipts retained; completed owned DB bytes retired.
    (base / "restore-retired.json").write_text(
        json.dumps(
            {
                **owned,
                "absent": True,
                "clients_before_drop": clients,
                "free_bytes": shutil.disk_usage(base).free,
            },
            indent=2,
        )
        + "\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path)
    args = parser.parse_args()
    if args.authorize_live:
        if args.preflight is None:
            parser.error("--authorize-live requires --preflight")
        PassingPreflight(args.preflight).check()
    base = args.output.resolve()
    base.parent.mkdir(parents=True, exist_ok=True)
    if not args.authorize_live:
        with base.with_suffix(".native-yield.log").open("w") as output:
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-x",
                    "--tb=short",
                    "tests/app/test_learning_normal_terminal.py::test_worker_early_terminal_restart_authority_correction_completion_and_cold",
                    "tests/semantic_loop/test_learning_provider_inquiry_batches.py::test_completed_context_accepts_later_inquiry_progress_but_rechecks_its_access",
                ],
                stdout=output,
                stderr=subprocess.STDOUT,
                check=True,
            )
    name = "fyralis_simulated_founder_" + uuid.uuid4().hex[:12]
    with psycopg.connect(dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
    state = {"database": name, "oid": oid, "source": "fresh empty synthetic DB; no company copy"}
    base.with_suffix(".owned.json").write_text(json.dumps(state, indent=2) + "\n")

    def connect():
        return psycopg.connect(
            dbname=name, application_name="fyralis-simulated-founder-qualification"
        )

    with connect() as connection:
        apply_migrations(connection)
    result = run(connect, base, live=args.authorize_live, preflight=args.preflight)
    restore_check(base, name)
    result["checks"]["backup_restore"] = True
    result["checks"]["native_yield_recovery"] = True
    result["checks"]["historical_inquiry_progress"] = True
    (base / "receipt.json").write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {"passed": result["passed"], "database": name, "receipt": str(base / "receipt.json")}
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
