"""Finite, provider-disabled Alpen browser qualification on the normal product HTTP host.

Only an authored interpretation/model and explicitly advanced localhost participants are
simulated. Ask, grounded admission, work/plans/actions, source capture, provider readback,
verification, session/CSRF and product controls are production paths. No live company API,
paid model, company database, historical allowance or human-paused run is used.

Serve: uv run --no-sync python -m tests.support.alpen_work_browser serve --receipts DIR
Drive: uv run --no-sync python -m tests.support.alpen_work_browser advance --receipts DIR
Other controls: status, withdraw, restore, reload-static, snapshot, stop.
The actual user starts work in app Ask.
"""

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import threading
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

import psycopg
import uvicorn
from psycopg import sql
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.execution import WorkDecision
from fyralis.execution.runner import operation_id
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from scripts.migrate import apply_migrations
from scripts.serve_company_preview import preview_host
from tests.retrieval.conftest import register_object
from tests.support.alpen_work import CASE, AlpenWorkflow, P
from tests.tools.test_slack_work import slack

INSTRUCTION = "Get F-77 ready with Rohan on Slack and maintain auditor acceptance for 48 hours."

# Compact operational/source receipts from this empty fixture, never a company DB dump.
SNAPSHOT_TABLES = (
    ("evidence", "source_descriptors"),
    ("evidence", "source_items"),
    ("evidence", "items"),
    ("evidence", "append_receipts"),
    ("evidence", "route_outbox"),
    ("evidence", "tenant_sequences"),
    ("objects", "objects"),
    ("objects", "object_command_receipts"),
    ("objects", "object_outbox"),
    ("objects", "registry_versions"),
    ("semantic_runs", "runs"),
    ("semantic_runs", "attempts"),
    ("semantic_runs", "searches"),
    ("semantic_runs", "product_ask_requests"),
    ("semantic_runs", "goal_gap_changes"),
    ("semantic_runs", "capability_publications"),
    ("semantic_runs", "capability_versions"),
    ("tool_execution", "connections"),
    ("tool_execution", "grants"),
    ("tool_execution", "authority_events"),
    ("tool_execution", "actions"),
    ("tool_execution", "action_events"),
    ("tool_execution", "work"),
    ("tool_execution", "work_events"),
    ("tool_execution", "work_commands"),
    ("tool_execution", "work_admissions"),
    ("tool_execution", "external_expectations"),
    ("tool_execution", "provider_event_inbox"),
    ("tool_execution", "external_followups"),
    ("tool_execution", "capability_bindings"),
    ("fyralis_migrations", "applied_migrations"),
)


