"""Run the retained six-workflow witnesses over loopback HTTP and bounded live Ask.

Native proof is mandatory before live contacts. Physical WhatsApp is a separate
qualification; this runner cannot pair a phone or manufacture delivery receipts.
Run with PYTHONPATH=src:. and FYRALIS_TEST_ADMIN_DSN for an isolated lab cluster.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
TEST = "tests/e2e/test_sap_six_workflow_scenario.py"
MODEL = "gpt-6.1-sol"
EFFORT = "medium"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_digest():
    # Include the actual runtime, retained witness, transports and fixture producers.
    names = subprocess.check_output(
        [
            "git",
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            "src",
            "plugins",
            "migrations",
            "scripts",
            "tests",
            "pyproject.toml",
        ],
        cwd=ROOT,
    ).split(b"\0")
    rows = []
    for name in sorted(set(os.fsdecode(n) for n in names if n)):
        path = ROOT / name
        rows.append((name, digest(path) if path.is_file() and not path.is_symlink() else None))
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def provider():
    executable = shutil.which("codex")
    if not executable:
        raise PermissionError("The authenticated Codex CLI is unavailable")
    path = Path(executable).resolve(strict=True)
    return {"path": str(path), "sha256": digest(path), "model": MODEL, "effort": EFFORT}


def native_identity(directory):
    junit = directory / "native.xml"
    cases = ET.parse(junit).findall(".//testcase")
    expected = {
        "test_six_workflow_scenario_matches_reviewed_exports",
        "test_six_workflow_sap_native_capture",
    }
    expected.update(
        "test_six_workflows_through_real_http[" + name + "]"
        for name in ("collections", "orders", "lost_sales", "dispatch", "management", "daily")
    )
    expected.update(
        "test_six_workflows_whatsapp_fixture_and_real_web_staff[" + name + "]"
        for name in ("collections", "orders", "lost_sales", "dispatch", "management", "daily")
    )
    if len(cases) != 14 or {c.get("name") for c in cases} != expected:
        raise PermissionError(
            "Native proof must contain the exact fourteen scenario/channel witnesses"
        )
    if any(any(c.find(k) is not None for k in ("error", "failure", "skipped")) for c in cases):
        raise PermissionError("Native proof contains a failed, errored or skipped witness")
    return {
        "checkout": str(ROOT),
        "source_sha256": source_digest(),
        "junit_sha256": digest(junit),
        "provider": provider(),
        "status": "passed",
    }


@contextmanager
def live_interpreter(output, proof):
    from fyralis.providers.codex_cli import CodexCliConfig
    from fyralis.providers.product_ask_cli import ProductAskCliProvider
    from fyralis.providers.pursuit_dispatch import (
        PursuitDispatch,
        one_provider_contact,
        pursuit_dispatch,
    )
    from scripts.serve_company_preview import AskCalls
    from tests.support.staff_preset_live import MESSAGES

    admitted = json.loads(proof.read_bytes())
    if admitted != native_identity(proof.parent):
        raise PermissionError("Native proof no longer matches this runtime or provider")
    seal = digest(proof)
    deadline = datetime.now(UTC) + timedelta(minutes=45)
    completed = []

    def guard():
        if (
            datetime.now(UTC) >= deadline
            or digest(proof) != seal
            or native_identity(proof.parent) != admitted
        ):
            raise PermissionError("The native proof, runtime, provider or bounded deadline changed")

    calls = AskCalls(output / "ledger", calls=6, before_contact=guard)
    try:
        config = CodexCliConfig(
            executable=admitted["provider"]["path"],
            model=MODEL,
            reasoning_effort=EFFORT,
            timeout_seconds=120,
        )
        calls.configure_pursuits(config, guard)
        transport = calls.pursuit_transport.runner("ask")

        def invoke(command, prompt, workspace, timeout):
            guard()
            ordinal = len(completed)
            _, separator, packet = prompt.partition('\n{"message":')
            if (
                ordinal >= 6
                or not separator
                or json.loads('{"message":' + packet)["message"] != list(MESSAGES.values())[ordinal]
            ):
                raise PermissionError("Only the next reviewed six-workflow request is admitted")
            if not (workspace / "ask-turn-response.schema.json").is_file():
                raise PermissionError("Only read-only Ask interpretation is admitted")
            if calls.budget.snapshot()["physical_calls"] != ordinal:
                raise PermissionError("No retry or additional model contact is admitted")
            pending = set()

            def reserve(command_id, kind):
                if kind != "model" or pending:
                    raise PermissionError("Only one tool-free inference per workflow")
                pending.add(command_id)

            def settle(command_id, *, known, receipt=None):
                if known:
                    pending.remove(command_id)

            def allowance():
                return SimpleNamespace(
                    deadline=deadline,
                    model_limit=6,
                    model_calls=calls.budget.snapshot()["physical_calls"],
                    tool_limit=0,
                    tool_calls=0,
                    unsettled=tuple(pending),
                )

            scope = PursuitDispatch(
                "six-workflow-" + list(MESSAGES)[ordinal],
                reserve,
                settle,
                allowance,
                False,
                guard,
                allow_model_tools=False,
            )
            with pursuit_dispatch(scope), one_provider_contact():
                return transport(command, prompt, workspace, timeout)

        model = ProductAskCliProvider(
            config, runner=invoke, tool_runner=invoke, stage_preflight=calls.stage_preflight
        )
        yield model, calls, completed
    finally:
        calls.close()


def live(output, proof):
    import logging

    import psycopg
    import pytest

    from scripts.migrate import apply_migrations
    from tests.conftest import owned_postgres_database
    from tests.product import test_staff_workflow_presets as retained
    from tests.support.loopback_staff_routes import loopback_staff_routes
    from tests.support.sap_six_workflow_scenario import write_scenario
    from tests.support.staff_preset_live import MESSAGES

    output.mkdir(mode=0o700, exist_ok=False)
    write_scenario(output / "scenario")
    results = []
    try:
        with live_interpreter(output, proof) as (model, calls, completed):
            native_no_model = retained.NoModel
            original_start = retained._start

            class InterpreterOnly(native_no_model):
                def interpret_ask_turn(self, **kwargs):
                    return model.interpret_ask_turn(**kwargs)

            async def start(request, name, **kwargs):
                # The missing-source correction probe is deliberately provider-free.
                if kwargs.get("request_id") == "missing-original":
                    return await original_start(request, name, **kwargs)
                text = MESSAGES[name]

                async def natural_request(method, path, body=None, **options):
                    if path == "/api/ask" and body is not None:
                        body = {**body, "question": text, "message_text": text}
                    return await request(method, path, body, **options)

                body = await original_start(natural_request, name, **kwargs)
                for _ in range(600):
                    if body.get("status") not in {"pending", "running"}:
                        break
                    await asyncio.sleep(0.25)
                    body, _ = await request(
                        "GET", "/api/ask/" + body["conversation_id"], status=(200, 202)
                    )
                return body

            request = SimpleNamespace(config=SimpleNamespace(getoption=lambda _: False))
            caplog = SimpleNamespace(
                set_level=lambda level, logger: logging.getLogger(logger).setLevel(level)
            )
            for name in MESSAGES:
                receipts = []
                began = datetime.now(UTC)
                with (
                    pytest.MonkeyPatch.context() as patch,
                    owned_postgres_database(request) as database,
                ):
                    with psycopg.connect(database) as connection:
                        apply_migrations(connection)
                    patch.setattr(retained, "NoModel", InterpreterOnly)
                    patch.setattr(retained, "_start", start)
                    directory = output / name
                    directory.mkdir()
                    with loopback_staff_routes(patch, receipts=receipts):
                        retained.test_installed_staff_workflow_uses_signed_review_and_current_evidence(
                            name, database, directory, caplog, patch
                        )
                completed.append(name)
                results.append(
                    {
                        "workflow": name,
                        "status": "passed",
                        "began_at": began.isoformat(),
                        "http_requests": len(receipts),
                        "physical_model_calls": calls.budget.snapshot()["physical_calls"],
                        "route_receipts": receipts,
                    }
                )
                (output / "results.json").write_text(json.dumps(results, indent=2))
                print("LIVE_HTTP_PASSED " + name, flush=True)
            assert calls.budget.snapshot()["physical_calls"] == 6
    except BaseException as error:
        (output / "failure.json").write_text(
            json.dumps(
                {
                    "type": type(error).__name__,
                    "message": str(error),
                    "completed": [r["workflow"] for r in results],
                },
                indent=2,
            )
        )
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("native", "live"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--proof", type=Path)
    args = parser.parse_args()
    output = args.output.absolute()
    if args.mode == "live":
        if args.proof is None:
            parser.error("live requires --proof")
        live(output, args.proof.resolve(strict=True))
        return
    if args.proof is not None:
        parser.error("native does not accept a proof")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    before = source_digest()
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-x",
            "-q",
            "--tb=short",
            "--junitxml=" + str(output / "native.xml"),
            TEST,
        ],
        cwd=ROOT,
        check=True,
    )
    record = native_identity(output)
    if record["source_sha256"] != before:
        raise PermissionError("Candidate source changed while producing native proof")
    (output / "proof.json").write_text(json.dumps(record, indent=2))
    print(output / "proof.json", flush=True)


if __name__ == "__main__":
    main()
