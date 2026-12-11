"""Run the exact signed collections journey with zero or one real model contact."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest

import fyralis
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel
from scripts.serve_company_preview import AskCalls
from tests.product.test_jagadamba_collections import NOTE, PLUGIN
from tests.support.jagadamba_model import MODEL, REASONING_EFFORT
from tests.support.jagadamba_photo_rehearsal import _deny_remote, _one_pass, _save, _sha

ROOT = Path(__file__).resolve().parents[2]
TEST = (
    "tests/product/test_jagadamba_collections.py::test_signed_receivables_promise_to_posted_payment"
)
TIMEOUT = 120
_POPEN = subprocess.Popen


def scope(executable):
    if Path(fyralis.__file__).resolve() != ROOT / "src/fyralis/__init__.py":
        raise PermissionError("Use the Fyralis source from this rehearsal checkout.")
    tracked = {
        path
        for directory in ("src/fyralis", "migrations")
        for path in (ROOT / directory).rglob("*")
        if path.is_file() and path.suffix in {".py", ".sql"}
    }
    tracked.update(
        ROOT / name
        for name in (
            "pyproject.toml",
            "uv.lock",
            "tests/conftest.py",
            "tests/product/test_jagadamba_collections.py",
            "tests/product/test_local_preview_session.py",
            "tests/support/analytics_host.py",
            "tests/support/packaged_pilot/pilot_host.py",
            "tests/support/jagadamba_receivables_fixtures.py",
            "tests/support/jagadamba_collections_rehearsal.py",
            "tests/support/jagadamba_model.py",
            "tests/support/jagadamba_photo_rehearsal.py",
            "scripts/serve_company_preview.py",
            "scripts/serve_company_work_team.py",
            "scripts/company_host_config.py",
        )
    )
    return {
        "root": str(ROOT),
        "test": TEST,
        "source": {
            str(path.relative_to(ROOT)): _sha(path.read_bytes()) for path in sorted(tracked)
        },
        "note": NOTE,
        "currency": "NPR",
        "today": "2026-12-01",
        "executable": str(executable),
        "cli_sha256": _sha(executable.read_bytes()),
        "model": MODEL,
        "effort": REASONING_EFFORT,
        "timeout": TIMEOUT,
        "maximum_contacts": 1,
    }


def require_proof(path, executable):
    try:
        raw = path.read_bytes()
        proof = json.loads(raw)
        junit = path.with_name("pytest.xml")
        if (
            proof["kind"] != "jagadamba-collections-provider-free-v1"
            or type(proof["physical_model_calls"]) is not int
            or proof["physical_model_calls"] != 0
            or not _one_pass(junit)
            or proof["junit_sha256"] != _sha(junit.read_bytes())
            or proof["scope"] != scope(executable)
        ):
            raise ValueError("Proof mismatch")
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise PermissionError(
            "Missing, failed, stale, or foreign collections rehearsal proof."
        ) from error
    return _sha(raw)


class LivePromise:
    def __init__(self, proof, executable, output):
        self.proof = proof
        self.executable = executable
        self.output = output
        self.seal = require_proof(proof, executable)
        self.launched = False
        self.calls = AskCalls(output / "model", calls=1, before_contact=self.check)

    def check(self):
        if require_proof(self.proof, self.executable) != self.seal:
            raise PermissionError("The admitted collections proof changed.")

    def launch(self, command, *args, **kwargs):
        self.check()
        if self.launched or tuple(command[:2]) != (str(self.executable), "exec"):
            raise PermissionError("Only the one admitted collections model process may start.")
        self.launched = True
        return _POPEN(command, *args, **kwargs)

    def interpret(self, *, note, currency, today):
        self.check()
        if (note, currency, today) != (NOTE, "NPR", date(2026, 12, 1)):
            raise PermissionError("Only the admitted synthetic update may reach the model.")
        model = CodexWorkflowAuthoringModel(
            CodexCliConfig(
                executable=str(self.executable),
                model=MODEL,
                reasoning_effort=REASONING_EFFORT,
                timeout_seconds=TIMEOUT,
            ),
            runner=self.calls.invoke,
        )
        with patch.object(subprocess, "Popen", self.launch):
            result = model.interpret_collection_promise(note=note, currency=currency, today=today)
        _save(self.output / "interpretation.json", result.model_dump(mode="json"))
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proof", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    executable = shutil.which(CodexCliConfig().executable)
    if executable is None:
        raise FileNotFoundError("The configured model CLI is unavailable.")
    executable = Path(executable).resolve(strict=True)
    before = scope(executable)
    if args.proof:
        require_proof(args.proof, executable)
    else:
        sys.addaudithook(_deny_remote)
    os.umask(0o077)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    plugin = LivePromise(args.proof, executable, args.output) if args.proof else None

    class Registration:
        @staticmethod
        def pytest_configure(config):
            if plugin is not None:
                config.pluginmanager.register(plugin, PLUGIN)

    junit = args.output.resolve() / "pytest.xml"
    try:
        result = pytest.main(
            [TEST, "--tb=short", "-p", "no:cacheprovider", f"--junitxml={junit}"],
            plugins=[Registration()],
        )
    finally:
        if plugin is not None:
            usage = plugin.calls.budget.snapshot()
            plugin.calls.close()
    passed = result == 0 and _one_pass(junit) and scope(executable) == before
    contacts = 0
    if plugin is None and passed:
        _save(
            args.output / "proof.json",
            {
                "kind": "jagadamba-collections-provider-free-v1",
                "physical_model_calls": 0,
                "junit_sha256": _sha(junit.read_bytes()),
                "scope": before,
            },
        )
    if plugin is not None:
        contacts = usage["physical_calls"]
        passed = (
            passed
            and contacts == 1
            and usage["unknown_input_calls"] == 0
            and (args.output / "interpretation.json").is_file()
        )
    _save(
        args.output / "result.json",
        {
            "status": "passed" if passed else "failed",
            "physical_model_calls": contacts,
        },
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
