import hashlib
from collections.abc import Callable
from pathlib import Path

from psycopg import Connection

from fyralis.app.source_trial import TrialImportLimitsV1, TrialSourceImporterV1
from fyralis.foundation import FrozenClock
from scripts.run_source_trial import build_parser, main
from tests.app.test_source_trial_postgres import _slack_observation, _spool


def test_source_trial_cli_exposes_only_provider_free_think_commands() -> None:
    parser = build_parser()
    preflight = parser.parse_args(
        [
            "think-preflight",
            "--database-url-env",
            "SYNTHETIC_DATABASE_URL",
            "--import-receipt",
            "/tmp/import.json",
            "--import-receipt-sha256",
            "a" * 64,
            "--output",
            "/tmp/preflight.json",
        ]
    )
    scripted = parser.parse_args(
        [
            "think-scripted",
            "--database-url-env",
            "SYNTHETIC_DATABASE_URL",
            "--preflight-receipt",
            "/tmp/preflight.json",
            "--preflight-receipt-sha256",
            "b" * 64,
            "--output",
            "/tmp/result.json",
            "--batch-limit",
            "1",
        ]
    )

    assert preflight.command == "think-preflight"
    assert scripted.command == "think-scripted"
    assert "--database-url" not in parser.format_help()
    assert "codex" not in parser.format_help().casefold()
    assert "live" not in parser.format_help().casefold()


def test_source_trial_cli_freezes_and_runs_provider_free_stage(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
    tmp_path: Path,
    monkeypatch,
) -> None:
    spool = _spool(tmp_path / "spool", tuple(_slack_observation(i) for i in range(2)))
    import_path = tmp_path / "import.json"
    TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        import_path,
        limits=TrialImportLimitsV1(
            max_observations=2,
            max_evidence=2,
            cohort_size=1,
            assimilation_batch_size=2,
        ),
    )
    monkeypatch.setenv("SYNTHETIC_DATABASE_URL", postgres_database_url)
    preflight_path = tmp_path / "preflight.json"
    result_path = tmp_path / "result.json"

    assert (
        main(
            [
                "think-preflight",
                "--database-url-env",
                "SYNTHETIC_DATABASE_URL",
                "--import-receipt",
                str(import_path),
                "--import-receipt-sha256",
                hashlib.sha256(import_path.read_bytes()).hexdigest(),
                "--output",
                str(preflight_path),
                "--batch-size",
                "2",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "think-scripted",
                "--database-url-env",
                "SYNTHETIC_DATABASE_URL",
                "--preflight-receipt",
                str(preflight_path),
                "--preflight-receipt-sha256",
                hashlib.sha256(preflight_path.read_bytes()).hexdigest(),
                "--output",
                str(result_path),
                "--batch-limit",
                "1",
            ]
        )
        == 0
    )
    assert result_path.is_file()
