"""Finite disposable loopback host for the Goal/Ask/correction app proof.

Native session/source/report/refresh routes serve the built app. Private filesystem
commands exercise the existing source worker and authority controls; no control HTTP API.
"""

import argparse
import json
import os
import shutil
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psycopg
import uvicorn
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.foundation import TenantId
from scripts.migrate import apply_migrations
from scripts.serve_company_preview import preview_host
from tests.support.goal_ask_correction_loop import environment
from tests.support.workflow_teaching_browser import NoOutbound


def save(path, value):
    temporary = path.with_suffix(".next")
    temporary.write_text(json.dumps(value, indent=2, default=str) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--port", type=int, default=5269)
    args = parser.parse_args()
    root = args.receipts.resolve()
    root.mkdir(parents=True, exist_ok=False)
    database = "fyralis_goal_ask_loop_" + uuid4().hex[:12]
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (database,)).fetchone()[
            0
        ]
    dsn = make_conninfo(admin_dsn, dbname=database)

    def connect():
        return psycopg.connect(dsn)

    servers, threads = [], []
    tenant = TenantId("goal-ask-browser-loop")
    now = datetime(2026, 10, 31, 12, tzinfo=UTC)
    stop = threading.Event()
    try:
        with connect() as conn:
            apply_migrations(conn)
        guard = NoOutbound()
        guard.install()
        env = environment(connect, tenant, now)
        baseline = env.protected()
        refreshed = env.runtime.goal_gaps.refresh(env.viewer, env.goal.goal_id, "browser-initial")
        assert refreshed.status == "completed"
        origin = f"http://127.0.0.1:{args.port}"
        metadata = {
            "database": database,
            "oid": oid,
            "dsn": dsn,
            "origin": origin,
            "tenant": str(tenant),
            "now": now.isoformat(),
            "saved": env.saved,
            "protected": baseline,
        }
        save(root / "fixture.json", metadata)
        access = None

        def snapshot():
            with connect() as conn:
                data = {
                    table: conn.execute(
                        sql.SQL("SELECT row_to_json(t) FROM {} t").format(
                            sql.Identifier(*table.split("."))
                        )
                    ).fetchall()
                    for table in (
                        "semantic_runs.product_ask_requests",
                        "semantic_runs.goal_gap_assessments",
                        "semantic_runs.goal_versions",
                        "semantic_runs.object_local_state_entry_versions",
                        "evidence.items",
                        "evidence.route_outbox",
                    )
                }
            value = {
                "model_calls": env.model.calls,
                "identity_calls": env.identity.calls,
                "physical_providers": 0,
                "reviewers": 0,
                "external_attempts": guard.attempts,
                "learning_absent": env.runtime.learning_worker is None
                and env.runtime.scientific_learning_loop is None,
                "protected_unchanged": env.protected() == baseline,
                "tables": data,
            }
            save(root / "snapshot.json", value)
            save(root / "authored-requests.json", env.model.requests)
            return {k: v for k, v in value.items() if k != "tables"}

        def start():
            native = preview_host(
                env.browser(origin, direct=True),
                Path("plugins/web/client/dist").resolve(),
                company_writes=True,
            )

            async def app(scope, receive, send):
                started = time.monotonic()
                status = None

                async def capture(message):
                    nonlocal status
                    if message["type"] == "http.response.start":
                        status = message["status"]
                    await send(message)

                try:
                    await native(scope, receive, capture)
                finally:
                    with (root / "http.jsonl").open("a") as out:
                        out.write(
                            json.dumps(
                                {
                                    "method": scope.get("method"),
                                    "path": scope.get("path"),
                                    "status": status,
                                    "elapsed_ms": (time.monotonic() - started) * 1000,
                                }
                            )
                            + "\n"
                        )

            server = uvicorn.Server(
                uvicorn.Config(
                    app,
                    host="127.0.0.1",
                    port=args.port,
                    log_level="warning",
                    access_log=False,
                    lifespan="off",
                )
            )
            thread = threading.Thread(target=server.run, daemon=True)
            servers.append(server)
            threads.append(thread)
            thread.start()
            deadline = time.monotonic() + 10
            while not server.started:
                assert thread.is_alive() and time.monotonic() < deadline
                time.sleep(0.05)

        start()
        save(root / "ready.json", metadata)
        print(
            json.dumps({"ready": origin, "goal_id": env.goal.goal_id, "database": database}),
            flush=True,
        )
        deadline = time.monotonic() + 30 * 60
        previous = None
        while time.monotonic() < deadline and not stop.is_set():
            command = root / "command.json"
            if command.exists():
                value = json.loads(command.read_text())
                if value["id"] != previous:
                    previous = value["id"]
                    operation = value["operation"]
                    result = {"id": previous, "operation": operation}
                    if operation in {"process", "lose_ack"}:

                        def fault(point):
                            if point == "after_batch_receipt":
                                raise RuntimeError("Controlled lost source acknowledgement")

                        result["processing"] = (
                            env.maintenance(fault if operation == "lose_ack" else None)
                            .run_once(env.viewer, goal_ids=(env.goal.goal_id,))
                            .model_dump(mode="json")
                        )
                    elif operation == "withdraw":
                        gap = env.runtime.goal_gaps.get(env.viewer, env.goal.goal_id).current_gap
                        eid = gap.conditions[0].evidence_ids[0]
                        with connect() as conn:
                            acl = conn.execute(
                                "SELECT access_compartments FROM evidence.items "
                                "WHERE evidence_id=%s",
                                (eid,),
                            ).fetchone()[0]
                            conn.execute(
                                "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                                "WHERE evidence_id=%s",
                                (eid,),
                            )
                        access = (eid, acl)
                        result["evidence_id"] = eid
                    elif operation == "restore":
                        assert access is not None
                        with connect() as conn:
                            conn.execute(
                                "UPDATE evidence.items SET access_compartments=%s "
                                "WHERE evidence_id=%s",
                                (access[1], access[0]),
                            )
                        access = None
                    elif operation == "restart":
                        servers[-1].should_exit = True
                        threads[-1].join(timeout=15)
                        assert not threads[-1].is_alive()
                        snapshot()
                        env = environment(connect, tenant, now, saved=env.saved)
                        start()
                    elif operation == "finish":
                        stop.set()
                    elif operation != "snapshot":
                        raise ValueError("Unsupported controlled operation")
                    result.update(snapshot())
                    save(root / ("result-" + str(previous) + ".json"), result)
                    print(json.dumps(result), flush=True)
            time.sleep(0.1)
        assert stop.is_set(), "Explicit completion required within bounded fixture lifetime"
    finally:
        for server in servers:
            server.should_exit = True
        for thread in threads:
            thread.join(timeout=15)
            assert not thread.is_alive(), "Retain database: serving thread is still alive"
        with psycopg.connect(admin_dsn, autocommit=True) as admin:
            assert admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (database,)
            ).fetchone() == (oid,)
            clients = admin.execute(
                "SELECT pid FROM pg_stat_activity WHERE datid=%s", (oid,)
            ).fetchall()
            assert not clients, clients
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
            assert (
                admin.execute(
                    "SELECT oid FROM pg_database WHERE datname=%s", (database,)
                ).fetchone()
                is None
            )
        save(
            root / "retirement.json",
            {
                "database": database,
                "oid": oid,
                "clients": clients,
                "absent": True,
                "free_space_bytes": shutil.disk_usage(root).free,
            },
        )


if __name__ == "__main__":
    main()
