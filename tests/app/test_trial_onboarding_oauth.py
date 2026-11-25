import json
import stat
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.app.trial_onboarding_oauth import (
    NOTION_REFRESH_TOKEN_VARIABLE,
    NOTION_TOKEN_VARIABLE,
    SLACK_REQUIRED_USER_SCOPES,
    SLACK_TOKEN_VARIABLE,
    TrialOAuthCoordinator,
    TrialOAuthError,
    TrialOAuthSettingsV1,
    TrialOAuthStateStore,
    TrialSecretStore,
    notion_token_bundle_v1,
    slack_access_token_from_bundle,
    slack_trial_manifest_v1,
)
from fyralis.connectors import EnvironmentSecretReferenceV1
from fyralis.foundation import FrozenClock
from tests.connectors.test_source_http import mock_source

VAULT_PASSPHRASE = SecretStr("synthetic-vault-passphrase-for-tests")
ROOT = Path(__file__).parents[2]


def secret_store(path: Path) -> TrialSecretStore:
    return TrialSecretStore(path, passphrase=VAULT_PASSPHRASE)


def test_secret_store_accepts_large_bounded_oauth_tokens(tmp_path: Path) -> None:
    store = secret_store(tmp_path / "vault.gpg")
    token = "t" * 12_000

    store.put("FYRALIS_TEST_LARGE_OAUTH_TOKEN", SecretStr(token))

    assert store.resolve("FYRALIS_TEST_LARGE_OAUTH_TOKEN").get_secret_value() == token


def settings(base_url: str) -> TrialOAuthSettingsV1:
    return TrialOAuthSettingsV1(
        public_base_url="https://trial.example",
        slack_authorize_origin="https://slack.com",
        slack_api_origin=base_url,
        slack_client_id="slack-client-id",
        slack_client_secret_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_SLACK_CLIENT_SECRET"
        ),
        notion_authorize_origin="https://api.notion.com",
        notion_api_origin=base_url,
        notion_client_id="notion-client-id",
        notion_client_secret_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_NOTION_CLIENT_SECRET"
        ),
        state_ttl_seconds=600,
    )


def test_oauth_state_is_provider_bound_expiring_and_single_use() -> None:
    now = datetime(2026, 9, 6, tzinfo=UTC)
    clock = FrozenClock(now)
    states = TrialOAuthStateStore(clock=clock, token_factory=lambda: "state-one")

    state = states.issue("slack", ttl=timedelta(minutes=10))
    with pytest.raises(TrialOAuthError, match="provider"):
        states.consume("notion", state)
    states.consume("slack", state)
    with pytest.raises(TrialOAuthError, match="invalid or already used"):
        states.consume("slack", state)
    with pytest.raises(TrialOAuthError, match="unique"):
        states.issue("slack", ttl=timedelta(minutes=10))

    expired = TrialOAuthStateStore(clock=clock, token_factory=lambda: "state-expired")
    token = expired.issue("notion", ttl=timedelta(seconds=-1))
    with pytest.raises(TrialOAuthError, match="expired"):
        expired.consume("notion", token)


def test_slack_oauth_requests_user_scopes_and_stores_only_user_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    response = json.dumps(
        {
            "ok": True,
            "team": {"id": "T-ACME", "name": "Acme"},
            "authed_user": {
                "id": "U-CONSENTING",
                "scope": ",".join(SLACK_REQUIRED_USER_SCOPES),
                "access_token": "xoxp-synthetic-user-token",
                "refresh_token": "xoxe-synthetic-refresh-token",
                "expires_in": 43200,
            },
            "access_token": "xoxb-synthetic-bot-token",
        }
    ).encode()
    monkeypatch.setenv("FYRALIS_SLACK_CLIENT_SECRET", "synthetic-client-secret")
    with mock_source([(200, {}, response)]) as (base_url, requests):
        coordinator = TrialOAuthCoordinator(
            settings(base_url),
            TrialOAuthStateStore(token_factory=lambda: "slack-state"),
            secret_store(tmp_path / "credentials.gpg"),
        )
        authorization = coordinator.begin("slack")
        result = coordinator.complete("slack", state="slack-state", code="temporary-code")

    assert authorization.startswith("https://slack.com/oauth/v2/authorize?")
    assert "user_scope=" in authorization
    assert "scope=" not in authorization.replace("user_scope=", "")
    assert result.external_installation_id == "T-ACME"
    assert result.external_user_id == "U-CONSENTING"
    assert result.token_variable_name == SLACK_TOKEN_VARIABLE
    assert result.granted_scopes == tuple(sorted(SLACK_REQUIRED_USER_SCOPES))
    assert requests == [("/api/oauth.v2.access", None)]
    raw_vault = (tmp_path / "credentials.gpg").read_bytes()
    assert b"xoxp-synthetic-user-token" not in raw_vault
    assert b"xoxb-synthetic-bot-token" not in raw_vault
    stored = json.loads(
        secret_store(tmp_path / "credentials.gpg").resolve(SLACK_TOKEN_VARIABLE).get_secret_value()
    )
    assert stored["access_token"] == "xoxp-synthetic-user-token"
    assert stored["refresh_token"] == "xoxe-synthetic-refresh-token"
    assert stored["schema_version"] == "slack-oauth-user-token-bundle-v1"
    assert "synthetic-client-secret" not in result.model_dump_json()


