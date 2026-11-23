from __future__ import annotations

import os

import psycopg

from fyralis.app.migrations import apply_migrations, migration_inspection


def main() -> None:
    url = os.environ.get("FYRALIS_DATABASE_URL", "").strip()
    if not url:
        raise ValueError("FYRALIS_DATABASE_URL is required")
    with psycopg.connect(url) as connection:
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
    with psycopg.connect(url) as connection:
        apply_migrations(connection)
    inspection = migration_inspection()
    print(
        f"Applied {inspection['migration_count']} migrations; "
        f"set digest {inspection['migration_set_digest']}"
    )


if __name__ == "__main__":
    main()
