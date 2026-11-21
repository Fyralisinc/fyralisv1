"""Own and retire only one fresh, server-local empty synthetic QA database."""

import json
import shutil
import time
import uuid
from contextlib import contextmanager

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool

from scripts.migrate import apply_migrations


@contextmanager
def owned(directory):
    admin_dsn = "postgresql:///postgres"
    name = "fyralis_pilot_qa_" + uuid.uuid4().hex[:12]
    url = make_conninfo(admin_dsn, dbname=name)
    receipt = {
        "database": name,
        "source": "empty PostgreSQL database and installed migrations",
        "purpose": "independent, synthetic, provider-free installed rehearsal",
    }

    def save():
        (directory / "database.json").write_text(json.dumps(receipt, indent=2) + "\n")

    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
    receipt.update(oid=oid, retired=False)
    save()
    try:
        with psycopg.connect(url) as db:
            apply_migrations(db)
        with ConnectionPool(
            conninfo=url,
            min_size=2,
            max_size=8,
            kwargs={
                "application_name": "fyralis-pilot-qualification",
                "options": "-c statement_timeout=30000",
            },
        ) as pool:
            pool.wait(timeout=10)
            yield pool.connection
    finally:
        with psycopg.connect(admin_dsn, autocommit=True) as admin:
            current = admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (name,)
            ).fetchone()
            if current != (oid,):
                raise RuntimeError("Owned database OID changed")
            for _ in range(40):
                clients = admin.execute(
                    "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (oid,)
                ).fetchone()[0]
                if clients == 0:
                    break
                time.sleep(0.1)
            if clients:
                raise RuntimeError(f"Owned database still has {clients} active clients")
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
            absent = (
                admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone()
                is None
            )
            assert absent
        receipt.update(
            retired=absent,
            clients_before_drop=clients,
            free_bytes_after=shutil.disk_usage(directory).free,
        )
        save()
