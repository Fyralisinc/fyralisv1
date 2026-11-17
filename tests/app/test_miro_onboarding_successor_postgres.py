"""Actual nonowner Miro HTTP/custody correction; provider endpoints are finite fake seams."""

import base64
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlencode, urlsplit

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app import source_onboarding_miro
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_machine_runtime import (
    MachineOnboardingRawCustodyV1,
    MiroSourceOnboardingRuntimeConfigV1,
    compose_machine_source_onboarding_runtime_v1,
)
from fyralis.app.source_onboarding_miro_oauth import MiroOAuthCoordinatorV1, MiroOAuthError
from fyralis.connectors.http import SourceAuthenticationError, SourceHttpError
from fyralis.connectors.miro import authority_digest
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.deployment.test_database_access_postgres import _disposable_database

ORIGIN = "https://localhost:8790"
TIME = "2026-11-15T01:02:03.123456Z"


def raw(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


@pytest.fixture
def miro_preview_http(monkeypatch):
    """Mock only the provider boundary; preview uses the real bounded HTTP client."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from fyralis.app import source_onboarding_miro_canary as preview
    from fyralis.connectors.http import SourceHttpClient

    state = {"identity": lambda: ("team-a", "user-a"), "requests": []}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            state["requests"].append(self.path)
            team, user = state["identity"]()
            if path == "/v1/oauth-token":
                value = {
                    "type": "token",
                    "team": {"id": team},
                    "user": {"id": user},
                    "scopes": ["boards:read"],
                }
            elif path.endswith("/items"):
                assert parse_qs(urlsplit(self.path).query) == {"limit": ["10"]}
                value = {
                    "data": [
                        {
                            "id": "preview-item",
                            "type": "text",
                            "modifiedAt": TIME,
                            "data": {"content": "Actual sealed bounded work"},
                        }
                    ],
                    "size": 1,
                    "total": 1,
                }
            else:
                value = {
                    "id": path.split("/")[-1],
                    "name": "Reviewed",
                    "team": {"id": team},
                    "modifiedAt": TIME,
                }
            self.send_response(200)
            self.end_headers()
            self.wfile.write(raw(value))

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def client(*, base_url, **values):
        assert base_url == "https://api.miro.com"
        return SourceHttpClient(base_url=f"http://127.0.0.1:{server.server_port}", **values)

    monkeypatch.setattr(preview, "SourceHttpClient", client)
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.postgres
def test_miro_native_http_fresh_grant_projection_successor_scope_restart_and_old_fences(
    tmp_path, monkeypatch, miro_preview_http
):
    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, "tenant-miro-ui")
            return connection

        with connect() as connection:
            assert connection.execute("SELECT current_user").fetchone() == (
                roles["source-runtime"],
            )
        mount = tmp_path / "mount"
        mount.mkdir()
        config = MiroSourceOnboardingRuntimeConfigV1(
            source_instance_id="miro:reviewed-team",
            connector_installation_id="miro-reviewed",
            installation_generation=1,
            canary_item_limit=10,
            secret_namespace="fyralis",
            secret_name="miro-token",
            secret_mount_root=mount,
            artifact_directory=tmp_path / "artifacts",
            required_compartments=frozenset({"company"}),
            native_credential_reference="secret-ref:miro/token",
            run_id="miro-native-ui",
            oauth_client_id="miro-client",
            oauth_client_secret_reference={"variable_name": "MIRO_CLIENT_SECRET"},
        )
        with pytest.raises(ValueError):
            MiroSourceOnboardingRuntimeConfigV1.model_validate(
                {**config.model_dump(), "canary_item_limit": 1}
            )
        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-miro-ui")
        projected = []

        def patch(*, target, merge_patch):
            projected.append(base64.b64decode(json.loads(merge_patch)["data"][target.secret_key]))

        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        custody = MachineOnboardingRawCustodyV1(objects=objects, reader=objects, broker=broker)
        exchanges, revokes, reads = [], [], []
        response_team, response_user = ["team-a"], ["user-a"]
        read_failure = [None]
        board_names = {
            "board-a": "<script>alert(1)</script> Planning & Review",
            "board-b": "Project delivery",
        }
        miro_preview_http["identity"] = lambda: (response_team[0], response_user[0])

        def token_request(self, url, parameters, *, form_body=False):
            assert form_body == (parameters["grant_type"] == "refresh_token")
            exchanges.append(parameters["grant_type"])
            return {
                "access_token": f"access-{len(exchanges)}",
                "refresh_token": f"refresh-{len(exchanges)}",
                "token_type": "bearer",
                "expires_in": 3600,
                "team_id": response_team[0],
                "user_id": response_user[0],
            }

        monkeypatch.setattr(MiroOAuthCoordinatorV1, "_token_request", token_request)
        monkeypatch.setattr(
            MiroOAuthCoordinatorV1, "revoke", lambda self, pair: revokes.append(True)
        )

        class Client:
            def __init__(self, authority, credential, **kwargs):
                self.authority = authority
                self.authority_digest = authority_digest(authority)

            def read(self, checkpoint):
                reads.append(checkpoint.kind)
                if read_failure[0] is not None:
                    raise read_failure[0]
                if checkpoint.kind == "context":
                    return raw(
                        {
                            "type": "token",
                            "team": {"id": self.authority.team_id},
                            "user": {"id": self.authority.user_id},
                            "scopes": ["boards:read"],
                        }
                    )
                if checkpoint.kind == "discovery":
                    return raw(
                        {
                            "data": [
                                {"id": board, "name": board_names[board], "team": {"id": "team-a"}}
                                for board in ("board-a", "board-b")
                            ],
                            "size": 2,
                            "total": 2,
                            "offset": 0,
                            "limit": self.authority.page_size,
                        }
                    )
                board = self.authority.selected_board_ids[checkpoint.board_index]
                if checkpoint.kind == "board":
                    return raw(
                        {
                            "id": board,
                            "name": "Reviewed",
                            "team": {"id": "team-a"},
                            "modifiedAt": TIME,
                        }
                    )
                return raw(
                    {
                        "data": [
                            {
                                "id": f"item-{board}",
                                "type": "text",
                                "modifiedAt": TIME,
                                "data": {"content": "Bounded synthetic work"},
                            }
                        ],
                        "size": 1,
                        "limit": self.authority.page_size,
                    }
                )

        monkeypatch.setattr(source_onboarding_miro, "MiroReadOnlyClientV1", Client)

        def compose():
            return compose_machine_source_onboarding_runtime_v1(
                config,
                tenant_id="tenant-miro-ui",
                origin=ORIGIN,
                store=store,
                raw_custody=custody,
                patch_secret=patch,
                environment={"MIRO_CLIENT_SECRET": "test-app-secret"},
            )

        runtime = compose()
        app = runtime.mounted_app

        def state():
            return runtime.binding.current_lifecycle().snapshot

        def post(path, generation, **values):
            return app.handle(
                "POST",
                path,
                {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
                urlencode(
                    {"csrf_token": "csrf", "generation": str(generation), **values}, doseq=True
                ).encode(),
                csrf_token="csrf",
            )

        callbacks = []

        def authorize(generation):
            begun = app.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf")
            assert begun.status == 303
            nonce = parse_qs(urlsplit(begun.headers["Location"]).query)["state"][0]
            callback = f"/oauth/callback?state={nonce}&code=code&client_id=miro-client"
            callbacks.append(callback)
            return app.handle(
                "GET",
                callback,
                {},
                b"",
                csrf_token="csrf",
            )

        assert authorize(1).status == 303
        assert state().state.value == "authorization_ready"
        pending_response = post("/verify", 1)
        assert pending_response.status == 409
        assert b"/sources/miro/setup/reconnect" in pending_response.body
        assert b'name="credential"' not in pending_response.body
        assert len(exchanges) == 1
        assert app.handle("GET", callbacks[-1], {}, b"", csrf_token="csrf").status == 400
        assert len(exchanges) == 1 and len(projected) == 1
        (mount / "credential").write_bytes(projected[-1])
        friendly = board_names["board-a"]
        for malformed_name in (None, "x" * 4097):
            board_names["board-a"] = malformed_name
            assert post("/verify", 1).status == 400
            assert state().state.value == "authorization_ready"
        board_names["board-a"] = friendly
        assert post("/verify", 1).status == 303
        scope_page = app.handle("GET", "/", {}, b"", csrf_token="csrf")
        assert b"&lt;script&gt;alert(1)&lt;/script&gt; Planning &amp; Review" in scope_page.body
        assert b"<script>alert(1)</script>" not in scope_page.body
        assert b"Project delivery" in scope_page.body
        # Native partial restart must retain the verified namespace before scope selection.
        app = compose().mounted_app
        assert post("/selection", 1, resource_id=["board:board-a", "board:board-b"]).status == 303
        assert post("/ready", 1).status == 400
        assert state().state.value == "scope_selected"
        assert post("/canary", 1).status == 303
        preview_page = app.handle("GET", "/", {}, b"", csrf_token="csrf")
        assert b"Sealed local parser preview: 1 item(s)" in preview_page.body
        assert b"No preview content was published" in preview_page.body
        assert not broker.messages and objects.write_count == 0
        assert not (tmp_path / "artifacts" / "enabled.json").exists()
        assert post("/ready", 1).status == 303
        assert post("/activate", 1).status == 303
        assert state().state.value == "active"
        old_runtime = app._current()
        old_app = old_runtime.mounted_app
        old_operations = old_app._bridge._verify.__self__
        old_oauth = old_app._oauth
        versions = store.credential_version_store(
            source_key="miro", connector_installation_id="miro-reviewed", installation_generation=1
        )
        assert versions.active() is not None
        # Closed native request controls are checked before any credential/lifecycle effect.
        for headers, body, expected in (
            (
                {
                    "origin": "https://foreign.example",
                    "content-type": "application/x-www-form-urlencoded",
                },
                b"csrf_token=csrf&generation=1",
                403,
            ),
            (
                {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
                b"csrf_token=wrong&generation=1",
                403,
            ),
            (
                {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
                b"csrf_token=csrf&generation=0",
                400,
            ),
            (
                {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
                b"csrf_token=csrf&csrf_token=csrf&generation=1",
                400,
            ),
        ):
            assert (
                app.handle("POST", "/reconnect", headers, body, csrf_token="csrf").status
                == expected
            )
            assert state().installation_generation == 1 and state().state.value == "active"
            assert len(projected) == 1 and not revokes
        assert post("/credentials", 1, credential="forbidden-raw-paste").status == 404
        # Lease contention must leave the original grant and lifecycle intact.
        active = versions.active()
        now = datetime.now(UTC)
        assert versions.claim_refresh(
            active.credential_version,
            owner="other-worker",
            now=now,
            lease_expires_at=now + timedelta(minutes=1),
        )
        assert post("/reconnect", 1).status == 400
        assert state().state.value == "active" and state().installation_generation == 1
        versions.release_refresh(active.credential_version, owner="other-worker")
        assert post("/reconnect", 1).status == 303
        assert state().installation_generation == 2 and state().state.value == "setup"
        assert versions.active() is None and versions.pending() is None
        assert not revokes
        assert (
            old_app.handle(
                "POST",
                "/reconnect",
                {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
                b"csrf_token=csrf&generation=1",
                csrf_token="csrf",
            ).status
            == 400
        )
        assert state().installation_generation == 2
        calls, writes = len(exchanges), len(projected)
        assert old_app.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf").status == 400
        with pytest.raises(MiroOAuthError):
            old_operations._refresh_credential()
        with pytest.raises(MiroOAuthError):
            old_oauth.refresh(SecretStr(projected[-1].decode()))
        assert (len(exchanges), len(projected)) == (calls, writes)
        # A team switch fails before credential custody; correction requires a fresh one-use state.
        response_team[0] = "foreign-team"
        assert authorize(2).status == 400
        assert len(projected) == writes and state().state.value == "setup"
        response_team[0], response_user[0] = "team-a", "another-user"
        assert authorize(2).status == 303
        (mount / "credential").write_bytes(projected[-1])
        assert post("/verify", 2).status == 303
        assert state().authority_reference == "team:team-a:user:another-user"
        assert state().selected_scope_ids == ()
        assert post("/selection", 2, resource_id=["board:board-a"]).status == 303
        page = app.handle("GET", "/", {}, b"", csrf_token="csrf")
        assert b"Reviewed production bound: at most 20 pages" in page.body
        assert b"complete inventory" in page.body
        assert post("/canary", 2).status == 303
        assert post("/ready", 2).status == 303
        assert post("/activate", 2).status == 303
        assert state().selected_scope_ids == ("board:board-a",)
        assert (tmp_path / "artifacts" / "generation-2" / "enabled.json").is_file()
        restarted = compose()
        assert restarted.binding.current_lifecycle().snapshot == state()
        assert restarted.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").status == 200
        # Known transport failures remain retryable; a finite authentication denial fences
        # only Miro and remains visible after restart, without repeating provider work on GET.
        assert post("/reconnect", 2).status == 303
        assert authorize(3).status == 303
        (mount / "credential").write_bytes(projected[-1])
        read_failure[0] = SourceHttpError("transport-sensitive-sentinel")
        assert post("/verify", 3).status == 409
        assert state().state.value == "authorization_ready"
        assert b'name="credential"' not in post("/verify", 3).body
        read_failure[0] = RuntimeError("programming-sensitive-sentinel")
        with pytest.raises(RuntimeError, match="programming-sensitive-sentinel"):
            post("/verify", 3)
        read_failure[0] = SourceAuthenticationError("credential-sensitive-sentinel")
        denied = post("/verify", 3)
        assert denied.status == 409 and b"Reconnect Miro" in denied.body
        assert b"sensitive-sentinel" not in denied.body
        assert state().state.value == "action_required"
        read_count = len(reads)
        attention = compose()
        assert attention.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").status == 200
        assert attention.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").status == 200
        assert len(reads) == read_count
        read_failure[0] = None
        assert post("/reconnect", 3).status == 303
        assert authorize(4).status == 303
        # Simulate a mount-delayed intent whose native metadata has expired. Use native
        # staging with an earlier legal observation, never an owner/SQL lifecycle reset.
        fourth = store.credential_version_store(
            source_key="miro", connector_installation_id="miro-reviewed", installation_generation=4
        )
        fourth.require_reconnect(fourth.pending().credential_version, now=datetime.now(UTC))
        fourth.stage_projection(
            SecretStr(projected[-1].decode()),
            now=datetime.now(UTC) - timedelta(hours=2),
            provider_expires_at=datetime.now(UTC) - timedelta(hours=1),
        )
        assert post("/verify", 4).status == 409
        assert state().state.value == "action_required" and fourth.pending() is None
        assert len(reads) == read_count
        assert post("/reconnect", 4).status == 303
        assert authorize(5).status == 303
        (mount / "credential").write_bytes(projected[-1])
        assert post("/verify", 5).status == 303
        assert post("/selection", 5, resource_id=["board:board-a"]).status == 303
        assert post("/canary", 5).status == 303
        assert post("/ready", 5).status == 303
        assert post("/activate", 5).status == 303
        fifth = store.credential_version_store(
            source_key="miro", connector_installation_id="miro-reviewed", installation_generation=5
        )
        current_operations = app._current().mounted_app._bridge._verify.__self__
        assert fifth.active().credential_version == 1
        current_operations._refresh_credential()
        assert exchanges[-1] == "refresh_token"
        assert fifth.active().credential_version == 1 and fifth.pending().credential_version == 2
        (mount / "credential").write_bytes(projected[-1])
        current_operations._access_token(state().secret_reference)
        assert fifth.active().credential_version == 2 and fifth.pending() is None
        # Explicit disconnect retains the provider revoke path, unlike reviewed reconnect.
        assert post("/disconnect", 5).status == 303
        assert revokes == [True] and state().state.value == "disconnected"
        assert fifth.active() is None and fifth.pending() is None

        # Legacy full-run receipts are retained as history, never reinterpreted as previews.
        assert post("/reconnect", 5).status == 303
        assert authorize(6).status == 303
        (mount / "credential").write_bytes(projected[-1])
        assert post("/verify", 6).status == 303
        assert post("/selection", 6, resource_id=["board:board-a"]).status == 303
        assert post("/canary", 6).status == 303
        legacy_path = tmp_path / "artifacts" / "generation-6" / "canary.json"
        legacy_path.write_text(
            json.dumps(
                {
                    "authority_digest": "a" * 64,
                    "completed_checkpoint": {"kind": "done"},
                    "raw_digests": ["b" * 64] * 4,
                }
            )
        )
        legacy_path.chmod(0o600)
        blocked = post("/ready", 6)
        assert blocked.status == 400 and b"Reconnect" in blocked.body
        assert state().state.value == "canary_passed"
        restarted_legacy = compose()
        page = restarted_legacy.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
        assert (
            page.status == 200
            and b"previous Miro canary" in page.body
            and b"Reconnect Miro" in page.body
        )
        assert post("/reconnect", 6).status == 303
        assert authorize(7).status == 303
        (mount / "credential").write_bytes(projected[-1])
        assert post("/verify", 7).status == 303
        assert post("/selection", 7, resource_id=["board:board-a"]).status == 303
        assert post("/canary", 7).status == 303
        assert post("/ready", 7).status == 303 and post("/activate", 7).status == 303
        assert state().state.value == "active"
        assert "completed_checkpoint" in legacy_path.read_text()
        assert not broker.messages and objects.write_count == 0
