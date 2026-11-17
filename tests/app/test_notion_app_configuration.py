"""Notion app credential configuration and safe OAuth errors, without live providers."""

import json
from typing import cast

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.app.notion_app_credentials import NotionAppCredentialsV1
from fyralis.app.source_onboarding_slack_notion_runtime import (
    SlackNotionSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.trial_onboarding_oauth import (
    NotionOAuthAuthorizationError,
    TrialOAuthCoordinator,
    TrialOAuthError,
    TrialOAuthStateStore,
    TrialSecretStore,
)
from tests.app.test_source_onboarding_slack_notion_runtime import configuration
from tests.connectors.test_source_http import mock_source


@pytest.mark.parametrize("change", ["same-secret", "foreign-namespace", "shared-mount"])
def test_notion_app_target_must_be_a_dedicated_approved_secret(tmp_path, change):
    raw = configuration(tmp_path).model_dump(mode="json")
    app = {
        "secret_target": {
            "namespace": "fyralis",
            "secret_name": "notion-app",
            "secret_key": "credential",
        },
        "secret_mount_root": str(tmp_path / "app"),
        "state_directory": str(tmp_path / "app-state"),
    }
    if change == "same-secret":
        app["secret_target"]["secret_name"] = "notion-token"
        app["secret_target"]["secret_key"] = "different-key-still-same-secret"
    elif change == "foreign-namespace":
        app["secret_target"]["namespace"] = "foreign"
    else:
        app["secret_mount_root"] = str(tmp_path / "notion")
    raw["notion_app"] = app
    with pytest.raises(ValidationError):
        SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(json.dumps(raw))


@pytest.mark.parametrize(
    "status,body",
    [
        (401, b'{"error":"unknown","private":"NEVER-RENDER"}'),
        (401, b"NEVER-RENDER"),
        (401, b'{"error":{"nested":"NEVER-RENDER"}}'),
        (500, b'{"error":"invalid_client","private":"NEVER-RENDER"}'),
    ],
)
def test_unknown_notion_exchange_failures_never_include_provider_body(tmp_path, status, body):
    with mock_source([(status, {}, body)]) as (endpoint, requests):
        config = (
            configuration(tmp_path)
            .oauth_settings("https://trial.example")
            .model_copy(update={"notion_api_origin": endpoint})
        )
        oauth = TrialOAuthCoordinator(
            config,
            TrialOAuthStateStore(token_factory=lambda: "opaque-state"),
            cast(TrialSecretStore, object()),
            resolve_client_secret=lambda _: "NEVER-RENDER-SECRET",
        )
        oauth.begin("notion")
        with pytest.raises(TrialOAuthError) as failed:
            oauth.complete("notion", state="opaque-state", code="synthetic")
        assert "NEVER-RENDER" not in str(failed.value)
        assert len(requests) == 1


def test_notion_app_repr_never_contains_client_secret():
    app = NotionAppCredentialsV1(
        tenant_id="tenant",
        installation_generation=1,
        client_id="21111111-1111-4111-8111-111111111111",
        client_secret=SecretStr("NEVER-RENDER"),
        redirect_uri="https://trial.example/oauth/notion/callback",
    )
    assert "NEVER-RENDER" not in repr(app)
    assert "NEVER-RENDER" not in app.model_dump_json()


def test_app_correction_during_exchange_cannot_stage_old_app_grant(tmp_path, monkeypatch):
    app = NotionAppCredentialsV1(
        tenant_id="tenant",
        installation_generation=1,
        client_id="21111111-1111-4111-8111-111111111111",
        client_secret=SecretStr("original-app"),
        redirect_uri="https://trial.example/oauth/notion/callback",
    )
    current = [app]
    oauth = TrialOAuthCoordinator(
        configuration(tmp_path).oauth_settings("https://trial.example"),
        TrialOAuthStateStore(token_factory=lambda: "opaque-state"),
        cast(TrialSecretStore, object()),
        notion_app=lambda: current[0],
    )
    oauth.begin("notion")

    def exchange(*_):
        current[0] = app.model_copy(update={"client_secret": SecretStr("explicitly-corrected-app")})
        return {
            "token_type": "bearer",
            "access_token": "must-not-stage",
            "refresh_token": "must-not-stage",
            "workspace_id": "workspace-1",
            "bot_id": "bot-1",
        }

    monkeypatch.setattr(oauth, "_post_notion", exchange)
    with pytest.raises(TrialOAuthError, match="changed during authorization"):
        oauth.complete("notion", state="opaque-state", code="old-app-code")


@pytest.mark.parametrize(
    "payload",
    [
        {"error": "invalid_client", "private": "NEVER-RENDER"},
        {"object": "error", "code": "invalid_client", "message": "NEVER-RENDER"},
    ],
)
def test_documented_notion_oauth_error_envelopes_are_actionable(tmp_path, payload):
    with mock_source([(401, {}, json.dumps(payload).encode())]) as (endpoint, _requests):
        config = (
            configuration(tmp_path)
            .oauth_settings("https://trial.example")
            .model_copy(update={"notion_api_origin": endpoint})
        )
        oauth = TrialOAuthCoordinator(
            config,
            TrialOAuthStateStore(token_factory=lambda: "opaque"),
            cast(TrialSecretStore, object()),
            resolve_client_secret=lambda _: "synthetic",
        )
        oauth.begin("notion")
        with pytest.raises(NotionOAuthAuthorizationError) as failed:
            oauth.complete("notion", state="opaque", code="synthetic")
        assert failed.value.code == "invalid_client" and "NEVER-RENDER" not in str(failed.value)