def snapshot_source_provenance(destination: Path) -> dict:
    """Identify the current narrow source tree, never claim already-loaded code identity."""
    repository = Path(__file__).resolve().parents[2]
    paths = {
        Path(name)
        for name in (
            "tests/support/alpen_work_browser.py",
            "tests/support/alpen_work.py",
            "tests/tools/test_slack_work.py",
            "tests/tools/test_dispatch.py",
            "tests/retrieval/conftest.py",
            "scripts/migrate.py",
            "scripts/serve_company_preview.py",
            "src/fyralis/app/__init__.py",
            "src/fyralis/app/compose.py",
            "src/fyralis/app/goal_host.py",
            "src/fyralis/app/review_verification.py",
            "src/fyralis/app/review_observer.py",
            "src/fyralis/answering/service.py",
            "src/fyralis/answering/product_requests.py",
            "src/fyralis/answering/stored_answers.py",
            "src/fyralis/semantic_loop/runtime.py",
            "src/fyralis/semantic_loop/journal.py",
            "src/fyralis/semantic_loop/types.py",
            "src/fyralis/connectors/http.py",
            "plugins/web/client/src/app/WorkReceipt.tsx",
            "plugins/web/client/src/app/GoalConversation.tsx",
            "plugins/web/client/src/app/useProductData.ts",
            "plugins/web/client/src/api/client.ts",
        )
    }
    for directory in (
        "src/fyralis/execution",
        "src/fyralis/tools",
        "src/fyralis/product",
        "src/fyralis/connectors/operations",
    ):
        paths.update(path.relative_to(repository) for path in (repository / directory).glob("*.py"))
    paths.update(
        path.relative_to(repository)
        for path in (repository / "plugins/web/client/dist").rglob("*")
        if path.is_file()
    )
    names = sorted(str(path) for path in paths)

    def git(*arguments):
        return subprocess.run(
            ["git", *arguments], cwd=repository, capture_output=True, check=True
        ).stdout

    def hashes():
        return {
            name: {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
            for name in names
            if (repository / name).is_file()
            for raw in ((repository / name).read_bytes(),)
        }

    files = hashes()
    diff = git("diff", "HEAD", "--", *names)
    (destination / "source-diff.patch").write_bytes(diff)
    provenance = {
        "snapshot_at": datetime.now(UTC).isoformat(),
        "meaning": "Current scoped working-tree snapshot; not launch or loaded-process provenance.",
        "loaded_process_source_identity": (
            "Not captured at launch; cannot be recovered from this snapshot."
        ),
        "scope": (
            "Explicit browser/Ask/Work/execution/tool source paths and current plugins/web/client/dist assets; "
            "not a full dependency closure."
        ),
        "git_head": git("rev-parse", "HEAD").decode().strip(),
        "git_branch": git("branch", "--show-current").decode().strip(),
        "git_scoped_status": git(
            "status", "--porcelain=v1", "--untracked-files=all", "--", *names
        ).decode(),
        "files": files,
        "files_unchanged_during_capture": files == hashes(),
        "tracked_diff": {
            "file": "source-diff.patch",
            "sha256": hashlib.sha256(diff).hexdigest(),
            "bytes": len(diff),
            "meaning": (
                "Tracked source differences from HEAD; untracked files are identified "
                "by status and hashes."
            ),
        },
    }
    raw = (json.dumps(provenance, indent=2, sort_keys=True) + "\n").encode()
    (destination / "source-provenance.json").write_bytes(raw)
    return {
        "file": "source-provenance.json",
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "meaning": provenance["meaning"],
    }


def snapshot_receipts(root: Path, *, stage: str = "manual") -> dict:
    """Read-only consistent receipt export; it neither drives nor extends the pilot."""
    host = json.loads((root / "host.json").read_text())
    if not host["database"].startswith("fyralis_alpen_browser_"):
        raise ValueError("Only an owned empty browser fixture can be exported")
    captured = {}
    with psycopg.connect(host["dsn"]) as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        actual = connection.execute(
            "SELECT current_database(),oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
        if actual != (host["database"], host["oid"]):
            raise ValueError("Owned fixture database identity changed; preserve it for inspection")
        for schema, table in SNAPSHOT_TABLES:
            rows = connection.execute(
                sql.SQL("SELECT row_to_json(t) FROM {}.{} t ORDER BY row_to_json(t)::text").format(
                    sql.Identifier(schema), sql.Identifier(table)
                )
            ).fetchall()
            captured[schema + "." + table] = [row[0] for row in rows]
    destination = root / "snapshots" / (stage + "-" + uuid4().hex[:12])
    destination.mkdir(parents=True, exist_ok=False)
    manifest = {
        "database": host["database"],
        "oid": host["oid"],
        "pid": host["pid"],
        "snapshot_at": datetime.now(UTC).isoformat(),
        "read_only_consistent_snapshot": True,
        "stage": stage,
        "tables": {},
        "meaning": "Immutable operational/source proof receipts; no automatic restore is claimed.",
    }
    for name, rows in captured.items():
        filename = name + ".json"
        raw = (json.dumps(rows, indent=2, sort_keys=True, default=str) + "\n").encode()
        (destination / filename).write_bytes(raw)
        manifest["tables"][name] = {
            "rows": len(rows),
            "file": filename,
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    manifest["source_provenance"] = snapshot_source_provenance(destination)
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return {
        "manifest": str(destination / "manifest.json"),
        "tables": len(captured),
        "rows": sum(len(rows) for rows in captured.values()),
        "read_only": True,
    }


class AuthoredAsk:
    """An explicit fixture interpretation, never a fresh semantic/model qualification."""

    def __init__(self):
        self.calls = 0

    def deliberate(self, request):
        self.calls += 1
        text = request.question_user_message or ""
        if text.strip() != INSTRUCTION:
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text="This controlled pilot accepts the displayed F-77 "
                                "instruction. Use its work receipt for status and controls.",
                                factual=False,
                            ),
                        ),
                        coverage_statement="Authored provider-disabled browser qualification.",
                    ),
                )
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text="I'll prepare a small plan and work through the controlled "
                            "F-77 review. Its work receipt will track progress and waits.",
                            factual=False,
                        ),
                    ),
                    coverage_statement="Provider-disabled controlled browser qualification.",
                    message_interpretation=MessageInterpretation(
                        work_outcome=text, work_passage=text, work_kind="maintain_outcome"
                    ),
                ),
            )
        )


