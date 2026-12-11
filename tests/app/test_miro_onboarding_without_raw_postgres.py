"""Top-level disabled Miro onboarding needs no production publication authority."""

import base64
import json
from urllib.parse import parse_qs, urlencode, urlsplit

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app import source_onboarding_machine_runtime as machine_runtime
from fyralis.app import source_onboarding_miro_canary as preview
from fyralis.app import source_onboarding_runtime as runtime
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_miro_oauth import MiroOAuthCoordinatorV1
from fyralis.connectors.http import SourceHttpClient
from fyralis.connectors.miro import native
from tests.deployment.test_database_access_postgres import _disposable_database
from tests.deployment.test_miro_app_poll_postgres import _provider

ORIGIN = "https://localhost:8790"


def _values(tmp_path, legacy_raw=False):
    values = {
        "tenant_id": "tenant-miro-no-raw",
        "origin": ORIGIN,
        "machine_sources": [
            {
                "source_key": "miro",
                "source_instance_id": "miro:reviewed-team",
                "connector_installation_id": "miro-reviewed",
                "installation_generation": 1,
                "canary_item_limit": 10,
                "secret_namespace": "fyralis",
                "secret_name": "miro-token",
                "secret_mount_root": str(tmp_path / "mount"),
                "artifact_directory": str(tmp_path / "artifacts"),
                "required_compartments": ["company"],
                "native_credential_reference": "secret-ref:miro/token",
                "run_id": "miro-no-raw",
                "oauth_client_id": "miro-client",
                "oauth_client_secret_reference": {"variable_name": "MIRO_CLIENT_SECRET"},
            }
        ],
    }
    if legacy_raw:
        values["machine_raw_custody"] = {
            "s3": {"bucket": "unused-raw", "region": "us-east-1", "retention_class": "raw-30d"},
            "kafka": {
                "bootstrap_servers": "unused.internal:9093",
                "client_id": "unused-onboarding",
            },
        }
    return values


def test_miro_only_configuration_accepts_no_production_raw_custody(tmp_path):
    config = runtime.SourceOnboardingRuntimeConfigV1.model_validate_json(
        json.dumps(_values(tmp_path))
    )
    assert config.machine_raw_custody is None


@pytest.mark.postgres
@pytest.mark.parametrize("legacy_raw", [False, True])
def test_native_top_factory_oauth_preview_activate_without_publication_authority(
    tmp_path, monkeypatch, legacy_raw
):
    config = runtime.SourceOnboardingRuntimeConfigV1.model_validate_json(
        json.dumps(_values(tmp_path, legacy_raw))
    )
    machine = config.machine_sources[0]
    machine.secret_mount_root.mkdir(mode=0o700)
    board = {
        "id": "board-a",
        "name": "Reviewed board",
        "team": {"id": "team-a"},
        "modifiedAt": "2026-11-15T01:02:03Z",
    }
    context = {
        "type": "token",
        "team": {"id": "team-a"},
        "user": {"id": "user-a"},
        "scopes": ["boards:read"],
    }
    queue = [
        (200, value)
        for value in (
            {
                "access_token": "synthetic-access",
                "refresh_token": "synthetic-refresh",
                "expires_in": 3600,
                "token_type": "bearer",
                "team_id": "team-a",
                "user_id": "user-a",
            },
            context,
            {"data": [board], "size": 1, "total": 1, "offset": 0, "limit": 50},
            context,
            board,
            {
                "data": [
                    {
                        "id": "item-a",
                        "type": "text",
                        "modifiedAt": "2026-11-15T01:02:03Z",
                        "data": {"content": "Sealed preview"},
                    }
                ],
                "size": 1,
                "total": 1,
            },
        )
    ]

    def forbidden(*_, **__):
        raise AssertionError("Disabled Miro onboarding must not construct raw publication adapters")

    monkeypatch.setattr(runtime, "compose_machine_onboarding_raw_custody_v1", forbidden)
    monkeypatch.setattr(machine_runtime, "compose_machine_onboarding_raw_custody_v1", forbidden)
    monkeypatch.setattr(machine_runtime, "S3RawObjectStore", forbidden)
    monkeypatch.setattr(machine_runtime, "KafkaConfirmedPublisher", forbidden)
    with (
        _disposable_database() as (dsn, roles, passwords),
        _provider(queue) as (endpoint, requests),
    ):
        monkeypatch.setattr(
            machine_runtime,
            "MiroOAuthCoordinatorV1",
            lambda **kw: MiroOAuthCoordinatorV1(api_origin=endpoint, **kw),
        )

        def client(**kwargs):
            assert kwargs.pop("base_url") == "https://api.miro.com"
            return SourceHttpClient(base_url=endpoint, **kwargs)

        monkeypatch.setattr(native, "SourceHttpClient", client)
        monkeypatch.setattr(preview, "SourceHttpClient", client)
        projected = []

        def patch(*, target, merge_patch):
            projected.append(base64.b64decode(json.loads(merge_patch)["data"][target.secret_key]))

        source_url = make_conninfo(
            dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
        )

        def connect():
            conn = psycopg.connect(source_url)
            bind_tenant_session(conn, config.tenant_id)
            return conn

        store = PostgresSourceConnectionStoreV1(connect, tenant_id=config.tenant_id)
        executable = runtime.compose_source_onboarding_runtime_v1(
            config,
            environment={
                "FYRALIS_DATABASE_URL": source_url,
                "FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN": "synthetic-bootstrap",
                "MIRO_CLIENT_SECRET": "synthetic-app",
            },
            patch_secret=patch,
        )
        app = executable.application
        prefix = "/sources/miro/setup"
        headers = {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"}
        assert app.handle("GET", prefix, {}, b"").status == 401
        login = app.handle("POST", "/session", headers, b"token=synthetic-bootstrap")
        cookie = login.headers["Set-Cookie"].split(";", 1)[0]
        headers["cookie"] = cookie
        csrf = app._sessions[cookie.split("=", 1)[1]].csrf_token
        begun = app.handle("GET", prefix + "/oauth/start", headers, b"")
        assert begun.status == 303
        nonce = parse_qs(urlsplit(begun.headers["Location"]).query)["state"][0]
        callback = prefix + f"/oauth/callback?state={nonce}&code=code&client_id=miro-client"
        assert app.handle("GET", callback, headers, b"").status == 303
        assert len(projected) == 1 and len(requests) == 1
        path = machine.secret_mount_root / "credential"
        path.write_bytes(projected[0])
        path.chmod(0o600)

        def post(action, **values):
            body = urlencode({"csrf_token": csrf, "generation": "1", **values}, doseq=True).encode()
            return app.handle("POST", prefix + action, headers, body)

        assert post("/verify").status == 303
        assert post("/selection", resource_id="board:board-a").status == 303
        assert post("/ready").status == 400
        assert post("/canary").status == 303
        assert len(requests) == 6 and not queue
        with connect() as conn:
            assert conn.execute("SELECT current_user").fetchone() == (roles["source-runtime"],)
            assert conn.execute(
                "SELECT count(*) FROM connector_runtime.ingestion_installations"
            ).fetchone() == (0,)
            assert conn.execute(
                "SELECT count(*) FROM connector_runtime.miro_runtime_checkpoints"
            ).fetchone() == (0,)
        assert post("/ready").status == 303
        assert post("/activate").status == 303
        assert (
            store.load(
                connector_installation_id=machine.connector_installation_id,
                installation_generation=1,
            ).snapshot.state.value
            == "active"
        )
        assert len(requests) == 6 and not executable._close_callbacks
        executable.close()
