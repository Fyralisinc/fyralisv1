"""Exact Notion revoke endpoint and terminal discovery feedback with synthetic HTTP."""

import base64
import json
from urllib.request import build_opener

import pytest
from pydantic import SecretStr

from fyralis.app.trial_onboarding_oauth import (
    TrialOAuthCoordinator,
    TrialOAuthError,
    TrialOAuthStateStore,
)
from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.notion import NotionDiscoveryClientV1, NotionDiscoveryConfigV1
from fyralis.connectors.notion.discovery import NotionDiscoveryAuthenticationError
from tests.app.test_trial_onboarding_oauth import secret_store, settings
from tests.connectors.test_source_http import mock_source


def test_notion_revoke_uses_exact_current_token_and_app_basic_auth(tmp_path):
    bodies = []

    class RecordingOpener:
        def open(self, request, *, timeout):
            bodies.append((request.data, request.get_header("Notion-version")))
            return build_opener().open(request, timeout=timeout)

    with mock_source([(200, {}, b'{"request_id":"synthetic-receipt"}')]) as (origin, requests):
        oauth = TrialOAuthCoordinator(
            settings(origin),
            TrialOAuthStateStore(),
            secret_store(tmp_path / "unused"),
            resolve_client_secret=lambda _: "synthetic-app-secret",
        )
        oauth._opener = RecordingOpener()
        oauth.revoke_notion(SecretStr("exact-current-access"))
    assert requests == [
        (
            "/v1/oauth/revoke",
            "Basic " + base64.b64encode(b"notion-client-id:synthetic-app-secret").decode(),
        )
    ]
    assert json.loads(bodies[0][0]) == {"token": "exact-current-access"}
    assert bodies[0][1] == "2025-09-03"


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (401, b'{"message":"private-provider-body"}'),
        (200, b'{"error":"private-provider-body"}'),
        (200, b"{}"),
    ],
)
def test_notion_revoke_denial_does_not_claim_disconnect_or_echo_body(tmp_path, status, body):
    with mock_source([(status, {}, body)]) as (origin, requests):
        oauth = TrialOAuthCoordinator(
            settings(origin),
            TrialOAuthStateStore(),
            secret_store(tmp_path / "unused"),
            resolve_client_secret=lambda _: "synthetic-app-secret",
        )
        with pytest.raises(TrialOAuthError) as failure:
            oauth.revoke_notion(SecretStr("exact-current-access"))
        assert "private-provider-body" not in str(failure.value)
        assert "exact-current-access" not in str(failure.value)
    assert len(requests) == 1


def test_notion_discovery_terminal_denial_is_typed_and_redacted():
    with mock_source([(401, {}, b'{"message":"private-provider-body"}')]) as (origin, requests):
        client = NotionDiscoveryClientV1(
            NotionDiscoveryConfigV1(
                base_url=origin, notion_version="2022-06-28", http_limits=SourceHttpLimitsV1()
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-access")),
        )
        with pytest.raises(NotionDiscoveryAuthenticationError, match="reconnect") as failure:
            client.discover()
    assert len(requests) == 1 and "private-provider-body" not in str(failure.value)


def test_missing_oauth_bot_has_no_custody_then_fresh_callback_preserves_verified_identity(tmp_path):
    from fyralis.app.trial_onboarding_oauth import NOTION_TOKEN_VARIABLE

    grant = {
        "access_token": "synthetic-access",
        "refresh_token": "synthetic-refresh",
        "token_type": "bearer",
        "workspace_id": "workspace-reviewed",
    }
    with mock_source(
        [
            (200, {}, json.dumps(grant).encode()),
            (200, {}, json.dumps({**grant, "bot_id": "bot-reviewed"}).encode()),
        ]
    ) as (origin, requests):
        store = secret_store(tmp_path / "vault")
        oauth = TrialOAuthCoordinator(
            settings(origin),
            TrialOAuthStateStore(),
            store,
            resolve_client_secret=lambda _: "synthetic-app-secret",
        )
        from urllib.parse import parse_qs, urlsplit

        state = parse_qs(urlsplit(oauth.begin("notion")).query)["state"][0]
        with pytest.raises(TrialOAuthError, match="bot ID"):
            oauth.complete("notion", state=state, code="mistaken")
        assert store.variable_names() == ()
        with pytest.raises(TrialOAuthError):
            oauth.complete("notion", state=state, code="mistaken")
        corrected = parse_qs(urlsplit(oauth.begin("notion")).query)["state"][0]
        connection = oauth.complete("notion", state=corrected, code="corrected")
        assert connection.external_user_id is None  # A provider bot is never an employee subject.
        assert secret_store(tmp_path / "vault").notion_identity() == (
            "workspace-reviewed",
            "bot-reviewed",
        )
        assert (
            secret_store(tmp_path / "vault").resolve(NOTION_TOKEN_VARIABLE).get_secret_value()
            == "synthetic-access"
        )
    assert len(requests) == 2


@pytest.mark.parametrize("changed", [None, "workspace_id", "bot_id"])
def test_notion_refresh_preserves_oauth_identity_and_rejects_changed_realm_or_bot(
    tmp_path, changed
):
    from fyralis.app.trial_onboarding_oauth import (
        notion_identity_from_bundle_v1,
        notion_token_bundle_v1,
    )

    response = {
        "access_token": "successor-access",
        "refresh_token": "successor-refresh",
        "token_type": "bearer",
    }
    if changed is not None:
        response[changed] = "foreign"
    with mock_source([(200, {}, json.dumps(response).encode())]) as (origin, requests):
        oauth = TrialOAuthCoordinator(
            settings(origin),
            TrialOAuthStateStore(),
            secret_store(tmp_path / "unused"),
            resolve_client_secret=lambda _: "synthetic-app-secret",
        )
        bundle = notion_token_bundle_v1(
            "prior-access",
            "prior-refresh",
            workspace_id="workspace-reviewed",
            bot_id="bot-reviewed",
        )
        if changed is None:
            assert notion_identity_from_bundle_v1(oauth.refresh(bundle)) == (
                "workspace-reviewed",
                "bot-reviewed",
            )
        else:
            with pytest.raises(TrialOAuthError, match="identity differs"):
                oauth.refresh(bundle)
    assert len(requests) == 1