def test_notion_oauth_exchanges_code_and_private_store_is_collision_safe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    response = json.dumps(
        {
            "access_token": "ntn_synthetic_access_token",
            "refresh_token": "nrt_synthetic_refresh_token",
            "token_type": "bearer",
            "workspace_id": "workspace-1",
            "workspace_name": "Acme",
            "bot_id": "bot-1",
        }
    ).encode()
    monkeypatch.setenv("FYRALIS_NOTION_CLIENT_SECRET", "synthetic-notion-secret")
    path = tmp_path / "protected" / "credentials.gpg"
    with mock_source([(200, {}, response)]) as (base_url, _):
        coordinator = TrialOAuthCoordinator(
            settings(base_url),
            TrialOAuthStateStore(token_factory=lambda: "notion-state"),
            secret_store(path),
        )
        authorization = coordinator.begin("notion")
        result = coordinator.complete("notion", state="notion-state", code="temporary-code")

    assert authorization.startswith("https://api.notion.com/v1/oauth/authorize?")
    assert result.external_installation_id == "workspace-1"
    assert result.external_user_id is None
    assert result.token_variable_name == NOTION_TOKEN_VARIABLE
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    store = secret_store(path)
    assert store.resolve(NOTION_TOKEN_VARIABLE).get_secret_value() == "ntn_synthetic_access_token"
    assert (
        store.resolve(NOTION_REFRESH_TOKEN_VARIABLE).get_secret_value()
        == "nrt_synthetic_refresh_token"
    )
    store.put_notion_tokens(
        SecretStr("ntn_synthetic_access_token"),
        SecretStr("nrt_synthetic_refresh_token"),
        workspace_id="workspace-1",
        bot_id="bot-1",
    )
    with pytest.raises(TrialOAuthError, match="different token"):
        store.put(NOTION_TOKEN_VARIABLE, SecretStr("different"))
    assert b"ntn_synthetic_access_token" not in path.read_bytes()
    with pytest.raises(TrialOAuthError, match="could not be decrypted"):
        TrialSecretStore(
            path,
            passphrase=SecretStr("wrong-synthetic-passphrase"),
        ).resolve(NOTION_TOKEN_VARIABLE)


