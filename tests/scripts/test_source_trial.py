import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialSourceImportError,
    TrialSourceImporterV1,
)
from fyralis.app.trial_onboarding_oauth import TrialSecretStore
from fyralis.connectors.notion import NotionInstallationConfigV1
from fyralis.connectors.runtime import TrialFileCustody, TrialObservationSpool
from fyralis.connectors.slack import SlackInstallationConfigV1
from fyralis.foundation import FrozenClock
from scripts.run_source_trial import build_parser, main
from tests.support.app_source_trial_postgres import _slack_observation, _spool
from tests.support.connectors_notion_trial_acquisition import config as notion_config
from tests.support.connectors_notion_trial_acquisition import fixture as notion_fixture
from tests.support.connectors_slack_trial_acquisition import config as slack_config
from tests.support.connectors_slack_trial_acquisition import fixture as slack_fixture
from tests.support.connectors_source_http import mock_source

ROOT = Path(__file__).parents[2]


def test_source_trial_cli_exposes_provider_free_pipeline_commands() -> None:
    parser = build_parser()
    capture = parser.parse_args(
        [
            "capture-normalize",
            "--source",
            "slack",
            "--configuration",
            "/tmp/slack.json",
            "--capture-root",
            "/tmp/capture",
            "--spool-root",
            "/tmp/spool",
            "--credential-vault",
            "/tmp/credentials.gpg",
        ]
    )
    export = parser.parse_args(
        [
            "capture-normalize-slack-export",
            "--configuration",
            "/tmp/slack.json",
            "--export-root",
            "/tmp/export",
            "--capture-root",
            "/tmp/capture",
            "--spool-root",
            "/tmp/spool",
        ]
    )
    import_stage = parser.parse_args(
        [
            "import",
            "--database-url-env",
            "SYNTHETIC_DATABASE_URL",
            "--input",
            "/tmp/capture",
            "/tmp/spool",
            "--output",
            "/tmp/import.json",
            "--grounding-catalog",
            "/tmp/grounding.json",
        ]
    )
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
    live = parser.parse_args(
        [
            "think-live-codex",
            "--database-url-env",
            "SYNTHETIC_DATABASE_URL",
            "--preflight-receipt",
            "/tmp/preflight.json",
            "--preflight-receipt-sha256",
            "c" * 64,
            "--output",
            "/tmp/live.json",
            "--acknowledge-external-model-data-egress",
            "--acknowledge-physical-call-ceiling",
            "15",
        ]
    )

    assert capture.command == "capture-normalize"
    assert capture.credential_vault == Path("/tmp/credentials.gpg")
    assert export.command == "capture-normalize-slack-export"
    assert import_stage.command == "import"
    assert import_stage.grounding_catalog == Path("/tmp/grounding.json")
    assert preflight.command == "think-preflight"
    assert scripted.command == "think-scripted"
    assert live.command == "think-live-codex"
    assert live.acknowledge_external_model_data_egress is True
    assert live.acknowledge_physical_call_ceiling == 15
    assert "--database-url" not in parser.format_help()


def test_source_trial_configuration_templates_are_strict_disabled_and_secret_free() -> None:
    templates = (
        (
            SlackInstallationConfigV1,
            ROOT / "docs/examples/slack-source-trial-config.json",
        ),
        (
            NotionInstallationConfigV1,
            ROOT / "docs/examples/notion-source-trial-config.json",
        ),
    )
    for contract, path in templates:
        raw = path.read_bytes()
        configuration = contract.model_validate_json(raw, strict=True)
        assert configuration.enabled is False
        assert b'"secret"' not in raw.lower()
        assert b"bearer " not in raw.lower()


def test_capture_configuration_failure_does_not_echo_input(
    tmp_path: Path,
) -> None:
    configuration = tmp_path / "invalid.json"
    configuration.write_text('{"token":"must-not-appear"}', encoding="utf-8")
    with pytest.raises(SystemExit, match="source configuration is invalid") as captured:
        main(
            [
                "capture-normalize",
                "--source",
                "slack",
                "--configuration",
                str(configuration),
                "--capture-root",
                str(tmp_path / "capture"),
                "--spool-root",
                str(tmp_path / "spool"),
            ]
        )
    assert "must-not-appear" not in str(captured.value)


