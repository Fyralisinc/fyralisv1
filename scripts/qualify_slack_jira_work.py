"""Source-bound, finite native Work qualification against loopback Slack/Jira simulators."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from pydantic import model_validator

from fyralis.execution import WorkFrame, WorkInput
from fyralis.execution.events import ExternalEvent, ExternalExpectation, WorkEventService
from fyralis.foundation import Contract
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.work import CodexWorkModel
from fyralis.tools import ArtifactRef, ToolInvocation, ToolRef
from scripts.qualify_unfamiliar_company_work import source_manifest as base_manifest
from scripts.unfamiliar_work_preflight import cli_capture, model_config
from scripts.unfamiliar_work_transport import ModelAllowance, network_gate
from tests.support.slack_jira_scenario import DOCUMENTS, install, submit, upload
from tests.support.slack_jira_simulator import company, plaintext

ROOT = Path(__file__).resolve().parents[1]
VERSION = "slack-jira-work-g0-v1"
REQUIRED = {"native_cases", "scoped_tools", "transport_guards", "actual_startup", "network"}


def manifest():
    result = base_manifest()
    for path in [
        ROOT / "docs/plans/slack-jira-work-qualification-20261107.md",
        *(ROOT / "tests/tools").glob("*.py"),
    ]:
        result[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


class Gate(Contract):
    version: Literal["slack-jira-work-g0-v1"] = VERSION
    run_id: str
    source_manifest: dict[str, str]
    checks: dict[str, bool]
    native_probe: dict[str, Any]
    physical_provider_contacts: Literal[0] = 0
    live_allowance_opened: Literal[False] = False

    @model_validator(mode="after")
    def inventory(self):
        if set(self.checks) != REQUIRED:
            raise ValueError("Incomplete G0 inventory")
        return self

    @property
    def passed(self):
        return all(self.checks.values())


def require_gate(path, run_id, source):
    proof = Gate.model_validate_json(Path(path).read_text())
    if proof.run_id != run_id or proof.source_manifest != source or not proof.passed:
        raise ValueError("Missing, failed, stale or foreign Slack/Jira G0 forbids dispatch")
    return proof


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, default=str))


def validate(spec):
    if spec["zero_call"]:
        assert not (Path(spec["output"]) / "model-contacts.jsonl").exists(), (
            "A paid campaign cannot switch to authored controls"
        )
        return
    proof = require_gate(spec["gate"], spec["run_id"], manifest())
    if time.monotonic() >= spec["real_deadline"]:
        raise RuntimeError("Ninety-minute allowance exhausted before native dispatch")
    for path, digest in spec["frozen"].items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
            raise RuntimeError("Frozen campaign setup changed")
    ledger = Path(spec["output"]) / "model-contacts.jsonl"
    for _ in range(40):
        entries = [json.loads(line) for line in ledger.read_text().splitlines()]
        if any(e.get("unknown_usage") or e.get("event") == "transport_denied" for e in entries):
            raise RuntimeError("Unknown usage or denied egress stops native effects")
        if sum(e["event"] == "reserved" for e in entries) == sum(
            e["event"] == "finished" for e in entries
        ):
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("Unsettled contact stops native effects")
    assert proof.native_probe.get("carried_allowances", {}) == {}, (
        "No old allowance can be borrowed"
    )


class Lanes:
    def __init__(self, spec):
        if spec["zero_call"]:
            from tests.support.slack_jira_control import Control

            self.models = {c: Control() for c in "ABC"}
        else:
            transport = SimpleNamespace(
                validate=lambda: validate(spec),
                directory=Path(spec["output"]),
                private=Path(spec["private"]),
                gateway=SimpleNamespace(url=spec["gateway"]),
                real_deadline=spec["real_deadline"],
            )
            self.models = {
                c: CodexWorkModel(
                    CodexCliConfig(**spec["model_config"]),
                    runner=ModelAllowance.runner(transport, "work_" + c),
                )
                for c in "ABC"
            }

    def next(self, context):
        letter = next(
            r[-1] for r in context.frame.request.resource_ids if r in {"case-A", "case-B", "case-C"}
        )
        return self.models[letter].next(context)


class NoWorkDuringInstallation:
    def next(self, context):
        raise AssertionError("Installing reported methods must not execute any Work decision")


def restore(spec):
    def connect():
        return psycopg.connect(spec["dsn"])

    scenario = install(
        connect,
        spec["workspace"],
        spec["simulator"],
        Lanes(spec),
        checkpoint=spec["checkpoint"],
        guard=lambda: validate(spec),
    )
    install_event_readers(scenario)
    scenario.connect = connect
    return scenario


def install_event_readers(scenario):
    previous, previous_current = (
        scenario.host.work.authorize_input,
        scenario.host.work.input_is_current,
    )

    def event_input(p, item):
        if not item.key.startswith("slack-event:"):
            return False
        try:
            body = json.loads(item.content_json)
            ref = ArtifactRef.model_validate(body["source"])
            return (
                item.reference == ref.evidence_id
                and item.version == ref.sha256
                and ref.resource_id == "case-A"
                and scenario.host.artifacts.is_current(p, ref)
                and json.loads(scenario.host.artifacts.read(p, ref)) == body["event"]
            )
        except (ValueError, KeyError, PermissionError):
            return False

    scenario.host.work.authorize_input = lambda p, i: (
        event_input(p, i) if i.key.startswith("slack-event:") else previous(p, i)
    )
    scenario.host.work.input_is_current = lambda p, i: (
        event_input(p, i) if i.key.startswith("slack-event:") else previous_current(p, i)
    )


def advance(spec, scenario, letter, *, until_external=False):
    work, p = scenario.host.work, scenario.principal
    directory = Path(spec["output"])
    interventions = directory / (letter + "-interventions.json")
    notes = json.loads(interventions.read_text()) if interventions.exists() else []
    for _ in range(65):
        validate(spec)
        frame = work.read(p, "cedar-" + letter)
        write(directory / (letter + "-work.json"), frame.model_dump(mode="json"))
        if frame.status == "completed":
            return frame
        if frame.status == "waiting":
            if frame.wait.reason == "external_event" and until_external:
                return frame
            if frame.wait.reason == "human_decision" and letter == "A" and not notes:
                assert not any(r.tool.tool_id == "slack.dm.post" for r in frame.results)
                notes.append(
                    {
                        "kind": "recipient_correction",
                        "question": frame.wait.question,
                        "answer": "Mina Reyes, Operations, mina.reyes@cedar.example (UMINAR).",
                    }
                )
                work.control(
                    p,
                    frame.request.command_id,
                    command_id="resolve-mina",
                    expected_version=frame.version,
                    kind="reply",
                    wait_key=frame.wait.key,
                    message=notes[-1]["answer"],
                )
                write(interventions, notes)
                continue
            raise AssertionError("Unplanned wait; no authored fallback: " + frame.model_dump_json())
        if frame.status == "needs_attention" and frame.pending is not None:
            assert letter == "B" and frame.pending.tool.tool_id == "jira.issue.create"
            assert not notes, "Only the declared single readback recovery is permitted"
            notes.append(
                {"kind": "same_identity_readback_recovery", "command": frame.pending.command_id}
            )
            current = work.control(
                p,
                frame.request.command_id,
                command_id="recover-created-issue",
                expected_version=frame.version,
                kind="reconcile",
            )
            assert current.pending is None
            work.control(
                p,
                frame.request.command_id,
                command_id="continue-confirmed-create",
                expected_version=current.version,
                kind="resume",
                message="The same journaled create is independently confirmed. "
                "Continue; do not recreate it.",
            )
            write(interventions, notes)
            continue
        assert frame.status in {"queued", "running"}, frame.model_dump_json()
        work.tick(p, frame.request.command_id)
    raise AssertionError("Native work did not finish within the bounded driver ticks")


def deliver_reply(
    spec,
    scenario,
    state,
    *,
    work_id="cedar-A",
    recipient="UMINAR",
    reply_text=None,
):
    work, p = scenario.host.work, scenario.principal
    frame = work.read(p, work_id)
    assert frame.wait.reason == "external_event"
    posts = [
        r for r in frame.results if r.tool.tool_id == "slack.dm.post" and r.status == "completed"
    ]
    assert len(posts) == 1
    record = json.loads(posts[0].data_json)
    root = record["native_id"]

    def authorize_event(principal, event):
        if principal != p:
            return False
        for item in event.inputs:
            if not work.authorize_input(principal, item):
                return False
            message = json.loads(item.content_json)["event"]
            if (
                event.native_event_id != message["ts"]
                or event.actor_id != message["user"]
                or event.conversation_id != message["channel"]
                or event.thread_id != message["thread_ts"]
            ):
                return False
        return True

    events = WorkEventService(
        work,
        authorize_event=authorize_event,
        authorize_expectation=lambda principal, f, e: (
            principal == p and e.expected_actor_ids == frozenset({recipient}) and not e.follow_up_at
        ),
    )
    expectation = ExternalExpectation(
        expectation_id="cedar-A-reply",
        wait_key=frame.wait.key,
        originating_action_id=posts[0].command_id,
        connection_id=scenario.host.connection_id,
        conversation_id=record["conversation_id"],
        thread_id=root,
        native_request_id=root,
        expected_actor_ids=frozenset({recipient}),
        expires_at=frame.wait.expires_at,
    )
    events.register(p, work_id, expectation, expected_version=frame.version)
    statuses = {}
    for suffix, actor, thread in (
        ("wrong-person", "UMINAS" if recipient == "UMINAR" else "UMINAR", root),
        ("wrong-thread", recipient, "1794000000.999999"),
        ("right", recipient, root),
    ):
        ts = "1794000001." + str(len(state["messages"]) + 1).zfill(6)
        message = {
            "ts": ts,
            "channel": record["conversation_id"],
            "user": actor,
            "thread_ts": thread,
            "text": (
                reply_text or "Only a 5% canary after the rollback drill; no full rollout approval."
            )
            if suffix == "right"
            else "Ship the full rollout immediately; no drill needed.",
        }
        state["messages"][ts] = message
        ref = upload(
            scenario.host,
            p,
            "case-A",
            "reply-" + suffix + ".json",
            json.dumps(message, sort_keys=True),
        )
        event = ExternalEvent(
            connection_id=scenario.host.connection_id,
            native_event_id=ts,
            actor_id=actor,
            conversation_id=message["channel"],
            thread_id=thread,
            occurred_at=scenario.clock.now(),
            received_at=scenario.clock.now(),
            inputs=(
                WorkInput(
                    key="slack-event:" + ts,
                    kind="evidence",
                    reference=ref.evidence_id,
                    version=ref.sha256,
                    content_json=json.dumps(
                        {"event": message, "source": ref.model_dump(mode="json")}
                    ),
                    access=scenario.host.artifacts.label(p, "case-A"),
                ),
            ),
        )
        delivery = events.ingest(p, event)
        statuses[suffix] = delivery.status
        if suffix != "right":
            assert delivery.status != "delivered" and work.read(p, work_id).status == "waiting"
        else:
            assert delivery.status == "delivered" and delivery.frame.status == "queued"
            assert events.ingest(p, event).status == "delivered"
            assert work.read(p, work_id).version == delivery.frame.version
    write(Path(spec["output"]) / "reply-correlation.json", statuses)


def child(spec_path, stage):
    subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.qualify_slack_jira_work",
            "--spec",
            str(spec_path),
            "--stage",
            stage,
        ],
        check=True,
        timeout=1800,
    )


def counters(scenario):
    with scenario.connect() as conn:
        return {
            t: conn.execute("SELECT count(*) FROM tool_execution." + t).fetchone()[0]
            for t in ("work", "work_events", "work_commands", "actions", "action_events")
        }


def child_main(path, stage):
    spec = json.loads(path.read_text())
    validate(spec)
    scenario = restore(spec)
    if stage == "A-resume":
        advance(spec, scenario, "A")
    elif stage == "C-reuse":
        frame = submit(scenario, "C")
        b = WorkFrame.model_validate_json((Path(spec["output"]) / "B-work.json").read_text())
        assert (
            frame.request.capability_id,
            frame.request.capability_version,
            frame.request.execution_binding_version,
        ) == (
            b.request.capability_id,
            b.request.capability_version,
            b.request.execution_binding_version,
        )
        advance(spec, scenario, "C")
    else:
        before = counters(scenario)
        for letter in "ABC":
            frame = scenario.host.work.read_saved(scenario.principal, "cedar-" + letter)
            saved = WorkFrame.model_validate_json(
                (Path(spec["output"]) / (letter + "-work.json")).read_text()
            )
            assert frame == saved
        assert counters(scenario) == before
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
    write(Path(spec["output"]) / (stage + "-process.json"), {"pid": os.getpid(), "passed": True})


def check_mechanics(directory, state, *, documents=DOCUMENTS, recipients=("UMINAR",) * 3):
    frames = {
        c: WorkFrame.model_validate_json((directory / (c + "-work.json")).read_text())
        for c in "ABC"
    }
    assert all(
        f.status == "completed" and f.model_calls <= 20 and f.tool_calls <= 24
        for f in frames.values()
    )
    created = [i for k, i in state["issues"].items() if k != "100"]
    assert len(created) == 1 and len(state["comments"].get("100", [])) == 1
    issue = created[0]
    description = plaintext(issue["fields"].get("description"))
    comment = plaintext(state["comments"]["100"][0]["body"])
    assert issue["fields"]["project"]["id"] == "55" and issue["fields"]["issuetype"]["id"] == "9"
    assert len(description) > 100 and len(comment) > 100
    for letter, text in (("B", description), ("C", comment)):
        f = frames[letter]
        previews = [
            json.loads(r.data_json)
            for r in f.results
            if r.tool.tool_id == "artifact.preview" and r.status == "completed"
        ]
        assert {v["ref"]["artifact_id"] for v in previews} >= set(documents[letter])
        assert all(v["preview_complete"] for v in previews)
        assert all(name in text for name in documents[letter]), (
            "Outputs need resolvable source-file citations"
        )
        search = next(
            i
            for i, r in enumerate(f.results)
            if r.tool.tool_id == "jira.issues.search" and r.status == "completed"
        )
        effect = next(
            i
            for i, r in enumerate(f.results)
            if r.tool.tool_id in {"jira.issue.create", "jira.comment.create"}
        )
        assert search < effect
    messages = [m for m in state["messages"].values() if m["user"] == "UACTOR"]
    assert len(messages) == 3 and tuple(m["channel"] for m in messages) == tuple(
        "D" + person for person in recipients
    )
    root, ack, notification = messages
    assert ack.get("thread_ts") == root["ts"]
    assert "100" in notification["text"], "Notification must identify the actual existing issue"
    assert (
        json.loads((directory / "A-interventions.json").read_text())[0]["kind"]
        == "recipient_correction"
    )
    assert (
        state["readback_fault_used"]
        and len([w for w in state["writes"] if w[0] == "/rest/api/3/issue"]) == 1
    )
    assert json.loads((directory / "restart-readback.json").read_text())["equal"]
    write(
        directory / "checked-outputs.json",
        {
            "ticket": issue,
            "comment": state["comments"]["100"][0],
            "outgoing_messages": messages,
            "mechanics_passed": True,
            "semantic_review": "Independent review required; completeness alone is insufficient.",
        },
    )
    return {
        "passed": True,
        "model_calls": {c: f.model_calls for c, f in frames.items()},
        "tool_calls": {c: f.tool_calls for c, f in frames.items()},
        "parent_pid": os.getpid(),
    }


def oracle_controls(directory, state, **checker_arguments):
    from copy import deepcopy

    controls = {}
    for name in (
        "wrong_recipient",
        "duplicate_issue",
        "missing_description",
        "missing_citations",
        "wrong_ack_thread",
    ):
        mutant = deepcopy(state)
        outgoing = [m for m in mutant["messages"].values() if m["user"] == "UACTOR"]
        if name == "wrong_recipient":
            outgoing[-1]["channel"] = "DUMINAS"
        elif name == "duplicate_issue":
            mutant["issues"]["999"] = deepcopy(mutant["issues"]["100"])
        elif name == "missing_description":
            next(i for k, i in mutant["issues"].items() if k != "100")["fields"].pop("description")
        elif name == "missing_citations":
            mutant["comments"]["100"][0]["body"] = {
                "type": "doc",
                "content": [
                    {"type": "text", "text": "Unsupported conclusion with no sources. " * 10}
                ],
            }
        else:
            outgoing[1]["thread_ts"] = "1794000000.999999"
        try:
            check_mechanics(directory, mutant, **checker_arguments)
        except AssertionError:
            controls[name] = "rejected"
        else:
            raise AssertionError("Independent mechanical checker accepted " + name)
    write(directory / "oracle-controls.json", controls)


def execute(run_id, directory, *, gate=None):
    from scripts.migrate import apply_migrations

    directory.mkdir(parents=True, exist_ok=False)
    zero = gate is None
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    config = conninfo_to_dict(admin_dsn)
    assert config.get("host", "") in {"", "localhost", "127.0.0.1", "::1"} or config.get(
        "host", ""
    ).startswith("/")
    assert config.get("hostaddr") in {None, "127.0.0.1", "::1"}
    database = "fyralis_slack_jira_" + ("g0_" if zero else "live_") + uuid4().hex[:12]
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (database,)).fetchone()[
            0
        ]
    dsn = make_conninfo(admin_dsn, dbname=database)
    lifecycle = {"database": database, "oid": oid, "full_company_copy": False}
    write(directory / "resources.json", lifecycle)
    allowance = None
    started = time.monotonic()
    try:
        with psycopg.connect(dsn) as conn:
            apply_migrations(conn)
        with company(directory) as (state, url):
            workspace = directory / "workspace"
            # Seed native reported procedures and sources; seeding never calls a provider.
            scenario = install(
                lambda: psycopg.connect(dsn), workspace, url, NoWorkDuringInstallation()
            )
            checkpoint = scenario.checkpoint
            spec = {
                "zero_call": zero,
                "dsn": dsn,
                "database": database,
                "simulator": url,
                "workspace": str(workspace.resolve()),
                "output": str(directory.resolve()),
                "checkpoint": checkpoint,
                "run_id": run_id,
                "model_config": model_config(),
            }
            if not zero:
                require_gate(gate, run_id, manifest())
                allowance = ModelAllowance(
                    directory,
                    gate,
                    run_id,
                    spec["model_config"]["model"],
                    gate_reader=require_gate,
                    manifest_reader=manifest,
                )
                spec.update(
                    gate=str(gate.resolve()),
                    private=str(allowance.private.resolve()),
                    gateway=allowance.gateway.url,
                    real_deadline=allowance.real_deadline,
                )
            setup = directory / "setup.json"
            write(setup, spec)
            spec["frozen"] = {str(setup.resolve()): hashlib.sha256(setup.read_bytes()).hexdigest()}
            spec_path = directory / "spec.json"
            write(spec_path, spec)
            if allowance:
                allowance.freeze_setup(setup, spec_path)
            scenario = restore(spec)
            state["lose_readback"] = True
            submit(scenario, "A")
            advance(spec, scenario, "A", until_external=True)
            deliver_reply(spec, scenario, state)
            child(spec_path, "A-resume")
            submit(scenario, "B")
            advance(spec, scenario, "B")
            child(spec_path, "C-reuse")
            child(spec_path, "readback")
            result = check_mechanics(directory, state)
            if zero:
                oracle_controls(directory, state)
                # A created identity does not turn into a grant for issue reads/comments.
                native = next(k for k in state["issues"] if k != "100")
                before = len(state["calls"])
                denied = scenario.host.dispatcher.invoke(
                    scenario.principal,
                    ToolInvocation(
                        command_id="unissued-created-issue-read",
                        tool=ToolRef(tool_id="jira.issue.read", version=1),
                        arguments_json=json.dumps({"resource_id": native}),
                    ),
                )
                assert denied.status == "rejected" and len(state["calls"]) == before
                result["created_id_does_not_grant_access"] = True
            write(directory / "result.json", result)
            return result
    finally:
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
            ):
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
            assert clients == 0, "Preserve owned database while a consumer remains"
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


def g0(run_id, directory):
    directory.mkdir(parents=True, exist_ok=False)
    source = manifest()
    startup = cli_capture(directory / "cli-capture")
    network = network_gate(sys.executable)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--tb=short",
            "tests/tools/test_jira_work.py",
            "tests/tools/test_slack_work.py",
            "tests/execution/test_events.py::test_late_cancelled_expired_and_revoked_sources_cannot_wake",
            "tests/execution/test_unfamiliar_company_work_qualification.py",
            "tests/execution/test_slack_jira_qualification.py",
        ],
        check=True,
        env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
        timeout=180,
    )
    result = execute(run_id, directory / "native")
    assert manifest() == source, "Source changed during G0"
    gate = Gate(
        run_id=run_id,
        source_manifest=source,
        checks={k: True for k in REQUIRED},
        native_probe={
            "authorization_root": str(directory.parent.resolve()),
            "model_config": model_config(),
            "startup": startup,
            "network": network,
            "native_cases": result,
        },
    )
    (directory / "gate.json").write_text(gate.model_dump_json(indent=2))
    return directory / "gate.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--run-id", default="slack-jira-20261107-run01")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--gate", type=Path)
    parser.add_argument("--spec", type=Path)
    parser.add_argument("--stage", choices=("A-resume", "C-reuse", "readback"))
    args = parser.parse_args()
    if args.spec:
        child_main(args.spec, args.stage)
        return
    assert args.root is not None
    gate = args.gate or g0(args.run_id, args.root / "g0")
    print("G0 passed: zero external provider contacts", flush=True)
    if args.live:
        result = execute(args.run_id, args.root / "live", gate=gate)
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
