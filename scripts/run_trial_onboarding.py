from __future__ import annotations

import argparse
import getpass
import json
import os
import secrets
from pathlib import Path
from urllib.parse import urlencode

from pydantic import SecretStr, ValidationError

from fyralis.app.trial_onboarding import TrialOnboardingConfigV1, TrialOnboardingService
from fyralis.app.trial_onboarding_http import (
    TrialOnboardingWebApp,
    build_trial_onboarding_server,
)
from fyralis.app.trial_onboarding_oauth import (
    TrialOAuthCoordinator,
    TrialOAuthError,
    TrialOAuthStateStore,
    TrialSecretStore,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the disposable loopback-only Slack/Notion trial onboarding service."
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--credential-vault", type=Path, required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--operator-token-reference",
        default="FYRALIS_TRIAL_OPERATOR_ACCESS_TOKEN",
    )
    parser.add_argument(
        "--vault-passphrase-reference",
        default="FYRALIS_TRIAL_VAULT_PASSPHRASE",
    )
    return parser


def _read_configuration(path: Path) -> TrialOnboardingConfigV1:
    raw = path.read_bytes()
    if len(raw) > 1_048_576:
        raise ValueError("trial onboarding configuration exceeded byte bound")
    return TrialOnboardingConfigV1.model_validate_json(raw)


def _prompt_if_absent(reference: str, label: str) -> bool:
    if os.environ.get(reference):
        return False
    value = getpass.getpass(f"{label}: ")
    if not value or len(value) > 4096:
        raise TrialOAuthError(f"{label} length is invalid")
    os.environ[reference] = value
    return True


def _vault_passphrase(path: Path, reference: str) -> SecretStr:
    if os.environ.get(reference):
        return SecretStr(os.environ[reference])
    value = getpass.getpass("Trial credential-vault passphrase: ")
    if not path.exists():
        confirmation = getpass.getpass("Confirm new credential-vault passphrase: ")
        if value != confirmation:
            raise TrialOAuthError("credential-vault passphrases do not match")
    return SecretStr(value)


def main() -> int:
    args = _parser().parse_args()
    transient_references: list[str] = []
    try:
        configuration = _read_configuration(args.configuration)
        for reference, label in (
            (
                configuration.oauth.slack_client_secret_reference.variable_name,
                "Slack OAuth client secret",
            ),
            (
                configuration.oauth.notion_client_secret_reference.variable_name,
                "Notion OAuth client secret",
            ),
        ):
            if _prompt_if_absent(reference, label):
                transient_references.append(reference)
        operator_token = os.environ.get(args.operator_token_reference)
        if not operator_token:
            operator_token = secrets.token_urlsafe(32)
        secret_store = TrialSecretStore(
            args.credential_vault,
            passphrase=_vault_passphrase(
                args.credential_vault,
                args.vault_passphrase_reference,
            ),
        )
        oauth = TrialOAuthCoordinator(
            configuration.oauth,
            TrialOAuthStateStore(),
            secret_store,
        )
        application = TrialOnboardingWebApp(
            TrialOnboardingService(configuration, oauth, secret_store),
            public_base_url=configuration.oauth.public_base_url,
            operator_access_token=SecretStr(operator_token),
        )
        server = build_trial_onboarding_server(
            application,
            host=args.host,
            port=args.port,
        )
    except (OSError, ValueError, ValidationError, TrialOAuthError):
        print("trial onboarding configuration failed safely")
        for reference in transient_references:
            os.environ.pop(reference, None)
        return 78
    host, port = server.server_address[:2]
    display_host = f"[{host}]" if ":" in host else host
    print(
        json.dumps(
            {
                "bind": f"http://{display_host}:{port}",
                "operator_bootstrap_url": (
                    f"{configuration.oauth.public_base_url}/?"
                    + urlencode({"access": operator_token})
                ),
                "public_base_url": configuration.oauth.public_base_url,
                "provider_credentials_logged": False,
                "status": "ready",
            },
            sort_keys=True,
            separators=(",", ":"),
        ),
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        for reference in transient_references:
            os.environ.pop(reference, None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
