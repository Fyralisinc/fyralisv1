"""Reviewed ordinary CLI installation, native HTTP and shared allowance; no providers."""

import base64
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest

from fyralis.execution import WorkContext
from fyralis.foundation import PrincipalContext
from scripts import serve_company_preview as preview
from scripts.company_work_preview import FiniteWorkLoop, LocalWorkConfig
from tests.execution.test_modular_company_preparation import installed_company
from tests.product.test_browser_product_e2e import invoke


def test_work_only_wrapper_preserves_company_boundary_and_exact_launch_routes(tmp_path):
    seen = []

    async def native(scope, receive, send):
        seen.append(scope["path"])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"{}"})

    host = preview.preview_host(native, tmp_path, work_writes=True)
    for path in (
        "/work/prepare",
        "/artifacts",
        "/demonstrations/capture",
        "/goals/g/next/n/work",
        "/capability-requests/r/work",
        "/workflows/authoring/a/commands",
    ):
        assert invoke(host, method="POST", path="/api" + path)[0] == 200
    for path in (
        "/goals",
        "/goals/g/next/n/accept",
        "/capability-requests/r/commit",
        "/goals/g/next/n/work/extra",
        "/capability-requests/r/work/extra",
        "/workflows/authoring/a/commands/extra",
    ):
        assert invoke(host, method="POST", path="/api" + path)[0] == 403
    assert len(seen) == 6


def test_reviewed_config_cannot_install_company_facts_or_defaults():
    config = {
        "policy_id": "reviewed-preview-local",
        "policy_version": 1,
        "workspaces": [{"resource_id": "files", "root": "/reviewed/local"}],
        "tools": [{"tool_id": "artifact.head", "version": 1}],
        "bindings": [{"capability_id": "ability", "capability_version": 1, "binding_version": 1}],
        "references": [
            {
                "key": "workspace",
                "native_kind": "workspace",
                "native_id": "files",
                "canonical_id": "native-company",
                "evidence_id": "native-evidence",
                "payload_digest": "a" * 64,
                "mention": {"text": "Company", "start": 0, "end": 7},
            }
        ],
        "max_model_calls": 8,
        "max_tool_calls": 6,
        "deadline": "2026-10-25T12:00:00Z",
    }
    accepted = LocalWorkConfig.model_validate_json(json.dumps(config))
    assert accepted.references[0].native_id == "files"
    for key, value in (("is_default", True), ("procedure", "Assume the report is accepted")):
        with pytest.raises(ValueError, match="Extra inputs are not permitted"):
            LocalWorkConfig.model_validate_json(json.dumps({**config, key: value}))
    reference = config["references"][0]
    for key, value in (("is_default", True), ("aliases", ["default workspace"])):
        with pytest.raises(ValueError, match="Extra inputs are not permitted"):
            LocalWorkConfig.model_validate_json(
                json.dumps({**config, "references": [{**reference, key: value}]})
            )


def test_finite_worker_requires_explicit_start_and_closes_without_resuming():
    principal = PrincipalContext(tenant_id="tenant", principal_id="operator", policy_version=1)
    called = Event()
    limits = []

    def run_once(*, limit):
        limits.append(limit)
        called.set()

    def worker(*, principal: object):
        resolver = principal
        assert resolver("tenant", "operator") == selected
        assert resolver("tenant", "someone-else") is None
        return SimpleNamespace(run_once=run_once)

    selected = principal
    loop = FiniteWorkLoop(SimpleNamespace(worker=worker), principal, seconds=10, join_timeout=2)
    assert not called.is_set() and not loop.thread.is_alive()
    loop.start()
    assert called.wait(2), "Explicit worker never reached the native polling boundary"
    loop.close()
    assert not loop.thread.is_alive() and limits == [1]
    loop.close()
    assert limits == [1]


