import json
from datetime import UTC, datetime
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding_jira_http import JiraSourceOnboardingHttpApp
from fyralis.app.source_onboarding_jira_oauth import (
    JIRA_OAUTH_SCOPES,
    JiraOAuthCoordinatorV1,
    JiraOAuthError,
    jira_access_token_from_bundle,
    jira_token_bundle_expiration,
)
from fyralis.foundation import FrozenClock
from tests.connectors.test_source_http import mock_source


def test_jira_oauth_uses_one_fyralis_app_and_preserves_rotating_token_pair() -> None:
    token = "access-secret-never-render"
    refresh = "refresh-secret-never-render"
    responses = [
        (
            200,
            {},
            json.dumps(
                {
                    "access_token": token,
                    "expires_in": 3600,
                    "refresh_token": refresh,
                    "token_type": "Bearer",
                }
            ).encode(),
        ),
        (
            200,
            {},
            json.dumps(
                [
                    {
                        "id": "cloud-123",
                        "name": "Acme Jira",
                        "scopes": ["read:jira-user", "read:jira-work"],
                        "url": "https://acme.atlassian.net",
                    }
                ]
            ).encode(),
        ),
    ]
    with mock_source(responses) as (origin, requests):
        coordinator = JiraOAuthCoordinatorV1(
            public_base_url="https://localhost:8790",
            client_id="fyralis-client",
            resolve_client_secret=lambda: "client-secret",
            token_factory=lambda: "one-use-state",
            authorize_origin=origin,
            api_origin=origin,
        )
        authorization = urlsplit(coordinator.begin())
        query = parse_qs(authorization.query)
        assert query == {
            "audience": ["api.atlassian.com"],
            "client_id": ["fyralis-client"],
            "prompt": ["consent"],
            "redirect_uri": ["https://localhost:8790/oauth/jira/callback"],
            "response_type": ["code"],
            "scope": [" ".join(JIRA_OAUTH_SCOPES)],
            "state": ["one-use-state"],
        }

        grant = coordinator.complete(state="one-use-state", code="provider-code")

    assert grant.sites[0].cloud_id == "cloud-123"
    assert grant.sites[0].site_url == "https://acme.atlassian.net"
    assert jira_access_token_from_bundle(grant.token_bundle).get_secret_value() == token
    assert refresh in grant.token_bundle.get_secret_value()
    assert token not in repr(grant)
    assert requests == [
        ("/oauth/token", None),
        ("/oauth/token/accessible-resources", f"Bearer {token}"),
    ]
    with pytest.raises(JiraOAuthError, match="invalid or already used"):
        coordinator.complete(state="one-use-state", code="replayed-code")


def test_jira_oauth_rejects_grants_without_required_read_scopes() -> None:
    responses = [
        (
            200,
            {},
            b'{"access_token":"a","expires_in":3600,"refresh_token":"r","token_type":"Bearer"}',
        ),
        (
            200,
            {},
            b'[{"id":"cloud-123","name":"Acme","scopes":["read:jira-user"],'
            b'"url":"https://acme.atlassian.net"}]',
        ),
    ]
    with mock_source(responses) as (origin, _):
        coordinator = JiraOAuthCoordinatorV1(
            public_base_url="https://localhost:8790",
            client_id="fyralis-client",
            resolve_client_secret=lambda: "client-secret",
            token_factory=lambda: "scope-state",
            authorize_origin=origin,
            api_origin=origin,
        )
        coordinator.begin()
        with pytest.raises(JiraOAuthError, match="eligible site"):
            coordinator.complete(state="scope-state", code="provider-code")


def test_jira_oauth_refresh_rotates_pair_and_records_absolute_expiration() -> None:
    now = datetime(2026, 11, 8, 5, 0, tzinfo=UTC)
    responses = [
        (
            200,
            {},
            b'{"access_token":"successor-access","expires_in":3600,'
            b'"refresh_token":"successor-refresh","token_type":"Bearer"}',
        )
    ]
    prior = SecretStr(
        '{"access_token":"prior-access","refresh_token":"prior-refresh",'
        '"schema_version":"jira-oauth-token-pair-v1","token_type":"Bearer"}'
    )
    with mock_source(responses) as (origin, requests):
        coordinator = JiraOAuthCoordinatorV1(
            public_base_url="https://localhost:8790",
            client_id="fyralis-client",
            resolve_client_secret=lambda: "client-secret",
            authorize_origin=origin,
            api_origin=origin,
            clock=FrozenClock(now),
        )
        successor = coordinator.refresh(prior)

    assert jira_access_token_from_bundle(successor).get_secret_value() == "successor-access"
    assert jira_token_bundle_expiration(successor, now) == now.replace(hour=6)
    assert "successor-refresh" in successor.get_secret_value()
    assert requests == [("/oauth/token", None)]


def test_jira_http_exposes_oauth_without_customer_credentials() -> None:
    class Bridge:
        lifecycle = SimpleNamespace(snapshot=SimpleNamespace(state=SourceConnectionStateV1.SETUP))

        def begin_oauth(self, *, installation_generation: int) -> str:
            assert installation_generation == 4
            return "https://auth.atlassian.com/authorize?state=opaque"

    app = JiraSourceOnboardingHttpApp(Bridge(), installation_generation=4)  # type: ignore[arg-type]
    page = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    body = page.body.decode()
    assert page.status == 200
    assert "Continue with Atlassian" in body
    assert "site_url" not in body
    assert "account_email" not in body
    assert "api_token" not in body

    started = app.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf")
    assert started.status == 303
    assert started.headers["Location"].startswith("https://auth.atlassian.com/authorize?")
    assert app.allows_unauthenticated("GET", "/oauth/callback?state=x&code=y")
    assert not app.allows_unauthenticated("POST", "/oauth/callback")
