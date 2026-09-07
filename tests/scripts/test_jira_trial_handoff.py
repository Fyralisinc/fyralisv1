import hashlib
import json
import stat
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.trial_onboarding_oauth import JIRA_TOKEN_VARIABLE, TrialSecretStore
from fyralis.connectors import JiraCloudDiscoveredProjectV1, JiraCloudDiscoveryResultV1
from fyralis.connectors.jira import JiraAcquisitionError
from scripts import run_jira_trial_handoff


def _inventory(path: Path) -> Path:
    write_private_contract(
        path,
        JiraCloudDiscoveryResultV1(
            site_url="https://synthetic.atlassian.net",
            account_id="account-owner",
            account_display_name="Maya Example",
            account_email_digest=hashlib.sha256(b"owner@example.invalid").hexdigest(),
            projects=(
                JiraCloudDiscoveredProjectV1(
                    project_id="10001",
                    project_key="SAFE",
                    display_name="Safety Platform",
                    project_type="software",
                ),
                JiraCloudDiscoveredProjectV1(
                    project_id="10002",
                    project_key="OPS",
                    display_name="Operations",
                    project_type="service_desk",
                ),
            ),
        ),
    )
    return path


def test_jira_selection_is_discovery_bound_disabled_then_explicitly_activated(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inventory = _inventory(tmp_path / "inventory.json")
    selected = tmp_path / "selected"
    assert run_jira_trial_handoff.main(
        [
            "configure",
            "--inventory",
            str(inventory),
            "--project-id",
            "10001",
            "--tenant-id",
            "tenant-synthetic",
            "--account-email",
            "owner@example.invalid",
            "--output-directory",
            str(selected),
        ]
    ) == 0
    disabled_path = selected / "jira-installation.json"
    disabled = json.loads(disabled_path.read_text())
    assert disabled["enabled"] is False
    assert disabled["allowed_project_ids"] == ["10001"]
    assert disabled["expected_account_id"] == "account-owner"
    assert disabled["credential_reference"] == {"variable_name": JIRA_TOKEN_VARIABLE}
    assert stat.S_IMODE(disabled_path.stat().st_mode) == 0o600

    active = tmp_path / "active"
    assert run_jira_trial_handoff.main(
        ["activate", "--input", str(disabled_path), "--output-directory", str(active)]
    ) == 78
    assert run_jira_trial_handoff.main(
        [
            "activate",
            "--input",
            str(disabled_path),
            "--output-directory",
            str(active),
            "--acknowledge-company-read",
        ]
    ) == 0
    assert json.loads((active / "jira-installation.json").read_text())["enabled"] is True
    assert "owner@example.invalid" not in capsys.readouterr().out


def test_jira_configuration_rejects_project_outside_discovery(tmp_path: Path) -> None:
    inventory = _inventory(tmp_path / "inventory.json")

    assert run_jira_trial_handoff.main(
        [
            "configure",
            "--inventory",
            str(inventory),
            "--project-id",
            "99999",
            "--tenant-id",
            "tenant-synthetic",
            "--account-email",
            "owner@example.invalid",
            "--output-directory",
            str(tmp_path / "selected"),
        ]
    ) == 78
    assert not (tmp_path / "selected" / "jira-installation.json").exists()


def test_jira_configuration_rejects_an_email_not_used_for_discovery(tmp_path: Path) -> None:
    inventory = _inventory(tmp_path / "inventory.json")

    assert run_jira_trial_handoff.main(
        [
            "configure",
            "--inventory",
            str(inventory),
            "--project-id",
            "10001",
            "--tenant-id",
            "tenant-synthetic",
            "--account-email",
            "different@example.invalid",
            "--output-directory",
            str(tmp_path / "selected"),
        ]
    ) == 78
    assert not (tmp_path / "selected" / "jira-installation.json").exists()


def test_jira_doctor_is_content_free_and_requires_encrypted_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    inventory = _inventory(tmp_path / "inventory.json")
    selected = tmp_path / "selected"
    run_jira_trial_handoff.main(
        [
            "configure",
            "--inventory",
            str(inventory),
            "--project-id",
            "10001",
            "--tenant-id",
            "tenant-synthetic",
            "--account-email",
            "owner@example.invalid",
            "--output-directory",
            str(selected),
        ]
    )
    active = tmp_path / "active"
    run_jira_trial_handoff.main(
        [
            "activate",
            "--input",
            str(selected / "jira-installation.json"),
            "--output-directory",
            str(active),
            "--acknowledge-company-read",
        ]
    )
    passphrase = "synthetic-vault-passphrase-for-tests"
    token = "synthetic-jira-token-never-print"
    vault = tmp_path / "credentials.gpg"
    TrialSecretStore(vault, passphrase=SecretStr(passphrase)).put(
        JIRA_TOKEN_VARIABLE, SecretStr(token)
    )
    monkeypatch.setenv("FYRALIS_TRIAL_VAULT_PASSPHRASE", passphrase)

    assert run_jira_trial_handoff.main(
        [
            "doctor",
            "--configuration",
            str(active / "jira-installation.json"),
            "--credential-vault",
            str(vault),
        ]
    ) == 0
    output = capsys.readouterr().out
    assert '"status":"ready"' in output
    assert token not in output
    assert "owner@example.invalid" not in output


def test_jira_discovery_failure_is_redacted_at_the_cli_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    passphrase = "synthetic-vault-passphrase-for-tests"
    token = "synthetic-jira-token-never-print"
    vault = tmp_path / "credentials.gpg"
    TrialSecretStore(vault, passphrase=SecretStr(passphrase)).put(
        JIRA_TOKEN_VARIABLE, SecretStr(token)
    )
    monkeypatch.setenv("FYRALIS_TRIAL_VAULT_PASSPHRASE", passphrase)

    class FailingClient:
        def __init__(self, *args: object) -> None:
            pass

        def discover(self) -> None:
            raise JiraAcquisitionError("safe synthetic discovery failure")

    monkeypatch.setattr(run_jira_trial_handoff, "JiraCloudDiscoveryClientV1", FailingClient)
    assert run_jira_trial_handoff.main(
        [
            "discover",
            "--site-url",
            "https://synthetic.atlassian.net",
            "--account-email",
            "owner@example.invalid",
            "--credential-vault",
            str(vault),
            "--output-directory",
            str(tmp_path / "discovered"),
            "--acknowledge-live-provider-read",
        ]
    ) == 78
    output = capsys.readouterr().out
    assert "failed safely" in output
    assert token not in output
