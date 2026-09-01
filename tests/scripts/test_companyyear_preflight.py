import sys
from pathlib import Path
from typing import NoReturn

import pytest

from fyralis.app.companyyear import CorpusExecutionError
from scripts import run_companyyear_corpus


def test_companyyear_live_prompt_limit_is_explicit() -> None:
    assert run_companyyear_corpus.COMPANYYEAR_RENDERED_PROMPT_CHARACTER_LIMIT == 100_000


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["--belief-reconciliation"], "requires --state-only"),
        (
            ["--belief-reconciliation", "--state-only"],
            "currently requires --authorize-live",
        ),
    ],
)
def test_belief_reconciliation_cli_rejects_invalid_selection_before_external_work(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
    message: str,
) -> None:
    def forbidden(*args: object, **kwargs: object) -> NoReturn:
        raise AssertionError("invalid selection must fail before external work")

    monkeypatch.setattr(run_companyyear_corpus, "_database", forbidden)
    monkeypatch.setattr(run_companyyear_corpus, "CodexCliProvider", forbidden)
    monkeypatch.setattr(sys, "argv", ["run_companyyear_corpus.py", *arguments])

    with pytest.raises(SystemExit, match="2"):
        run_companyyear_corpus.main()

    assert message in capsys.readouterr().err


def test_live_cli_rejects_small_bootstrap_cap_before_database_or_provider(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    def forbidden(*args: object, **kwargs: object) -> NoReturn:
        raise AssertionError("preflight must run before database or provider construction")

    monkeypatch.setattr(run_companyyear_corpus, "_database", forbidden)
    monkeypatch.setattr(run_companyyear_corpus, "CodexCliProvider", forbidden)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_companyyear_corpus.py",
            "--authorize-live",
            "--partition",
            "open",
            "--corpus",
            str(run_companyyear_corpus.DEFAULT_CORPUS),
            "--manifest",
            str(run_companyyear_corpus.DEFAULT_MANIFEST),
            "--state",
            str(tmp_path / "state.json"),
            "--run-dir",
            str(tmp_path / "run"),
            "--database-url",
            "postgresql://must-not-connect",
            "--bootstrap-max-characters",
            "256",
        ],
    )

    with pytest.raises(CorpusExecutionError, match=r"configured .* cap is too small"):
        run_companyyear_corpus.main()

    assert not (tmp_path / "run").exists()


def test_live_cli_rejects_conflicting_corpus_before_database_or_provider(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    failed_corpus = run_companyyear_corpus.DEFAULT_CORPUS.with_name("phase9-long-horizon-v2")
    failed_manifest = run_companyyear_corpus.DEFAULT_MANIFEST.with_name(
        "phase9_long_horizon_manifest_v2.json"
    )

    def forbidden(*args: object, **kwargs: object) -> NoReturn:
        raise AssertionError("preflight must run before database or provider construction")

    monkeypatch.setattr(run_companyyear_corpus, "_database", forbidden)
    monkeypatch.setattr(run_companyyear_corpus, "CodexCliProvider", forbidden)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_companyyear_corpus.py",
            "--authorize-live",
            "--partition",
            "open",
            "--corpus",
            str(failed_corpus),
            "--manifest",
            str(failed_manifest),
            "--state",
            str(tmp_path / "state.json"),
            "--run-dir",
            str(tmp_path / "run"),
            "--database-url",
            "postgresql://must-not-connect",
            "--bootstrap-max-characters",
            "40000",
        ],
    )

    with pytest.raises(
        ValueError,
        match="conflicting immutable Evidence identity in long-horizon corpus",
    ):
        run_companyyear_corpus.main()

    assert not (tmp_path / "run").exists()
