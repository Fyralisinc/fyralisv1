"""Replay signed commitment tracking after a source-bound native acceptance run."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path
from unittest.mock import patch
from xml.etree.ElementTree import ParseError

import pytest

from fyralis.providers import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from scripts.serve_company_preview import AskCalls
from tests.product.test_management_commitment_probe import INPUT_DIR
from tests.product.test_public_commitment_trial import INPUT as PUBLIC_INPUT
from tests.product.test_public_commitment_trial import PDFS, RECEIVED
from tests.support.jagadamba_photo_rehearsal import _deny_remote, _one_pass, _save, _sha
from tests.support.management_commitment_rehearsal import MODEL, REASONING_EFFORT, ROOT, scope

TEST = "tests/product/test_commitment_tracking.py"
PUBLIC_TEST = "tests/product/test_public_commitment_trial.py"
KIND = "native-commitment-tracking-v1"
CALLS, TIMEOUT = 2, 90
_POPEN = subprocess.Popen


def bindings(source, executable, *, public):
    input_names = ("meeting-note.txt", *PDFS) if public else ("meeting-note.txt", "meeting.wav")
    return {
        "native": scope(source, executable, input_names=input_names),
        "test": _sha((ROOT / (PUBLIC_TEST if public else TEST)).read_bytes()),
        "limit": 1 if public else CALLS,
        "timeout": TIMEOUT,
    }


def require_proof(proof, expected):
    try:
        raw = proof.read_bytes()
        value = json.loads(raw)
        junit = proof.with_name("pytest.xml")
        if (
            value["kind"] != KIND
            or value["scope"] != expected
            or type(value["contacts"]) is not int
            or value["contacts"] != 0
            or value["junit"] != _sha(junit.read_bytes())
            or not _one_pass(junit)
        ):
            raise ValueError("Proof mismatch")
    except (OSError, ValueError, TypeError, KeyError, ParseError) as error:
        raise PermissionError(
            "Missing, failed, stale or foreign commitment tracking proof."
        ) from error
    return _sha(raw)


class Live:
    def __init__(self, source, output, executable, proof, *, public):
        self.source, self.output, self.executable, self.proof = source, output, executable, proof
        self.public = public
        self.proof_digest = require_proof(proof, bindings(source, executable, public=public))
        self.admitted = (source / "meeting-note.txt").read_text().strip()
        self.calls = AskCalls(
            output / "model", calls=1 if public else CALLS, before_contact=self.check
        )
        self.model = ProductAskCliProvider(
            CodexCliConfig(
                executable=str(executable),
                model=MODEL,
                reasoning_effort=REASONING_EFFORT,
                timeout_seconds=TIMEOUT,
            ),
            runner=self.calls.invoke,
            tool_runner=self.calls.invoke,
            stage_preflight=self.calls.stage_preflight,
        )

    def check(self):
        if (
            require_proof(self.proof, bindings(self.source, self.executable, public=self.public))
            != self.proof_digest
        ):
            raise PermissionError("The admitted commitment proof changed.")

    def reader(self, *, text, local_date, instructions):
        self.check()
        admitted_date = RECEIVED.date() if self.public else date(2026, 12, 2)
        if (text, local_date, instructions) != (self.admitted, admitted_date, None):
            raise PermissionError("Only the admitted meeting note may reach Ask.")
        launched = False

        def launch(command, *args, **kwargs):
            nonlocal launched
            self.check()
            if launched or tuple(command[:2]) != (str(self.executable), "exec"):
                raise PermissionError("Only the admitted Ask commitment reader may start.")
            launched = True
            return _POPEN(command, *args, **kwargs)

        with patch.object(subprocess, "Popen", launch):
            return self.model.draft_meeting_commitments(
                text=text,
                local_date=local_date,
                instructions=instructions,
            )

    def witness(self, details, *, name="witness.json"):
        _save(self.output / name, details)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--proof", type=Path)
    parser.add_argument("--public-meeting", action="store_true")
    args = parser.parse_args()
    found = shutil.which(CodexCliConfig().executable)
    if found is None:
        parser.error("The configured model CLI is unavailable.")
    source, output, executable = args.input.resolve(), args.output.resolve(), Path(found).resolve()
    public = args.public_meeting
    test = PUBLIC_TEST if public else TEST
    original = bindings(source, executable, public=public)
    if args.proof:
        require_proof(args.proof, original)
    else:
        sys.addaudithook(_deny_remote)
    os.umask(0o077)
    output.mkdir(mode=0o700, parents=True)
    os.environ[PUBLIC_INPUT if public else INPUT_DIR] = str(source)
    live = Live(source, output, executable, args.proof, public=public) if args.proof else None

    class Registration:
        @staticmethod
        def pytest_configure(config):
            if live:
                config.pluginmanager.register(live, "commitment-tracking-live")

    junit = output / "pytest.xml"
    try:
        code = pytest.main(
            [test, "--tb=short", "-p", "no:cacheprovider", f"--junitxml={junit}"],
            plugins=[Registration()],
        )
    finally:
        usage = live.calls.budget.snapshot() if live else None
        if live:
            live.calls.close()
    passed = (
        code == 0 and _one_pass(junit) and bindings(source, executable, public=public) == original
    )
    if live:
        passed = (
            passed
            and usage["physical_calls"] == original["limit"]
            and usage["unknown_input_calls"] == 0
            and usage["in_flight_calls"] == 0
            and (output / "witness.json").is_file()
        )
    elif passed:
        _save(
            output / "proof.json",
            {
                "kind": KIND,
                "scope": original,
                "contacts": 0,
                "junit": _sha(junit.read_bytes()),
            },
        )
    _save(output / "result.json", {"status": "passed" if passed else "failed", "usage": usage})
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
