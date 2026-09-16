import json
import stat
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.app.trial_onboarding_oauth import TrialSecretStore
from fyralis.connectors.notion import NotionDiscoveredPageV1, NotionDiscoveryResultV1
from fyralis.connectors.slack import SlackDiscoveredConversationV1, SlackDiscoveryResultV1
from scripts import run_company_trial_handoff
from tests.support.connectors_notion_trial_acquisition import config as notion_config
from tests.support.connectors_slack_trial_acquisition import config as slack_config


def _write_disabled_configs(tmp_path: Path) -> tuple[Path, Path]:
    slack_path = tmp_path / "selected" / "slack-installation.json"
    notion_path = tmp_path / "selected" / "notion-installation.json"
    slack_path.parent.mkdir()
    slack_path.write_text(
        slack_config("https://slack.com", enabled=False).model_dump_json(),
        encoding="utf-8",
    )
    notion_path.write_text(
        notion_config("https://api.notion.com")
        .model_copy(update={"enabled": False})
        .model_dump_json(),
        encoding="utf-8",
    )
    slack_path.chmod(0o600)
    notion_path.chmod(0o600)
    return slack_path, notion_path


def test_activate_then_doctor_is_content_free_and_handoff_ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    slack_input, notion_input = _write_disabled_configs(tmp_path)
    active = tmp_path / "active"
    assert (
        run_company_trial_handoff.main(
            [
                "activate",
                "--slack-input",
                str(slack_input),
                "--notion-input",
                str(notion_input),
                "--output-directory",
                str(active),
                "--acknowledge-company-read",
            ]
        )
        == 0
    )
    slack_path = active / "slack-installation.json"
    notion_path = active / "notion-installation.json"
    assert json.loads(slack_path.read_text())["enabled"] is True
    assert json.loads(notion_path.read_text())["enabled"] is True
    assert stat.S_IMODE(slack_path.stat().st_mode) == 0o600

    passphrase = "synthetic-vault-passphrase-for-tests"
    vault = tmp_path / "credentials.gpg"
    store = TrialSecretStore(vault, passphrase=SecretStr(passphrase))
    store.put("FYRALIS_SLACK_TOKEN", SecretStr("xoxp-do-not-print"))
    store.put("FYRALIS_NOTION_TOKEN", SecretStr("ntn_do_not_print"))
    monkeypatch.setenv("FYRALIS_TRIAL_VAULT_PASSPHRASE", passphrase)
    monkeypatch.setenv("SYNTHETIC_DATABASE_URL", "postgresql://must-not-be-printed")
    monkeypatch.setattr(run_company_trial_handoff, "_database_check", lambda _: None)
    monkeypatch.setattr(run_company_trial_handoff.shutil, "which", lambda _: "/usr/bin/tool")

    assert (
        run_company_trial_handoff.main(
            [
                "doctor",
                "--slack-configuration",
                str(slack_path),
                "--notion-configuration",
                str(notion_path),
                "--credential-vault",
                str(vault),
                "--database-url-env",
                "SYNTHETIC_DATABASE_URL",
                "--trial-root",
                str(tmp_path / "trial-data"),
                "--minimum-free-gib",
                "0",
                "--require-live-think",
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    assert '"status":"ready"' in output
    assert "xoxp-do-not-print" not in output
    assert "ntn_do_not_print" not in output
    assert "must-not-be-printed" not in output


def test_activation_requires_explicit_acknowledgment(tmp_path: Path, capsys) -> None:
    slack_input, notion_input = _write_disabled_configs(tmp_path)

    assert (
        run_company_trial_handoff.main(
            [
                "activate",
                "--slack-input",
                str(slack_input),
                "--notion-input",
                str(notion_input),
                "--output-directory",
                str(tmp_path / "active"),
            ]
        )
        == 78
    )
    assert "failed safely" in capsys.readouterr().out


def test_token_free_inventory_selection_writes_disabled_source_configs(tmp_path: Path) -> None:
    slack_inventory = tmp_path / "slack-inventory.json"
    notion_inventory = tmp_path / "notion-inventory.json"
    slack_inventory.write_text(
        SlackDiscoveryResultV1(
            workspace_id="T-COMPANY",
            workspace_name="Company",
            authorizing_user_id="U-TESTER",
            conversations=(
                SlackDiscoveredConversationV1(
                    conversation_id="C-PUBLIC",
                    display_name="general",
                    kind="public_channel",
                    is_member=True,
                ),
                SlackDiscoveredConversationV1(
                    conversation_id="D-DIRECT",
                    display_name="dm-U-OTHER",
                    kind="direct_message",
                    is_member=True,
                ),
            ),
        ).model_dump_json(),
        encoding="utf-8",
    )
    notion_inventory.write_text(
        NotionDiscoveryResultV1(
            workspace_identity="notion-company",
            workspace_name="Company",
            pages=(
                NotionDiscoveredPageV1(
                    page_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                    display_name="Roadmap",
                    url="https://notion.so/Roadmap-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                ),
            ),
        ).model_dump_json(),
        encoding="utf-8",
    )
    slack_inventory.chmod(0o600)
    notion_inventory.chmod(0o600)
    selected = tmp_path / "selected"

    assert (
        run_company_trial_handoff.main(
            [
                "configure",
                "--slack-inventory",
                str(slack_inventory),
                "--notion-inventory",
                str(notion_inventory),
                "--slack-conversation-id",
                "C-PUBLIC",
                "--slack-conversation-id",
                "D-DIRECT",
                "--notion-page-id",
                "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                "--tenant-id",
                "tenant-company-trial",
                "--slack-oldest-timestamp",
                "1.000000",
                "--output-directory",
                str(selected),
            ]
        )
        == 0
    )
    slack = json.loads((selected / "slack-installation.json").read_text())
    notion = json.loads((selected / "notion-installation.json").read_text())
    assert slack["enabled"] is False
    assert slack["conversation_kinds"] == ["direct_message", "public_channel"]
    assert slack["credential_reference"]["variable_name"] == ("FYRALIS_COMPANY_SLACK_USER_TOKEN")
    assert slack["limits"]["acquisition_workers"] == 4
    assert slack["limits"]["max_messages"] == 10_000_000
    assert slack["limits"]["max_requests"] == 10_000_000
    assert slack["limits"]["max_pages_per_resource"] == 100_000
    assert notion["enabled"] is False
    assert notion["allowed_page_ids"] == ["aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"]
    assert notion["limits"]["acquisition_workers"] == 2
    assert notion["limits"]["max_pages"] == 100_000
    assert notion["limits"]["max_blocks"] == 10_000_000
    assert notion["limits"]["max_requests"] == 10_000_000
    assert notion["http_limits"]["minimum_request_interval_milliseconds"] == 350


def test_doctor_rejects_configuration_from_different_tenants(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    slack_path, notion_path = _write_disabled_configs(tmp_path)
    slack = slack_config("https://slack.com", enabled=True)
    notion = notion_config("https://api.notion.com").model_copy(
        update={"enabled": True, "tenant_id": "different-tenant"}
    )
    slack_path.write_text(slack.model_dump_json(), encoding="utf-8")
    notion_path.write_text(notion.model_dump_json(), encoding="utf-8")
    slack_path.chmod(0o600)
    notion_path.chmod(0o600)
    monkeypatch.setenv("SYNTHETIC_DATABASE_URL", "postgresql://not-used")

    assert (
        run_company_trial_handoff.main(
            [
                "doctor",
                "--slack-configuration",
                str(slack_path),
                "--notion-configuration",
                str(notion_path),
                "--credential-vault",
                str(tmp_path / "missing.gpg"),
                "--database-url-env",
                "SYNTHETIC_DATABASE_URL",
                "--trial-root",
                str(tmp_path / "trial-data"),
                "--minimum-free-gib",
                "0",
            ]
        )
        == 78
    )
    assert "failed safely" in capsys.readouterr().out


def test_database_doctor_accepts_exact_fresh_migrated_postgres(
    postgres_database_url: str,
) -> None:
    run_company_trial_handoff._database_check(postgres_database_url)