def test_slack_file_scope_rejection_allows_explicit_fresh_authorization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FYRALIS_SLACK_CLIENT_SECRET", "synthetic-client-secret")
    granted = set(SLACK_REQUIRED_USER_SCOPES) - {"files:read"}

    def response(scopes: set[str]) -> bytes:
        return json.dumps(
            {
                "ok": True,
                "team": {"id": "T-ACME"},
                "authed_user": {
                    "id": "U-ADMIN",
                    "scope": ",".join(sorted(scopes)),
                    "access_token": "xoxp-synthetic-user-token",
                    "refresh_token": "xoxe-synthetic-refresh-token",
                    "expires_in": 43200,
                },
            }
        ).encode()

    path = tmp_path / "credentials.gpg"
    tokens = iter(("original-state", "corrected-state"))
    with mock_source(
        [(200, {}, response(granted)), (200, {}, response(granted | {"files:read"}))]
    ) as (base_url, requests):
        coordinator = TrialOAuthCoordinator(
            settings(base_url),
            TrialOAuthStateStore(token_factory=lambda: next(tokens)),
            secret_store(path),
        )
        authorization = coordinator.begin("slack")
        assert "files%3Aread" in authorization
        with pytest.raises(TrialOAuthError, match=r"files:read.*start a new authorization"):
            coordinator.complete("slack", state="original-state", code="original-code")
        assert not path.exists()
        with pytest.raises(TrialOAuthError, match="invalid or already used"):
            coordinator.complete("slack", state="original-state", code="original-code")

        coordinator.begin("slack")
        corrected = coordinator.complete("slack", state="corrected-state", code="corrected-code")

    assert corrected.external_installation_id == "T-ACME"
    assert "files:read" in corrected.granted_scopes
    assert (
        slack_access_token_from_bundle(
            secret_store(path).resolve(SLACK_TOKEN_VARIABLE)
        ).get_secret_value()
        == "xoxp-synthetic-user-token"
    )
    assert len(requests) == 2


def test_slack_and_notion_refresh_rotate_both_token_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FYRALIS_SLACK_CLIENT_SECRET", "slack-secret")
    monkeypatch.setenv("FYRALIS_NOTION_CLIENT_SECRET", "notion-secret")
    slack_exchange = {
        "ok": True,
        "team": {"id": "T-ACME"},
        "authed_user": {
            "id": "U-ADMIN",
            "scope": ",".join(SLACK_REQUIRED_USER_SCOPES),
            "access_token": "slack-access-1",
            "refresh_token": "slack-refresh-1",
            "expires_in": 3600,
        },
    }
    slack_refresh = {
        "ok": True,
        "authed_user": {
            "access_token": "slack-access-2",
            "refresh_token": "slack-refresh-2",
            "expires_in": 3600,
        },
    }
    with mock_source(
        [
            (200, {}, json.dumps(slack_exchange).encode()),
            (200, {}, json.dumps(slack_refresh).encode()),
        ]
    ) as (base_url, _):
        store = secret_store(tmp_path / "slack.gpg")
        coordinator = TrialOAuthCoordinator(
            settings(base_url),
            TrialOAuthStateStore(token_factory=lambda: "state"),
            store,
        )
        coordinator.begin("slack")
        coordinator.complete("slack", state="state", code="code")
        successor = coordinator.refresh(store.resolve(SLACK_TOKEN_VARIABLE))
    assert slack_access_token_from_bundle(successor).get_secret_value() == "slack-access-2"
    assert json.loads(successor.get_secret_value())["refresh_token"] == "slack-refresh-2"

    notion_refresh = {
        "access_token": "notion-access-2",
        "refresh_token": "notion-refresh-2",
        "token_type": "bearer",
    }
    with mock_source([(200, {}, json.dumps(notion_refresh).encode())]) as (base_url, _):
        coordinator = TrialOAuthCoordinator(
            settings(base_url), TrialOAuthStateStore(), secret_store(tmp_path / "notion.gpg")
        )
        successor = coordinator.refresh(
            notion_token_bundle_v1("notion-access-1", "notion-refresh-1")
        )
    assert json.loads(successor.get_secret_value()) == {
        "access_token": "notion-access-2",
        "refresh_token": "notion-refresh-2",
        "schema_version": "notion-oauth-token-pair-v1",
    }


def test_slack_uninstall_uses_current_token_and_app_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FYRALIS_SLACK_CLIENT_SECRET", "slack-secret")
    coordinator = TrialOAuthCoordinator(
        settings("https://slack.example"),
        TrialOAuthStateStore(),
        secret_store(tmp_path / "vault.gpg"),
    )
    requests = []

    class RecordingOpener:
        def open(self, request, *, timeout):  # type: ignore[no-untyped-def]
            requests.append(request)
            return BytesIO(b'{"ok":true}')

    coordinator._opener = RecordingOpener()  # type: ignore[assignment]
    coordinator.uninstall_slack(SecretStr("slack-access"))

    assert len(requests) == 1
    request = requests[0]
    assert request.full_url == "https://slack.example/api/apps.uninstall"
    assert parse_qs(request.data.decode()) == {
        "client_id": ["slack-client-id"],
        "client_secret": ["slack-secret"],
    }
    assert request.get_header("Authorization") == "Bearer slack-access"
    assert b"slack-access" not in request.data


