from __future__ import annotations

import argparse
import os
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import SecretStr

from fyralis.app.slack_mcp_onboarding import (
    SlackMcpOnboardingService,
    SlackMcpOnboardingSettingsV1,
)
from fyralis.app.slack_mcp_onboarding_http import (
    SlackMcpOnboardingHttpApp,
    build_slack_mcp_onboarding_server,
)
from fyralis.app.trial_onboarding_oauth import TrialSecretStore
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.foundation import TenantId


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the disposable tenant-facing Slack MCP OAuth demo"
    )
    parser.add_argument("--tenant", default="tenant-slack-mcp-demo")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument(
        "--vault",
        type=Path,
        default=Path("/tmp/fyralis-slack-mcp-demo/credentials.gpg"),
    )
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    client_id = _required("FYRALIS_SLACK_CLIENT_ID")
    _required("FYRALIS_SLACK_CLIENT_SECRET")
    passphrase = _required("FYRALIS_SLACK_MCP_DEMO_VAULT_PASSPHRASE")
    public_base_url = os.environ.get(
        "FYRALIS_SLACK_MCP_DEMO_PUBLIC_BASE_URL", f"http://127.0.0.1:{args.port}"
    )
    parsed = urlsplit(public_base_url)
    if parsed.scheme == "http" and parsed.port != args.port:
        parser.error("public base URL port must match --port")
    handoff = args.vault.parent / "slack-mcp-ingestion.json"
    settings = SlackMcpOnboardingSettingsV1(
        tenant_id=TenantId(args.tenant),
        public_base_url=public_base_url,
        slack_client_id=client_id,
        slack_client_secret_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_SLACK_CLIENT_SECRET"
        ),
        vault_path=args.vault,
        handoff_configuration_path=handoff,
    )
    vault = TrialSecretStore(args.vault, passphrase=SecretStr(passphrase))
    service = SlackMcpOnboardingService(settings, vault)
    server = build_slack_mcp_onboarding_server(
        SlackMcpOnboardingHttpApp(service), host="127.0.0.1", port=args.port
    )
    print(f"Slack MCP onboarding demo: {public_base_url}")
    print(f"Register this exact Slack redirect URL: {public_base_url}/oauth/slack/callback")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"set {name}")
    return value


if __name__ == "__main__":
    main()
