#!/usr/bin/env python3
"""Serve the compiled Shaurya workspace over the accepted synthetic exports."""

import argparse
import asyncio
import json
import secrets
import signal
import socket
import tempfile
from contextlib import ExitStack, contextmanager, suppress
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from time import monotonic, sleep

import psycopg
import uvicorn
from psycopg import sql
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.pilot_worker import PilotAutomationLoop
from fyralis.app.runtime_settings import AutomationSettings
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.foundation import Clock, FrozenClock
from fyralis.product import ProductGoalBrowserHttpApp
from scripts.migrate import apply_migrations
from scripts.serve_company_preview import NoModel, preview_host
from tests.support.staff_workflow_host import mount_staff_workflow_host

ROOT = Path(__file__).resolve().parents[1]
BIND = "127.0.0.1"
SOURCE = "company-records"
OPERATOR = "finance-operator"
STAFF = "sales"
MORNING = datetime(2026, 12, 7, 3, 10, tzinfo=UTC)
DEMO_STAFF_NAMES = {
    OPERATOR: "Anil Karki (CEO)",
    "commercial": "Nisha Paudel (Commercial)",
    "dispatch": "Arun Gurung (Dispatch)",
    "engineering": "Gita Rana (Engineering)",
    "finance": "Kiran Joshi (Finance)",
    "production": "Deepak Rai (Production)",
    "receiving": "Puja Lama (Receiving)",
    STAFF: "Rita Shah (Sales)",
    "stores": "Mina Thapa (Stores)",
}
COMMANDS = {
    "collections": "Start collections",
    "orders": "Start orders",
    "lost_sales": "Start lost sales",
    "dispatch": "Start dispatch",
    "management": "Start management",
    "daily": "Start daily reconciliation",
}


def retire_database(admin, database, identity):
    for _ in range(40):
        active = admin.execute(
            "SELECT 1 FROM pg_stat_activity WHERE datid=%s LIMIT 1", identity
        ).fetchone()
        if not active:
            break
        sleep(0.05)
    current = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (database,)).fetchone()
    if current != identity or active:
        raise RuntimeError(f"Preserved {database}: identity changed or clients remain")
    admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
    assert (
        admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (database,)).fetchone() is None
    )
    print(f"Retired synthetic database {database}", flush=True)


@contextmanager
def isolated_database(
    pg_socket: Path,
    *,
    preserve_failure: bool = False,
    preserve_success: bool = False,
):
    database = "fyralis_shaurya_demo_" + secrets.token_hex(8)
    connect = partial(psycopg.connect, host=str(pg_socket), connect_timeout=5)
    with connect(dbname="postgres", autocommit=True) as admin:
        if admin.execute("SELECT inet_server_addr()").fetchone() != (None,):
            raise RuntimeError("The demo requires a local Unix socket connection")
        admin.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(database))
        )
        identity = admin.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (database,)
        ).fetchone()
        print(f"Created synthetic database {database} (OID {identity[0]})", flush=True)
        failed = False
        try:
            with connect(dbname=database) as connection:
                apply_migrations(connection)
            yield psycopg.conninfo.make_conninfo(
                "",
                host=str(pg_socket),
                dbname=database,
                connect_timeout=5,
                application_name="fyralis-shaurya-demo",
                options="-c statement_timeout=10000",
            )
        except BaseException:
            failed = True
            raise
        finally:
            if (failed and preserve_failure) or (not failed and preserve_success):
                print(
                    f"Preserved synthetic database {database} (OID {identity[0]})",
                    flush=True,
                )
            else:
                retire_database(admin, database, identity)


class DemoMorningClock:
    def __init__(self):
        self.start_of_shift = MORNING
        self.started = monotonic()

    def next_morning(self):
        self.start_of_shift += timedelta(days=1)
        self.started = monotonic()

    def now(self) -> datetime:
        return self.start_of_shift + timedelta(seconds=monotonic() - self.started)


