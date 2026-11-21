"""Guided Slack app custody and OAuth correction; never fetch source content."""

import base64
import json
from typing import cast
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.app.slack_app_credentials import (
    SlackAppConfigurationError,
    SlackAppCredentialConfigV1,
    SlackAppCredentialStoreV1,
    SlackAppCredentialsV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretTargetV1,
    SourceCredentialProjectionPendingError,
)
from fyralis.app.source_onboarding_slack_notion_http import SlackNotionSourceOnboardingHttpApp
from fyralis.app.source_onboarding_slack_notion_runtime import (
    SlackNotionSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.trial_onboarding_oauth import (
    SLACK_REQUIRED_USER_SCOPES,
    SlackOAuthAuthorizationError,
    TrialOAuthCoordinator,
    TrialOAuthError,
    TrialOAuthStateStore,
    TrialSecretStore,
)
from tests.app.test_source_onboarding_slack_notion_http import StubService, _bridge
from tests.app.test_source_onboarding_slack_notion_runtime import MemoryStore, configuration
from tests.connectors.test_source_http import mock_source


def test_first_time_slack_setup_offers_protected_app_inputs():
    app = SlackNotionSourceOnboardingHttpApp(
        _bridge(StubService()),
        provider="slack",
        installation_generation=7,
        origin="https://trial.example",
        slack_app_configure=lambda **_: None,
    )
    response = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert response.status == 200
    for field in ("client_id", "client_secret", "signing_secret"):
        assert f'name="{field}"'.encode() in response.body
    assert b"restart the onboarding deployment" not in response.body


@pytest.mark.parametrize("fault", ["origin", "csrf", "generation", "extra"])
def test_app_save_rejects_wrong_request_without_custody(fault):
    calls = []
    app = SlackNotionSourceOnboardingHttpApp(
        _bridge(StubService()),
        provider="slack",
        installation_generation=7,
        origin="https://trial.example",
        slack_app_configure=lambda **values: calls.append(values),
    )
    form = dict(
        csrf_token="csrf",
        generation="7",
        client_id="123.456",
        client_secret="PRIVATE-CLIENT",
        signing_secret="PRIVATE-SIGNING",
    )
    headers = {
        "origin": "https://trial.example",
        "content-type": "application/x-www-form-urlencoded",
    }
    if fault == "origin":
        headers["origin"] = "https://other.example"
    if fault == "csrf":
        form["csrf_token"] = "wrong"
    if fault == "generation":
        form["generation"] = "6"
    if fault == "extra":
        form["unexpected"] = "private"
    result = app.handle(
        "POST", "/app/configure", headers, urlencode(form).encode(), csrf_token="csrf"
    )
    assert result.status in (400, 403) and not calls
    assert b"PRIVATE-" not in result.body


@pytest.mark.parametrize("change", ["same-secret", "foreign-namespace", "shared-mount"])
def test_slack_app_requires_dedicated_approved_mount(tmp_path, change):
    raw = configuration(tmp_path).model_dump(mode="json")
    app = dict(
        secret_target=dict(namespace="fyralis", secret_name="slack-app", secret_key="credential"),
        secret_mount_root=str(tmp_path / "app"),
        state_directory=str(tmp_path / "app-state"),
    )
    if change == "same-secret":
        app["secret_target"]["secret_name"] = "slack-token"
    if change == "foreign-namespace":
        app["secret_target"]["namespace"] = "foreign"
    if change == "shared-mount":
        app["secret_mount_root"] = str(tmp_path / "slack")
    raw["slack_app"] = app
    with pytest.raises(ValidationError):
        SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(json.dumps(raw))


def app_store(tmp_path):
    mount = tmp_path / "app"
    mount.mkdir(mode=0o700)
    patches = []

    def patch(*, target, merge_patch):
        patches.append(base64.b64decode(json.loads(merge_patch)["data"][target.secret_key]))

    cfg = SlackAppCredentialConfigV1(
        secret_target=KubernetesSecretTargetV1("fyralis", "slack-app", "credential"),
        secret_mount_root=mount,
        state_directory=tmp_path / "state",
    )
    memory = MemoryStore()

    def make(**changes):
        args = dict(
            tenant_id="tenant",
            connector_installation_id=None,
            installation_generation=3,
            origin="https://trial.example",
            store=cast(PostgresSourceConnectionStoreV1, memory),
            patch_secret=patch,
        )
        args.update(changes)
        return SlackAppCredentialStoreV1(cfg, **args)

    def project():
        path = mount / "credential"
        path.write_bytes(patches[-1])
        path.chmod(0o600)

    return make, patches, project


def test_app_save_projection_cold_restore_correction_and_private_receipts(tmp_path):
    make, patches, project = app_store(tmp_path)
    app = make()
    with pytest.raises(SlackAppConfigurationError):
        app.load()
    with pytest.raises(SlackAppConfigurationError):
        app.configure(
            client_id="123.456", client_secret=SecretStr("same"), signing_secret=SecretStr("same")
        )
    assert not patches
    app.configure(
        client_id="123.456",
        client_secret=SecretStr("PRIVATE-CLIENT"),
        signing_secret=SecretStr("PRIVATE-SIGNING"),
    )
    with pytest.raises(SourceCredentialProjectionPendingError):
        app.load()
    project()
    restored = make().load()
    assert restored.client_secret.get_secret_value() == "PRIVATE-CLIENT"
    assert "PRIVATE-" not in repr(restored) and "PRIVATE-" not in restored.model_dump_json()
    for path in (tmp_path / "state").rglob("*"):
        if path.is_file():
            assert path.stat().st_mode & 0o077 == 0
            assert b"PRIVATE-" not in path.read_bytes()
    app.configure(
        client_id="123.456",
        client_secret=SecretStr("CORRECTED"),
        signing_secret=SecretStr("PRIVATE-SIGNING"),
    )
    with pytest.raises(SourceCredentialProjectionPendingError):
        make().load()
    project()
    assert make().load().client_secret.get_secret_value() == "CORRECTED"
    with pytest.raises(SlackAppConfigurationError):
        make(tenant_id="other").load()
    with pytest.raises(SlackAppConfigurationError):
        make(origin="https://other.example").load()


class Tokens:
    def __init__(self):
        self.values = {}
        self.identity = None

    def bind_installation(self, provider, workspace):
        self.identity = (provider, workspace)

    def put(self, key, value):
        self.values[key] = value


def test_actual_exchange_wrong_secret_correct_app_new_state_refresh_and_uninstall(
    tmp_path, monkeypatch
):
    make, _, project = app_store(tmp_path)
    app = make()
    app.configure(
        client_id="123.456", client_secret=SecretStr("wrong"), signing_secret=SecretStr("signing")
    )
    project()
    payload = dict(
        ok=True,
        team={"id": "T-ACME"},
        authed_user=dict(
            id="U-ADMIN",
            access_token="access",
            refresh_token="refresh",
            expires_in=3600,
            scope=",".join(SLACK_REQUIRED_USER_SCOPES),
        ),
    )
    refresh = dict(
        ok=True, token_type="user", access_token="next", refresh_token="next-r", expires_in=3600
    )
    tokens = Tokens()
    with mock_source(
        [
            (200, {}, b'{"ok":false,"error":"bad_client_secret","private":"NEVER"}'),
            (200, {}, json.dumps(payload).encode()),
            (200, {}, json.dumps(refresh).encode()),
            (200, {}, b'{"ok":true}'),
        ]
    ) as (endpoint, requests):
        oauth = TrialOAuthCoordinator(
            configuration(tmp_path)
            .oauth_settings("https://trial.example")
            .model_copy(update={"slack_api_origin": endpoint}),
            TrialOAuthStateStore(),
            cast(TrialSecretStore, tokens),
            slack_app=make().load,
            resolve_client_secret=lambda _: pytest.fail("legacy fallback"),
        )
        posted = []
        original_post = oauth._post

        def post(url, body, headers):
            posted.append(body)
            return original_post(url, body, headers)

        monkeypatch.setattr(oauth, "_post", post)
        first = parse_qs(urlsplit(oauth.begin("slack")).query)
        assert first["client_id"] == ["123.456"]
        with pytest.raises(SlackOAuthAuthorizationError):
            oauth.complete("slack", state=first["state"][0], code="wrong-code")
        assert not tokens.values
        app.configure(
            client_id="123.456",
            client_secret=SecretStr("correct"),
            signing_secret=SecretStr("signing"),
        )
        project()
        second = parse_qs(urlsplit(oauth.begin("slack")).query)
        with pytest.raises(SlackOAuthAuthorizationError):
            oauth.complete("slack", state=first["state"][0], code="replay")
        oauth.complete("slack", state=second["state"][0], code="fresh")
        assert tokens.identity == ("slack", "T-ACME")
        bundle = next(iter(tokens.values.values()))
        updated = oauth.refresh(bundle)
        assert "next-r" in updated.get_secret_value()
        oauth.uninstall_slack(SecretStr("next"))
        assert len(requests) == 4
        for body in posted[1:]:
            assert parse_qs(body.decode())["client_secret"] == ["correct"]


def test_app_correction_during_exchange_cannot_stage_old_grant(tmp_path, monkeypatch):
    app = SlackAppCredentialsV1(
        tenant_id="tenant",
        installation_generation=3,
        client_id="123.456",
        client_secret=SecretStr("original"),
        signing_secret=SecretStr("signing"),
        redirect_uri="https://trial.example/oauth/slack/callback",
    )
    current = [app]
    tokens = Tokens()
    oauth = TrialOAuthCoordinator(
        configuration(tmp_path).oauth_settings("https://trial.example"),
        TrialOAuthStateStore(),
        cast(TrialSecretStore, tokens),
        slack_app=lambda: current[0],
    )
    state = parse_qs(urlsplit(oauth.begin("slack")).query)["state"][0]

    def exchange(*_):
        current[0] = app.model_copy(update={"client_secret": SecretStr("corrected")})
        return dict(
            ok=True,
            team={"id": "T-ACME"},
            authed_user=dict(
                id="U-ADMIN",
                access_token="access",
                refresh_token="refresh",
                expires_in=3600,
                scope=",".join(SLACK_REQUIRED_USER_SCOPES),
            ),
        )

    monkeypatch.setattr(oauth, "_post", exchange)
    with pytest.raises(TrialOAuthError, match="changed during authorization"):
        oauth.complete("slack", state=state, code="old")
    assert not tokens.values


def test_native_managed_http_save_pending_mount_cold_restart_and_oauth_start(tmp_path):
    from fyralis.app.source_onboarding_slack_notion_runtime import (
        SlackNotionSourceOnboardingRuntimeV1,
    )

    raw = configuration(tmp_path).model_dump(mode="json")
    raw["slack_app"] = dict(
        secret_target=dict(namespace="fyralis", secret_name="slack-app", secret_key="credential"),
        secret_mount_root=str(tmp_path / "app"),
        state_directory=str(tmp_path / "app-state"),
    )
    raw["notion_app"] = dict(
        secret_target=dict(namespace="fyralis", secret_name="notion-app", secret_key="credential"),
        secret_mount_root=str(tmp_path / "notion-app"),
        state_directory=str(tmp_path / "notion-app-state"),
    )
    for field in (
        "slack_client_id",
        "notion_client_id",
        "slack_client_secret_reference",
        "notion_client_secret_reference",
        "slack_signing_secret_reference",
    ):
        raw.pop(field)
    cfg = SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(json.dumps(raw))
    for name in ("slack", "notion", "slack-signing", "app"):
        (tmp_path / name).mkdir(mode=0o700)
    patches = {}
    memory = MemoryStore()

    def patch(*, target, merge_patch):
        patches[target.secret_name] = base64.b64decode(
            json.loads(merge_patch)["data"][target.secret_key]
        )

    def cold():
        return SlackNotionSourceOnboardingRuntimeV1(
            cfg,
            tenant_id="tenant",
            origin="https://trial.example",
            environment={},
            store=cast(PostgresSourceConnectionStoreV1, memory),
            patch_secret=patch,
        )

    app = cold().mounted_apps["slack"]
    assert not patches
    headers = {
        "origin": "https://trial.example",
        "content-type": "application/x-www-form-urlencoded",
    }
    form = dict(
        csrf_token="csrf",
        generation="3",
        client_id="123.456",
        client_secret="PRIVATE-CLIENT",
        signing_secret="PRIVATE-SIGNING",
    )
    response = app.handle(
        "POST", "/app/configure", headers, urlencode(form).encode(), csrf_token="csrf"
    )
    assert response.status == 303
    assert set(patches) == {"slack-app", "slack-signing-secret"}
    pending = cold().mounted_apps["slack"].handle("GET", "/oauth/start", {}, b"", csrf_token="csrf")
    assert pending.status == 400 and b"projection is pending" in pending.body
    for name, mount in [("slack-app", "app"), ("slack-signing-secret", "slack-signing")]:
        path = tmp_path / mount / "credential"
        path.write_bytes(patches[name])
        path.chmod(0o600)
    restored = cold().mounted_apps["slack"]
    result = restored.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf")
    assert result.status == 303
    assert "client_id=123.456" in dict(result.headers)["Location"]
    assert b"PRIVATE-" not in restored.handle("GET", "/", {}, b"", csrf_token="csrf").body


def test_active_app_immutable_and_explicit_reviewed_successor_reuses_only_app(tmp_path):
    from types import SimpleNamespace

    from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1

    make, patches, project = app_store(tmp_path)
    original = make(connector_installation_id="trial-slack-T-ACME")
    original.configure(
        client_id="123.456", client_secret=SecretStr("client"), signing_secret=SecretStr("signing")
    )
    project()
    states = {3: SourceConnectionStateV1.ACTIVE}

    class LifecycleStore:
        def latest_generation(self, **_):
            return max(states)

        def load(self, *, installation_generation, **_):
            return SimpleNamespace(snapshot=SimpleNamespace(state=states[installation_generation]))

        def credential_version_store(self, **_):
            return SimpleNamespace(active=lambda: None, pending=lambda: None)

    store = cast(PostgresSourceConnectionStoreV1, LifecycleStore())
    active = make(connector_installation_id="trial-slack-T-ACME", store=store)
    before = len(patches)
    with pytest.raises(SlackAppConfigurationError, match="Review reconnect"):
        active.configure(
            client_id="other",
            client_secret=SecretStr("replacement"),
            signing_secret=SecretStr("signing"),
        )
    assert len(patches) == before
    states[4] = SourceConnectionStateV1.SETUP
    successor = make(
        connector_installation_id="trial-slack-T-ACME", installation_generation=4, store=store
    )
    with pytest.raises(SlackAppConfigurationError, match="Retire the predecessor"):
        successor.reuse_previous(predecessor_generation=3)
    states[3] = SourceConnectionStateV1.DISCONNECTED
    reused = successor.reuse_previous(predecessor_generation=3)
    assert reused.installation_generation == 4 and reused.client_id == "123.456"
    assert reused.client_secret.get_secret_value() == "client"
    with pytest.raises(SourceCredentialProjectionPendingError):
        successor.load()
    project()
    assert successor.load().expected_workspace_id == "T-ACME"
    with pytest.raises(SlackAppConfigurationError, match="older setup"):
        active.load()


def test_guided_bad_client_feedback_returns_to_form_without_environment_restart():
    app = SlackNotionSourceOnboardingHttpApp(
        _bridge(StubService()),
        provider="slack",
        installation_generation=7,
        origin="https://trial.example",
        slack_app_configure=lambda **_: None,
    )
    result = app._callback_failure(SlackOAuthAuthorizationError("client_secret_invalid"))
    assert b"protected setup form" in result.body
    assert b"restart" not in result.body and b"fresh one-use state" in result.body


def test_interrupted_app_receipt_requires_explicit_same_request_correction(tmp_path, monkeypatch):
    import fyralis.app.slack_app_credentials as custody

    make, patches, project = app_store(tmp_path)
    original = custody._atomic_write

    def interrupted(*_):
        raise OSError("synthetic private custody fault")

    monkeypatch.setattr(custody, "_atomic_write", interrupted)
    with pytest.raises(OSError):
        make().configure(
            client_id="123.456",
            client_secret=SecretStr("client"),
            signing_secret=SecretStr("signing"),
        )
    assert len(patches) == 1
    project()
    with pytest.raises(SlackAppConfigurationError):
        make().load()
    monkeypatch.setattr(custody, "_atomic_write", original)
    make().configure(
        client_id="123.456", client_secret=SecretStr("client"), signing_secret=SecretStr("signing")
    )
    project()
    assert make().load().client_id == "123.456"


def test_app_save_private_write_failure_is_safe_and_actionable():
    def configure(**_):
        raise OSError("PRIVATE-SECRET-BYTES")

    app = SlackNotionSourceOnboardingHttpApp(
        _bridge(StubService()),
        provider="slack",
        installation_generation=7,
        origin="https://trial.example",
        slack_app_configure=configure,
    )
    result = app.handle(
        "POST",
        "/app/configure",
        {"origin": "https://trial.example", "content-type": "application/x-www-form-urlencoded"},
        urlencode(
            dict(
                csrf_token="csrf",
                generation="7",
                client_id="123.456",
                client_secret="PRIVATE-CLIENT",
                signing_secret="PRIVATE-SIGNING",
            )
        ).encode(),
        csrf_token="csrf",
    )
    assert result.status == 409 and b"save the app again" in result.body
    assert b"PRIVATE-" not in result.body


def test_slack_notion_app_metadata_must_not_share_current_pointer(tmp_path):
    raw = configuration(tmp_path).model_dump(mode="json")
    for source in ("slack", "notion"):
        raw[source + "_app"] = dict(
            secret_target=dict(
                namespace="fyralis", secret_name=source + "-app", secret_key="credential"
            ),
            secret_mount_root=str(tmp_path / (source + "-app")),
            state_directory=str(tmp_path / "shared-app-state"),
        )
    with pytest.raises(ValidationError, match="separate app state"):
        SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(json.dumps(raw))


def test_blank_guided_profiles_render_without_provider_credentials_in_json(tmp_path):
    from fyralis.app.source_onboarding_slack_notion_runtime import (
        SlackNotionSourceOnboardingRuntimeV1,
    )

    raw = configuration(tmp_path).model_dump(mode="json")
    for name in (
        "slack_client_id",
        "notion_client_id",
        "slack_client_secret_reference",
        "notion_client_secret_reference",
        "slack_signing_secret_reference",
    ):
        raw.pop(name)
    for source in ("slack", "notion"):
        raw[source + "_app"] = dict(
            secret_target=dict(
                namespace="fyralis", secret_name=source + "-app", secret_key="credential"
            ),
            secret_mount_root=str(tmp_path / (source + "-app")),
            state_directory=str(tmp_path / (source + "-app-state")),
        )
        (tmp_path / source).mkdir(mode=0o700)
    cfg = SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(
        json.dumps(raw), strict=True
    )
    patches = []
    composed = SlackNotionSourceOnboardingRuntimeV1(
        cfg,
        tenant_id="tenant",
        origin="https://trial.example",
        environment={},
        store=cast(PostgresSourceConnectionStoreV1, MemoryStore()),
        patch_secret=lambda **values: patches.append(values),
    )
    for source in ("slack", "notion"):
        app = composed.mounted_apps[source]
        page = app.handle("GET", "/", {}, b"", csrf_token="csrf")
        assert page.status == 200 and b'name="client_id"' in page.body
        blocked = app.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf")
        assert blocked.status in (400, 409) and "Location" not in dict(blocked.headers)
    assert not patches


def test_legacy_profiles_still_require_explicit_real_client_ids(tmp_path):
    raw = configuration(tmp_path).model_dump(mode="json")
    raw.pop("slack_client_id")
    with pytest.raises(ValidationError):
        SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(json.dumps(raw), strict=True)


def test_first_time_slack_leads_with_prefilled_manifest_before_credential_transfer():
    import html
    import re

    app = SlackNotionSourceOnboardingHttpApp(
        _bridge(StubService()),
        provider="slack",
        installation_generation=1,
        origin="https://127.0.0.1:8791",
        slack_app_configure=lambda **_: None,
    )
    page = app.handle("GET", "/", {}, b"", csrf_token="PRIVATE-CSRF").body.decode()
    hrefs = [html.unescape(url) for url in re.findall(r'href="([^"]+)"', page)]
    create = next(url for url in hrefs if "manifest_json=" in url)
    query = parse_qs(urlsplit(create).query)
    assert urlsplit(create).netloc == "api.slack.com"
    assert query["new_app"] == ["1"]
    generated = app.handle("GET", "/app-manifest", {}, b"", csrf_token="csrf")
    assert json.loads(query["manifest_json"][0]) == json.loads(generated.body)
    assert "PRIVATE-CSRF" not in create
    assert "client_secret" not in create and "signing_secret" not in create
    assert page.index("1. Create your Slack app") < page.index('name="client_id"')
    assert 'class="setup-panel setup-guide"' in page
    assert 'class="setup-panel setup-connect"' in page
    assert "2. Copy the credentials Slack issues" in page
    assert "3. Authorize Slack" in page
    assert "cannot return them automatically to this page" in page
    assert "app configuration token" in page
