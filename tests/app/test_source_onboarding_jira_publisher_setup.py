"""First-time publisher configuration stays separate from company Jira consent."""

import base64
import json
from types import SimpleNamespace
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from pydantic import SecretStr

from fyralis.app.jira_publisher_app import JiraPublisherAppConfigV1, JiraPublisherAppStoreV1
from fyralis.app.source_connection_lifecycle import SourceConnectionLifecycleV1
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretTargetV1,
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
)
from fyralis.app.source_onboarding_jira_http import JiraSourceOnboardingHttpApp
from fyralis.app.source_onboarding_jira_oauth import JiraOAuthCoordinatorV1, JiraOAuthError
from tests.app.test_source_onboarding_jira import _bridge


def test_first_time_jira_explains_publisher_callback_scopes_and_company_consent(tmp_path):
    app = JiraSourceOnboardingHttpApp(
        _bridge(tmp_path, "http://127.0.0.1:1"),
        installation_generation=3,
        origin="https://fyralis.example",
    )
    page = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Fyralis app publisher" in page.body
    assert b"https://fyralis.example/oauth/jira/callback" in page.body
    assert b"read:jira-work" in page.body and b"read:jira-user" in page.body
    assert b"offline_access" in page.body
    assert b"Company administrators do not create a separate 3LO app" in page.body


def _publisher(tmp_path):
    lifecycle = _bridge(tmp_path, "http://127.0.0.1:1").lifecycle
    store = SimpleNamespace(latest_generation=lambda **kw: 3, load=lambda **kw: lifecycle)
    patches = []
    config = JiraPublisherAppConfigV1(
        secret_target=KubernetesSecretTargetV1(namespace="fyralis", secret_name="jira-publisher"),
        secret_mount_root=tmp_path / "mount",
        state_directory=tmp_path / "publisher",
    )
    publisher = JiraPublisherAppStoreV1(
        config,
        tenant_id="tenant-acme",
        connector_installation_id=lifecycle.snapshot.connector_installation_id,
        installation_generation=3,
        origin="https://fyralis.example",
        store=store,
        patch_secret=lambda **kw: patches.append(json.loads(kw["merge_patch"])),
    )
    return publisher, patches, lifecycle, store


def _project(publisher, patches):
    publisher.config.secret_mount_root.mkdir(exist_ok=True)
    path = publisher.config.secret_mount_root / publisher.config.secret_target.secret_key
    path.write_bytes(base64.b64decode(patches[-1]["data"]["credential"]))
    path.chmod(0o600)


def test_jira_publisher_invalid_request_corrected_and_projected_without_activation(tmp_path):
    publisher, patches, lifecycle, store = _publisher(tmp_path)
    bridge = _bridge(tmp_path, "http://127.0.0.1:1")
    app = JiraSourceOnboardingHttpApp(
        bridge, installation_generation=3, origin="https://fyralis.example", publisher_app=publisher
    )
    common = {"csrf_token": "csrf", "generation": "3"}
    headers = {
        "origin": "https://fyralis.example",
        "content-type": "application/x-www-form-urlencoded",
    }

    def save(fields):
        return app.handle(
            "POST", "/publisher/save", headers, urlencode(fields).encode(), csrf_token="csrf"
        )

    for change in (
        {"client_id": "bad/ID"},
        {"csrf_token": "bad"},
        {"generation": "2"},
        {"extra": "bad"},
    ):
        rejected = save(
            common | {"client_id": "publisher", "client_secret": "private-app-secret"} | change
        )
        assert rejected.status in {400, 403}
        assert b"private-app-secret" not in rejected.body
    assert patches == []
    assert (
        save(common | {"client_id": "publisher", "client_secret": "private-app-secret"}).status
        == 303
    )
    with pytest.raises(SourceCredentialProjectionPendingError):
        publisher.load()
    assert "private-app-secret" not in (publisher.root / "receipt.json").read_text()
    _project(publisher, patches)
    assert publisher.load().client_id == "publisher"
    assert b"Continue with Atlassian" in app.handle("GET", "/", {}, b"", csrf_token="csrf").body
    assert lifecycle.snapshot.state.value == "setup"
    store.latest_generation = lambda **kw: 4
    with pytest.raises(SourceCredentialCustodyError):
        publisher.save(client_id="changed", client_secret=SecretStr("changed-secret"))
    assert len(patches) == 1


