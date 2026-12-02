from __future__ import annotations

import io
import json
from pathlib import Path
from types import SimpleNamespace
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
            "oauth_client_id": "jira-client",
            "oauth_client_secret_reference": {"variable_name": "JIRA_OAUTH_CLIENT_SECRET"},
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

    error = io.StringIO()
    assert (
        main(
            [
                "source-onboarding",
                "--config",
                "/missing",
                "--tls-certificate",
                "/missing.crt",
            ],
            environ={},
            stderr=error,
        )
        == 78
    )
    assert "startup failed" in error.getvalue()


@pytest.mark.parametrize(
    "hash_value,bootstrap", [("", ""), ("invalid", ""), ("invalid", "old-token")]
)
def test_managed_operator_auth_rejects_invalid_or_mixed_credentials_before_io(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    hash_value: str,
    bootstrap: str,
) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        raise AssertionError("database was contacted")

    monkeypatch.setattr(runtime.psycopg, "connect", unexpected)
    config = _parse({**_config(tmp_path), "admin_authentication": "password"})
    with pytest.raises(ValueError, match="password"):
        runtime.compose_source_onboarding_runtime_v1(
            config,
            environment={
                "FYRALIS_DATABASE_URL": "not-contacted",
                "FYRALIS_SOURCE_ADMIN_PASSWORD_HASH": hash_value,
                "FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN": bootstrap,
            },
        )


def test_listener_allows_only_loopback_or_explicit_tls_wildcard() -> None:
    runtime.validate_source_onboarding_listen_v1("127.0.0.1", 8790)
    runtime.validate_source_onboarding_listen_v1("0.0.0.0", 8790, tls_enabled=True)
    with pytest.raises(ValueError, match="TLS wildcard"):
        runtime.validate_source_onboarding_listen_v1("0.0.0.0", 8790)
    with pytest.raises(ValueError, match="TLS wildcard"):
        runtime.validate_source_onboarding_listen_v1("192.0.2.10", 8790, tls_enabled=True)
    with pytest.raises(ValueError, match="valid port"):
        runtime.validate_source_onboarding_listen_v1("127.0.0.1", 0)