class AuthoredWork:
    """Adaptive authored fixture decisions; native verification still determines completion."""

    def __init__(self):
        self.workflow = None

    def next(self, context):
        w = self.workflow
        frame = context.frame
        if not frame.plan_history or frame.plan_needs_revision:
            return w.plan(
                frame.plan_history[-1].version + 1 if frame.plan_history else 1,
                "Inspect current evidence, correct mistakes and verify the original outcome",
            )
        version = frame.plan_history[-1].version

        def done(command):
            identity = operation_id(frame.request.command_id, command)
            return next(
                (
                    result
                    for result in frame.results
                    if result.command_id == identity
                    and result.status == "completed"
                    and result.command_id not in frame.invalidated_commands
                ),
                None,
            )

        def invoke(tool, command, step, **arguments):
            return WorkDecision(
                kind="invoke", step_key=step, invocation=w.invocation(tool, command, **arguments)
            )

        finding = json.loads(w.sources["finding"].candidate.content)
        test = json.loads(w.sources["test"].candidate.content)
        revision = finding["fix_revision"]
        for role in ("finding", "test"):
            command = f"source-{role}-plan-{version}"
            if not done(command):
                return invoke(
                    "alpen.review.source.read", command, "inspect", resource_id=CASE, role=role
                )
        if test["executed_revision"] != revision:
            if not done("open-rohan"):
                return invoke("slack.dm.open", "open-rohan", "request", resource_id="UROHAN")
            command = f"report-{revision}-response-{w.report_responses}"
            if not done(command):
                text = f"Please send the F-77 {revision} executed regression report."
                if w.report_responses:
                    text += f" Received {test['executed_revision']}; required {revision}."
                return invoke(
                    "slack.dm.post",
                    command,
                    "request",
                    resource_id="UROHAN",
                    conversation_id="D123",
                    text=text,
                )
            return w.wait("await-" + command)
        wanted = w.packet().model_dump_json()
        current_packet = w.sources.get("packet")
        if current_packet is None or json.loads(current_packet.candidate.content) != json.loads(
            wanted
        ):
            arguments = dict(resource_id="packet-workspace", path="review-packet.json", text=wanted)
            path = w.root / "review-packet.json"
            if path.exists():
                arguments["expected_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            return invoke(
                "artifact.write", f"packet-{revision}-plan-{version}", "packet", **arguments
            )
        verified = w.verifier.verify(P, CASE)
        if verified.acceptance != "satisfied":
            if not done("open-reviewer"):
                return invoke("slack.dm.open", "open-reviewer", "review", resource_id="UOTHER")
            review = w.sources.get("review")
            review_version = str(review.evidence_sequence) if review else "none"
            command = f"review-{revision}-after-{review_version}"
            if not done(command):
                text = f"Review F-77 {revision} packet {current_packet.evidence_id}."
                if (
                    review is not None
                    and json.loads(review.candidate.content)["disposition"] == "changes_requested"
                ):
                    text += " security_adequacy: not_assessed"
                return invoke(
                    "slack.dm.post",
                    command,
                    "review",
                    resource_id="UOTHER",
                    conversation_id="DOTHER",
                    text=text,
                )
            return w.wait("await-" + command, "review")
        command = f"verify-{revision}-plan-{version}"
        if not done(command):
            return invoke("alpen.review.verify", command, "verify", resource_id=CASE)
        return WorkDecision(kind="complete", evidence_commands=(command,))


