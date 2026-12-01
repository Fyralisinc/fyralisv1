"""Qualification-only snapshots of owned synthetic fixtures before native cleanup."""

import gzip
import hashlib
import json
import os
from pathlib import Path

import pytest
from psycopg import sql


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_teardown(item):
    target = os.environ.get("FYRALIS_WORK_NATIVE_RECEIPTS")
    if not target:
        return
    factory = next(
        (
            item.funcargs.get(key)
            for key in ("connection_factory", "work_database", "action_database")
            if callable(item.funcargs.get(key))
        ),
        None,
    )
    if factory is None:
        return
    with factory() as conn:
        name = conn.info.dbname
        if not name.startswith(("fyralis_test_", "fyralis_tool_actions_")):
            raise RuntimeError("Qualification snapshots require an owned empty synthetic fixture")
        tables = {}
        for table in (
            "work",
            "actions",
            "work_commands",
            "external_expectations",
            "provider_event_inbox",
        ):
            full = "tool_execution." + table
            if conn.execute("SELECT to_regclass(%s)", (full,)).fetchone()[0] is not None:
                tables[full] = [
                    row[0]
                    for row in conn.execute(
                        sql.SQL("SELECT row_to_json(t) FROM tool_execution.{} t").format(
                            sql.Identifier(table)
                        )
                    ).fetchall()
                ]
    path = Path(target)
    path.mkdir(parents=True, exist_ok=True)
    identity = hashlib.sha256(item.nodeid.encode()).hexdigest()[:24]
    raw = json.dumps(
        {"case": item.nodeid, "database": name, "tables": tables}, default=str
    ).encode()
    (path / (identity + ".json.gz")).write_bytes(gzip.compress(raw, mtime=0))