def test_jira_publisher_binds_issuance_exchange_and_refresh_before_provider_io(
    tmp_path, monkeypatch
):
    publisher, patches, _, _ = _publisher(tmp_path)
    publisher.save(client_id="publisher", client_secret=SecretStr("private-app-secret"))
    _project(publisher, patches)
    states = iter(("original-state", "before-change", "corrected-state"))
    coordinator = JiraOAuthCoordinatorV1(
        public_base_url="https://fyralis.example",
        client_id="legacy-must-not-use",
        resolve_client_secret=lambda: "legacy-must-not-use",
        token_factory=lambda: next(states),
        app_credentials=publisher.load,
    )
    requests = []

    def request(url, **kwargs):
        requests.append(kwargs)
        if kwargs["method"] == "GET":
            return {
                "resources": [
                    {
                        "id": "site",
                        "name": "Test",
                        "url": "https://jira.example",
                        "scopes": ["read:jira-work", "read:jira-user"],
                    }
                ]
            }
        assert kwargs["body"]["client_id"] == publisher.load().client_id
        assert kwargs["body"]["client_secret"] == publisher.load().client_secret.get_secret_value()
        return {
            "access_token": "access",
            "refresh_token": "rotated",
            "token_type": "Bearer",
            "expires_in": 3600,
        }

    monkeypatch.setattr(coordinator, "_json_request", request)
    assert parse_qs(urlsplit(coordinator.begin()).query)["client_id"] == ["publisher"]
    grant = coordinator.complete(state="original-state", code="code")
    refreshed = coordinator.refresh(grant.token_bundle)
    assert (
        json.loads(refreshed.get_secret_value())["publisher_app_binding"]
        == publisher.load().binding
    )
    assert len(requests) == 3
    coordinator.begin()  # Still outstanding when the reviewed app changes.
    publisher.save(client_id="changed", client_secret=SecretStr("new-private-secret"))
    _project(publisher, patches)
    with pytest.raises(JiraOAuthError, match="Reauthorize"):
        coordinator.refresh(refreshed)
    with pytest.raises(JiraOAuthError, match="Reauthorize"):
        coordinator.discover_sites(refreshed)
    with pytest.raises(JiraOAuthError, match="invalid or already used"):
        coordinator.complete(state="before-change", code="wrong-app-code")
    assert len(requests) == 3
    assert parse_qs(urlsplit(coordinator.begin()).query)["client_id"] == ["changed"]
    corrected = coordinator.complete(state="corrected-state", code="new-app-code")
    assert (
        json.loads(corrected.token_bundle.get_secret_value())["publisher_app_binding"]
        == publisher.load().binding
    )
    assert len(requests) == 5


def test_jira_explicit_successor_reuse_and_pending_projection_cannot_restore_prior_app(tmp_path):
    publisher, patches, _, store = _publisher(tmp_path)
    publisher.save(client_id="publisher", client_secret=SecretStr("first-secret"))
    _project(publisher, patches)
    original = publisher.load()
    publisher.save(client_id="updated", client_secret=SecretStr("second-secret"))
    with pytest.raises(SourceCredentialProjectionPendingError):
        publisher.reuse()
    assert len(patches) == 2
    _project(publisher, patches)
    store.latest_generation = lambda **kw: 4
    current = SourceConnectionLifecycleV1(
        connector_installation_id=publisher.connector,
        installation_generation=4,
        canary_item_limit=2,
    )
    store.load = lambda **kw: current
    successor = JiraPublisherAppStoreV1(
        publisher.config,
        tenant_id=publisher.tenant,
        connector_installation_id=publisher.connector,
        installation_generation=4,
        origin="https://fyralis.example",
        store=store,
        patch_secret=lambda **kw: patches.append(json.loads(kw["merge_patch"])),
    )
    successor.reuse()
    _project(successor, patches)
    assert successor.load().installation_generation == 4
    assert successor.load().binding != original.binding
    current.record_authorization_ready(
        installation_generation=4, secret_reference=publisher.reference
    )
    with pytest.raises(SourceCredentialCustodyError):
        successor.save(client_id="forbidden", client_secret=SecretStr("cannot-change"))
    assert len(patches) == 3


@pytest.mark.parametrize("application", ["jira", "slack"])
@pytest.mark.parametrize("collision", ["target", "mount"])
def test_publisher_app_custody_is_disjoint_from_every_source_token(
    tmp_path, application, collision
):
    from tests.app.test_source_onboarding_runtime import _config, _parse
    from tests.app.test_source_onboarding_slack_notion_runtime import configuration

    values = _config(tmp_path)
    jira = values["jira"]
    profile = {
        "secret_target": {"namespace": "fyralis", "secret_name": "publisher-app"},
        "secret_mount_root": str(tmp_path / "publisher-mount"),
        "state_directory": str(tmp_path / "publisher-state"),
    }
    if collision == "target":
        profile["secret_target"]["secret_name"] = jira["secret_name"]
    else:
        profile["secret_mount_root"] = jira["secret_mount_root"]
    if application == "jira":
        jira["publisher_app"] = profile
    else:
        values["slack_notion"] = configuration(tmp_path).model_dump(mode="json")
        values["slack_notion"]["slack_app"] = profile
    with pytest.raises(ValueError, match=r"Secret key|mount file"):
        _parse(values)


