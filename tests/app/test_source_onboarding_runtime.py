from __future__ import annotations

import io
import json
from pathlib import Path
from urllib.parse import urlencode

import pytest

from fyralis.app import source_onboarding_runtime as runtime
from fyralis.app.cli import main
from fyralis.app.source_connection_lifecycle import SourceConnectionLifecycleV1
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse


def _config(tmp_path: Path) -> dict[str, object]:
    return {
        "tenant_id": "tenant-acme",
        "origin": "https://fyralis.example",
        "jira": {
            "connector_installation_id": "jira-acme",
            "installation_generation": 3,
            "source_instance_id": "jira:synthetic",
            "canary_item_limit": 2,
            "credential_variable_name": "FYRALIS_SOURCE_CREDENTIAL",
            "secret_namespace": "fyralis",
            "secret_name": "jira-source",
            "secret_mount_root": str(tmp_path / "secrets"),
            "disabled_configuration_path": str(tmp_path / "disabled.json"),
            "activation_directory": str(tmp_path / "active"),
        },
    }


def _parse(values: dict[str, object]) -> runtime.SourceOnboardingRuntimeConfigV1:
    return runtime.SourceOnboardingRuntimeConfigV1.model_validate_json(
        json.dumps(values), strict=True
    )


def _google_config(tmp_path: Path) -> dict[str, object]:
    from fyralis.connectors.gmail.types import (
        GMAIL_READONLY_SCOPE,
        GmailAuthorizationModeV1,
        GmailInstallationConfigV1,
        GmailMailboxV1,
    )
    from fyralis.connectors.google_workspace.dwd import (
        GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
        GoogleWorkspaceDwdAuthorityV1,
        GoogleWorkspaceDwdKeyReferenceV1,
    )
    from fyralis.connectors.http import EnvironmentSecretReferenceV1

    target = "secret://kubernetes/fyralis/google-workspace/service-account.json"
    authority = GoogleWorkspaceDwdAuthorityV1(
        enabled=True,
        tenant_id="tenant-acme",
        authority_id="google-dwd-acme",
        authority_generation=1,
        workspace_domain="example.com",
        service_account_email="fyralis-reader@synthetic-project.iam.gserviceaccount.com",
        service_account_client_id="123456789012345678901",
        key_reference=GoogleWorkspaceDwdKeyReferenceV1(secret_id=target),
        allowed_subjects=("admin@example.com", "alice@example.com"),
        granted_scopes=tuple(sorted((GOOGLE_DIRECTORY_USER_READONLY_SCOPE, GMAIL_READONLY_SCOPE))),
    )
    gmail = GmailInstallationConfigV1(
        tenant_id="tenant-acme",
        source_instance_id="gmail:acme",
        connector_installation_id="gmail-acme",
        installation_generation=4,
        credential_reference=EnvironmentSecretReferenceV1(variable_name="GOOGLE_DWD_KEY"),
        authorization_mode=GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        granted_scopes=(GMAIL_READONLY_SCOPE,),
        selected_mailboxes=(
            GmailMailboxV1(
                email_address="alice@example.com",
                owner_principal_id="principal-alice",
            ),
        ),
    )
    return {
        "authority": authority.model_dump(mode="json"),
        "gmail": gmail.model_dump(mode="json"),
        "directory_customer_id": "C-acme",
        "administrator_subject": "alice@example.com",
        "canary_item_limit": 3,
        "secret_namespace": "fyralis",
        "secret_name": "google-workspace",
        "secret_key": "service-account.json",
        "secret_mount_root": str(tmp_path / "google-secrets"),
        "disabled_configuration_path": str(tmp_path / "google-disabled.json"),
        "activation_directory": str(tmp_path / "google-active"),
    }


@pytest.mark.parametrize(
    "origin", ["http://localhost", "https://user:pass@example.com", "https://example.com/a"]
)
def test_config_rejects_non_origin_values(tmp_path: Path, origin: str) -> None:
    with pytest.raises(ValueError):
        _parse({**_config(tmp_path), "origin": origin})


