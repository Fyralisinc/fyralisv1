"""Render a named tunnel's remote ingress configuration. Performs no provider requests."""

from __future__ import annotations

import argparse
import json
import re


def tunnel_config(hostname: str) -> dict[str, object]:
    if (
        len(hostname) > 253
        or hostname != hostname.lower()
        or "." not in hostname
        or hostname.endswith(".trycloudflare.com")
        or any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", p)
            for p in hostname.split(".")
        )
    ):
        raise ValueError("provide the exact owned DNS hostname, without scheme, wildcard or path")
    return {
        "config": {
            "ingress": [
                {
                    "hostname": hostname,
                    "path": "^/webhooks/github$",
                    "service": "http://github-webhook.fyralis-github.svc.cluster.local:8788",
                },
                {
                    "hostname": hostname,
                    "service": "https://github-onboarding.fyralis-github.svc.cluster.local:8443",
                    "originRequest": {
                        "originServerName": "localhost",
                        "caPool": "/etc/cloudflared/origin-ca/tls.crt",
                        "noTLSVerify": False,
                    },
                },
                {"service": "http_status:404"},
            ]
        }
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hostname", required=True)
    args = parser.parse_args()
    print(json.dumps(tunnel_config(args.hostname), indent=2))


if __name__ == "__main__":
    main()
