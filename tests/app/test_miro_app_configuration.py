"""Closed Miro app profile needs no legacy credential placeholder or manual provider IDs."""

import json
import traceback
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.app.miro_app_credentials import MiroAppCredentialsV1
from fyralis.app.source_onboarding_machine_runtime import MiroSourceOnboardingRuntimeConfigV1
from fyralis.app.source_onboarding_miro_oauth import MiroOAuthCoordinatorV1, MiroOAuthError


def config_values(tmp_path):
    return dict(
        source_instance_id="miro:source",
        connector_installation_id="miro-connector",
        installation_generation=3,
        canary_item_limit=10,
        secret_namespace="fyralis",
        secret_name="miro-token",
        secret_mount_root=tmp_path / "token",
        artifact_directory=tmp_path / "artifacts",
        native_credential_reference="secret-ref:miro/token",
        run_id="core",
        required_compartments=["company"],
        oauth_app={
            "secret_target": {
                "namespace": "fyralis",
                "secret_name": "miro-app",
                "secret_key": "credential",
            },
            "secret_mount_root": tmp_path / "app",
            "state_directory": tmp_path / "app-state",
        },
    )


def parse(raw):
    return MiroSourceOnboardingRuntimeConfigV1.model_validate_json(json.dumps(raw, default=str))


def test_first_install_profile_requires_no_legacy_pair(tmp_path):
    value = parse(config_values(tmp_path))
    assert value.oauth_app is not None
    assert value.oauth_client_id is None and value.oauth_client_secret_reference is None
    raw = config_values(tmp_path)
    raw.pop("oauth_app")
    with pytest.raises(ValidationError):
        parse(raw)
    fixed = parse(
        {
            **raw,
            "oauth_client_id": "legacy-client",
            "oauth_client_secret_reference": {"variable_name": "MIRO_CLIENT_SECRET"},
        }
    )
    assert fixed.oauth_app is None


@pytest.mark.parametrize(
    "fault", ["token-secret", "foreign-namespace", "same-mount", "small-bound"]
)
def test_invalid_profile_requires_explicit_configuration_correction(tmp_path, fault):
    raw = config_values(tmp_path)
    if fault == "token-secret":
        raw["oauth_app"]["secret_target"]["secret_name"] = "miro-token"
        raw["oauth_app"]["secret_target"]["secret_key"] = "different-key"
    elif fault == "foreign-namespace":
        raw["oauth_app"]["secret_target"]["namespace"] = "foreign"
    elif fault == "same-mount":
        raw["oauth_app"]["secret_mount_root"] = tmp_path / "token"
    else:
        raw["canary_item_limit"] = 9
    with pytest.raises(ValidationError):
        parse(raw)
    assert parse(config_values(tmp_path)).canary_item_limit == 10


def app():
    return MiroAppCredentialsV1(
        tenant_id="tenant",
        source_instance_id="miro:source",
        connector_installation_id="miro-connector",
        installation_generation=3,
        client_id="app-client",
        client_secret=SecretStr("NEVER-RENDER-SECRET"),
        redirect_uri="https://trial.example/oauth/miro/callback",
    )


@pytest.mark.parametrize("change", ["pair", "native-team"])
def test_app_or_native_team_changed_during_exchange_cannot_return_old_grant(change):
    original = app()
    current = [original]
    calls = []
    oauth = MiroOAuthCoordinatorV1(
        public_base_url="https://trial.example", app_credentials=lambda: current[0]
    )
    nonce = parse_qs(urlsplit(oauth.begin()).query)["state"][0]

    def exchange(*_, **__):
        calls.append(True)
        current[0] = original.model_copy(
            update={"client_secret": SecretStr("new-secret")}
            if change == "pair"
            else {"expected_team_id": "team-1"}
        )
        return {
            "access_token": "must-not-stage",
            "refresh_token": "must-not-stage",
            "expires_in": 3600,
            "team_id": "team-other",
            "user_id": "user-1",
            "token_type": "bearer",
        }

    oauth._token_request = exchange
    with pytest.raises(MiroOAuthError, match=r"changed|reviewed Miro team"):
        oauth.complete(
            state=nonce,
            code="synthetic",
            callback_client_id="app-client",
            callback_team_id=None,
            callback_user_id=None,
        )
    with pytest.raises(MiroOAuthError, match="invalid"):
        oauth.complete(
            state=nonce,
            code="replay",
            callback_client_id="app-client",
            callback_team_id=None,
            callback_user_id=None,
        )
    assert calls == [True]


def test_transport_trace_does_not_include_provider_url_secret_or_body():
    oauth = MiroOAuthCoordinatorV1(public_base_url="https://trial.example", app_credentials=app)

    def fail(*_, **__):
        raise URLError("NEVER-RENDER-SECRET")

    oauth._opener.open = fail
    with pytest.raises(MiroOAuthError) as failed:
        oauth._token_request(
            "https://api.miro.com/v1/oauth/token", {"client_secret": "NEVER-RENDER-SECRET"}
        )
    assert "NEVER-RENDER" not in "".join(traceback.format_exception(failed.value))