def test_config_rejects_unknown_fields_relative_paths_and_coercion(tmp_path: Path) -> None:
    values = _config(tmp_path)
    with pytest.raises(ValueError):
        _parse({**values, "api_token": "secret"})
    jira = dict(values["jira"])  # type: ignore[arg-type]
    for change in (
        {"secret_mount_root": "relative"},
        {"installation_generation": "3"},
        {"provider_free_base_url": "http://localhost"},
    ):
        with pytest.raises(ValueError):
            _parse({**values, "jira": {**jira, **change}})


def test_config_requires_a_source_and_rejects_cross_source_credential_collisions(
    tmp_path: Path,
) -> None:
    from tests.app.test_source_onboarding_slack_notion_runtime import configuration

    with pytest.raises(ValueError, match="at least one"):
        _parse({"tenant_id": "tenant-acme", "origin": "https://fyralis.example"})
    values = _config(tmp_path)
    oauth = configuration(tmp_path).model_dump(mode="json")
    jira = dict(values["jira"])  # type: ignore[arg-type]
    jira.update({"secret_name": "slack-token", "secret_key": "credential"})
    with pytest.raises(ValueError, match="Secret key"):
        _parse({**values, "jira": jira, "slack_notion": oauth})
    jira.update(
        {
            "secret_name": "different-secret",
            "secret_mount_root": oauth["slack_token"]["secret_mount_root"],
        }
    )
    with pytest.raises(ValueError, match="mount file"):
        _parse({**values, "jira": jira, "slack_notion": oauth})


def test_google_runtime_config_is_exact_disabled_and_credential_bound(tmp_path: Path) -> None:
    google = _google_config(tmp_path)
    parsed = _parse(
        {
            "tenant_id": "tenant-acme",
            "origin": "https://fyralis.example",
            "google_workspace_gmail": google,
        }
    )
    assert parsed.google_workspace_gmail is not None
    assert parsed.google_workspace_gmail.gmail.enabled is False
    changed = json.loads(json.dumps(google))
    changed["authority"]["key_reference"]["secret_id"] = "vault://wrong/key"
    with pytest.raises(ValueError, match="authority and Gmail"):
        _parse(
            {
                "tenant_id": "tenant-acme",
                "origin": "https://fyralis.example",
                "google_workspace_gmail": changed,
            }
        )
    enabled = json.loads(json.dumps(google))
    enabled["gmail"]["enabled"] = True
    with pytest.raises(ValueError, match="authority and Gmail"):
        _parse(
            {
                "tenant_id": "tenant-acme",
                "origin": "https://fyralis.example",
                "google_workspace_gmail": enabled,
            }
        )


def test_google_runtime_credential_target_participates_in_global_collision_checks(
    tmp_path: Path,
) -> None:
    values = _config(tmp_path)
    google = _google_config(tmp_path)
    jira = dict(values["jira"])  # type: ignore[arg-type]
    jira.update(
        {
            "secret_name": "google-workspace",
            "secret_key": "service-account.json",
        }
    )
    with pytest.raises(ValueError, match="Secret key"):
        _parse({**values, "jira": jira, "google_workspace_gmail": google})


def test_missing_credentials_and_non_loopback_cli_fail_without_database_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        raise AssertionError("database was contacted")

    monkeypatch.setattr(runtime.psycopg, "connect", unexpected)
    with pytest.raises(ValueError, match="required"):
        runtime.compose_source_onboarding_runtime_v1(_parse(_config(tmp_path)), environment={})
    error = io.StringIO()
    assert (
        main(
            ["source-onboarding", "--config", "/missing", "--host", "0.0.0.0"],
            environ={},
            stderr=error,
        )
        == 78
    )
    assert "startup failed" in error.getvalue()


