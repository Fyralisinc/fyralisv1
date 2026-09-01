from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "query_companyyear_state.py"
CORPUS_SCRIPT = ROOT / "scripts" / "run_companyyear_corpus.py"


def _run(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        (sys.executable, str(SCRIPT), *arguments),
        cwd=ROOT,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join((str(ROOT / "src"), str(ROOT))),
        },
        capture_output=True,
        text=True,
        check=False,
    )


def _run_corpus(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        (sys.executable, str(CORPUS_SCRIPT), *arguments),
        cwd=ROOT,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join((str(ROOT / "src"), str(ROOT))),
        },
        capture_output=True,
        text=True,
        check=False,
    )


def test_saved_query_help_exposes_explicit_live_controls() -> None:
    result = _run("--help")

    assert result.returncode == 0
    for option in (
        "--authorize-live",
        "--model",
        "--reasoning-effort",
        "--physical-call-limit",
        "--timeout-seconds",
    ):
        assert option in result.stdout


def test_saved_query_rejects_live_controls_without_authorization(tmp_path: Path) -> None:
    result = _run(
        "--run-dir",
        str(tmp_path),
        "--question",
        "What changed?",
        "--model",
        "gpt-5.6-sol",
    )

    assert result.returncode == 2
    assert "live model controls require --authorize-live" in result.stderr


def test_saved_query_rejects_nonpositive_live_call_limit(tmp_path: Path) -> None:
    result = _run(
        "--run-dir",
        str(tmp_path),
        "--question",
        "What changed?",
        "--authorize-live",
        "--physical-call-limit",
        "0",
    )

    assert result.returncode == 2
    assert "--physical-call-limit must be positive" in result.stderr


def test_companyyear_runner_exposes_demo_local_search_controls() -> None:
    result = _run_corpus("--help")

    assert result.returncode == 0
    assert "--search-max-results" in result.stdout
    assert "--search-max-characters" in result.stdout
