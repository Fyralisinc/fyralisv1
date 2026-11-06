from __future__ import annotations

import io
import json
from pathlib import Path
from urllib.parse import urlencode

import pytest

from fyralis.app import source_onboarding_runtime as runtime
from fyralis.app.cli import main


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
        app = runtime.compose_source_onboarding_runtime_v1(config, environment=environment)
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
        assert restarted.handle("GET", "/sources", headers, b"").status == 401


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
    monkeypatch.setattr(runtime, "compose_source_onboarding_runtime_v1", lambda *a, **k: object())
    monkeypatch.setattr(
        source_onboarding_admin_http,
        "build_source_onboarding_admin_server",
        lambda *a, **k: Server(),
    )
    output = io.StringIO()
    assert main(["source-onboarding", "--config", str(config_path)], stdout=output, environ={}) == 0
    assert events == ["closed"]
    assert "bootstrap" not in output.getvalue()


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