def test_capture_normalize_resumes_sealed_slack_without_provider_access(
    tmp_path: Path, monkeypatch
) -> None:
    configuration = slack_config("http://127.0.0.1:7001")
    configuration_path = tmp_path / "slack.json"
    configuration_path.write_text(configuration.model_dump_json(), encoding="utf-8")
    capture_root = tmp_path / "capture"
    spool_root = tmp_path / "spool"
    monkeypatch.setenv("FYRALIS_SLACK_TOKEN", "synthetic-cli-secret")
    responses = [
        (200, {}, slack_fixture("auth.json")),
        (200, {}, slack_fixture("channels_page_1.json")),
        (200, {}, slack_fixture("channels_page_2.json")),
        (200, {}, slack_fixture("history_page_1.json")),
        (200, {}, slack_fixture("history_page_2.json")),
        (200, {}, slack_fixture("replies.json")),
    ]
    with mock_source(responses) as (base_url, _):
        bound_configuration = configuration.model_copy(update={"base_url": base_url})
        configuration_path.write_text(
            bound_configuration.model_dump_json(),
            encoding="utf-8",
        )
        arguments = [
            "capture-normalize",
            "--source",
            "slack",
            "--configuration",
            str(configuration_path),
            "--capture-root",
            str(capture_root),
            "--spool-root",
            str(spool_root),
        ]
        assert main(arguments) == 0

    first_capture = TrialFileCustody(capture_root).verify_sealed()
    first_spool = TrialObservationSpool(spool_root, first_capture).verified_manifest()
    assert first_spool.record_count == 4

    # The provider is now offline. A sealed rerun verifies and reuses exact artifacts.
    assert main(arguments) == 0
    assert TrialFileCustody(capture_root).verify_sealed() == first_capture
    assert TrialObservationSpool(spool_root, first_capture).verified_manifest() == first_spool

    changed = bound_configuration.model_copy(update={"installation_generation": 4})
    configuration_path.write_text(changed.model_dump_json(), encoding="utf-8")
    with pytest.raises(TrialSourceImportError, match="configuration"):
        main(arguments)


def test_capture_normalize_resolves_provider_token_from_encrypted_vault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    configuration = slack_config("http://127.0.0.1:7001")
    configuration_path = tmp_path / "slack.json"
    capture_root = tmp_path / "capture"
    spool_root = tmp_path / "spool"
    vault = tmp_path / "credentials.gpg"
    passphrase = "synthetic-vault-passphrase-for-tests"
    TrialSecretStore(vault, passphrase=SecretStr(passphrase)).put(
        configuration.credential_reference.variable_name,
        SecretStr("synthetic-cli-secret"),
    )
    monkeypatch.setenv("FYRALIS_TRIAL_VAULT_PASSPHRASE", passphrase)
    monkeypatch.delenv(configuration.credential_reference.variable_name, raising=False)
    responses = [
        (200, {}, slack_fixture("auth.json")),
        (200, {}, slack_fixture("channels_page_1.json")),
        (200, {}, slack_fixture("channels_page_2.json")),
        (200, {}, slack_fixture("history_page_1.json")),
        (200, {}, slack_fixture("history_page_2.json")),
        (200, {}, slack_fixture("replies.json")),
    ]
    with mock_source(responses) as (base_url, _):
        configuration_path.write_text(
            configuration.model_copy(update={"base_url": base_url}).model_dump_json(),
            encoding="utf-8",
        )
        assert (
            main(
                [
                    "capture-normalize",
                    "--source",
                    "slack",
                    "--configuration",
                    str(configuration_path),
                    "--capture-root",
                    str(capture_root),
                    "--spool-root",
                    str(spool_root),
                    "--credential-vault",
                    str(vault),
                ]
            )
            == 0
        )

    assert (
        TrialObservationSpool(spool_root, TrialFileCustody(capture_root).verify_sealed())
        .verified_manifest()
        .record_count
        == 4
    )