class BrowserPilot:
    def __init__(self, connect, root, remote, url, *, origin, secret, static_root):
        self.lock = threading.RLock()
        self.stopped = threading.Event()
        self.errors = []
        self.review_replies = 0
        self.changed_revision = False
        model = AuthoredWork()
        self.workflow = AlpenWorkflow(connect, root / "packet", remote, url, model, model_limit=96)
        model.workflow = self.workflow
        self.ask = AuthoredAsk()
        self.runtime = compose_runtime(
            connect, self.ask, work=self.workflow.work, clock=self.workflow.clock
        )
        actor = register_object(
            self.runtime.objects,
            P.tenant_id,
            "Controlled pilot operator",
            "browser-operator",
            kind=ObjectKind.PERSON,
        )
        policy = GoalHostPolicy(
            principal=P, actor_object_id=actor.object_id, company_name="Alpen · simulated API pilot"
        )
        self.product = ProductGoalBrowserHttpApp(
            self.runtime,
            bearer_secret=SecretStr(secret),
            policy=policy,
            origin=origin,
            secure_cookie=False,
            direct_local_access=True,
        )
        self.server = None
        self.secret = secret
        self.static_root = static_root
        self.app = preview_host(self.product, self.static_root, company_writes=True)
        self.thread = threading.Thread(
            target=self._worker, name="controlled-alpen-worker", daemon=True
        )

    def _current(self):
        with self.workflow.connect() as conn:
            rows = conn.execute(
                "SELECT work_id FROM tool_execution.work WHERE tenant_id=%s "
                "AND principal_id=%s ORDER BY created_at LIMIT 2",
                (str(P.tenant_id), str(P.principal_id)),
            ).fetchall()
        if not rows:
            return None
        if len(rows) != 1:
            raise RuntimeError("This finite browser fixture admits only one user-started work item")
        self.workflow.work_id = rows[0][0]
        return self.workflow.work.store.read(P, rows[0][0])

    def _worker(self):
        while not self.stopped.wait(0.4):
            try:
                with self.lock:
                    frame = self._current()
                    if frame is None or frame.status not in {"queued", "running"}:
                        continue
                    if not self.workflow.source_allowed:
                        continue
                    self.workflow.observe()
                    self.workflow.tick()
            except Exception as error:
                self.errors.append({"type": type(error).__name__, "message": str(error)[:1000]})
                self.stopped.wait(1)

    def status(self):
        with self.lock:
            frame = self._current()
            w = self.workflow
            return {
                "qualification": "authored model and simulated participants; native app/runtime",
                "physical_model_calls": 0,
                "external_company_api_calls": 0,
                "instruction": INSTRUCTION,
                "source_allowed": w.source_allowed,
                "ask_authored_contacts": self.ask.calls,
                "work": frame.model_dump(mode="json") if frame else None,
                "report_replies": w.report_responses,
                "reviewer_replies": self.review_replies,
                "revision_advanced": self.changed_revision,
                "errors": self.errors[-5:],
            }

    def advance(self):
        with self.lock:
            frame = self._current()
            if frame is None or frame.status != "waiting" or frame.wait is None:
                raise ValueError("Wait for the actual user-started work to reach a provider wait.")
            w = self.workflow
            if frame.wait.key.startswith("maintained:"):
                if self.changed_revision:
                    return {"event": "R4 accepted; use the app Stop control to end the mandate."}
                w.publish_finding("R4")
                w.observe()
                self.changed_revision = True
                return {"event": "Controlled current fix advanced from R3 to R4."}
            outgoing = next(
                result
                for result in reversed(frame.results)
                if result.tool.tool_id == "slack.dm.post" and result.status == "completed"
            )
            actor = json.loads(outgoing.data_json)["resource_id"]
            expectation = w.expect(outgoing.command_id, actor)
            if actor == "UROHAN":
                revision = (
                    "R2"
                    if w.report_responses == 0
                    else json.loads(w.sources["finding"].candidate.content)["fix_revision"]
                )
                w.reply(expectation, f"browser-report-{w.report_responses + 1}", revision=revision)
                return {"event": f"Simulated Rohan supplied the {revision} execution report."}
            if actor == "UOTHER":
                disposition = "changes_requested" if self.review_replies == 0 else "accepted"
                self.review_replies += 1
                w.reply(
                    expectation, f"browser-review-{self.review_replies}", disposition=disposition
                )
                return {"event": "Simulated auditor disposition: " + disposition}
            raise ValueError("Unexpected controlled recipient")

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope.get("type") != "http" or not path.startswith("/__fixture/"):
            return await self.app(scope, receive, send)
        headers = {key.decode().lower(): value.decode() for key, value in scope.get("headers", ())}
        permitted = scope.get("client", ("",))[0] in {
            "127.0.0.1",
            "::1",
        } and secrets.compare_digest(headers.get("authorization", ""), "Bearer " + self.secret)
        status, body = 200, {}
        if not permitted:
            status, body = 403, {"error": "fixture_control_denied"}
        else:
            action = path.removeprefix("/__fixture/")
            try:
                if action == "status" and scope["method"] == "GET":
                    body = await asyncio.to_thread(self.status)
                elif scope["method"] != "POST":
                    status, body = 405, {"error": "method_not_allowed"}
                elif action == "advance":
                    body = await asyncio.to_thread(self.advance)
                elif action in {"withdraw", "restore"}:
                    with self.lock:
                        self.workflow.source_allowed = action == "restore"
                    body = {"source_allowed": self.workflow.source_allowed}
                elif action == "reload-static":
                    self.app = await asyncio.to_thread(
                        preview_host, self.product, self.static_root, company_writes=True
                    )
                    body = {"static_reloaded": True}
                elif action == "stop":
                    self.server.should_exit = True
                    body = {"stopping": True}
                else:
                    status, body = 404, {"error": "unknown_fixture_control"}
            except (ValueError, RuntimeError, StopIteration) as error:
                status, body = 409, {"error": str(error)}
        raw = json.dumps(body).encode()
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(raw)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": raw})