async def seed(
    connect,
    directory: Path,
    *,
    fresh: bool,
    morning: bool = False,
    clock: Clock | None = None,
    staff_display_names: dict[str, str] | None = None,
):
    cases = json.loads((ROOT / "tests/fixtures/staff_taught_workflows/six_cases.json").read_text())
    # The executive demo opens at 08:55 in Kathmandu before the morning meeting.
    demo_time = MORNING if morning else datetime(2026, 12, 7, 10, tzinfo=UTC)
    no_model = NoModel()
    host = mount_staff_workflow_host(
        connect,
        directory,
        clock=clock or FrozenClock(demo_time),
        staff_display_names=staff_display_names,
        ask_model=no_model,
        work_model=no_model,
        author_model=no_model,
        sources=(SOURCE,),
        staff=tuple(sorted({name for case in cases for name in case["staff"]})),
        owner=OPERATOR,
        company_name="Shaurya Cement (synthetic demo)",
        staff_channel="web",
        staff_workflow_presets={
            case["id"]: StaffPresetInputs.model_validate(
                {
                    "sources": {
                        filename: {"resource_id": SOURCE, "artifact_id": filename}
                        for filename in case["fresh"]
                    },
                    "staff": {name: name for name in case["business_checks"]["required_roles"]},
                }
            )
            for case in cases
        },
    )
    for case in cases:
        for filename, (header, *rows) in case["fresh"].items():
            host.source(SOURCE, filename, [dict(zip(header, row, strict=True)) for row in rows])
    request = await host.session(OPERATOR)

    async def activate(name, command):
        answer, _ = await request(
            "POST",
            "/api/ask",
            {
                "mode": "auto",
                "question": command,
                "message_text": command,
                "request_id": "synthetic-demo-" + name,
            },
        )
        confirmation, _ = await request(
            "POST",
            "/api/work/staff-cases/confirm",
            {
                "token": answer["staff_case_preview"]["token"],
            },
        )
        print(f"Activated synthetic workflow {name}", flush=True)
        return confirmation["subscription_id"]

    tasks = {}
    async with asyncio.TaskGroup() as activations:
        for name, command in COMMANDS.items():
            if not (fresh and name == "collections"):
                tasks[name] = activations.create_task(activate(name, command))
    return host, tasks["orders" if fresh else "collections"].result()


def prepare_sales_question(host, subscription_id):
    principal = host.principals[OPERATOR]
    staff = host.principals[STAFF]
    cases = host.work.staff_cases
    print("Preparing the first addressed Sales question", flush=True)
    cases.poll(principal)
    case = next(
        (entry for entry in cases.cases(principal, subscription_id) if entry.work_ids), None
    )
    if case is None:
        raise RuntimeError("The synthetic sample did not issue its native Work")

    for _ in range(10):
        frame = host.work.work.tick(principal, case.work_ids[-1])
        if frame.status not in {"queued", "running"}:
            break
    if frame.status == "waiting" and frame.wait and frame.wait.reason == "external_event":
        for question in host.mailbox.inbox(staff):
            if (
                question.case_id == case.case_id
                and question.channel == "web"
                and not question.replies
            ):
                return question.question_id
    raise RuntimeError(f"The synthetic sample did not reach a Sales question ({frame.status})")


def run_preview(host, sockets, static_root, question_id, *, ceo: bool):
    roles = [OPERATOR, STAFF]
    listeners = list(sockets)
    with ExitStack() as stack:
        if ceo:
            for role in sorted(set(host.mailbox.members) - set(roles)):
                roles.append(role)
                listeners.append(stack.enter_context(socket.create_server((BIND, 0))))
        _serve_roles(host, listeners, roles, static_root, question_id, ceo=ceo)


