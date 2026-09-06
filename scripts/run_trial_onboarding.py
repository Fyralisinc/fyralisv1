from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from pydantic import SecretStr, ValidationError

from fyralis.app.trial_onboarding import TrialOnboardingConfigV1, TrialOnboardingService
from fyralis.app.trial_onboarding_http import (
    TrialOnboardingWebApp,
    build_trial_onboarding_server,
)
from fyralis.app.trial_onboarding_oauth import (
    TrialOAuthCoordinator,
    TrialOAuthStateStore,
    TrialSecretStore,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the disposable loopback-only Slack/Notion trial onboarding service."
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--secret-store", type=Path, required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--operator-token-reference",
        default="FYRALIS_TRIAL_OPERATOR_ACCESS_TOKEN",
    )
    return parser


def _read_configuration(path: Path) -> TrialOnboardingConfigV1:
    raw = path.read_bytes()
    if len(raw) > 1_048_576:
        raise ValueError("trial onboarding configuration exceeded byte bound")
    return TrialOnboardingConfigV1.model_validate_json(raw)


def main() -> int:
    args = _parser().parse_args()
    try:
        configuration = _read_configuration(args.configuration)
        operator_token = os.environ.get(args.operator_token_reference)
        if not operator_token:
            raise ValueError("operator access-token reference is not available")
        secret_store = TrialSecretStore(args.secret_store)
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
    except (OSError, ValueError, ValidationError):
        print("trial onboarding configuration failed safely")
        return 78
    host, port = server.server_address[:2]
    display_host = f"[{host}]" if ":" in host else host
    print(
        json.dumps(
            {
                "bind": f"http://{display_host}:{port}",
                "public_base_url": configuration.oauth.public_base_url,
                "secrets_logged": False,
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