def test_slack_export_command_uses_same_sealed_normalized_handoff(tmp_path: Path) -> None:
    export_root = tmp_path / "export"
    (export_root / "approved").mkdir(parents=True)
    (export_root / "channels.json").write_text(
        '[{"id":"C-ALLOWED","name":"approved"}]', encoding="utf-8"
    )
    (export_root / "approved" / "2024-01-01.json").write_text(
        '[{"type":"message","user":"U-1","text":"approved history","ts":"1704067201.000000"}]',
        encoding="utf-8",
    )
    configuration = slack_config("https://slack.com")
    configuration_path = tmp_path / "slack.json"
    configuration_path.write_text(configuration.model_dump_json(), encoding="utf-8")
    capture_root = tmp_path / "capture"
    spool_root = tmp_path / "spool"
    arguments = [
        "capture-normalize-slack-export",
        "--configuration",
        str(configuration_path),
        "--export-root",
        str(export_root),
        "--capture-root",
        str(capture_root),
        "--spool-root",
        str(spool_root),
    ]

    assert main(arguments) == 0
    capture = TrialFileCustody(capture_root).verify_sealed()
    spool = TrialObservationSpool(spool_root, capture)
    assert spool.verified_manifest().record_count == 1
    assert spool.read_verified()[0].payload.text == "approved history"
    assert main(arguments) == 0


def test_capture_normalize_resumes_sealed_notion_without_provider_access(
    tmp_path: Path, monkeypatch
) -> None:
    configuration_path = tmp_path / "notion.json"
    capture_root = tmp_path / "capture"
    spool_root = tmp_path / "spool"
    monkeypatch.setenv("FYRALIS_NOTION_TOKEN", "synthetic-cli-secret")
    responses = [
        (200, {}, notion_fixture("me.json")),
        (200, {}, notion_fixture("page.json")),
        (200, {}, notion_fixture("blocks_page_1.json")),
        (200, {}, notion_fixture("blocks_page_2.json")),
        (200, {}, notion_fixture("nested_blocks.json")),
    ]
    with mock_source(responses) as (base_url, _):
        configuration_path.write_text(notion_config(base_url).model_dump_json(), encoding="utf-8")
        arguments = [
            "capture-normalize",
            "--source",
            "notion",
            "--configuration",
            str(configuration_path),
            "--capture-root",
            str(capture_root),
            "--spool-root",
            str(spool_root),
        ]
        assert main(arguments) == 0

    first_capture = TrialFileCustody(capture_root).verify_sealed()
    first_spool = TrialObservationSpool(spool_root, first_capture).verified_manifest()
    assert first_spool.record_count == 1
    assert main(arguments) == 0
    assert TrialFileCustody(capture_root).verify_sealed() == first_capture
    assert TrialObservationSpool(spool_root, first_capture).verified_manifest() == first_spool


def test_import_cli_accepts_verified_capture_spool_inputs(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    tmp_path: Path,
    monkeypatch,
) -> None:
    value = _slack_observation(1)
    spool = _spool(tmp_path / "source", (value,))
    manifest = spool.verified_manifest()
    capture_root = tmp_path / "capture"
    capture = TrialFileCustody(capture_root)
    capture.bind_authority(manifest.authority)
    capture.commit_page(
        source_type="slack",
        resource_id="fixture",
        cursor_before=None,
        cursor_after=None,
        complete=True,
        raw_response=json.dumps({"fixture": True}).encode(),
    )
    capture.seal("slack", ("fixture",))
    # Rebuild a spool bound to the real capture, as the CLI requires an exact handoff.
    rebound = TrialObservationSpool(tmp_path / "rebound", capture.verify_sealed())
    assert rebound.stage(value)
    rebound.seal(skips=(), truncations=())
    monkeypatch.setenv("SYNTHETIC_DATABASE_URL", postgres_database_url)
    output = tmp_path / "import.json"

    assert (
        main(
            [
                "import",
                "--database-url-env",
                "SYNTHETIC_DATABASE_URL",
                "--input",
                str(capture_root),
                str(tmp_path / "rebound"),
                "--output",
                str(output),
                "--cohort-size",
                "1",
                "--assimilation-batch-size",
                "1",
            ]
        )
        == 0
    )
    receipt = json.loads(output.read_text(encoding="utf-8"))
    assert receipt["observation_count"] == 1
    assert receipt["evidence_count"] == 1
    assert receipt["pending_routes"] == 1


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