def test_jira_missing_publisher_or_explicit_legacy_app_is_rejected_then_corrected(tmp_path):
    from tests.app.test_source_onboarding_runtime import _config, _parse

    values = _config(tmp_path)
    jira = values["jira"]
    jira.pop("oauth_client_id")
    jira.pop("oauth_client_secret_reference")
    with pytest.raises(ValueError, match=r"publisher app|legacy"):
        _parse(values)
    jira["publisher_app"] = {
        "secret_target": {"namespace": "fyralis", "secret_name": "jira-publisher"},
        "secret_mount_root": str(tmp_path / "publisher-mount"),
        "state_directory": str(tmp_path / "publisher-state"),
    }
    assert _parse(values).jira.publisher_app is not None


def test_jira_publisher_metadata_directory_must_not_alias_slack_app(tmp_path):
    from tests.app.test_source_onboarding_runtime import _config, _parse
    from tests.app.test_source_onboarding_slack_notion_runtime import configuration

    values = _config(tmp_path)
    profile = {
        "secret_target": {"namespace": "fyralis", "secret_name": "jira-publisher"},
        "secret_mount_root": str(tmp_path / "jira-publisher-mount"),
        "state_directory": str(tmp_path / "publisher-state"),
    }
    values["jira"]["publisher_app"] = profile
    values["slack_notion"] = configuration(tmp_path).model_dump(mode="json")
    values["slack_notion"]["slack_app"] = profile | {
        "secret_target": {"namespace": "fyralis", "secret_name": "slack-app"},
        "secret_mount_root": str(tmp_path / "slack-publisher-mount"),
    }
    with pytest.raises(ValueError, match="metadata director"):
        _parse(values)


def test_jira_actual_generation_composition_uses_ui_app_without_environment_secret(tmp_path):
    from fyralis.app import source_onboarding_runtime as runtime
    from tests.app.test_source_onboarding_runtime import _config, _parse
    from tests.app.test_source_onboarding_slack_notion_runtime import MemoryStore

    values = _config(tmp_path)
    jira = values["jira"]
    jira.pop("oauth_client_id")
    jira.pop("oauth_client_secret_reference")
    jira["publisher_app"] = {
        "secret_target": {"namespace": "fyralis", "secret_name": "jira-publisher"},
        "secret_mount_root": str(tmp_path / "publisher-mount"),
        "state_directory": str(tmp_path / "publisher-state"),
    }
    (tmp_path / "secrets").mkdir()
    config = _parse(values)
    store = MemoryStore()
    store.save_jira_setup_context = lambda **kw: None
    store.load_jira_setup_context = lambda **kw: None
    patches = []
    _, app, bridge = runtime._compose_jira_generation(
        config,
        config.jira,
        store=store,
        environment={},
        patch_secret=lambda **kw: patches.append(json.loads(kw["merge_patch"])),
    )
    saved = app.handle(
        "POST",
        "/publisher/save",
        {"origin": config.origin, "content-type": "application/x-www-form-urlencoded"},
        urlencode(
            {
                "csrf_token": "csrf",
                "generation": "3",
                "client_id": "ui-publisher",
                "client_secret": "ui-secret",
            }
        ).encode(),
        csrf_token="csrf",
    )
    assert saved.status == 303
    pending = app.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf")
    assert pending.status == 400
    _project(app._publisher_app, patches)
    redirect = app.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf")
    assert redirect.status == 303
    assert parse_qs(urlsplit(redirect.headers["Location"]).query)["client_id"] == ["ui-publisher"]
    assert bridge.lifecycle.snapshot.state.value == "setup"


def test_jira_publisher_miro_metadata_alias_rejects_then_accepts_distinct_directory(tmp_path):
    from tests.app.test_miro_app_configuration import config_values
    from tests.app.test_source_onboarding_runtime import _config, _parse

    values = _config(tmp_path)
    profile = {
        "secret_target": {"namespace": "fyralis", "secret_name": "jira-publisher"},
        "secret_mount_root": str(tmp_path / "jira-publisher-mount"),
        "state_directory": str(tmp_path / "app-state"),
    }
    values["jira"]["publisher_app"] = profile
    # JSON conversion matches the actual central closed config loader.
    miro = json.loads(json.dumps(config_values(tmp_path), default=str))
    miro["source_key"] = "miro"
    values["machine_sources"] = [miro]
    with pytest.raises(ValueError, match="metadata director"):
        _parse(values)
    profile["state_directory"] = str(tmp_path / "jira-app-state")
    assert _parse(values).jira.publisher_app is not None
