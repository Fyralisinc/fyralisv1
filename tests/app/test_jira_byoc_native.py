"""New broker credentials through real native onboarding, projection and refresh boundaries."""

import base64
import hashlib
import json
import threading
import time
from contextlib import contextmanager
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import build_opener

import pytest
from cryptography.fernet import Fernet

from fyralis.app import source_onboarding_runtime as runtime
from fyralis.app.jira_byoc_broker import JiraBrokerEnrollment, JiraByocBroker
from fyralis.app.jira_byoc_http import JiraBrokerHttpApp, jira_broker_http_server
from fyralis.app.jira_byoc_store import EncryptedJiraBrokerStore
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialRefreshTransientError
from tests.app.test_jira_byoc_broker_core import Provider
from tests.app.test_jira_byoc_http import CREDENTIAL, NoRedirect
from tests.app.test_source_onboarding_jira import SITE, _discovery_responses
from tests.app.test_source_onboarding_jira_http import _post
from tests.app.test_source_onboarding_jira_successor import _canary_responses, _finish
from tests.app.test_source_onboarding_runtime import _config, _parse
from tests.connectors.test_source_http import mock_source


@contextmanager
def backend(tmp_path):
    class NativeProvider(Provider):
        def result(self):
            result = super().result()
            result["expires_at"] = time.time() + 3600
            result["sites"] = [
                {"cloud_id": SITE.cloud_id, "name": SITE.name, "site_url": SITE.site_url}
            ]
            return result

    provider = NativeProvider()
    enrollment = JiraBrokerEnrollment(
        "native-qa",
        "tenant-acme",
        "jira-acme",
        "https://fyralis.example/oauth/jira/callback",
        hashlib.sha256(CREDENTIAL.encode()).hexdigest(),
    )
    broker = JiraByocBroker(
        store=EncryptedJiraBrokerStore(
            tmp_path / "broker-private" / "state.db", encryption_key=Fernet.generate_key()
        ),
        provider=provider,
        enrollments=(enrollment,),
        now=time.time,
    )
    server = jira_broker_http_server(JiraBrokerHttpApp(broker), ("127.0.0.1", 0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield provider, broker, f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def config(tmp_path, base):
    values = _config(tmp_path)
    jira = values["jira"]
    jira.pop("oauth_client_id")
    jira.pop("oauth_client_secret_reference")
    jira["installation_generation"] = 1
    jira["byoc_broker"] = {
        "base_url": base,
        "deployment_id": "native-qa",
        "credential_reference": {"variable_name": "JIRA_ENROLLMENT"},
    }
    return _parse(values)


def callback(app, base):
    issued = app.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf-token")
    assert issued.status == 303, issued.body
    state = parse_qs(urlsplit(issued.headers["Location"]).query)["state"][0]
    with pytest.raises(HTTPError) as result:
        build_opener(NoRedirect()).open(
            base + "/oauth/jira/callback?state=" + state + "&code=provider-code"
        )
    assert result.value.code == 303
    return app.handle(
        "GET",
        "/oauth/callback?" + urlsplit(result.value.headers["Location"]).query,
        {},
        b"",
        csrf_token="csrf-token",
    )


def test_broker_native_onboarding_refresh_cold_recompose_and_explicit_successor(
    tmp_path, connection_factory, monkeypatch
):
    with (
        backend(tmp_path) as (provider, _broker, base),
        mock_source([*_discovery_responses(), *_canary_responses()]) as (origin, _requests),
    ):
        cfg = config(tmp_path, base)
        cfg.jira.secret_mount_root.mkdir()
        original = runtime.JiraSourceOnboardingBridgeV1
        monkeypatch.setattr(
            runtime,
            "JiraSourceOnboardingBridgeV1",
            lambda **kw: original(**kw, provider_free_base_url=origin),
        )
        store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id=cfg.tenant_id)
        patches = []

        def patch(*, target, merge_patch):
            payload = json.loads(merge_patch)
            patches.append(payload)
            path = cfg.jira.secret_mount_root / "credential"
            path.write_bytes(base64.b64decode(payload["data"]["credential"]))
            path.chmod(0o600)

        def compose():
            return runtime._compose_jira(
                cfg,
                cfg.jira,
                store=store,
                environment={"JIRA_ENROLLMENT": CREDENTIAL},
                patch_secret=patch,
            )

        binding, app = compose()
        page = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
        assert b"Continue with Atlassian" in page.body and b'name="client_secret"' not in page.body
        assert (
            b"publisher configuration" not in page.body
            and b"Fyralis retains the refresh grant" in page.body
        )
        assert callback(app, base).status == 303
        assert len(patches) == 1 and "PRIVATE-REFRESH" not in json.dumps(patches)

        def bundle():
            return json.loads((cfg.jira.secret_mount_root / "credential").read_text())

        assert bundle()["schema_version"] == "jira-broker-access-v1"
        assert "refresh_token" not in bundle()
        assert (
            _post(
                app,
                "/site",
                [("csrf_token", "csrf-token"), ("generation", "1"), ("cloud_id", SITE.cloud_id)],
            ).status
            == 303
        )
        _finish(app, 1)
        bridge = app._current()[2]
        manager = bridge._credential_manager
        manager.credential(force_refresh=True)
        assert provider.rotations == 1 and bundle()["revision"] == 2
        manager.credential()  # Confirm the existing versioned Secret projection before comparison.
        active = manager._versions.active()
        opener = bridge._oauth._opener

        class Offline:
            def open(self, *args, **kwargs):
                raise URLError("simulated connection outage")

        bridge._oauth._opener = Offline()
        with pytest.raises(SourceOAuthCredentialRefreshTransientError):
            manager.credential(force_refresh=True)
        assert manager._versions.active().credential_version == active.credential_version
        bridge._oauth._opener = opener
        # Cold native composition sees mounted confirmed access credentials; no publisher secret.
        binding, app = compose()
        assert binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
        assert (
            app._current()[2]
            ._credential_manager.credential()
            .secret.get_secret_value()
            .startswith("access-")
        )
        assert provider.exchanges == 1
        assert (
            _post(app, "/reconnect", [("csrf_token", "csrf-token"), ("generation", "1")]).status
            == 303
        )
        assert binding.current_lifecycle().snapshot.installation_generation == 2
        assert binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.SETUP
        # Old access is not copied into successor; fresh consent is required.
        assert len(patches) == 2
        nextpage = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
        assert (
            b"Continue with Atlassian" in nextpage.body
            and b"Review current grant" not in nextpage.body
        )
        assert callback(app, base).status == 303
        assert provider.exchanges == 2 and bundle()["installation_generation"] == 2
        assert all(
            "client_secret" not in base64.b64decode(p["data"]["credential"]).decode()
            and "refresh_token" not in base64.b64decode(p["data"]["credential"]).decode()
            for p in patches
        )


def test_broker_config_forbids_direct_secret_fallback_and_transport_downgrade(tmp_path):
    cfg = config(tmp_path, "https://authorization.example")
    values = cfg.model_dump(mode="json", exclude_unset=True)
    for extra in [
        {"oauth_client_id": "should-not-be-in-byoc"},
        {"oauth_client_secret_reference": {"variable_name": "PUBLISHER_SECRET"}},
    ]:
        with pytest.raises(ValueError, match="publisher credentials"):
            _parse({**values, "jira": {**values["jira"], **extra}})
    with pytest.raises(ValueError):
        config(tmp_path, "http://authorization.example")
