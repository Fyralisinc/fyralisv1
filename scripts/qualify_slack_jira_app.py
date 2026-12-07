"""Finite actual React/product app qualification; company providers stay on loopback."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal
from uuid import uuid4

import psycopg
import uvicorn
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from pydantic import SecretStr, model_validator

from fyralis.execution import WorkFrame
from fyralis.foundation import Contract
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.providers.codex_cli import CodexCliProvider
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.work import CodexWorkModel
from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel
from scripts.qualify_slack_jira_work import (
    NoWorkDuringInstallation,
    check_mechanics,
    deliver_reply,
    install_event_readers,
    oracle_controls,
    write,
)
from scripts.qualify_slack_jira_work import (
    manifest as native_manifest,
)
from scripts.serve_company_preview import preview_host
from scripts.unfamiliar_work_preflight import cli_capture, model_config
from scripts.unfamiliar_work_transport import ModelAllowance, network_gate
from tests.support.slack_jira_app import AskControl, SelectionControl, installed, message
from tests.support.slack_jira_scenario import install
from tests.support.slack_jira_simulator import company

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {
    "app_ui",
    "native_outputs",
    "actual_startup",
    "network",
    "guards",
    "restart_readback",
    "binding_correction",
    "business_effects",
    "source_closure",
}


def manifest(static):
    result = native_manifest()
    paths = [
        ROOT / "docs/plans/slack-jira-app-qualification-20261107.md",
        ROOT / "docs/plans/unseen-app-qualification-20261107.md",
        ROOT / "plugins/web/client/package.json",
        ROOT / "plugins/web/client/package-lock.json",
        ROOT / "plugins/web/client/vite.config.ts",
        ROOT / "plugins/web/client/index.html",
        ROOT / "plugins/web/client/tsconfig.json",
        ROOT / "plugins/web/client/tsconfig.app.json",
        ROOT / "plugins/web/client/tsconfig.node.json",
    ]
    paths += [
        p
        for p in (ROOT / "plugins/web/client/src").rglob("*")
        if p.is_file()
        and ".test." not in p.name
        and "test" not in p.relative_to(ROOT / "plugins/web/client/src").parts
    ]
    for p in paths:
        if p.is_file():
            result[str(p.relative_to(ROOT))] = hashlib.sha256(p.read_bytes()).hexdigest()
    for p in sorted(Path(static).rglob("*")):
        if p.is_file():
            result["@built/" + str(p.relative_to(static))] = hashlib.sha256(
                p.read_bytes()
            ).hexdigest()
    return result


class AppGate(Contract):
    version: Literal["slack-jira-app-g0-v1"] = "slack-jira-app-g0-v1"
    run_id: str
    source_manifest: dict[str, str]
    checks: dict[str, bool]
    native_probe: dict[str, Any]
    physical_provider_contacts: Literal[0] = 0
    live_allowance_opened: Literal[False] = False

    @model_validator(mode="after")
    def inventory(self):
        if set(self.checks) != REQUIRED:
            raise ValueError("App G0 must cover every native and browser boundary")
        return self

    @property
    def passed(self):
        return all(self.checks.values())


def require_gate(path, run_id, source):
    gate = AppGate.model_validate_json(Path(path).read_text())
    if gate.run_id != run_id or gate.source_manifest != source or not gate.passed:
        raise ValueError("Missing, failed, stale or foreign app G0 blocks dispatch")
    return gate


def validate(spec):
    if manifest(spec["static"]) != spec["source_manifest"]:
        raise RuntimeError("App source or built assets changed; no dispatch")
    if spec["zero_call"]:
        assert not (Path(spec["output"]) / "model-contacts.jsonl").exists()
        return
    proof = require_gate(spec["gate"], spec["run_id"], manifest(spec["static"]))
    if proof.native_probe.get("task_set", "original") != spec.get("task_set", "original"):
        raise RuntimeError("Foreign task-set proof stops dispatch")
    if time.monotonic() >= spec["real_deadline"]:
        raise RuntimeError("Ninety-minute app allowance exhausted")
    for path, digest in spec["frozen"].items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
            raise RuntimeError("Frozen app setup changed")
    ledger = Path(spec["output"]) / "model-contacts.jsonl"
    for _ in range(40):
        events = [json.loads(line) for line in ledger.read_text().splitlines()]
        if any(e.get("unknown_usage") or e.get("event") == "transport_denied" for e in events):
            raise RuntimeError("Unknown usage or denied egress stops the app experiment")
        if sum(e["event"] == "reserved" for e in events) == sum(
            e["event"] == "finished" for e in events
        ):
            return
        time.sleep(0.05)
    raise RuntimeError("Unsettled provider contact stops native app effects")


class WorkLanes:
    def __init__(self, models):
        self.models = models

    def next(self, context):
        cases = set(context.frame.request.resource_ids or ()) & {"case-A", "case-B", "case-C"}
        assert len(cases) == 1, "Exactly one case must be admitted"
        return self.models[next(iter(cases))[-1]].next(context)


def tasks(task_set):
    if task_set == "original":
        return None
    if task_set != "unseen-v1":
        raise ValueError("Unknown frozen task set")
    from tests.support import slack_jira_unseen

    return slack_jira_unseen


def request_message(letter, task_set):
    profile = tasks(task_set)
    return profile.MESSAGES[letter] if profile else message(letter)


def checker_arguments(task_set):
    profile = tasks(task_set)
    return (
        {"documents": profile.DOCUMENTS, "recipients": ("UMINAS", "UMINAS", "UMINAR")}
        if profile
        else {}
    )


def models(spec):
    if spec["zero_call"]:
        from tests.support.slack_jira_control import Control

        profile = tasks(spec.get("task_set", "original"))
        if profile:
            return (
                WorkLanes({c: profile.Control() for c in "ABC"}),
                profile.AskControl(),
                profile.SelectionControl(),
            )
        return WorkLanes({c: Control() for c in "ABC"}), AskControl(), SelectionControl()
    validate(spec)
    transport = SimpleNamespace(
        validate=lambda: validate(spec),
        directory=Path(spec["output"]),
        private=Path(spec["private"]),
        gateway=SimpleNamespace(url=spec["gateway"]),
        real_deadline=spec["real_deadline"],
    )
    config = CodexCliConfig(**spec["model_config"])
    return (
        WorkLanes(
            {
                c: CodexWorkModel(config, runner=ModelAllowance.runner(transport, "work_" + c))
                for c in "ABC"
            }
        ),
        CodexCliProvider(
            config,
            runner=ModelAllowance.runner(transport, "ask"),
            tool_runner=ModelAllowance.runner(transport, "ask"),
        ),
        CodexWorkflowAuthoringModel(
            config, runner=ModelAllowance.runner(transport, "authoring_selection")
        ),
    )


def scenario(spec, *, administrative=False):
    validate(spec)
    assert spec["database"].startswith("fyralis_slack_jira_app_")
    assert conninfo_to_dict(spec["dsn"])["dbname"] == spec["database"]
    trio = (NoWorkDuringInstallation(),) * 3 if administrative else models(spec)
    s = installed(
        lambda: psycopg.connect(spec["dsn"]),
        spec["workspace"],
        spec["simulator"],
        *trio,
        checkpoint=spec["checkpoint"],
        guard=lambda: validate(spec),
        documents=(
            tasks(spec.get("task_set", "original")).DOCUMENTS
            if spec.get("task_set", "original") != "original"
            else None
        ),
    )
    install_event_readers(s)
    s.connect = lambda: psycopg.connect(spec["dsn"])
    return s


def saved_frames(spec):
    with psycopg.connect(spec["dsn"]) as conn:
        rows = conn.execute(
            "SELECT frame_json FROM tool_execution.work ORDER BY created_at"
        ).fetchall()
    frames = {}
    for row in rows:
        f = WorkFrame.model_validate_json(row[0])
        cases = set(f.request.resource_ids or ()) & {"case-A", "case-B", "case-C"}
        if len(cases) == 1:
            key = next(iter(cases))[-1]
            assert key not in frames, "Duplicate app work admission"
            frames[key] = f
    for c, f in frames.items():
        write(Path(spec["output"]) / (c + "-work.json"), f.model_dump(mode="json"))
    return frames


class Host:
    def __init__(self, spec):
        self.spec = spec
        self.directory = Path(spec["output"])
        self.s = scenario(spec)
        self.stop, self.busy, self.errors = threading.Event(), False, []
        self.worker = self.s.host.worker(
            principal=lambda tenant, actor: (
                self.s.principal
                if tenant == self.s.principal.tenant_id and actor == self.s.principal.principal_id
                else None
            )
        )
        product = ProductGoalBrowserHttpApp(
            self.s.runtime,
            bearer_secret=SecretStr(spec["secret"]),
            policy=self.s.policy,
            origin=spec["origin"],
            secure_cookie=False,
            direct_local_access=True,
        )
        self.app = preview_host(product, Path(spec["static"]), company_writes=True)
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        while not self.stop.wait(0.3):
            paused = (self.directory / "worker.pause").exists()
            write(
                self.directory / "worker-state.json",
                {"pid": os.getpid(), "busy": False, "paused": paused, "errors": self.errors},
            )
            if paused or self.errors:
                continue
            try:
                self.busy = True
                write(
                    self.directory / "worker-state.json",
                    {"pid": os.getpid(), "busy": True, "paused": False, "errors": self.errors},
                )
                self.worker.run_once(limit=1)
            except Exception as exc:
                self.errors.append(type(exc).__name__ + ": " + str(exc))
            finally:
                self.busy = False

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path, method = scope["path"], scope["method"]
        bodies, responses, status = [], [], 0
        if method != "GET" and path.startswith("/api/"):
            validate(self.spec)

        async def capture_receive():
            data = await receive()
            if data["type"] == "http.request":
                bodies.append(data.get("body", b""))
            return data

        async def capture_send(data):
            nonlocal status
            if data["type"] == "http.response.start":
                status = data["status"]
            if data["type"] == "http.response.body":
                responses.append(data.get("body", b""))
            await send(data)

        try:
            await self.app(scope, capture_receive, capture_send)
        finally:
            if path.startswith("/api/") and (
                method != "GET" or "/work/" in path or "/ask/" in path
            ):
                entry = {
                    "pid": os.getpid(),
                    "method": method,
                    "path": path,
                    "status": status,
                    "at": time.time(),
                    "response": b"".join(responses).decode(errors="replace"),
                }
                if path != "/api/session":
                    entry["request"] = b"".join(bodies).decode(errors="replace")
                with (self.directory / "app-http.jsonl").open("a") as stream:
                    stream.write(json.dumps(entry) + "\n")


def host_main(path):
    spec = json.loads(path.read_text())
    pilot = Host(spec)
    pilot.thread.start()
    server = uvicorn.Server(
        uvicorn.Config(
            pilot,
            host="127.0.0.1",
            port=spec["port"],
            log_level="warning",
            lifespan="off",
            timeout_graceful_shutdown=10,
        )
    )

    def shutdown_request():
        stop_path = Path(spec["output"]) / "host-stop.json"
        while not pilot.stop.wait(0.2):
            if stop_path.exists() and json.loads(stop_path.read_text())["pid"] == os.getpid():
                server.should_exit = True
                return

    threading.Thread(target=shutdown_request, daemon=True).start()
    write(Path(spec["output"]) / "host-ready.json", {"pid": os.getpid(), "origin": spec["origin"]})
    try:
        server.run()
    finally:
        pilot.stop.set()
        pilot.thread.join(timeout=310)
        assert not pilot.thread.is_alive()
        write(
            Path(spec["output"]) / ("host-stopped-" + str(os.getpid()) + ".json"),
            {"pid": os.getpid(), "worker_stopped": True, "errors": pilot.errors},
        )


def readback(spec):
    s = scenario(spec, administrative=True)
    with s.connect() as conn:
        tables = ("work", "work_events", "work_commands", "actions", "action_events")
        before = {
            t: conn.execute("SELECT count(*) FROM tool_execution." + t).fetchone()[0]
            for t in tables
        }
    for frame in saved_frames(spec).values():
        assert s.host.work.read_saved(s.principal, frame.request.command_id) == frame
    with s.connect() as conn:
        after = {
            t: conn.execute("SELECT count(*) FROM tool_execution." + t).fetchone()[0]
            for t in tables
        }
    assert before == after
    write(
        Path(spec["output"]) / "restart-readback.json",
        {
            "pid": os.getpid(),
            "counts": before,
            "equal": True,
            "additional_effects": 0,
            "additional_model_calls": 0,
        },
    )


def export_app(spec):
    frames = saved_frames(spec)
    assert set(frames) == set("ABC") and all(f.status == "completed" for f in frames.values())
    out = Path(spec["output"])
    events = [json.loads(line) for line in (out / "app-http.jsonl").read_text().splitlines()]
    asks = [e for e in events if e["method"] == "POST" and e["path"] == "/api/ask"]
    assert len(asks) == 3 and all(e["status"] in {200, 202} for e in asks)
    for c in "ABC":
        assert any(
            json.loads(e["request"])["message_text"]
            == request_message(c, spec.get("task_set", "original"))
            for e in asks
        )
    assert all(
        f.request.preparation_version == 1 and f.request.capability_id for f in frames.values()
    )
    assert (
        frames["B"].request.capability_id,
        frames["B"].request.capability_version,
        frames["B"].request.execution_binding_version,
    ) == (
        frames["C"].request.capability_id,
        frames["C"].request.capability_version,
        frames["C"].request.execution_binding_version,
    )
    controls = [
        e
        for e in events
        if e["method"] == "POST" and e["path"].endswith("/control") and e["status"] == 200
    ]
    a = [
        e
        for e in controls
        if frames["A"].request.command_id in e["path"]
        and json.loads(e["request"])["kind"] == "reply"
    ]
    assert len(a) == 1
    write(
        out / "A-interventions.json",
        [{"kind": "recipient_correction", "source": "actual app HTTP control", **a[0]}],
    )
    b = [e for e in controls if frames["B"].request.command_id in e["path"]]
    assert [json.loads(e["request"])["kind"] for e in b] == ["reconcile", "resume"]
    write(out / "B-interventions.json", b)
    restarts = json.loads((out / "restarts.json").read_text())
    assert len(restarts) >= 3 and len({v["pid"] for v in restarts}) == len(restarts)
    ui = json.loads((out / "ui-evidence.json").read_text())
    assert set(ui["cases"]) == set("ABC") and all(
        v["completed_visible"] for v in ui["cases"].values()
    )
    write(
        out / "app-path-proof.json",
        {
            "ask_count": 3,
            "control_count": len(controls),
            "restarts": restarts,
            "method_reused": True,
            "all_admissions_native": True,
            "task_set": spec.get("task_set", "original"),
            "requests_name_no_saved_method": all(
                "method" not in request_message(c, spec["task_set"]).lower()
                and "capability:" not in request_message(c, spec["task_set"])
                for c in "ABC"
            )
            if spec.get("task_set") == "unseen-v1"
            else False,
        },
    )


def native_preflight(directory, task_set):
    """Provider-free checks only; this cannot issue the complete browser gate or allowance."""
    profile = tasks(task_set)
    preflight = {
        "startup": cli_capture(directory / "cli-capture"),
        "network": network_gate(sys.executable),
    }
    # Keep bounded failure output and cleanup within each affected lifecycle instead of
    # killing the expanded suite halfway through an owned database transaction.
    groups = [
        [
            "tests/execution/test_slack_jira_app.py",
            "tests/execution/test_slack_jira_app_gate.py",
            *(
                ["tests/execution/test_slack_jira_unseen.py"]
                if profile
                else [
                    "tests/answering/test_product_exact_sources.py",
                    "tests/answering/test_product_exact_source_state.py",
                    "tests/execution/test_unfamiliar_company_work_qualification.py",
                    "tests/tools/test_jira_work.py",
                ]
            ),
        ],
        [
            "tests/execution/test_work_binding.py",
        ],
        [
            "tests/execution/test_qualification_dependencies.py",
            "tests/providers/test_work_binding.py",
        ],
        ["tests/execution/test_work_binding_journey.py"],
    ]
    for index, nodes in enumerate(groups, 1):
        started = time.monotonic()
        timeout = 300 if nodes == ["tests/execution/test_work_binding_journey.py"] else 180
        subprocess.run(
            [sys.executable, "-m", "pytest", "-x", "-q", "--tb=short", *nodes],
            check=True,
            env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
            timeout=timeout,
        )
        preflight.setdefault("native_checks", []).append(
            {
                "group": index,
                "nodes": nodes,
                "passed": True,
                "test_timeout_seconds": timeout,
                "elapsed_seconds": time.monotonic() - started,
            }
        )
    return preflight


def run(directory, static, run_id, *, gate=None, task_set="original"):
    from scripts.migrate import apply_migrations

    directory.mkdir(parents=True, exist_ok=False)
    zero = gate is None
    profile = tasks(task_set)
    source = manifest(static)
    preflight = None
    if zero:
        preflight = native_preflight(directory, task_set)
    else:
        proof = require_gate(gate, run_id, source)
        if proof.native_probe.get("task_set", "original") != task_set:
            raise ValueError("Foreign task-set gate cannot open an allowance")
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    cfg = conninfo_to_dict(admin_dsn)
    assert cfg.get("host", "") in {"", "localhost", "127.0.0.1", "::1"} or cfg.get(
        "host", ""
    ).startswith("/")
    assert cfg.get("hostaddr") in {None, "127.0.0.1", "::1"}
    database = "fyralis_slack_jira_app_" + uuid4().hex[:12]
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (database,)).fetchone()[
            0
        ]
    dsn = make_conninfo(admin_dsn, dbname=database)
    lifecycle = {"database": database, "oid": oid, "full_company_copy": False}
    write(directory / "resources.json", lifecycle)
    allowance, process = None, None
    started = time.monotonic()
    try:
        with psycopg.connect(dsn) as conn:
            apply_migrations(conn)
        with company(directory, existing_issue=profile.EXISTING_ISSUE if profile else None) as (
            state,
            simulator,
        ):
            state["lose_readback"] = True
            seed = install(
                lambda: psycopg.connect(dsn),
                directory / "workspace",
                simulator,
                NoWorkDuringInstallation(),
                documents=profile.DOCUMENTS if profile else None,
            )
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            spec = {
                "zero_call": zero,
                "task_set": task_set,
                "dsn": dsn,
                "database": database,
                "output": str(directory.resolve()),
                "workspace": str((directory / "workspace").resolve()),
                "checkpoint": seed.checkpoint,
                "simulator": simulator,
                "static": str(static.resolve()),
                "port": port,
                "origin": f"http://127.0.0.1:{port}",
                "secret": secrets.token_urlsafe(36),
                "source_manifest": source,
                "run_id": run_id,
                "model_config": model_config(),
            }
            if not zero:
                allowance = ModelAllowance(
                    directory,
                    gate,
                    run_id,
                    spec["model_config"]["model"],
                    gate_reader=require_gate,
                    manifest_reader=lambda: manifest(static),
                )
                spec.update(
                    gate=str(gate.resolve()),
                    gateway=allowance.gateway.url,
                    private=str(allowance.private.resolve()),
                    real_deadline=allowance.real_deadline,
                )
            setup = directory / "setup.json"
            write(setup, spec)
            setup.chmod(0o600)
            spec["frozen"] = {str(setup.resolve()): hashlib.sha256(setup.read_bytes()).hexdigest()}
            path = directory / "spec.json"
            write(path, spec)
            path.chmod(0o600)
            if allowance:
                allowance.freeze_setup(setup, path)
            restarts = []

            def start_host():
                log = (directory / ("host-" + str(len(restarts) + 1) + ".log")).open("w")
                proc = subprocess.Popen(
                    [sys.executable, "-m", "scripts.qualify_slack_jira_app", "--host", str(path)],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
                log.close()
                restarts.append({"pid": proc.pid, "at": time.time()})
                write(directory / "restarts.json", restarts)
                return proc

            def stop_host(proc):
                stop_path = directory / "host-stop.tmp"
                write(stop_path, {"pid": proc.pid})
                stop_path.replace(directory / "host-stop.json")
                proc.wait(timeout=320)
                assert proc.returncode == 0, "Owned app process failed; inspect its preserved log"
                assert json.loads(
                    (directory / ("host-stopped-" + str(proc.pid) + ".json")).read_text()
                )["worker_stopped"]

            process = start_host()
            write(
                directory / "browser.json",
                {
                    "origin": spec["origin"],
                    "pid": process.pid,
                    "requests": {c: request_message(c, task_set) for c in "ABC"},
                    "recipient_answer": profile.RECIPIENT_ANSWER
                    if profile
                    else "Mina Reyes, Operations, mina.reyes@cedar.example (UMINAR).",
                    "mode": "zero" if zero else "live",
                },
            )
            print(
                json.dumps({"origin": spec["origin"], "output": str(directory), "zero_call": zero}),
                flush=True,
            )
            seen = set()
            while time.monotonic() - started < 90 * 60:
                assert process.poll() is None, "Owned app host exited unexpectedly"
                saved_frames(spec)
                command_path = directory / "controller-command.json"
                if command_path.exists():
                    cmd = json.loads(command_path.read_text())
                    if cmd["id"] not in seen:
                        seen.add(cmd["id"])
                        write(directory / ("control-" + cmd["id"] + ".json"), cmd)
                        if cmd["operation"] == "finish":
                            stop_host(process)
                            process = None
                            subprocess.run(
                                [
                                    sys.executable,
                                    "-m",
                                    "scripts.qualify_slack_jira_app",
                                    "--readback",
                                    str(path),
                                ],
                                check=True,
                                timeout=120,
                            )
                            export_app(spec)
                            result = check_mechanics(
                                directory, state, **checker_arguments(task_set)
                            )
                            if zero:
                                oracle_controls(directory, state, **checker_arguments(task_set))
                                assert manifest(static) == source
                                receipt = AppGate(
                                    run_id=run_id,
                                    source_manifest=source,
                                    checks={k: True for k in REQUIRED},
                                    native_probe={
                                        "authorization_root": str(directory.parent.resolve()),
                                        "model_config": model_config(),
                                        "task_set": task_set,
                                        **preflight,
                                        "app_result": result,
                                    },
                                )
                                (directory / "gate.json").write_text(
                                    receipt.model_dump_json(indent=2)
                                )
                            write(directory / "result.json", result)
                            print(json.dumps(result), flush=True)
                            return
                        if cmd["operation"] in {"restart", "reply_restart"}:
                            (directory / "worker.pause").touch()
                            for _ in range(200):
                                worker_path = directory / "worker-state.json"
                                if worker_path.exists():
                                    worker = json.loads(worker_path.read_text())
                                    if (
                                        worker["pid"] == process.pid
                                        and worker["paused"]
                                        and not worker["busy"]
                                    ):
                                        break
                                time.sleep(0.1)
                            else:
                                raise RuntimeError("Worker did not reach its owned pause")
                            if cmd["operation"] == "reply_restart":
                                s = scenario(spec, administrative=True)
                                a = saved_frames(spec)["A"]
                                deliver_reply(
                                    spec,
                                    s,
                                    state,
                                    work_id=a.request.command_id,
                                    **(
                                        {"recipient": "UMINAS", "reply_text": profile.REPLY}
                                        if profile
                                        else {}
                                    ),
                                )
                            stop_host(process)
                            (directory / "worker.pause").unlink()
                            process = start_host()
                            write(
                                directory / ("ack-" + cmd["id"] + ".json"),
                                {"restarted": True, "pid": process.pid},
                            )
                        else:
                            raise ValueError(
                                "Only fixture reply/restart/finalization controls are permitted"
                            )
                time.sleep(0.5)
            raise RuntimeError("Finite app experiment expired")
    finally:
        if process is not None and process.poll() is None:
            stop_host(process)
        if allowance:
            allowance.close()
        with psycopg.connect(dsn) as conn:
            for name in (
                "work",
                "work_events",
                "work_commands",
                "actions",
                "action_events",
                "capability_bindings",
                "workflow_authoring_events",
            ):
                exists = conn.execute(
                    "SELECT to_regclass(%s)", ("tool_execution." + name,)
                ).fetchone()[0]
                if exists:
                    rows = conn.execute(
                        sql.SQL("SELECT row_to_json(t) FROM tool_execution.{} t").format(
                            sql.Identifier(name)
                        )
                    ).fetchall()
                    write(directory / ("native-" + name + ".json"), [r[0] for r in rows])
        with psycopg.connect(admin_dsn, autocommit=True) as admin:
            assert admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (database,)
            ).fetchone() == (oid,)
            clients = admin.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (oid,)
            ).fetchone()[0]
            assert clients == 0
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
            assert (
                admin.execute(
                    "SELECT oid FROM pg_database WHERE datname=%s", (database,)
                ).fetchone()
                is None
            )
        import shutil

        lifecycle.update(
            retired=True,
            final_catalog_absent=True,
            active_clients_before_drop=clients,
            active_seconds=time.monotonic() - started,
            free_bytes=shutil.disk_usage(ROOT).free,
        )
        write(directory / "resources.json", lifecycle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--static", type=Path)
    parser.add_argument("--gate", type=Path)
    parser.add_argument("--run-id", default="slack-jira-app-20261107-run01")
    parser.add_argument("--task-set", choices=("original", "unseen-v1"), default="original")
    parser.add_argument("--host", type=Path)
    parser.add_argument("--readback", type=Path)
    args = parser.parse_args()
    if args.host:
        host_main(args.host)
    elif args.readback:
        readback(json.loads(args.readback.read_text()))
    else:
        run(args.output, args.static, args.run_id, gate=args.gate, task_set=args.task_set)


if __name__ == "__main__":
    main()
