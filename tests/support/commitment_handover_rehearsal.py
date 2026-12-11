"""Replay a shift handover through signed Chrome and gate one exact Ask contact."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from fyralis.providers import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from scripts.serve_company_preview import AskCalls
from tests.product.test_commitment_handover import INPUT, OUTPUT, RECEIVED
from tests.support.commitment_tracking_rehearsal import KIND, require_proof
from tests.support.jagadamba_photo_rehearsal import _deny_remote, _one_pass, _save, _sha
from tests.support.management_commitment_rehearsal import MODEL, REASONING_EFFORT, ROOT, scope

_TEST = "tests/product/test_commitment_handover.py"
_FIXTURES = ("handover.ogg", "receiving-first.json", "receiving-posted.json")
_BROWSER = "tests/support/packaged_pilot/browser/browser.mjs"
_CONTACTS, _TIMEOUT = 1, 90
_POPEN = subprocess.Popen


def binding(source, executable):
    assets = sorted(
        path for path in (ROOT / "plugins/web/client/dist").rglob("*") if path.is_file()
    )
    if not assets:
        raise ValueError("Build the browser assets before rehearsing this handover")
    playwright = Path(os.environ["FYRALIS_PLAYWRIGHT"]).resolve(strict=True)
    return {
        "core": scope(source, executable, input_names=_FIXTURES),
        "test": _sha((ROOT / _TEST).read_bytes()),
        "browser_driver": _sha((ROOT / _BROWSER).read_bytes()),
        "assets": {str(path.relative_to(ROOT)): _sha(path.read_bytes()) for path in assets},
        "browser_channel": os.environ.get("FYRALIS_CHROMIUM_CHANNEL"),
        "playwright": _sha((playwright / "package.json").read_bytes()),
        "contacts": _CONTACTS,
        "timeout": _TIMEOUT,
    }


class Live:
    def __init__(self, source, output, executable, proof):
        self.source, self.output, self.executable, self.proof = source, output, executable, proof
        self.proof_sha = require_proof(proof, binding(source, executable))
        self.admitted_transcript = proof.with_name("voice-transcript.txt").read_text()
        self.calls = AskCalls(output / "model", calls=_CONTACTS, before_contact=self.check)
        self.model = ProductAskCliProvider(
            CodexCliConfig(
                executable=str(executable),
                model=MODEL,
                reasoning_effort=REASONING_EFFORT,
                timeout_seconds=_TIMEOUT,
            ),
            runner=self.calls.invoke,
            tool_runner=self.calls.invoke,
            stage_preflight=self.calls.stage_preflight,
        )

    def check(self):
        if require_proof(
            self.proof, binding(self.source, self.executable)
        ) != self.proof_sha or json.loads(self.proof.read_bytes()).get("transcript") != _sha(
            self.admitted_transcript.encode()
        ):
            raise PermissionError("The admitted handover proof or transcript changed")

    def reader(self, *, text, local_date, instructions):
        self.check()
        if (text, local_date, instructions) != (self.admitted_transcript, RECEIVED.date(), None):
            raise PermissionError("Only the proved handover transcript may reach Ask")
        launched = False

        def launch(command, *args, **kwargs):
            nonlocal launched
            self.check()
            if launched or tuple(command[:2]) != (str(self.executable), "exec"):
                raise PermissionError("Only the admitted Ask handover reader may start")
            launched = True
            return _POPEN(command, *args, **kwargs)

        with patch.object(subprocess, "Popen", launch):
            return self.model.draft_meeting_commitments(
                text=text,
                local_date=local_date,
                instructions=instructions,
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--proof", type=Path)
    args = parser.parse_args()
    found = shutil.which(CodexCliConfig().executable)
    if found is None:
        parser.error("The configured model CLI is unavailable.")
    source, output, executable = args.input.resolve(), args.output.resolve(), Path(found).resolve()
    initial = binding(source, executable)
    if args.proof:
        require_proof(args.proof, initial)
    else:
        sys.addaudithook(_deny_remote)
    os.umask(0o077)
    output.mkdir(mode=0o700, parents=True)
    os.environ[INPUT], os.environ[OUTPUT] = str(source), str(output)
    live = Live(source, output, executable, args.proof) if args.proof else None

    class Registration:
        @staticmethod
        def pytest_configure(config):
            if live:
                config.pluginmanager.register(live, "commitment-handover-live")

    junit = output / "pytest.xml"
    try:
        code = pytest.main(
            [_TEST, "--tb=short", "-p", "no:cacheprovider", f"--junitxml={junit}"],
            plugins=[Registration()],
        )
    finally:
        usage = live.calls.budget.snapshot() if live else None
        if live:
            live.calls.close()
    passed = code == 0 and _one_pass(junit) and binding(source, executable) == initial
    if live:
        passed = (
            passed
            and usage["physical_calls"] == _CONTACTS
            and usage["unknown_input_calls"] == 0
            and usage["in_flight_calls"] == 0
            and (output / "witness.json").is_file()
        )
    elif passed:
        _save(
            output / "proof.json",
            {
                "kind": KIND,
                "scope": initial,
                "contacts": 0,
                "junit": _sha(junit.read_bytes()),
                "transcript": _sha((output / "voice-transcript.txt").read_bytes()),
            },
        )
    _save(output / "result.json", {"status": "passed" if passed else "failed", "usage": usage})
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
