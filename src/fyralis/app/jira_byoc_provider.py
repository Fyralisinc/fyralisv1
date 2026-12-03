"""Official Atlassian exchange/refresh adapter; lives only inside the authorization service."""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from pydantic import SecretStr

from fyralis.app.source_onboarding_jira_oauth import (
    JIRA_OAUTH_SCOPES,
    JiraOAuthCoordinatorV1,
    jira_access_token_from_bundle,
    jira_token_bundle_expiration,
)
from fyralis.foundation import SystemClock


class AtlassianJiraBrokerProvider:
    def __init__(self, *, origin: str, client_id: str, client_secret: SecretStr) -> None:
        self._origin, self._client_id = origin.rstrip("/"), client_id
        self._clock = SystemClock()
        self._oauth = JiraOAuthCoordinatorV1(
            public_base_url=origin,
            client_id=client_id,
            resolve_client_secret=client_secret.get_secret_value,
            clock=self._clock,
        )

    def authorization_url(self, state: str) -> str:
        return "https://auth.atlassian.com/authorize?" + urlencode(
            {
                "audience": "api.atlassian.com",
                "client_id": self._client_id,
                "prompt": "consent",
                "redirect_uri": self._origin + "/oauth/jira/callback",
                "response_type": "code",
                "scope": " ".join(JIRA_OAUTH_SCOPES),
                "state": state,
            }
        )

    def exchange(self, code: str) -> dict[str, Any]:
        # The broker has durably consumed/validated the actual provider state already. Reuse
        # the native wire exchange and validation behind its own one-use internal state.
        internal = parse_qs(urlsplit(self._oauth.begin()).query)["state"][0]
        grant = self._oauth.complete(state=internal, code=code)
        return self._result(grant.token_bundle)

    def refresh(self, bundle: str) -> dict[str, Any]:
        return self._result(self._oauth.refresh(SecretStr(bundle)))

    def _result(self, bundle: SecretStr) -> dict[str, Any]:
        sites = self._oauth.discover_sites(bundle)
        token = jira_access_token_from_bundle(bundle).get_secret_value()
        # Identity metadata only: the broker never requests issues, comments or attachments.
        profile = self._oauth._json_request(
            "https://api.atlassian.com/ex/jira/"
            + quote(sites[0].cloud_id, safe="")
            + "/rest/api/3/myself",
            method="GET",
            bearer=token,
        )
        account = profile.get("accountId")
        if not isinstance(account, str) or not account:
            raise ValueError("Jira account identity unavailable")
        return {
            "account_id": account,
            "provider_bundle": bundle.get_secret_value(),
            "access_token": token,
            "expires_at": jira_token_bundle_expiration(bundle, self._clock.now()).timestamp(),
            "sites": [
                {"cloud_id": s.cloud_id, "name": s.name, "site_url": s.site_url} for s in sites
            ],
        }