def test_normal_reviewed_authoring_config_installs_native_services_without_grants_or_contacts(
    connection_factory, tmp_path, tenant, instant
):
    from fyralis.app import GoalHostPolicy, compose_runtime
    from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy, WorkflowOperator
    from fyralis.app.workflow_qualification import WorkflowQualificationSource
    from fyralis.execution.preparation_contracts import (
        AskPreparationContext,
        CapabilityBindingRef,
        PreparationCommand,
    )
    from fyralis.foundation import FrozenClock
    from scripts.company_work_preview import ReviewedCompanyWork
    from tests.execution.test_workflow_authoring_native import (
        reconciliation_profiles,
        repository_draft,
    )
    from tests.support.modular_company_seed import NoSemanticCalls

    seed_root = tmp_path / "normal-authoring"
    seed_root.mkdir()
    source_runtime, source_host, p, work_model, seed, upload = installed_company(
        connection_factory, seed_root, tenant, instant
    )
    labels = upload(
        "reviewed-qualification-labels.json",
        json.dumps(
            {
                "kind": "workflow_qualification",
                "method_digest": "b" * 64,
                "cases": [
                    {
                        "work_id": "independent-case-requires-explicit-execution",
                        "expected_artifacts": [
                            {
                                "resource_id": "company-files",
                                "artifact_id": "expected-report.csv",
                                "format": "csv",
                                "expected_json": "[]",
                            }
                        ],
                    }
                ],
            }
        ).encode(),
        "application/json",
    )
    source = source_runtime.evidence.get(tenant, seed.sources[0], p)
    start = source.candidate.content.index(seed.company.canonical_name)
    tools = tuple(
        tool.tool
        for tool in source_host.dispatcher.discover(p)
        if tool.tool.tool_id in {"artifact.head", "table.reconcile", "table.verify_reconciliation"}
    )
    policy = GoalHostPolicy(
        principal=p,
        actor_object_id=seed.actor.object_id,
        capability_provider_object_id=seed.company.object_id,
    )
    authoring = WorkflowAuthoringPolicy(
        policy_id="normal-authoring",
        version=1,
        provider_object_id=str(seed.company.object_id),
        operators=(
            WorkflowOperator(
                principal_id=str(p.principal_id),
                actor_object_id=str(seed.actor.object_id),
                rights=("author", "use", "promote"),
            ),
        ),
        tools=tools,
        resource_ids=frozenset({"company-files"}),
        profiles=reconciliation_profiles(),
        max_model_calls=4,
        max_repairs=1,
        expires_at=instant + timedelta(hours=1),
    )
    config = LocalWorkConfig.model_validate_json(
        json.dumps(
            {
                "policy_id": "normal-work",
                "policy_version": 1,
                "workspaces": [
                    {"resource_id": "company-files", "root": str(seed_root / "workspace")}
                ],
                "tools": [tool.model_dump(mode="json") for tool in tools],
                "bindings": [],
                "workflow_authoring": authoring.model_dump(mode="json"),
                "workflow_qualifications": [
                    WorkflowQualificationSource(
                        evidence_id=labels.evidence_id, payload_digest=labels.payload_digest
                    ).model_dump(mode="json")
                ],
                "references": [
                    {
                        "key": "workspace",
                        "native_kind": "workspace",
                        "native_id": "company-files",
                        "canonical_id": str(seed.company.object_id),
                        "evidence_id": str(source.evidence_id),
                        "payload_digest": source.stable_payload_digest,
                        "mention": {
                            "text": seed.company.canonical_name,
                            "start": start,
                            "end": start + len(seed.company.canonical_name),
                        },
                    }
                ],
                "max_model_calls": 8,
                "max_tool_calls": 12,
                "deadline": (instant + timedelta(hours=2)).isoformat(),
            }
        )
    )

    def counts():
        with connection_factory() as connection:
            return {
                table: connection.execute(
                    f"SELECT count(*) FROM tool_execution.{table}"
                ).fetchone()[0]
                for table in (
                    "grants",
                    "actions",
                    "work",
                    "work_events",
                    "workflow_authoring_events",
                )
            }

    class NoAuthoringContacts:
        def select(self, request):
            pytest.fail("Normal construction/read cannot contact an authoring model")

        def propose(self, request):
            pytest.fail("Normal construction/read cannot contact an authoring model")

    def compose(selected):
        reviewed = ReviewedCompanyWork(
            connection_factory,
            selected,
            policy,
            work_model,
            clock=FrozenClock(instant),
            workflow_authoring_model=NoAuthoringContacts(),
        )
        runtime = compose_runtime(
            connection_factory,
            NoSemanticCalls(),
            clock=FrozenClock(instant),
            company_work_installation=reviewed.installation,
            demonstration_authorizer=reviewed.demonstration_authorizer,
        )
        reviewed.bind(runtime)
        return reviewed, runtime

    baseline = counts()
    reviewed, runtime = compose(config)
    assert counts() == baseline
    assert runtime.workflow_authoring.host is reviewed.installation
    assert runtime.workflow_authoring is not None and callable(runtime.workflow_authoring.qualify)
    with pytest.raises(ValueError, match="No configured independent labels match"):
        runtime.workflow_authoring.qualify(
            p, SimpleNamespace(draft=repository_draft(str(seed.company.object_id)))
        )
    assert counts() == baseline
    saved = runtime.workflow_authoring.begin(
        p,
        PreparationCommand(
            command_id="normal-authoring-review",
            instruction="Prepare a new local reviewed method.",
            outcome="A reviewed local method",
            context=AskPreparationContext(question_run_id="normal-authoring-review"),
        ),
    )
    after_begin = counts()
    assert (
        after_begin["grants"] == baseline["grants"]
        and after_begin["actions"] == baseline["actions"]
    )
    _, reopened = compose(config)
    assert reopened.workflow_authoring.read(p, saved["authoring_id"]) == saved
    assert counts() == after_begin
    binding = seed.bindings[0]
    absent = config.model_copy(
        update={
            "workflow_authoring": None,
            "workflow_qualifications": (),
            "bindings": (
                CapabilityBindingRef(
                    capability_id=binding.capability.capability_id,
                    capability_version=binding.capability.version,
                    binding_version=binding.version,
                ),
            ),
        }
    )
    _, unavailable = compose(absent)
    assert unavailable.workflow_authoring is None
    assert counts() == after_begin


