"""Store or verify trial provider credentials without command-line secret values."""

from __future__ import annotations

import argparse
import getpass
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import SecretStr

from fyralis.app.trial_onboarding_oauth import (
    JIRA_TOKEN_VARIABLE,
    NOTION_TOKEN_VARIABLE,
    SLACK_TOKEN_VARIABLE,
    TrialOAuthError,
    TrialSecretStore,
)

Provider = Literal["slack", "notion", "jira"]
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PASSPHRASE_REFERENCE = "FYRALIS_TRIAL_VAULT_PASSPHRASE"
PROVIDER_VARIABLES = {
    "slack": SLACK_TOKEN_VARIABLE,
    "notion": NOTION_TOKEN_VARIABLE,
    "jira": JIRA_TOKEN_VARIABLE,
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    store = commands.add_parser("store", help="prompt for and encrypt one provider credential")
    store.add_argument("--provider", choices=("slack", "notion", "jira"), required=True)
    check = commands.add_parser(
        "check", help="verify one provider or the legacy Slack/Notion credential pair"
    )
    check.add_argument("--provider", choices=("slack", "notion", "jira"))
    for command in (store, check):
        command.add_argument("--credential-vault", type=Path, required=True)
        command.add_argument("--vault-passphrase-reference", default=PASSPHRASE_REFERENCE)
    return parser


def _passphrase(path: Path, reference: str) -> SecretStr:
    configured = os.environ.get(reference)
    if configured:
        return SecretStr(configured)
    first = getpass.getpass("Trial credential-vault passphrase: ")
    if not path.exists():
        confirmation = getpass.getpass("Confirm new credential-vault passphrase: ")
        if first != confirmation:
            raise TrialOAuthError("credential-vault passphrases do not match")
    return SecretStr(first)


def _provider_secret(provider: Provider) -> SecretStr:
    value = getpass.getpass(f"{provider.title()} provider credential: ")
    if not value or len(value) > 4096:
        raise TrialOAuthError("provider credential length is invalid")
    if provider == "slack" and not value.startswith("xoxp-"):
        raise TrialOAuthError("Slack private/DM capture requires a human-user OAuth token")
    return SecretStr(value)


def _external_vault(path: Path) -> None:
    if not path.is_absolute() or path == REPOSITORY_ROOT or REPOSITORY_ROOT in path.parents:
        raise TrialOAuthError("credential vault must be outside the repository")


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _external_vault(args.credential_vault)
        store = TrialSecretStore(
            args.credential_vault,
            passphrase=_passphrase(args.credential_vault, args.vault_passphrase_reference),
        )
        if args.command == "store":
            provider: Provider = args.provider
            store.put(PROVIDER_VARIABLES[provider], _provider_secret(provider))
            print(f"credential vault updated: provider={provider} value_logged=false")
            return 0
        names = frozenset(store.variable_names())
        selected = (
            {args.provider: PROVIDER_VARIABLES[args.provider]}
            if args.provider is not None
            else {key: PROVIDER_VARIABLES[key] for key in ("slack", "notion")}
        )
        statuses = [
            f"{provider}={'available' if variable in names else 'missing'}"
            for provider, variable in selected.items()
        ]
        print("credential vault check: " + " ".join(statuses) + " values_logged=false")
        return 0 if set(selected.values()) <= names else 78
    except TrialOAuthError as error:
        print(f"trial credential operation failed safely: {error}")
        return 78
    except OSError:
        print("trial credential operation failed safely")
        return 78


if __name__ == "__main__":
    raise SystemExit(main())
