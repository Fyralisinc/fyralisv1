"""Persistent synthetic company using the existing web UI and real WhatsApp plugin.

Lab-only composition reuses the retained company scenario/native setup helpers.
Settings, phone, credentials, source files and the durable allowance stay private.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import secrets
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import psycopg
import uvicorn
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.foundation import SystemClock
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.providers.codex_cli import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.providers.pursuit_dispatch import PursuitDispatch, current_dispatch, pursuit_dispatch
from fyralis.providers.work import CodexWorkModel
from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel
from fyralis.semantic_loop import SemanticExecutionConfig
from scripts.company_work_preview import FiniteWorkLoop
from scripts.serve_company_preview import AskCalls, preview_host
from tests.support.sap_six_workflow_scenario import (
    capture_sap_scenario,
    rows,
    scenario,
    write_scenario,
)
from tests.support.staff_workflow_host import mount_staff_workflow_host


@contextmanager
def models(settings, directory):
    """Keep native pursuit authority; supply a bounded scope only for standalone Ask."""
    proof = Path(settings["sandbox_proof"])
    files = [
        Path(__file__).parents[1] / path
        for path in (
            "src/fyralis/providers/model_confinement.py",
            "src/fyralis/providers/qualified_transport.py",
        )
    ]
    pins = [hashlib.sha256(path.read_bytes()).hexdigest() for path in files]
    admitted = json.loads(proof.read_text())
    cases = ET.parse(proof.parent / "sandbox-native.xml").findall(".//testcase")
    if (
        admitted["source_sha256"] != pins
        or len(cases) != 3
        or any(
            any(case.find(k) is not None for k in ("error", "failure", "skipped")) for case in cases
        )
    ):
        raise PermissionError("Current OS confinement must pass its three native checks first")
    deadline = datetime.now(UTC) + timedelta(seconds=settings["lifetime_seconds"])

    def guard():
        if datetime.now(UTC) >= deadline or pins != [
            hashlib.sha256(p.read_bytes()).hexdigest() for p in files
        ]:
            raise PermissionError("The interactive allowance expired or confinement changed")

    calls = AskCalls(
        directory / "model-ledger",
        calls=settings["model_calls"],
        resume=settings.get("resume", False),
        before_contact=guard,
    )
    try:
        config = CodexCliConfig(model="gpt-6.1-sol", reasoning_effort="medium", timeout_seconds=120)
        calls.configure_pursuits(config, guard)

        def lane(name):
            transport = calls.pursuit_transport.runner(name)

            def invoke(command, prompt, workspace, timeout, environment=None, abort=None):
                guard()
                if current_dispatch() is not None:
                    return transport(command, prompt, workspace, timeout, environment, abort)
                pending = set()

                def reserve(command_id, kind):
                    if kind != "model" or pending:
                        raise PermissionError("Only one tool-free provider contact is admitted")
                    pending.add(command_id)

                def settle(command_id, *, known, receipt=None):
                    if known:
                        pending.remove(command_id)

                def allowance():
                    return SimpleNamespace(
                        deadline=deadline,
                        model_limit=settings["model_calls"],
                        model_calls=calls.budget.snapshot()["physical_calls"],
                        tool_limit=0,
                        tool_calls=0,
                        unsettled=tuple(pending),
                    )

                scope = PursuitDispatch(
                    "interactive-company-" + name,
                    reserve,
                    settle,
                    allowance,
                    False,
                    guard,
                    allow_model_tools=False,
                )
                with pursuit_dispatch(scope):
                    return transport(command, prompt, workspace, timeout, environment, abort)

            return invoke

        yield SimpleNamespace(
            ask=ProductAskCliProvider(
                config,
                runner=lane("ask"),
                tool_runner=lane("ask"),
                stage_preflight=calls.stage_preflight,
            ),
            work=CodexWorkModel(config, runner=lane("work_A")),
            author=CodexWorkflowAuthoringModel(config, runner=lane("authoring_selection")),
            calls=calls,
        )
    finally:
        calls.close()


def whatsapp_loop(settings, directory, host, api, stopping):
    """Start the existing plugin only for the exact requested, authenticated pairing."""
    import base64
    import hmac

    from fyralis.app.whatsapp_gateway import WHATSAPP_ACK_TOPIC_V1, WHATSAPP_DLQ_TOPIC_V1
    from fyralis.app.whatsapp_gateway_runtime import (
        compose_environment_whatsapp_question_gateway_v1,
    )
    from fyralis.app.whatsapp_workspace_outcomes import WhatsAppWorkspaceOutcomeWorker

    env = json.loads(Path(settings["whatsapp_environment"]).read_text())
    generation = int(env["FYRALIS_WHATSAPP_INSTALLATION_GENERATION"])
    marker = directory / "whatsapp-core-ready.json"

    def ready(value):
        marker.write_text(
            json.dumps(
                {
                    "paired_identity_matches": value,
                    "installation_generation": generation,
                    "process_id": os.getpid(),
                    "observed_at": datetime.now(UTC).isoformat(),
                }
            )
        )

    ready(False)
    expected = hmac.new(
        base64.b64decode(env["FYRALIS_WHATSAPP_CUSTODY_KEY"]),
        b"fyralis-whatsapp-identity-v1\0"
        + (env["FYRALIS_WHATSAPP_ALLOWED_USERS"] + "@s.whatsapp.net").encode(),
        hashlib.sha256,
    ).hexdigest()
    while not stopping.wait(1):
        with psycopg.connect(settings["database"]) as connection:
            paired = connection.execute(
                "SELECT lifecycle_state,paired_account_digest FROM connector_runtime.whatsapp_gateway_sessions "
                "WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s",
                (env["FYRALIS_TENANT_ID"], env["FYRALIS_WHATSAPP_INSTALLATION_ID"], generation),
            ).fetchone()
        if paired == ("active", expected):
            break
    if stopping.is_set():
        return
    os.environ.update(env)
    os.environ["FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID"] = host.owner
    os.environ["FYRALIS_WHATSAPP_ASK_COMPARTMENTS"] = ",".join(
        sorted(host.principals[host.owner].compartments)
    )
    core, consumer, publisher, worker = compose_environment_whatsapp_question_gateway_v1(
        api.ask_application.answering,
        application=api.ask_application,
        workspace_actions=api.workspace_actions,
    )
    outcomes = WhatsAppWorkspaceOutcomeWorker.from_question_worker(worker)
    try:
        consumer.check_ready()
        publisher.check_ready(topics=(WHATSAPP_ACK_TOPIC_V1, WHATSAPP_DLQ_TOPIC_V1))
        ready(True)
        while not stopping.is_set():
            delivery = consumer.poll()
            if delivery is not None:
                consumer.commit_durable(core.process(delivery))
            worker.run_once(limit=1)
            outcomes.run_once(limit=2)
    finally:
        ready(False)
        consumer.close()
        publisher.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", type=Path, required=True)
    args = parser.parse_args()
    settings = json.loads(args.settings.read_text())
    if not 1 <= settings["lifetime_seconds"] <= 3600:
        raise ValueError("Choose the existing finite worker window of 1 to 3600 seconds")
    directory = args.settings.parent
    data = scenario()
    staff = tuple(sorted({r for c in data["cases"].values() for r in c["staff"]}))
    installations = {
        name: StaffPresetInputs.model_validate(
            {
                "sources": {
                    file: {"resource_id": "company-records", "artifact_id": file}
                    for file in c["fresh"]
                },
                "staff": {r: r for r in c["business_checks"]["required_roles"]},
            }
        )
        for name, c in data["cases"].items()
    }
    stopping = threading.Event()
    servers = []
    threads = []
    with (
        ConnectionPool(
            settings["database"], min_size=2, max_size=16, reset=reset_pool_connection
        ) as pool,
        models(settings, directory) as model,
    ):
        pool.wait()
        host = mount_staff_workflow_host(
            pool.connection,
            directory / "company",
            clock=SystemClock(),
            ask_model=model.ask,
            work_model=model.work,
            author_model=model.author,
            sources=("company-records",),
            staff=staff,
            company_name=data["company"],
            staff_channel="web",
            staff_workflow_presets=installations,
            owner_compartments=frozenset(settings.get("sap_compartments", [])),
            staff_compartments=frozenset(settings.get("sap_compartments", [])),
            semantic_config=SemanticExecutionConfig(
                provider_id="codex-cli-chatgpt-auth", model_version="gpt-6.1-sol:medium"
            ),
        )
        if not (directory / "inputs-ready.json").exists():
            for c in data["cases"].values():
                for file, table in c["fresh"].items():
                    host.source("company-records", file, rows(table))
            write_scenario(directory / "scenario")
            (directory / "inputs-ready.json").write_text(
                json.dumps({"tables": 12, "company": data["company"]})
            )
        if not (directory / "sap-ready.json").exists():
            import pytest

            from fyralis.app import compose_runtime
            from tests.e2e.test_sap_b1_ceo_company import CompanyAuthor, CompanyIdentity

            with pytest.MonkeyPatch.context() as patch:
                company = capture_sap_scenario(
                    pool.connection, patch, tenant=str(host.principals[host.owner].tenant_id)
                )
                intelligence = compose_runtime(
                    pool.connection,
                    CompanyAuthor(),
                    clock=company.clock,
                    identity_model=CompanyIdentity(),
                )
                for resource in company.records:
                    for original in company.originals(resource):
                        intelligence.identities.resolve(
                            company.principal.tenant_id,
                            company.principal,
                            original.evidence_id,
                            "interactive-seed:" + str(original.evidence_id),
                        )
                results = intelligence.assimilation.run_once(
                    company.principal.tenant_id,
                    company.principal,
                    "interactive-synthetic-seed",
                    limit=40,
                    drain=True,
                    source_instance_id=company.current.source_instance_id,
                )
                (directory / "sap-ready.json").write_text(
                    json.dumps(
                        {
                            "records": 26,
                            "pages": 6,
                            "native_assimilation_results": len(results),
                            "author": "explicit synthetic fixture author; live Q/A separate",
                        }
                    )
                )
        work = FiniteWorkLoop(
            host.work,
            host.principals[host.owner],
            seconds=settings["lifetime_seconds"],
            join_timeout=130,
        )
        profiles = []
        for index, role in enumerate((host.owner, *staff)):
            port = settings["port"] + index
            browser = ProductGoalBrowserHttpApp(
                host.runtime,
                policy=host.policies[role],
                bearer_secret=SecretStr(secrets.token_urlsafe(32)),
                origin=f"http://127.0.0.1:{port}",
                secure_cookie=False,
                require_session_context=True,
                direct_local_access=True,
                shaurya_workspace=True,
                shaurya_workflow_home=False,
                shaurya_follow_up_issuer=role == host.owner,
                operation_availability={
                    "ask": role == host.owner,
                    "goal_create": False,
                    "goal_revise": False,
                },
                staff_questions=host.mailbox,
            )
            api = browser._app
            if role == host.owner:
                ceo_api = api
            app = preview_host(browser, Path(settings["static_root"]), work_writes=True)
            server = uvicorn.Server(
                uvicorn.Config(
                    app,
                    host="127.0.0.1",
                    port=port,
                    log_level="warning",
                    access_log=False,
                    proxy_headers=False,
                    server_header=False,
                )
            )
            servers.append(server)
            thread = threading.Thread(target=server.run, daemon=True)
            thread.start()
            threads.append(thread)
            profiles.append({"role": role, "url": f"http://127.0.0.1:{port}"})
        work.start()
        whatsapp = threading.Thread(
            target=whatsapp_loop, args=(settings, directory, host, ceo_api, stopping), daemon=True
        )
        whatsapp.start()
        (directory / "ui-ready.json").write_text(
            json.dumps(
                {
                    "profiles": profiles,
                    "company": data["company"],
                    "model_calls_ceiling": settings["model_calls"],
                    "expires_in_seconds": settings["lifetime_seconds"],
                },
                indent=2,
            )
        )
        print("PILOT_UI_READY " + profiles[0]["url"], flush=True)
        try:
            end = time.monotonic() + settings["lifetime_seconds"]
            while time.monotonic() < end and all(t.is_alive() for t in threads):
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            stopping.set()
            for server in servers:
                server.should_exit = True
            for thread in threads:
                thread.join(timeout=10)
            work.close()
            whatsapp.join(timeout=130)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    main()
