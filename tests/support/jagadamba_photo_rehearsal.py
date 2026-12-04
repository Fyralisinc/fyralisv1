"""Qualify one synthetic invoice photo through Jagadamba's native intake and Work."""

import argparse
import hashlib
import ipaddress
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

import pytest

import fyralis
from fyralis.app.media_reading import CliMediaReader
from fyralis.ingestion import MediaOccurrence
from fyralis.providers import CodexCliConfig, CodexMediaTransport
from tests.app.test_jagadamba_whatsapp_intake import INVOICE_PHOTO, PHOTO_REHEARSAL_PLUGIN
from tests.support.jagadamba_model import MODEL, REASONING_EFFORT

ROOT = Path(__file__).resolve().parents[2]
TEST = (
    "tests/app/test_jagadamba_whatsapp_intake.py::"
    "test_intake_custody_evidence_denial_and_replay_without_whatsapp_sends[native-core]"
)
_POPEN = subprocess.Popen
_TIMEOUT = 120


def _sha(content):
    return hashlib.sha256(content).hexdigest()


def _scope(executable):
    expected = ROOT / "src/fyralis/__init__.py"
    if Path(fyralis.__file__).resolve() != expected:
        raise PermissionError("Use the Fyralis source installed in the photo rehearsal checkout")
    paths = {
        p
        for directory in ("src/fyralis", "tests", "scripts", "migrations")
        for p in (ROOT / directory).rglob("*")
        if p.is_file() and p.suffix in {".py", ".json", ".sql"} and "__pycache__" not in p.parts
    }
    paths.update((ROOT / "pyproject.toml", ROOT / "uv.lock", INVOICE_PHOTO))
    for name in ("audio_document.wav", "bounded.pdf"):
        paths.add(INVOICE_PHOTO.with_name(name))
    return {
        "root": str(ROOT),
        "test": TEST,
        "source_files": {str(p.relative_to(ROOT)): _sha(p.read_bytes()) for p in sorted(paths)},
        "photo_sha256": _sha(INVOICE_PHOTO.read_bytes()),
        "cli_path": str(executable),
        "cli_sha256": _sha(executable.read_bytes()),
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "visual_contacts": 1,
        "timeout_seconds": _TIMEOUT,
    }


def _one_pass(path):
    cases = tuple(ElementTree.parse(path).iter("testcase"))
    return len(cases) == 1 and not any(
        child.tag in {"skipped", "error", "failure"} for child in cases[0]
    )


def _require_proof(path, executable):
    try:
        raw = path.read_bytes()
        proof = json.loads(raw)
        junit = path.parent / "pytest.xml"
        if (
            proof.get("kind") != "jagadamba-native-photo-intake-v1"
            or type(proof.get("physical_model_calls")) is not int
            or proof.get("physical_model_calls") != 0
            or not _one_pass(junit)
            or _sha(junit.read_bytes()) != proof.get("junit_sha256")
            or proof.get("scope") != _scope(executable)
        ):
            raise ValueError("proof mismatch")
    except (OSError, ValueError, TypeError, ElementTree.ParseError) as error:
        raise PermissionError(
            "Live invoice photo requires a passing proof for this exact native journey"
        ) from error
    return _sha(raw)


def _save(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")


class LivePhoto:
    def __init__(self, proof, executable, output):
        self.proof, self.executable, self.output = proof, executable, output
        self.seal = _require_proof(proof, executable)
        self.launched = False
        self.called = False

    def _check(self):
        if _require_proof(self.proof, self.executable) != self.seal:
            raise PermissionError("The admitted photo proof changed")

    def _turn(self):
        self._check()
        if self.called:
            raise PermissionError("The one-photo model allowance was already used")
        self.called = True
        _save(
            self.output / "contact-started.json",
            {
                "model": MODEL,
                "proof_sha256": self.seal,
                "photo_sha256": _sha(INVOICE_PHOTO.read_bytes()),
            },
        )

    def _launch(self, command, *args, **kwargs):
        self._check()
        if self.launched or command[:3] != [str(self.executable), "app-server", "--stdio"]:
            raise PermissionError("Only the admitted one-photo CLI process may start")
        self.launched = True
        return _POPEN(command, *args, **kwargs)

    def read(self, occurrence: MediaOccurrence, content: bytes):
        self._check()
        if occurrence.inspection.kind != "image" or _sha(content) != _sha(
            INVOICE_PHOTO.read_bytes()
        ):
            raise PermissionError("Use only the admitted synthetic invoice photo")
        transport = CodexMediaTransport(
            CodexCliConfig(
                executable=str(self.executable),
                model=MODEL,
                reasoning_effort=REASONING_EFFORT,
                timeout_seconds=_TIMEOUT,
            ),
            before_model_turn=self._turn,
        )
        reader = CliMediaReader(
            transport=transport,
            receipt_sink=lambda raw: (self.output / "provider.json").write_bytes(raw),
        )
        # The ordinary pytest guard remains installed outside this specific one-shot transport.
        with patch.object(subprocess, "Popen", self._launch):
            result = reader.read(occurrence, content)
        _save(self.output / "interpretation.json", result.model_dump(mode="json"))
        return result


def _deny_remote(event, args):
    if (
        event == "socket.connect"
        and isinstance(args[1], tuple)
        and not ipaddress.ip_address(args[1][0]).is_loopback
    ):
        raise PermissionError("Provider-free photo proof permits only local services")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--proof", type=Path, help="Use real vision after this native proof passes")
    args = parser.parse_args()
    executable = shutil.which(CodexCliConfig().executable)
    if executable is None:
        parser.error("The configured model CLI is unavailable")
    executable = Path(executable).resolve(strict=True)
    args.output = args.output.resolve()
    os.umask(0o077)
    plugin = LivePhoto(args.proof, executable, args.output) if args.proof else None
    scope = _scope(executable)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    if plugin is None:
        sys.addaudithook(_deny_remote)
    junit = args.output / "pytest.xml"
    pytest_args = [TEST, "--tb=short", "-p", "no:cacheprovider", f"--junitxml={junit}"]
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.chdir(ROOT)
        if plugin is None:
            result = pytest.main(pytest_args)
        else:

            class Registration:
                @staticmethod
                def pytest_configure(config):
                    config.pluginmanager.register(plugin, PHOTO_REHEARSAL_PLUGIN)

            result = pytest.main(pytest_args, plugins=[Registration()])
    passed = result == 0 and _one_pass(junit) and _scope(executable) == scope
    if plugin is None and passed:
        _save(
            args.output / "proof.json",
            {
                "kind": "jagadamba-native-photo-intake-v1",
                "scope": scope,
                "junit_sha256": _sha(junit.read_bytes()),
                "physical_model_calls": 0,
            },
        )
    if plugin is not None:
        passed = passed and plugin.called and (args.output / "interpretation.json").is_file()
    _save(
        args.output / "result.json",
        {
            "status": "passed" if passed else "failed",
            "physical_model_calls": int(plugin is not None and plugin.called),
        },
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