def test_ordinary_cli_native_http_work_shares_allowance_and_reopens_without_effects(
    connection_factory, tmp_path, tenant, monkeypatch
):
    now = datetime.now(UTC)
    seed_root = tmp_path / "seed"
    seed_root.mkdir()
    original, _source_host, p, authored, seeded, _ = installed_company(
        connection_factory, seed_root, tenant, now
    )
    source = original.evidence.get(tenant, seeded.sources[0], p)
    start = source.candidate.content.index(seeded.company.canonical_name)
    binding = seeded.bindings[0]
    config = {
        "policy_id": "reviewed-preview-local",
        "policy_version": 1,
        "workspaces": [{"resource_id": "company-files", "root": str(seed_root / "workspace")}],
        "tools": [
            tool.model_dump(mode="json")
            for tool in dict.fromkeys(item.tool for item in binding.step_tools)
        ],
        "bindings": [
            {
                "capability_id": binding.capability.capability_id,
                "capability_version": binding.capability.version,
                "binding_version": binding.version,
            }
        ],
        "references": [
            {
                "key": "workspace",
                "native_kind": "workspace",
                "native_id": "company-files",
                "canonical_id": str(seeded.company.object_id),
                "evidence_id": str(source.evidence_id),
                "payload_digest": source.stable_payload_digest,
                "mention": {
                    "text": seeded.company.canonical_name,
                    "start": start,
                    "end": start + len(seeded.company.canonical_name),
                },
            }
        ],
        "max_model_calls": 20,
        "max_tool_calls": 12,
        "deadline": (now + timedelta(hours=2)).isoformat(),
    }
    config_path = tmp_path / "work.json"
    config_path.write_text(json.dumps(config))
    token = tmp_path / "operator.token"
    secret = "reviewed-native-preview-secret-0123456789"
    token.write_text(secret)
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html>normal work installation</html>")
    with connection_factory() as connection:
        database = connection.info.dbname
        grants = connection.execute("SELECT count(*) FROM tool_execution.grants").fetchone()[0]
    receipts = tmp_path / "calls"
    from scripts import work_system_gate

    # Explicit controlled mechanics proof; final native qualification is issued only
    # by the aggregate runner, not by this test's supplied acceptance control.
    monkeypatch.setattr(work_system_gate, "source_manifest", lambda: {"controlled": "native"})
    proof_path = tmp_path / "native-proof.json"
    proof_path.write_text(
        work_system_gate.NativeWorkProof(
            run_id="cli-native",
            source_manifest={"controlled": "native"},
            configuration_sha256=frozenset({work_system_gate.config_digest(config_path)}),
            checks={k: True for k in work_system_gate.REQUIRED},
            evidence={k: "controlled-native-fixture" for k in work_system_gate.REQUIRED},
        ).model_dump_json()
    )
    arguments = [
        "preview",
        "--database",
        database,
        "--tenant",
        str(tenant),
        "--principal",
        str(p.principal_id),
        "--company",
        "Alpen",
        "--actor-object-id",
        str(seeded.actor.object_id),
        "--static-root",
        str(static),
        "--token-file",
        str(token),
        "--authorize-ask",
        "--max-calls",
        "50",
        "--receipts",
        str(receipts),
        "--authorize-work",
        "--work-config",
        str(config_path),
        "--work-proof",
        str(proof_path),
        "--work-proof-run-id",
        "cli-native",
    ]
    captured = {}
    calls = []
    original_compose, original_calls = preview.compose_runtime, preview.AskCalls

    def authored_process(command, prompt, workspace, timeout, **options):
        assert "WORK_CONTEXT_JSON\n" in prompt, "Only the Work provider may be contacted"
        context = WorkContext.model_validate_json(prompt.split("WORK_CONTEXT_JSON\n", 1)[1])
        decision = authored.next(context)
        from tests.support.work_decision_wire import work_wire

        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(work_wire(decision))
        )
        options["diagnostic_sink"](
            {"cli_event": "turn.completed", "usage": {"input_tokens": 12}}
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    def allowance(*args, **kwargs):
        instance = original_calls(*args, runner=authored_process, **kwargs)
        calls.append(instance)
        return instance

    def compose(connect, model, **options):
        runtime = original_compose(connect, model, **options)
        captured["runtime"] = runtime
        assert runtime.work is runtime.work_installation.work
        assert runtime.work.runner.model.provider._runner.__self__ is calls[-1]
        return runtime

    def serve(app, **options):
        runtime = captured["runtime"]
        status, headers, body = invoke(
            app,
            method="POST",
            path="/api/session",
            headers=(
                (b"origin", b"http://127.0.0.1:5174"),
                (b"authorization", ("Bearer " + secret).encode()),
            ),
        )
        assert status == 201
        session = (
            (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
            (b"origin", b"http://127.0.0.1:5174"),
            (b"x-fyralis-csrf", json.loads(body)["csrf_token"].encode()),
        )
        status, _, body = invoke(app, method="GET", path="/api/session", headers=session)
        assert status == 200 and json.loads(body)["operations"]["work"]
        assert not json.loads(body)["operations"]["company_write"]
        assert invoke(app, method="POST", path="/api/goals", headers=session)[0] == 403
        if "done" in captured:
            status, _, body = invoke(
                app, method="GET", path="/api/work/cli-supplier", headers=session
            )
            assert status == 200 and json.loads(body)["work"] == captured["done"]
            assert calls[-1].budget.snapshot()["physical_calls"] == captured["spent"]
            return
        status, _, body = invoke(
            app,
            method="POST",
            path="/api/artifacts",
            headers=session,
            body={
                "command_id": "normal-cli-original",
                "resource_id": "company-files",
                "artifact_id": "original-note.txt",
                "media_type": "text/plain",
                "data_base64": base64.b64encode(b"Original uploaded through native HTTP").decode(),
            },
        )
        assert status == 201, body
        command = {
            "command_id": "cli-supplier",
            "instruction": "Run Reconcile supplier exceptions in company-files",
            "outcome": "Produce and verify current supplier exceptions",
            "context": {"kind": "ask", "question_run_id": "cli-supplier"},
            "values": {"workspace": "company-files"},
        }
        status, _, body = invoke(
            app, method="POST", path="/api/work/prepare", headers=session, body=command
        )
        assert status == 202, body
        for _ in range(12):
            frame = runtime.work.tick(p, "cli-supplier")
            if frame.status == "completed":
                break
            assert frame.status == "running", frame.model_dump_json()
        assert frame.status == "completed"
        assert frame.results[-1].tool.tool_id == "table.verify_reconciliation"
        assert json.loads(frame.results[-1].data_json)["valid"] is True
        captured["done"], captured["spent"] = frame.model_dump(mode="json"), frame.model_calls
        assert calls[-1].budget.snapshot()["physical_calls"] == frame.model_calls
        status, _, replay = invoke(
            app, method="POST", path="/api/work/prepare", headers=session, body=command
        )
        assert status == 202 and json.loads(replay)["work"] == captured["done"]
        with connection_factory() as connection:
            assert (
                connection.execute("SELECT count(*) FROM tool_execution.grants").fetchone()[0]
                == grants
            )

    monkeypatch.setenv("OPENAI_API_KEY", "provider-free-startup-only")
    monkeypatch.setattr(preview, "AskCalls", allowance)
    monkeypatch.setattr(preview, "compose_runtime", compose)
    monkeypatch.setattr(preview.uvicorn, "run", serve)
    monkeypatch.setattr(sys, "argv", arguments)
    preview.main()
    monkeypatch.setattr(sys, "argv", [*arguments, "--resume-ask"])
    preview.main()
    assert len(calls) == 2
    assert json.loads((receipts / "usage.json").read_text())["physical_calls"] == captured["spent"]