def _serve_roles(host, sockets, roles, static_root, question_id, *, ceo: bool):
    ports = [listener.getsockname()[1] for listener in sockets]
    release = static_root / "release-id.json"
    release_id = json.loads(release.read_text())["release_id"] if release.is_file() else None
    apps = {}
    for port, role in zip(ports, roles, strict=True):
        product = ProductGoalBrowserHttpApp(
            host.runtime,
            bearer_secret=SecretStr(secrets.token_urlsafe(32)),
            policy=host.policies[role],
            origin=f"http://{BIND}:{port}",
            secure_cookie=False,
            direct_local_access=True,
            require_session_context=True,
            release_id=release_id,
            staff_questions=host.mailbox,
            shaurya_workspace=True,
            shaurya_workflow_home=True,
            shaurya_morning_brief=ceo and role == OPERATOR,
            shaurya_follow_up_issuer=ceo and role == OPERATOR,
            operation_availability={"ask": role == OPERATOR, "goal_create": False},
        )
        apps[port] = preview_host(product, static_root, work_writes=True)

    async def app(scope, receive, send):
        port = scope["server"][1] if scope["type"] == "http" else ports[0]
        await apps[port](scope, receive, send)

    def report_worker(status):
        if status["status"] in {"failed", "needs_attention"}:
            print(f"Synthetic Work needs review {status}", flush=True)

    worker = PilotAutomationLoop(
        host.runtime,
        host.principals[OPERATOR],
        AutomationSettings(enabled=True, run_learning=False),
        authorized=True,
        record=report_worker,
    )
    worker.start()
    try:
        landing = "CEO brief" if ceo else "finance operator"
        print(f"Synthetic {landing:<17} http://{BIND}:{ports[0]}/", flush=True)
        print(
            f"Synthetic sales inbox       http://{BIND}:{ports[1]}/?view=alerts"
            f"&question={question_id}",
            flush=True,
        )
        for port, role in zip(ports[2:], roles[2:], strict=True):
            print(f"Synthetic {role} inbox       http://{BIND}:{port}/?view=alerts", flush=True)
        uvicorn.Server(
            uvicorn.Config(
                app,
                host=BIND,
                proxy_headers=False,
                access_log=False,
                server_header=False,
                log_level="warning",
                timeout_graceful_shutdown=15,
            )
        ).run(sockets=sockets)
    finally:
        worker.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5279, help="Finance browser port")
    parser.add_argument(
        "--staff-port", type=int, default=0, help="Sales inbox port (0 picks a port)"
    )
    parser.add_argument("--pg-socket", type=Path, default=Path("/tmp"))
    parser.add_argument(
        "--assets",
        type=Path,
        default=ROOT / "plugins/web/client/dist",
        help="Use a specific compiled web build",
    )
    parser.add_argument(
        "--ceo", action="store_true", help="Open the Morning brief for the synthetic operator"
    )
    scenario = parser.add_mutually_exclusive_group()
    scenario.add_argument(
        "--changed-morning",
        action="store_true",
        help="Open the CEO brief after revised exports and an addressed dispatch review",
    )
    scenario.add_argument(
        "--follow-up-morning",
        action="store_true",
        help="Open Tuesday's CEO brief with an overdue request and a partial invoice payment",
    )
    scenario.add_argument(
        "--fresh-collections",
        action="store_true",
        help="Leave Collections ready for its first guided activation",
    )
    args = parser.parse_args()
    if not args.pg_socket.is_absolute() or "," in str(args.pg_socket):
        parser.error("Choose a single absolute local PostgreSQL Unix socket directory")
    static_root = args.assets.resolve()
    if not (static_root / "index.html").is_file():
        parser.error("Build the workspace first with npm --prefix plugins/web/client run build")

    def stop(_signum, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    with (
        suppress(KeyboardInterrupt),
        socket.create_server((BIND, args.port)) as finance,
        socket.create_server((BIND, args.staff_port)) as sales,
        tempfile.TemporaryDirectory(prefix="fyralis-shaurya-demo-") as directory,
        isolated_database(args.pg_socket) as conninfo,
        ConnectionPool(conninfo, min_size=2, max_size=8, reset=reset_pool_connection) as pool,
    ):
        pool.wait(timeout=10)
        executive = args.ceo or args.changed_morning or args.follow_up_morning
        clock = DemoMorningClock() if executive else None
        host, sample = asyncio.run(
            seed(
                pool.connection,
                Path(directory),
                fresh=args.fresh_collections,
                morning=executive,
                clock=clock,
                staff_display_names=DEMO_STAFF_NAMES if executive else None,
            )
        )
        question_id = prepare_sales_question(host, sample)
        if args.changed_morning:
            from tests.support.shaurya_brief_morning import apply_morning_revisions

            apply_morning_revisions(host, SOURCE)
        elif args.follow_up_morning:
            from tests.support.shaurya_followup_morning import (
                advance_follow_up_morning,
                prepare_follow_up_requests,
            )

            asyncio.run(prepare_follow_up_requests(host))
            clock.next_morning()
            advance_follow_up_morning(host, SOURCE)
        run_preview(host, [finance, sales], static_root, question_id, ceo=executive)


if __name__ == "__main__":
    main()