def test_composed_hub_authenticates_and_mounts_only_jira(
    tmp_path: Path, postgres_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Production composition uses the real store and mount resolver; only provider transport
    # and the Kubernetes PATCH boundary are replaced in provider-free tests.
    from tests.app.test_source_onboarding_jira import FIXTURES, _discovery_responses
    from tests.connectors.test_source_http import mock_source

    mount = tmp_path / "secrets"
    mount.mkdir()
    token = "synthetic-jira-token"
    patch_count = 0

    def patch(**kwargs: object) -> None:
        nonlocal patch_count
        patch_count += 1
        (mount / "credential").write_text("stale-token" if patch_count == 1 else token)

    monkeypatch.setattr(runtime, "InClusterKubernetesSecretPatchV1", lambda: patch)
    original_bridge = runtime.JiraSourceOnboardingBridgeV1
    responses = [
        *_discovery_responses(),
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, (FIXTURES / "issues_page_1.json").read_bytes()),
    ]
    with mock_source(responses) as (base_url, _requests):
        monkeypatch.setattr(
            runtime,
            "JiraSourceOnboardingBridgeV1",
            lambda **kwargs: original_bridge(**kwargs, provider_free_base_url=base_url),
        )
        config = _parse(_config(tmp_path))
        environment = {
            "FYRALIS_DATABASE_URL": postgres_database_url,
            "FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN": "bootstrap-secret",
        }
        executable = runtime.compose_source_onboarding_runtime_v1(config, environment=environment)
        app = executable.application
        headers = {"content-type": "application/x-www-form-urlencoded", "origin": config.origin}
        assert app.handle("GET", "/sources/jira/setup", {}, b"").status == 401
        login = app.handle("POST", "/session", headers, b"token=bootstrap-secret")
        cookie = login.headers["Set-Cookie"].split(";", 1)[0]
        headers["cookie"] = cookie
        csrf = app._sessions[cookie.split("=", 1)[1]]
        assert app.handle("GET", "/sources/notion/setup", headers, b"").status == 404
        stale = app.handle(
            "POST",
            "/sources/jira/setup/credentials",
            headers,
            urlencode(
                {
                    "csrf_token": csrf,
                    "generation": "3",
                    "site_url": "https://synthetic.atlassian.net",
                    "account_email": "owner@example.invalid",
                    "api_token": token,
                }
            ).encode(),
        )
        assert stale.status == 400
        assert b"submit the same credential again" in stale.body
        assert _requests == []
        assert token.encode() not in stale.body
        for action, fields in (
            (
                "credentials",
                {
                    "site_url": "https://synthetic.atlassian.net",
                    "account_email": "owner@example.invalid",
                    "api_token": token,
                },
            ),
            ("selection", {"resource_id": "10001"}),
            ("canary", {}),
            ("ready", {}),
            ("activate", {}),
        ):
            response = app.handle(
                "POST",
                f"/sources/jira/setup/{action}",
                headers,
                urlencode({"csrf_token": csrf, "generation": "3", **fields}).encode(),
            )
            assert response.status == 303, response.body
            assert token.encode() not in response.body
        assert (tmp_path / "active/jira-installation.json").is_file()
        # ACTIVE recovery reads authority from the exact artifact; no provider call is needed.
        restarted = runtime.compose_source_onboarding_runtime_v1(config, environment=environment)
        assert restarted.application.handle("GET", "/sources", headers, b"").status == 401
        executable.close()
        restarted.close()


def test_cli_closes_server_on_interrupt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fyralis.app import source_onboarding_admin_http

    events: list[str] = []

    class Server:
        def serve_forever(self) -> None:
            raise KeyboardInterrupt

        def server_close(self) -> None:
            events.append("closed")

    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(_config(tmp_path)))
    class Runtime:
        application = object()

        def close(self) -> None:
            events.append("runtime-closed")

    monkeypatch.setattr(runtime, "compose_source_onboarding_runtime_v1", lambda *a, **k: Runtime())
    monkeypatch.setattr(
        source_onboarding_admin_http,
        "build_source_onboarding_admin_server",
        lambda *a, **k: Server(),
    )
    output = io.StringIO()
    assert main(["source-onboarding", "--config", str(config_path)], stdout=output, environ={}) == 0
    assert events == ["closed", "runtime-closed"]
    assert "bootstrap" not in output.getvalue()


