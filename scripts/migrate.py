#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
from pathlib import Path

import psycopg
from psycopg import Connection

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "migrations"


def apply_migrations(connection: Connection[tuple[object, ...]]) -> None:
    manifest = json.loads((MIGRATIONS / "manifest.json").read_text())
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("CREATE SCHEMA IF NOT EXISTS fyralis_migrations")
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS fyralis_migrations.applied_migrations (
                component text NOT NULL,
                migration_id text NOT NULL,
                checksum text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY (component, migration_id)
            )
            """
        )
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('fyralis-migrations-v1'))")
        for component in manifest["components"]:
            for relative in component["migrations"]:
                path = MIGRATIONS / relative
                sql = path.read_text()
                checksum = hashlib.sha256(sql.encode()).hexdigest()
                cursor.execute(
                    """
                    SELECT checksum FROM fyralis_migrations.applied_migrations
                    WHERE component = %s AND migration_id = %s
                    """,
                    (component["name"], relative),
                )
                row = cursor.fetchone()
                if row is not None:
                    if row[0] != checksum:
                        raise RuntimeError(f"applied migration changed: {relative}")
                    continue
                cursor.execute(sql)
                cursor.execute(
                    """
                    INSERT INTO fyralis_migrations.applied_migrations
                        (component, migration_id, checksum)
                    VALUES (%s, %s, %s)
                    """,
                    (component["name"], relative, checksum),
                )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database-url", default=os.getenv("FYRALIS_DATABASE_URL"))
    args = parser.parse_args()
    if not args.database_url:
        parser.error("set FYRALIS_DATABASE_URL or pass --database-url")
    with psycopg.connect(args.database_url) as connection:
        apply_migrations(connection)
    print("migrations: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
