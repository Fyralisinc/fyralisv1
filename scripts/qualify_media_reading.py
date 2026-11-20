"""Focused source-bound reading-core proof; never grants model spending authority."""

import argparse
import hashlib
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = (
    "tests/connectors/test_media_reading_core.py",
    "tests/providers/test_codex_media.py",
    "tests/connectors/test_local_speech.py",
)
RUNTIME = (
    "src/fyralis/ingestion/media.py",
    "src/fyralis/connectors/media.py",
    "src/fyralis/app/media_reading.py",
    "src/fyralis/providers/codex_media.py",
    "src/fyralis/providers/local_speech.py",
)
CHECKS = ("native_core", "typing", "lint")


def source_files(root: Path) -> dict[str, str]:
    paths = {
        root / name
        for name in (
            *RUNTIME,
            *TESTS,
            "tests/conftest.py",
            "pyproject.toml",
            "uv.lock",
            "scripts/qualify_media_reading.py",
            "scripts/prepare_local_speech.py",
        )
    }
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)
    }


def require_proof(proof: Path, root: Path = ROOT) -> None:
    try:
        value = json.loads(proof.read_text())
        if value["schema_version"] != "media-reading-native-proof-v1":
            raise ValueError("unknown proof version")
        if value["root"] != str(root.resolve()):
            raise ValueError("foreign proof")
        if any(value["checks"].get(name) is not True for name in CHECKS):
            raise ValueError("missing or failed native check")
        if value["source_files"] != source_files(root):
            raise ValueError("stale or foreign sources")
        for name in (
            "fyralis.ingestion.media",
            "fyralis.connectors.media",
            "fyralis.app.media_reading",
            "fyralis.providers.codex_media",
            "fyralis.providers.local_speech",
        ):
            module_file = importlib.import_module(name).__file__
            if module_file is None:
                raise ValueError("media runtime module has no source file")
            actual = Path(module_file).resolve()
            expected = (root / "src" / Path(*name.split("."))).with_suffix(".py").resolve()
            if actual != expected:
                raise ValueError("foreign installed runtime")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise PermissionError("Media reading dispatch held: " + str(error)) from error


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    before = source_files(ROOT)
    targets = list(RUNTIME)
    commands = {
        "native_core": [sys.executable, "-m", "pytest", *TESTS],
        "typing": [sys.executable, "-m", "mypy", *targets, "--follow-imports=silent"],
        "lint": [
            sys.executable,
            "-m",
            "ruff",
            "check",
            *targets,
            *TESTS,
            "scripts/qualify_media_reading.py",
            "scripts/prepare_local_speech.py",
        ],
    }
    checks, logs = {}, {}
    for name, command in commands.items():
        done = subprocess.run(
            command,
            cwd=ROOT,
            env={**os.environ, "PYTHONPATH": ".:src"},
            capture_output=True,
            text=True,
        )
        checks[name] = done.returncode == 0
        logs[name] = {
            "command": command,
            "exit_code": done.returncode,
            "output": done.stdout + done.stderr,
        }
        print(name + ": " + ("PASS" if checks[name] else "FAIL"), flush=True)
    if before != source_files(ROOT):
        checks["native_core"] = False
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(
            {
                "schema_version": "media-reading-native-proof-v1",
                "root": str(ROOT),
                "checks": checks,
                "source_files": before,
                "logs": logs,
                "meaning": "Provider-free reading mechanics only; "
                "fidelity and company loop unqualified",
            },
            indent=2,
        )
        + "\n"
    )
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
