"""One-shot Slack app registration; configuration tokens never enter durable custody."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, OpenerDirector, ProxyHandler, Request, build_opener

from pydantic import SecretStr

from fyralis.app.slack_app_credentials import SlackAppConfigurationError
from fyralis.app.trial_onboarding_oauth import slack_trial_manifest_v1


class SlackAppCreationRejected(SlackAppConfigurationError):
    """Only a documented pre-creation rejection permits correction and retry."""


@dataclass(frozen=True)
class SlackCreatedApp:
    app_id: str
    client_id: str
    client_secret: SecretStr = field(repr=False)
    signing_secret: SecretStr = field(repr=False)


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


def create_slack_app(
    configuration_token: SecretStr,
    *,
    origin: str,
    app_name: str = "Fyralis",
    opener: OpenerDirector | None = None,
) -> SlackCreatedApp:
    token = configuration_token.get_secret_value()
    if not token or len(token) > 4096 or any(ord(c) < 33 or ord(c) > 126 for c in token):
        raise SlackAppCreationRejected(
            "Enter the workspace's current app configuration access token."
        )
    if not app_name or len(app_name) > 35 or any(ord(c) < 32 for c in app_name):
        raise SlackAppCreationRejected("The generated app name needs review before creation.")
    manifest = slack_trial_manifest_v1(origin)
    display = manifest["display_information"]
    assert isinstance(display, dict)
    manifest["display_information"] = {**display, "name": app_name}
    request = Request(
        "https://slack.com/api/apps.manifest.create",
        data=json.dumps({"manifest": json.dumps(manifest)}).encode(),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    client = opener or build_opener(ProxyHandler({}), _NoRedirects())
    try:
        with client.open(request, timeout=30) as response:
            raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError

        def unique(pairs):  # type: ignore[no-untyped-def]
            value = {}
            for k, v in pairs:
                if k in value:
                    raise ValueError
                value[k] = v
            return value

        value = json.loads(raw, object_pairs_hook=unique)
        if not isinstance(value, dict):
            raise ValueError
        rejections = {
            "invalid_auth": "Use an app configuration access token, not a bot or OAuth token.",
            "token_expired": "Generate a new configuration access token for this workspace.",
            "not_authed": "Supply the workspace's app configuration access token.",
            "missing_scope": "This token cannot create apps; use an app configuration token.",
            "invalid_manifest": "Review the generated manifest or use the manual creation option.",
        }
        code = value.get("error")
        if value.get("ok") is False and isinstance(code, str) and code in rejections:
            raise SlackAppCreationRejected(
                "Slack rejected the request before creation. " + rejections[code]
            )
        credentials = value.get("credentials")
        if value.get("ok") is not True or not isinstance(credentials, dict):
            raise ValueError
        app_id = value.get("app_id")
        import re

        if not isinstance(app_id, str) or re.fullmatch(r"A[A-Z0-9]{1,63}", app_id) is None:
            raise ValueError
        fields = [credentials.get(k) for k in ["client_id", "client_secret", "signing_secret"]]
        if any(not isinstance(v, str) or not v or len(v) > 4096 for v in fields):
            raise ValueError
        return SlackCreatedApp(
            app_id, str(fields[0]), SecretStr(str(fields[1])), SecretStr(str(fields[2]))
        )
    except SlackAppCreationRejected:
        raise
    except (HTTPError, URLError, OSError, ValueError, TypeError):
        raise SlackAppConfigurationError(
            "Slack app creation could not be confirmed. Do not create another app yet. "
            "Check Your Apps in Slack, then reconcile this attempt below."
        ) from None
