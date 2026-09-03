#!/usr/bin/env python3
import argparse
import os
from pathlib import Path

import psycopg
from psycopg import Connection

from fyralis.app.migrations import apply_migrations as apply_migration_bundle
from fyralis.app.migrations import load_migration_bundle

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "migrations"


def apply_migrations(connection: Connection[tuple[object, ...]]) -> None:
    apply_migration_bundle(connection, load_migration_bundle(MIGRATIONS))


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
