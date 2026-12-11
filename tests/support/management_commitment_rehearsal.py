"""Gate a bounded live Ask probe on the same local intake and signed journey."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from contextvars import ContextVar
from pathlib import Path
from unittest.mock import patch
from xml.etree.ElementTree import ParseError

import pytest

import fyralis
from fyralis.providers import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop.question_intent import without_conversation_history
from scripts.serve_company_preview import AskCalls
from tests.product import test_management_commitment_probe as probe
from tests.support.jagadamba_model import MODEL, REASONING_EFFORT
from tests.support.jagadamba_photo_rehearsal import _deny_remote, _one_pass, _save, _sha

ROOT = Path(__file__).resolve().parents[2]
TEST = "tests/product/test_management_commitment_probe.py"
CALLS, TIMEOUT = 12, 90
KIND = "management-commitment-native-v1"
_POPEN = subprocess.Popen


def scope(source, executable, *, input_names=("meeting-note.txt", "meeting.wav")):
    if Path(fyralis.__file__).resolve() != ROOT / "src/fyralis/__init__.py":
        raise PermissionError("Use the Fyralis source from this rehearsal checkout.")
    files = {
        path
        for directory in ("src/fyralis", "migrations", "tests/support")
        for path in (ROOT / directory).rglob("*")
        if path.is_file() and path.suffix in {".py", ".sql"}
    }
    files.update(
        ROOT / name
        for name in (
            "pyproject.toml",
            "uv.lock",
            "migrations/manifest.json",
            TEST,
            "tests/conftest.py",
            "tests/product/test_local_preview_session.py",
            "scripts/serve_company_preview.py",
        )
    )
    return {
        "root": str(ROOT),
        "test": TEST,
        "source": {str(path.relative_to(ROOT)): _sha(path.read_bytes()) for path in sorted(files)},
        "inputs": {name: _sha((source / name).read_bytes()) for name in input_names},
        "cli": str(executable),
        "cli_sha256": _sha(executable.read_bytes()),
        "model": MODEL,
        "effort": REASONING_EFFORT,
        "calls": CALLS,
        "timeout_seconds": TIMEOUT,
    }


def require_proof(path, current_scope):
    try:
        raw = path.read_bytes()
        proof = json.loads(raw)
        junit = path.with_name("pytest.xml")
        transcript = path.with_name("voice-transcript.txt").read_bytes()
        if (
            proof["kind"] != KIND
            or type(proof["physical_model_calls"]) is not int
            or proof["physical_model_calls"] != 0
            or proof["scope"] != current_scope
            or proof["junit"] != _sha(junit.read_bytes())
            or not _one_pass(junit)
            or proof["transcript"] != _sha(transcript)
        ):
            raise ValueError("Native proof mismatch")
    except (OSError, ValueError, TypeError, KeyError, ParseError) as error:
        raise PermissionError(
            "Missing, failed, stale or foreign management commitment proof."
        ) from error
    return _sha(raw), transcript.decode()


class LiveProbe:
    def __init__(self, source, executable, proof, output):
        self.source, self.executable, self.proof, self.output = source, executable, proof, output
        self.seal = require_proof(proof, scope(source, executable))
        self.transcript = None
        self.allowed = {
            (source / "meeting-note.txt").read_text().strip(),
            probe.PREVIEW,
            probe.VOICE_PREFIX + self.seal[1],
            probe.CLAIM,
        }
        admitted = ContextVar("management_commitment_admitted_message", default=None)

        def invoke(command, prompt, workspace, timeout, environment=None, abort=None):
            message = admitted.get()
            self.check()
            if self.transcript != self.seal[1] or message not in self.allowed:
                raise PermissionError(
                    "Only the proved synthetic Ask messages may contact the model."
                )
            launched = False

            def launch(actual, *args, **kwargs):
                nonlocal launched
                self.check()
                if (
                    launched
                    or tuple(actual) != tuple(command)
                    or tuple(actual[:2]) != (str(executable), "exec")
                ):
                    raise PermissionError("Only the admitted Ask CLI command may start.")
                launched = True
                return _POPEN(actual, *args, **kwargs)

            with patch.object(subprocess, "Popen", launch):
                return self.calls.invoke(command, prompt, workspace, timeout, environment, abort)

        class Model(ProductAskCliProvider):
            def interpret_ask_turn(self, *, message, context):
                token = admitted.set(message)
                try:
                    return super().interpret_ask_turn(message=message, context=context)
                finally:
                    admitted.reset(token)

            def _deliberate(self, request, runner):
                message = request.question_user_message or without_conversation_history(
                    request.context.trigger.question or ""
                )
                token = admitted.set(message)
                try:
                    return super()._deliberate(request, runner)
                finally:
                    admitted.reset(token)

        self.calls = AskCalls(output / "model", calls=CALLS, before_contact=self.check)
        self.model = Model(
            CodexCliConfig(
                executable=str(executable),
                model=MODEL,
                reasoning_effort=REASONING_EFFORT,
                timeout_seconds=TIMEOUT,
            ),
            runner=invoke,
            tool_runner=invoke,
            stage_preflight=self.calls.stage_preflight,
        )

    def check(self):
        if require_proof(self.proof, scope(self.source, self.executable)) != self.seal:
            raise PermissionError("The admitted native Ask proof changed.")

    def pin_transcript(self, value):
        if value != self.seal[1]:
            raise PermissionError("Audio intake differs from the proved transcript.")
        self.transcript = value

    def save_answers(self, value):
        _save(self.output / "answers.json", value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--proof", type=Path)
    args = parser.parse_args()
    available = shutil.which(CodexCliConfig().executable)
    if available is None:
        parser.error("The configured model CLI is unavailable.")
    executable = Path(available).resolve(strict=True)
    source, output = args.input.resolve(), args.output.resolve()
    start = scope(source, executable)
    if args.proof:
        require_proof(args.proof, start)
    else:
        sys.addaudithook(_deny_remote)
    os.umask(0o077)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    os.environ[probe.INPUT_DIR] = str(source)
    os.environ["FYRALIS_COMMITMENT_PROBE_OUTPUT"] = str(output)
    live = LiveProbe(source, executable, args.proof, output) if args.proof else None

    class Registration:
        @staticmethod
        def pytest_configure(config):
            if live is not None:
                config.pluginmanager.register(live, probe.PLUGIN)

    junit = output / "pytest.xml"
    try:
        result = pytest.main(
            [TEST, "--tb=short", "-p", "no:cacheprovider", f"--junitxml={junit}"],
            plugins=[Registration()],
        )
    finally:
        usage = live.calls.budget.snapshot() if live else None
        if live:
            live.calls.close()
    passed = result == 0 and _one_pass(junit) and scope(source, executable) == start
    if usage is not None:
        passed = (
            passed and 0 < usage["physical_calls"] <= CALLS and usage["unknown_input_calls"] == 0
        )
    elif passed:
        _save(
            output / "proof.json",
            {
                "kind": KIND,
                "physical_model_calls": 0,
                "scope": start,
                "junit": _sha(junit.read_bytes()),
                "transcript": _sha((output / "voice-transcript.txt").read_bytes()),
            },
        )
    _save(
        output / "result.json", {"status": "passed" if passed else "failed", "model_usage": usage}
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