def test_runtime_merges_selected_source_compositions_and_closes_telegram(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.app.test_source_onboarding_slack_notion_runtime import configuration

    oauth = configuration(tmp_path).model_dump(mode="json")
    telegram = {
        "authority_path": str(tmp_path / "telegram-authority.json"),
        "library_path": str(tmp_path / "libtdjson.so"),
        "native_pin_path": str(tmp_path / "native-pin.json"),
        "session_root": str(tmp_path / "telegram-session"),
        "application_version": "test-v1",
        "session_secret_reference": {"secret_id": "vault://telegram/session"},
        "prepared_installation_path": str(tmp_path / "telegram-prepared.json"),
        "active_installation_path": str(tmp_path / "telegram-active.json"),
        "canary_item_limit": 5,
    }
    config = _parse(
        {
            "tenant_id": "tenant-acme",
            "origin": "https://fyralis.example",
            "google_workspace_gmail": _google_config(tmp_path),
            "slack_notion": oauth,
            "telegram": telegram,
        }
    )
    closed: list[str] = []

    class Actions:
        def available_actions(self, snapshot: object) -> tuple[str, ...]:
            return ()

        def apply_action(self, **kwargs: object) -> None:
            raise ValueError

    class Mounted:
        def allows_unauthenticated(self, method: str, path: str) -> bool:
            return False

        def handle(self, *args: object, **kwargs: object) -> SourceOnboardingAdminHttpResponse:
            return SourceOnboardingAdminHttpResponse(200, {}, b"mounted")

    def binding(name: str) -> SourceOnboardingBinding:
        return SourceOnboardingBinding(
            SourceConnectionLifecycleV1(
                connector_installation_id=f"installation-{name}",
                installation_generation=1,
                canary_item_limit=5,
            ),
            Actions(),
        )

    class OAuthRuntime:
        def __init__(self, *args: object, **kwargs: object) -> None:
            self.bindings = {"slack": binding("slack"), "notion": binding("notion")}
            self.mounted_apps = {"slack": Mounted(), "notion": Mounted()}

    telegram_binding = binding("telegram")

    class TelegramRuntime:
        binding = telegram_binding
        mounted_app = Mounted()

        def close(self) -> None:
            closed.append("telegram")

    google_binding = binding("google")

    class GoogleRuntime:
        binding = google_binding
        mounted_app = Mounted()

    monkeypatch.setattr(runtime, "SlackNotionSourceOnboardingRuntimeV1", OAuthRuntime)
    monkeypatch.setattr(
        runtime,
        "compose_telegram_source_onboarding_runtime_v1",
        lambda *args, **kwargs: TelegramRuntime(),
    )
    monkeypatch.setattr(
        runtime,
        "compose_google_gmail_source_onboarding_runtime_v1",
        lambda *args, **kwargs: GoogleRuntime(),
    )
    executable = runtime.compose_source_onboarding_runtime_v1(
        config,
        environment={
            "FYRALIS_DATABASE_URL": "postgresql://not-contacted.invalid/database",
            "FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN": "bootstrap-secret",
        },
    )
    login = executable.application.handle(
        "POST",
        "/session",
        {"content-type": "application/x-www-form-urlencoded"},
        b"token=bootstrap-secret",
    )
    cookie = login.headers["Set-Cookie"].split(";", 1)[0]
    for source in ("slack", "notion", "telegram", "google_workspace"):
        response = executable.application.handle(
            "GET", f"/sources/{source}/setup", {"cookie": cookie}, b""
        )
        assert response.status == 200
        assert response.body == b"mounted"
    executable.close()
    executable.close()
    assert closed == ["telegram"]


def test_projection_pending_browser_guidance_is_fixed_and_secret_safe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fyralis.app.source_onboarding_credential_custody import (
        SourceCredentialProjectionPendingError,
    )
    from fyralis.app.source_onboarding_jira_http import JiraSourceOnboardingHttpApp
    from tests.app.test_source_onboarding_jira import _bridge

    bridge = _bridge(tmp_path, "http://127.0.0.1:1")

    def pending(**kwargs: object) -> None:
        raise SourceCredentialProjectionPendingError("sensitive diagnostic must not render")

    monkeypatch.setattr(bridge, "submit_credentials", pending)
    app = JiraSourceOnboardingHttpApp(bridge, installation_generation=3)
    response = app.handle(
        "POST",
        "/credentials",
        {"content-type": "application/x-www-form-urlencoded"},
        urlencode(
            {
                "csrf_token": "csrf",
                "generation": "3",
                "site_url": "https://example.com",
                "account_email": "owner@example.com",
                "api_token": "sensitive-token",
            }
        ).encode(),
        csrf_token="csrf",
    )
    assert response.status == 400
    assert b"submit the same credential again" in response.body
    assert b"sensitive" not in response.body


def test_google_workspace_gmail_composition_is_disabled_until_reviewed_activation(
    tmp_path: Path,
    postgres_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fyralis.connectors.google_workspace import dwd
    from tests.app.test_source_onboarding_google_gmail import directory, profile, response
    from tests.connectors.test_google_workspace_dwd import (
        CapturingOpener,
        private_key_pem,
        service_account_json,
    )
    from tests.connectors.test_source_http import mock_source

    rows = [directory(), directory(), directory(), profile(), response({
        "resultSizeEstimate": 1,
        "messages": [{"id": "message-1", "threadId": "thread-1"}],
    }), directory(), directory()]
    with mock_source(rows) as (base_url, requests):
        google = _google_config(tmp_path)
        google["directory_base_url"] = base_url
        authority = dict(google["authority"])  # type: ignore[arg-type]
        authority["token_url"] = f"{base_url}/token"
        google["authority"] = authority
        gmail = dict(google["gmail"])  # type: ignore[arg-type]
        gmail["api_url"] = base_url
        google["gmail"] = gmail
        mount = tmp_path / "google-secrets"
        mount.mkdir()
        (mount / "service-account.json").write_text(
            service_account_json(private_key_pem()).get_secret_value()
        )
        monkeypatch.setattr(
            dwd,
            "build_opener",
            lambda *args: CapturingOpener([
                b'{"access_token":"directory-token","expires_in":3600,"token_type":"Bearer"}',
                b'{"access_token":"gmail-token","expires_in":3600,"token_type":"Bearer"}',
            ]),
        )
        config = _parse({
            "tenant_id": "tenant-acme",
            "origin": "https://fyralis.example",
            "google_workspace_gmail": google,
        })
        environment = {
            "FYRALIS_DATABASE_URL": postgres_database_url,
            "FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN": "bootstrap-secret",
        }
        executable = runtime.compose_source_onboarding_runtime_v1(config, environment=environment)
        app = executable.application
        headers = {
            "content-type": "application/x-www-form-urlencoded",
            "origin": config.origin,
        }
        login = app.handle("POST", "/session", headers, b"token=bootstrap-secret")
        cookie = login.headers["Set-Cookie"].split(";", 1)[0]
        headers["cookie"] = cookie
        csrf = app._sessions[cookie.split("=", 1)[1]]
        for action, fields in (
            ("connect", {}),
            ("selection", {"mailbox": "alice@example.com"}),
            ("canary", {}),
            ("ready", {}),
            ("activate", {}),
        ):
            result = app.handle(
                "POST",
                f"/sources/google_workspace/setup/{action}",
                headers,
                urlencode({"csrf_token": csrf, "generation": "4", **fields}).encode(),
            )
            assert result.status == 303, result.body
        disabled = json.loads((tmp_path / "google-disabled.json").read_text())
        enabled = json.loads((tmp_path / "google-active/gmail-installation.json").read_text())
        assert disabled["enabled"] is False
        assert enabled["enabled"] is True
        assert [item["email_address"] for item in enabled["selected_mailboxes"]] == [
            "alice@example.com"
        ]
        executable.close()
        restarted = runtime.compose_source_onboarding_runtime_v1(config, environment=environment)
        restarted.close()
        assert len([path for path, _ in requests if "/admin/directory/v1/users" in path]) == 5
