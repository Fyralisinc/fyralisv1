from pathlib import Path

from pydantic import SecretStr

from fyralis.app.trial_onboarding_oauth import (
    JIRA_TOKEN_VARIABLE,
    NOTION_TOKEN_VARIABLE,
    SLACK_TOKEN_VARIABLE,
    TrialSecretStore,
)
from scripts import run_trial_credentials
from scripts.run_trial_credentials import main


def test_hidden_provider_credentials_are_encrypted_and_check_is_content_free(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    vault = tmp_path / "credentials.gpg"
    answers = iter(
        [
            "synthetic-vault-passphrase-for-tests",
            "synthetic-vault-passphrase-for-tests",
            "xoxp-synthetic-user-token",
            "synthetic-vault-passphrase-for-tests",
            "ntn_synthetic_token",
            "synthetic-vault-passphrase-for-tests",
        ]
    )
    monkeypatch.setattr("scripts.run_trial_credentials.getpass.getpass", lambda _: next(answers))

    assert main(["store", "--provider", "slack", "--credential-vault", str(vault)]) == 0
    assert main(["store", "--provider", "notion", "--credential-vault", str(vault)]) == 0
    assert main(["check", "--credential-vault", str(vault)]) == 0

    output = capsys.readouterr().out
    assert "xoxp-synthetic-user-token" not in output
    assert "ntn_synthetic_token" not in output
    assert "slack=available" in output
    assert "notion=available" in output
    raw = vault.read_bytes()
    assert b"xoxp-synthetic-user-token" not in raw
    assert b"ntn_synthetic_token" not in raw


def test_direct_slack_credential_rejects_bot_token(tmp_path: Path, monkeypatch, capsys) -> None:
    answers = iter(
        [
            "synthetic-vault-passphrase-for-tests",
            "synthetic-vault-passphrase-for-tests",
            "xoxb-synthetic-bot-token",
        ]
    )
    monkeypatch.setattr("scripts.run_trial_credentials.getpass.getpass", lambda _: next(answers))

    assert (
        main(
            [
                "store",
                "--provider",
                "slack",
                "--credential-vault",
                str(tmp_path / "credentials.gpg"),
            ]
        )
        == 78
    )
    assert "human-user OAuth token" in capsys.readouterr().out


def test_credential_vault_contains_only_expected_variable_names(
    tmp_path: Path, monkeypatch
) -> None:
    passphrase = "synthetic-vault-passphrase-for-tests"
    monkeypatch.setenv("FYRALIS_TRIAL_VAULT_PASSPHRASE", passphrase)
    monkeypatch.setattr(
        "scripts.run_trial_credentials.getpass.getpass",
        lambda _: "ntn_synthetic_token",
    )
    vault = tmp_path / "credentials.gpg"

    assert main(["store", "--provider", "notion", "--credential-vault", str(vault)]) == 0

    store = TrialSecretStore.from_environment(vault)
    assert store.variable_names() == (NOTION_TOKEN_VARIABLE,)
    assert SLACK_TOKEN_VARIABLE not in store.variable_names()


def test_credential_vault_cannot_be_created_inside_repository(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    monkeypatch.setattr(run_trial_credentials, "REPOSITORY_ROOT", tmp_path)
    vault = tmp_path / "credentials.gpg"

    assert main(["check", "--credential-vault", str(vault)]) == 78
    assert not vault.exists()
    assert "failed safely" in capsys.readouterr().out


def test_hidden_jira_token_is_encrypted_and_can_be_checked_independently(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    token = "synthetic-jira-token-never-print"
    answers = iter(
        [
            "synthetic-vault-passphrase-for-tests",
            "synthetic-vault-passphrase-for-tests",
            token,
            "synthetic-vault-passphrase-for-tests",
        ]
    )
    monkeypatch.setattr("scripts.run_trial_credentials.getpass.getpass", lambda _: next(answers))
    vault = tmp_path / "credentials.gpg"

    assert main(["store", "--provider", "jira", "--credential-vault", str(vault)]) == 0
    assert main(
        ["check", "--provider", "jira", "--credential-vault", str(vault)]
    ) == 0
    output = capsys.readouterr().out
    assert "jira=available" in output
    assert token not in output
    assert token.encode() not in vault.read_bytes()
    assert (
        TrialSecretStore(
            vault, passphrase=SecretStr("synthetic-vault-passphrase-for-tests")
        ).resolve(JIRA_TOKEN_VARIABLE).get_secret_value()
        == token
    )