def serve(args):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", args.port))
    root = args.receipts.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    secret = secrets.token_urlsafe(40)
    descriptor = os.open(root / "token", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        stream.write(secret)
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    name = "fyralis_alpen_browser_" + uuid4().hex[:12]
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
    dsn = make_conninfo(admin_dsn, dbname=name)
    remote = slack.__wrapped__()
    pilot = None
    try:
        with psycopg.connect(dsn) as conn:
            apply_migrations(conn)
        state, url = next(remote)
        origin = f"http://127.0.0.1:{args.port}"
        pilot = BrowserPilot(
            lambda: psycopg.connect(dsn),
            root,
            state,
            url,
            origin=origin,
            secret=secret,
            static_root=args.static_root.resolve(),
        )
        config = uvicorn.Config(
            pilot,
            host="127.0.0.1",
            port=args.port,
            log_level="warning",
            access_log=False,
            proxy_headers=False,
            lifespan="off",
        )
        server = uvicorn.Server(config)
        pilot.server = server
        (root / "host.json").write_text(
            json.dumps(
                {
                    "origin": origin,
                    "port": args.port,
                    "database": name,
                    "oid": oid,
                    "dsn": dsn,
                    "pid": os.getpid(),
                    "instruction": INSTRUCTION,
                    "provider_disabled": True,
                    "simulation": "authored Ask/work model; localhost preparer/reviewer/CI",
                    "lifetime_seconds": args.lifetime_seconds,
                },
                indent=2,
            )
        )
        timer = threading.Timer(args.lifetime_seconds, lambda: setattr(server, "should_exit", True))
        timer.daemon = True
        timer.start()
        pilot.thread.start()
        print(
            json.dumps({"ready": origin, "receipts": str(root), "instruction": INSTRUCTION}),
            flush=True,
        )
        try:
            server.run()
        finally:
            timer.cancel()
    finally:
        if pilot is not None:
            pilot.stopped.set()
            pilot.thread.join(timeout=15)
            if pilot.thread.is_alive():
                raise RuntimeError("Worker still active; preserve the owned fixture database")
            (root / "final-status.json").write_text(json.dumps(pilot.status(), indent=2))
            snapshot_receipts(root, stage="shutdown")
            with psycopg.connect(dsn) as conn:
                for table in ("work", "work_events", "work_commands", "actions", "action_events"):
                    rows = conn.execute(
                        sql.SQL("SELECT row_to_json(t) FROM tool_execution.{} t").format(
                            sql.Identifier(table)
                        )
                    ).fetchall()
                    (root / (table + ".json")).write_text(
                        json.dumps([r[0] for r in rows], indent=2, default=str)
                    )
            with psycopg.connect(dsn) as conn:
                for schema, table in (
                    ("evidence", "items"),
                    ("semantic_runs", "product_ask_requests"),
                    ("tool_execution", "work_admissions"),
                    ("tool_execution", "external_expectations"),
                    ("tool_execution", "provider_event_inbox"),
                ):
                    rows = conn.execute(
                        sql.SQL("SELECT row_to_json(t) FROM {}.{} t").format(
                            sql.Identifier(schema), sql.Identifier(table)
                        )
                    ).fetchall()
                    (root / (schema + "-" + table + ".json")).write_text(
                        json.dumps([row[0] for row in rows], indent=2, default=str)
                    )
            (root / "remote-writes.json").write_text(
                json.dumps(pilot.workflow.remote["writes"], indent=2)
            )
            (root / "sources.json").write_text(
                json.dumps(
                    {
                        key: value.model_dump(mode="json")
                        for key, value in pilot.workflow.sources.items()
                    },
                    indent=2,
                )
            )
        with suppress(Exception):
            remote.close()
        with psycopg.connect(admin_dsn, autocommit=True) as admin:
            assert admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (name,)
            ).fetchone() == (oid,)
            clients = admin.execute(
                "SELECT pid FROM pg_stat_activity WHERE datid=%s", (oid,)
            ).fetchall()
            assert not clients, clients
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
            assert (
                admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone()
                is None
            )
        (root / "retirement.json").write_text(
            json.dumps(
                {
                    "database": name,
                    "oid": oid,
                    "clients": clients,
                    "absent": True,
                    "physical_model_calls": 0,
                    "external_company_api_calls": 0,
                    "free_space_bytes": shutil.disk_usage(root).free,
                    "retained_owned_databases": [],
                    "shutdown_at": datetime.now(UTC).isoformat(),
                },
                indent=2,
            )
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=(
            "serve",
            "status",
            "advance",
            "withdraw",
            "restore",
            "reload-static",
            "snapshot",
            "stop",
        ),
    )
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--static-root", type=Path, default=Path("plugins/web/client/dist"))
    parser.add_argument("--port", type=int, default=5200)
    parser.add_argument("--lifetime-seconds", type=int, default=3600, metavar="30..7200")
    args = parser.parse_args()
    if not 30 <= args.lifetime_seconds <= 7200:
        parser.error("--lifetime-seconds must be between 30 and 7200")
    if args.command == "serve":
        return serve(args)
    if args.command == "snapshot":
        print(json.dumps(snapshot_receipts(args.receipts.resolve()), indent=2))
        return None
    host = json.loads((args.receipts / "host.json").read_text())
    secret = (args.receipts / "token").read_text()
    request = Request(
        host["origin"] + "/__fixture/" + args.command,
        headers={"Authorization": "Bearer " + secret},
        data=None if args.command == "status" else b"{}",
        method="GET" if args.command == "status" else "POST",
    )
    with urlopen(request, timeout=15) as response:
        print(response.read().decode())


if __name__ == "__main__":
    main()
