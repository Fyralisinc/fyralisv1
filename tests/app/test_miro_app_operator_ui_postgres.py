"""Native app bootstrap: protected HTTP correction, real exchange, custody and restart."""

import base64
import json
from urllib.parse import parse_qs, urlencode, urlsplit

import psycopg
import pytest

from fyralis.app import source_onboarding_miro
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.miro_app_credentials import MiroAppCredentialConfigV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretTargetV1,
    SourceCredentialCustodyError,
)
from fyralis.app.source_onboarding_machine_runtime import (
    MachineOnboardingRawCustodyV1,
    MiroSourceOnboardingRuntimeConfigV1,
    compose_machine_source_onboarding_runtime_v1,
)
from fyralis.app.source_onboarding_miro_oauth import MiroOAuthCoordinatorV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.app.test_miro_onboarding_successor_postgres import miro_preview_http  # noqa: F401
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database

ORIGIN = "https://localhost:8790"


@pytest.mark.postgres
def test_miro_app_native_http_first_install_correction_and_restart(
    tmp_path,
    monkeypatch,
    miro_preview_http,  # noqa: F811
):
    app_mount, token_mount = tmp_path / "app", tmp_path / "token"
    app_mount.mkdir(mode=0o700)
    token_mount.mkdir(mode=0o700)
    config = MiroSourceOnboardingRuntimeConfigV1(
        source_instance_id="miro:operator",
        connector_installation_id="miro-operator",
        installation_generation=1,
        canary_item_limit=10,
        secret_namespace="fyralis",
        secret_name="miro-token",
        secret_mount_root=token_mount,
        artifact_directory=tmp_path / "artifacts",
        required_compartments=frozenset({"company"}),
        native_credential_reference="secret-ref:miro/token",
        run_id="miro-app-operator",
        oauth_app=MiroAppCredentialConfigV1(
            secret_target=KubernetesSecretTargetV1("fyralis", "miro-app", "credential"),
            secret_mount_root=app_mount,
            state_directory=tmp_path / "app-state",
        ),
    )
    assert config.oauth_client_id is None and config.oauth_client_secret_reference is None
    patches, failing = {}, [True]

    def patch(*, target, merge_patch):
        if failing[0]:
            raise SourceCredentialCustodyError("private-api-body-MUST-NOT-RENDER")
        patches[target.secret_name] = base64.b64decode(
            json.loads(merge_patch)["data"][target.secret_key]
        )

    pair = {
        "access_token": "access-private",
        "refresh_token": "refresh-private",
        "token_type": "bearer",
        "expires_in": 3600,
        "team_id": "team-a",
        "user_id": "user-a",
    }
    queue = [
        (401, {}, b'{"private":"provider-private-MUST-NOT-RENDER"}'),
        (200, {}, json.dumps(pair).encode()),
    ]

    class Client:
        def __init__(self, authority, credential, **kwargs):
            self.authority = authority

        def read(self, checkpoint):
            if checkpoint.kind == "context":
                value = {
                    "type": "token",
                    "team": {"id": "team-a"},
                    "user": {"id": "user-a"},
                    "scopes": ["boards:read"],
                }
            elif checkpoint.kind == "discovery":
                value = {
                    "data": [{"id": "board-a", "name": "Reviewed board", "team": {"id": "team-a"}}],
                    "size": 1,
                    "total": 1,
                    "offset": 0,
                    "limit": self.authority.page_size,
                }
            else:
                raise AssertionError("Only identity/discovery use this seam")
            return json.dumps(value).encode()

    monkeypatch.setattr(source_onboarding_miro, "MiroReadOnlyClientV1", Client)
    original = MiroOAuthCoordinatorV1.__init__
    with _disposable_database() as (dsn, roles, passwords), mock_source(queue) as (api, requests):

        def init(self, **values):
            original(self, **{**values, "api_origin": api})

        monkeypatch.setattr(MiroOAuthCoordinatorV1, "__init__", init)

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, "tenant-miro-operator")
            return connection

        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-miro-operator")
        objects = InMemoryRawObjectStore()
        custody = MachineOnboardingRawCustodyV1(
            objects=objects, reader=objects, broker=InMemoryRawBroker()
        )

        def compose():
            return compose_machine_source_onboarding_runtime_v1(
                config,
                tenant_id="tenant-miro-operator",
                origin=ORIGIN,
                store=store,
                raw_custody=custody,
                patch_secret=patch,
                environment={},
            )

        runtime = compose()
        app = runtime.mounted_app
        rendered = []

        def handle(method, path, values=None, *, headers=None, csrf="csrf"):
            response = app.handle(
                method,
                path,
                headers
                if headers is not None
                else {"Origin": ORIGIN, "Content-Type": "application/x-www-form-urlencoded"},
                b"" if values is None else urlencode(values).encode(),
                csrf_token=csrf,
            )
            rendered.append(response.body)
            assert response.headers["Cache-Control"] == "no-store"
            return response

        form = {
            "csrf_token": "csrf",
            "generation": "1",
            "client_id": "first-client",
            "client_secret": "first-secret-private",
        }
        page = handle("GET", "/")
        assert page.status == 200 and b'type="password"' in page.body
        assert b"selected at creation" in page.body and b"boards:read" in page.body
        assert f"{ORIGIN}/oauth/miro/callback".encode() in page.body
        assert b"never paste it into this page" not in page.body
        assert handle("GET", "/oauth/start").status == 409
        assert not requests and not patches
        assert handle("POST", "/app/configure", form, csrf="").status == 403
        assert (
            handle("POST", "/app/configure", form, headers={"origin": "https://evil"}).status == 403
        )
        assert handle("POST", "/app/configure?secret=ignored", form).status == 405
        assert handle("POST", "/app/configure", {**form, "generation": "2"}).status == 400
        assert handle("POST", "/app/configure", {**form, "extra": "x"}).status == 400
        failed = handle("POST", "/app/configure", form)
        assert failed.status == 409 and b"provision its configured target" in failed.body
        failing[0] = False
        assert handle("POST", "/app/configure", form).status == 303
        assert handle("GET", "/oauth/start").status == 409
        assert not requests

        def project_app():
            path = app_mount / "credential"
            next_path = app_mount / "next"
            next_path.write_bytes(patches["miro-app"])
            next_path.chmod(0o440)
            next_path.replace(path)

        project_app()
        app = compose().mounted_app  # protected receipt and acknowledged digest survive restart

        def authorize(client):
            begun = handle("GET", "/oauth/start")
            assert begun.status == 303
            query = parse_qs(urlsplit(begun.headers["Location"]).query)
            assert query["client_id"] == [client]
            assert len(query["state"]) == 1
            callback = "/oauth/callback?" + urlencode(
                {
                    "state": query["state"][0],
                    "code": "code",
                    "client_id": client,
                }
            )
            return callback, handle("GET", callback)

        old_callback, rejected = authorize("first-client")
        assert rejected.status == 400 and b"Start a fresh Miro authorization" in rejected.body
        assert b'name="client_secret"' not in rejected.body  # callback has no trusted CSRF
        assert len(requests) == 1 and "miro-token" not in patches
        assert (
            handle(
                "POST",
                "/app/configure",
                {**form, "client_id": "correct-client", "client_secret": "correct-secret-private"},
            ).status
            == 303
        )
        assert handle("GET", "/oauth/start").status == 409
        project_app()
        app = compose().mounted_app
        assert handle("GET", old_callback).status == 400
        assert len(requests) == 1
        callback, accepted = authorize("correct-client")
        assert accepted.status == 303
        assert len(requests) == 2 and "miro-token" in patches
        snapshot = runtime.binding.current_lifecycle().snapshot
        assert snapshot.state.value == "authorization_ready"
        assert not snapshot.selected_scope_ids and snapshot.canary_item_count is None
        assert handle("GET", callback).status == 400 and len(requests) == 2
        assert handle("POST", "/app/configure", form).status == 409
        app = compose().mounted_app
        pending = handle("GET", "/")
        assert b"Verify team and discover boards" in pending.body
        assert not objects.write_count  # no content publication or fabricated grant scope
        token_path = token_mount / "credential"
        token_path.write_bytes(patches["miro-token"])
        token_path.chmod(0o600)

        def action(path, **fields):
            return handle("POST", path, {"csrf_token": "csrf", "generation": "1", **fields})

        assert action("/verify").status == 303
        assert action("/selection", resource_id="board:board-a").status == 303
        assert action("/canary").status == 303
        assert b"Sealed local parser preview: 1 item(s)" in handle("GET", "/").body
        assert action("/ready").status == 303
        assert action("/activate").status == 303
        app = compose().mounted_app
        assert runtime.binding.current_lifecycle().snapshot.state.value == "active"
        restarted = handle("GET", "/")
        assert restarted.status == 200
        assert b"Miro preview needs review" not in restarted.body
        assert runtime.binding.current_lifecycle().snapshot.selected_scope_ids == ("board:board-a",)
        assert not objects.write_count  # sealed canary is disabled/noncanonical
        joined = b"".join(rendered)
        for secret in (
            b"first-secret-private",
            b"correct-secret-private",
            b"access-private",
            b"refresh-private",
            b"private-api-body",
            b"provider-private",
        ):
            assert secret not in joined
