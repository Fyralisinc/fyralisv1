from __future__ import annotations

import argparse
import json
from pathlib import Path

from fyralis.app.trial_onboarding import TrialOnboardingConfigV1
from fyralis.app.trial_onboarding_oauth import slack_trial_manifest_v1


def main() -> int:
    parser = argparse.ArgumentParser(description="Render token-free trial OAuth provider setup.")
    parser.add_argument("--configuration", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = args.configuration.read_bytes()
        if len(raw) > 1_048_576:
            raise ValueError("configuration exceeded byte bound")
        configuration = TrialOnboardingConfigV1.model_validate_json(raw)
    except (OSError, ValueError):
        print("trial OAuth setup rendering failed safely")
        return 78
    base_url = configuration.oauth.public_base_url
    print(
        json.dumps(
            {
                "notion_redirect_uri": f"{base_url}/oauth/notion/callback",
                "slack_manifest": slack_trial_manifest_v1(base_url),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