def test_slack_uninstall_does_not_treat_an_ambiguous_revoked_token_as_completion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FYRALIS_SLACK_CLIENT_SECRET", "slack-secret")
    response = b'{"ok":false,"error":"token_revoked"}'
    with mock_source([(200, {}, response)]) as (base_url, _requests):
        coordinator = TrialOAuthCoordinator(
            settings(base_url), TrialOAuthStateStore(), secret_store(tmp_path / "vault.gpg")
        )
        with pytest.raises(TrialOAuthError, match="rejected"):
            coordinator.uninstall_slack(SecretStr("slack-access"))


def test_oauth_rejects_missing_scope_and_denial_without_storing_provider_body(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FYRALIS_SLACK_CLIENT_SECRET", "synthetic-client-secret")
    insufficient = json.dumps(
        {
            "ok": True,
            "team": {"id": "T-ACME"},
            "authed_user": {
                "id": "U-1",
                "scope": "channels:read",
                "access_token": "xoxp-do-not-store",
                "refresh_token": "xoxe-do-not-store",
                "expires_in": 43200,
            },
        }
    ).encode()
    path = tmp_path / "credentials.gpg"
    with mock_source([(200, {}, insufficient)]) as (base_url, _):
        coordinator = TrialOAuthCoordinator(
            settings(base_url),
            TrialOAuthStateStore(token_factory=lambda: "state"),
            secret_store(path),
        )
        coordinator.begin("slack")
        with pytest.raises(TrialOAuthError, match="required user scopes") as caught:
            coordinator.complete("slack", state="state", code="code")
    assert not path.exists()
    assert "xoxp-do-not-store" not in str(caught.value)

    denied = TrialOAuthCoordinator(
        settings("http://127.0.0.1:7001"),
        TrialOAuthStateStore(token_factory=lambda: "denied-state"),
        secret_store(path),
    )
    denied.begin("notion")
    with pytest.raises(TrialOAuthError, match="denied"):
        denied.deny("notion", state="denied-state", error="access_denied")


def test_oauth_rejects_wrong_workspace_before_storing_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FYRALIS_SLACK_CLIENT_SECRET", "synthetic-client-secret")
    configured = settings("http://127.0.0.1:7001").model_copy(
        update={"expected_slack_workspace_id": "T-EXPECTED"}
    )
    response = json.dumps(
        {
            "ok": True,
            "team": {"id": "T-OTHER"},
            "authed_user": {
                "id": "U-1",
                "scope": ",".join(SLACK_REQUIRED_USER_SCOPES),
                "access_token": "xoxp-do-not-store",
                "refresh_token": "xoxe-do-not-store",
                "expires_in": 43200,
            },
        }
    ).encode()
    path = tmp_path / "credentials.gpg"
    with mock_source([(200, {}, response)]) as (base_url, _):
        coordinator = TrialOAuthCoordinator(
            configured.model_copy(update={"slack_api_origin": base_url}),
            TrialOAuthStateStore(token_factory=lambda: "state"),
            secret_store(path),
        )
        coordinator.begin("slack")
        with pytest.raises(TrialOAuthError, match="unexpected workspace"):
            coordinator.complete("slack", state="state", code="code")
    assert not path.exists()


def test_slack_customer_owned_manifest_has_only_required_user_scopes() -> None:
    manifest = slack_trial_manifest_v1("https://trial.example")

    oauth = manifest["oauth_config"]
    assert oauth == {
        "redirect_urls": ["https://trial.example/oauth/slack/callback"],
        "scopes": {"user": list(SLACK_REQUIRED_USER_SCOPES)},
    }
    assert "bot" not in oauth["scopes"]
    assert "files:read" in oauth["scopes"]["user"]
    assert manifest["settings"]["socket_mode_enabled"] is False
    assert manifest["settings"]["token_rotation_enabled"] is True
    assert manifest["settings"]["event_subscriptions"]["user_events"] == [
        "message.channels",
        "app_uninstalled",
        "tokens_revoked",
    ]

    direct = json.loads((ROOT / "docs/examples/slack-company-trial-app-manifest.json").read_text())
    assert direct["oauth_config"]["scopes"] == {"user": list(SLACK_REQUIRED_USER_SCOPES)}
    assert "bot" not in direct["oauth_config"]["scopes"]
    assert direct["settings"]["socket_mode_enabled"] is False
    assert direct["settings"]["token_rotation_enabled"] is True


def test_oauth_client_ids_reject_credential_delimiters() -> None:
    payload = settings("http://127.0.0.1:7001").model_dump()
    payload["notion_client_id"] = "client:injected-secret"
    with pytest.raises(ValidationError):
        TrialOAuthSettingsV1.model_validate(payload)


def test_slack_top_level_user_refresh_persists_successor_pair_for_next_rotation(tmp_path):
    responses = iter(
        [
            {
                "ok": True,
                "token_type": "user",
                "access_token": "user-access-1",
                "refresh_token": "user-refresh-1",
                "expires_in": 43200,
            },
            {
                "ok": True,
                "token_type": "user",
                "access_token": "user-access-2",
                "refresh_token": "user-refresh-2",
                "expires_in": 43200,
            },
        ]
    )
    requests = []

    class Opener:
        def open(self, request, *, timeout):
            requests.append(parse_qs(request.data.decode()))
            return BytesIO(json.dumps(next(responses)).encode())

    coordinator = TrialOAuthCoordinator(
        settings("https://slack.com"),
        TrialOAuthStateStore(),
        secret_store(tmp_path / "vault.gpg"),
        resolve_client_secret=lambda _: "synthetic-client-secret",
    )
    coordinator._opener = Opener()
    prior = SecretStr(
        json.dumps(
            {
                "schema_version": "slack-oauth-user-token-bundle-v1",
                "refresh_token": "user-refresh-0",
            }
        )
    )
    first = coordinator.refresh(prior)
    second = coordinator.refresh(first)
    assert slack_access_token_from_bundle(first).get_secret_value() == "user-access-1"
    assert slack_access_token_from_bundle(second).get_secret_value() == "user-access-2"
    assert json.loads(second.get_secret_value())["refresh_token"] == "user-refresh-2"
    assert [request["refresh_token"] for request in requests] == [
        ["user-refresh-0"],
        ["user-refresh-1"],
    ]
    assert all(request["grant_type"] == ["refresh_token"] for request in requests)


@pytest.mark.parametrize(
    "response",
    [
        {"ok": True, "token_type": "bot"},
        {"ok": True, "token_type": "app_level"},
        {"ok": True},
        {"ok": True, "token_type": "user", "authed_user": {}},
        {"ok": True, "token_type": "bot", "authed_user": {"token_type": "user"}},
        {"ok": True, "authed_user": {"token_type": "bot"}},
        {"ok": True, "token_type": "user", "expires_in": False},
        {"ok": True, "token_type": "user", "expires_in": 0},
        {"ok": True, "token_type": "user", "refresh_token": ""},
        {"ok": False, "error": "private-provider-error"},
    ],
)
def test_slack_refresh_rejects_nonuser_malformed_or_ambiguous_pair_without_leaking(
    tmp_path, response
):
    value = {
        "access_token": "private-access-token",
        "refresh_token": "private-refresh-token",
        "expires_in": 43200,
        "private_body": "private-response-body",
        **response,
    }
    if "authed_user" in value:
        value["authed_user"] = {
            "access_token": "private-nested-access",
            "refresh_token": "private-nested-refresh",
            "expires_in": 43200,
            **value["authed_user"],
        }

    class Opener:
        def open(self, request, *, timeout):
            return BytesIO(json.dumps(value).encode())

    coordinator = TrialOAuthCoordinator(
        settings("https://slack.com"),
        TrialOAuthStateStore(),
        secret_store(tmp_path / "vault.gpg"),
        resolve_client_secret=lambda _: "synthetic-client-secret",
    )
    coordinator._opener = Opener()
    with pytest.raises(TrialOAuthError) as caught:
        coordinator.refresh(
            SecretStr(
                json.dumps(
                    {
                        "schema_version": "slack-oauth-user-token-bundle-v1",
                        "refresh_token": "prior-refresh",
                    }
                )
            )
        )
    assert "private" not in str(caught.value)
    assert "prior-refresh" not in str(caught.value)