@pytest.mark.parametrize("password_mode", [False, True])
def test_composed_hub_authenticates_and_mounts_only_jira(
    tmp_path: Path,
    postgres_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    password_mode: bool,
) -> None:
    # Use native OAuth, lifecycle/store, mount resolver and Jira clients. Only provider HTTP
    # origins and Kubernetes PATCH are substituted; no real account is contacted.
    import base64
    from urllib.parse import parse_qs, urlsplit

    from tests.app.test_source_onboarding_jira import FIXTURES, _discovery_responses
    from tests.connectors.test_source_http import mock_source

    mount = tmp_path / "secrets"
    mount.mkdir()
    token = "synthetic-jira-token"
    projected = None

    def patch(**kwargs: object) -> None:
        nonlocal projected
        value = base64.b64decode(json.loads(kwargs["merge_patch"])["data"]["credential"]).decode()
        projected = value
        (mount / "credential").write_text("stale-token")

    original_bridge = runtime.JiraSourceOnboardingBridgeV1
    original_oauth = runtime.JiraOAuthCoordinatorV1
    responses = [
        *_discovery_responses(),
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, (FIXTURES / "issues_page_1.json").read_bytes()),
    ]
    oauth_responses = [
        (
            200,
            {},
            json.dumps(
                {
                    "access_token": token,
                    "expires_in": 3600,
                    "refresh_token": "synthetic-refresh",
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
                        "id": "cloud-synthetic",
                        "name": "Synthetic Jira",
                        "scopes": ["read:jira-user", "read:jira-work"],
                        "url": "https://synthetic.atlassian.net",
                    }
                ]
            ).encode(),
        ),
    ]
    with (
        mock_source(responses) as (base_url, requests),
        mock_source(oauth_responses) as (oauth_origin, oauth_requests),
    ):
        monkeypatch.setattr(
            runtime,
            "JiraSourceOnboardingBridgeV1",
            lambda **kwargs: original_bridge(**kwargs, provider_free_base_url=base_url),
        )
        monkeypatch.setattr(
            runtime,
            "JiraOAuthCoordinatorV1",
            lambda **kwargs: original_oauth(
                **kwargs, authorize_origin=oauth_origin, api_origin=oauth_origin
            ),
        )
        config = _parse(_config(tmp_path))
        environment = {
            "FYRALIS_DATABASE_URL": postgres_database_url,
            "FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN": "bootstrap-secret",
            "JIRA_OAUTH_CLIENT_SECRET": "synthetic-client-secret",
        }
        login_form = {"token": "bootstrap-secret"}
        if password_mode:
            from pydantic import SecretStr

            from fyralis.app.source_admin_password import create_source_admin_password_hash

            config = config.model_copy(update={"admin_authentication": "password"})
            environment.pop("FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN")
            environment["FYRALIS_SOURCE_ADMIN_PASSWORD_HASH"] = create_source_admin_password_hash(
                SecretStr("synthetic-operator-password")
            ).get_secret_value()
            login_form = {"password": "synthetic-operator-password"}
        executable = runtime.compose_source_onboarding_runtime_v1(
            config, environment=environment, patch_secret=patch
        )
        app = executable.application
        headers = {"origin": config.origin, "content-type": "application/x-www-form-urlencoded"}
        assert app.handle("GET", "/sources", {}, b"").status == 401
        logged_in = app.handle("POST", "/session", headers, urlencode(login_form).encode())
        assert logged_in.status == 303
        cookie = logged_in.headers["Set-Cookie"].split(";", 1)[0]
        headers["cookie"] = cookie
        csrf = app._sessions[cookie.split("=", 1)[1]].csrf_token
        assert app.handle("GET", "/sources/notion/setup", headers, b"").status == 404

        def authorize():
            started = app.handle("GET", "/sources/jira/setup/oauth/start", headers, b"")
            assert started.status == 303
            state = parse_qs(urlsplit(started.headers["Location"]).query)["state"][0]
            return app.handle(
                "GET",
                "/oauth/jira/callback?" + urlencode({"state": state, "code": "provider-code"}),
                headers,
                b"",
            )

        grant = authorize()
        assert grant.status == 303
        assert requests == []
        stale = app.handle(
            "POST",
            "/sources/jira/setup/site",
            headers,
            urlencode(
                {"csrf_token": csrf, "generation": "3", "cloud_id": "cloud-synthetic"}
            ).encode(),
        )
        assert stale.status == 400
        assert b"Wait for the Secret projection" in stale.body
        assert not (tmp_path / "active/jira-installation.json").exists()
        assert token.encode() not in stale.body
        assert requests == []
        assert json.loads(projected)["access_token"] == token
        (mount / "credential").write_text(projected)
        for action, fields in (
            ("site", {"cloud_id": "cloud-synthetic"}),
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
        assert len(oauth_requests) == 2 and len(requests) == 5
        assert (tmp_path / "active/jira-installation.json").is_file()
        restarted = runtime.compose_source_onboarding_runtime_v1(
            config, environment=environment, patch_secret=patch
        )
        assert restarted.application.handle("GET", "/sources", headers, b"").status == 401
        executable.close()
        restarted.close()


@pytest.mark.parametrize("tls_enabled", [False, True])
def test_cli_closes_server_on_interrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tls_enabled: bool
) -> None:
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
    import ssl

    contexts = []

    class Context:
        def __init__(self, protocol):
            assert protocol == ssl.PROTOCOL_TLS_SERVER
            contexts.append(self)

        def load_cert_chain(self, certificate, private_key):
            assert (certificate, private_key) == (Path("cert.pem"), Path("key.pem"))

    monkeypatch.setattr(ssl, "SSLContext", Context)

    def build(application, **kwargs):
        assert kwargs["allow_non_loopback"] == tls_enabled
        assert kwargs["tls_context"] is (contexts[0] if tls_enabled else None)
        if tls_enabled:
            assert contexts[0].minimum_version == ssl.TLSVersion.TLSv1_2
        return Server()

    monkeypatch.setattr(source_onboarding_admin_http, "build_source_onboarding_admin_server", build)
    output = io.StringIO()
    args = ["source-onboarding", "--config", str(config_path)]
    if tls_enabled:
        args += ["--tls-certificate", "cert.pem", "--tls-private-key", "key.pem"]
    assert main(args, stdout=output, environ={}) == 0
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

    monkeypatch.setattr(runtime, "SlackNotionSourceOnboardingRuntimeV1", OAuthRuntime)
    monkeypatch.setattr(
        runtime,
        "compose_telegram_source_onboarding_runtime_v2",
        lambda *args, **kwargs: TelegramRuntime(),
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
    for source in ("slack", "notion", "telegram"):
        response = executable.application.handle(
            "GET", f"/sources/{source}/setup", {"cookie": cookie}, b""
        )
        assert response.status == 200
        assert response.body == b"mounted"
    executable.close()
    executable.close()
    assert closed == ["telegram"]


def test_runtime_mounts_every_catalog_source_when_all_source_configs_are_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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

    class CloseableRuntime:
        def __init__(self, name: str) -> None:
            self.binding = binding(name)
            self.mounted_app = Mounted()
            self.name = name

        def close(self) -> None:
            closed.append(self.name)

    class OAuthRuntime:
        def __init__(self, *args: object, **kwargs: object) -> None:
            self.bindings = {name: binding(name) for name in ("slack", "notion")}
            self.mounted_apps = {name: Mounted() for name in self.bindings}

    class GoogleRuntime:
        def __init__(self) -> None:
            self.service_bindings = {
                name: binding(f"google-{name}") for name in ("gmail", "calendar", "drive")
            }
            self.mounted_app = Mounted()

    machine_sources = tuple(
        SimpleNamespace(source_key=name)
        for name in ("fireflies", "grafana", "ashby", "hibob", "figma", "miro", "aws")
    )
    config = runtime.SourceOnboardingRuntimeConfigV1.model_construct(
        tenant_id="tenant-acme",
        origin="https://fyralis.example",
        jira=object(),
        google_workspace=object(),
        github=SimpleNamespace(policy=None),
        discord=object(),
        slack_notion=object(),
        telegram=object(),
        signal=object(),
        machine_sources=machine_sources,
        machine_raw_custody=SimpleNamespace(
            kafka_sasl_password_variable_name=None, s3=object(), kafka=object()
        ),
    )
    monkeypatch.setattr(runtime, "_compose_jira", lambda *a, **k: (binding("jira"), Mounted()))
    monkeypatch.setattr(
        runtime,
        "compose_google_workspace_source_onboarding_runtime_v1",
        lambda *a, **k: GoogleRuntime(),
    )
    monkeypatch.setattr(
        runtime,
        "compose_github_source_onboarding_runtime_v1",
        lambda *a, **k: CloseableRuntime("github"),
    )
    monkeypatch.setattr(
        runtime,
        "compose_discord_source_onboarding_runtime_v1",
        lambda *a, **k: CloseableRuntime("discord"),
    )
    monkeypatch.setattr(runtime, "SlackNotionSourceOnboardingRuntimeV1", OAuthRuntime)
    monkeypatch.setattr(
        runtime,
        "compose_telegram_source_onboarding_runtime_v2",
        lambda *a, **k: CloseableRuntime("telegram"),
    )
    monkeypatch.setattr(
        runtime,
        "compose_signal_source_onboarding_runtime_v1",
        lambda *a, **k: CloseableRuntime("signal"),
    )
    raw = SimpleNamespace(close=lambda: closed.append("raw"))
    monkeypatch.setattr(runtime, "compose_machine_onboarding_raw_custody_v1", lambda **kwargs: raw)
    monkeypatch.setattr(
        runtime,
        "compose_machine_source_onboarding_runtime_v1",
        lambda machine, **kwargs: SimpleNamespace(
            binding=binding(machine.source_key), mounted_app=Mounted()
        ),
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
    expected = {
        "slack",
        "notion",
        "jira",
        "github",
        "google_workspace",
        "fireflies",
        "grafana",
        "telegram",
        "discord",
        "hibob",
        "ashby",
        "aws",
        "figma",
        "miro",
    }
    for source in expected:
        response = executable.application.handle(
            "GET", f"/sources/{source}/setup", {"cookie": cookie}, b""
        )
        assert response.status == 200, (source, response.body)
    unsupported = executable.application.handle(
        "GET", "/sources/signal/setup", {"cookie": cookie}, b""
    )
    assert unsupported.status == 403
    assert b"No credential, device linking or activation is offered" in unsupported.body
    assert b"<form" not in unsupported.body
    executable.close()
    assert closed == ["raw", "signal", "telegram"]
