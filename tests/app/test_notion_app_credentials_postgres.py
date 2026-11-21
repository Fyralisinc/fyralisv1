"""B0: exact-role Notion app correction crosses real state/exchange/token custody."""

import base64
import json
from urllib.parse import parse_qs, urlsplit

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.notion_app_credentials import (
    NotionAppConfigurationError,
    NotionAppCredentialConfigV1,
    NotionAppCredentialStoreV1,
)
from fyralis.app.source_connection_lifecycle import SourceConnectionLifecycleV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretTargetV1,
    SourceCredentialProjectionPendingError,
)
from fyralis.app.source_onboarding_slack_notion_runtime import KubernetesSlackNotionTokenStoreV1
from fyralis.app.trial_onboarding_oauth import (
    NotionOAuthAuthorizationError,
    TrialOAuthCoordinator,
    TrialOAuthError,
    TrialOAuthStateStore,
)
from tests.app.test_source_onboarding_slack_notion_runtime import configuration
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database

CLIENT = "21111111-1111-4111-8111-111111111111"


@pytest.mark.postgres
@pytest.mark.parametrize("known_workspace", [False, True])
def test_b0_secure_app_projection_oauth_correction_restart_and_generation_fences(
    tmp_path, known_workspace
):
    tenant, connector, generation = "tenant-app-b0", "trial-notion-workspace-1", 3
    config = configuration(tmp_path)
    app_mount = tmp_path / "app"
    app_mount.mkdir(mode=0o700)
    for name in ("slack", "notion"):
        (tmp_path / name).mkdir(mode=0o700)
    appconfig = NotionAppCredentialConfigV1(
        secret_target=KubernetesSecretTargetV1("fyralis", "notion-app", "credential"),
        secret_mount_root=app_mount,
        state_directory=tmp_path / "app-state",
    )
    patches = {}

    def patch(*, target, merge_patch):
        patches[target.secret_name] = base64.b64decode(
            json.loads(merge_patch)["data"][target.secret_key]
        )

    response = {
        "token_type": "bearer",
        "access_token": "synthetic-access",
        "refresh_token": "synthetic-refresh",
        "workspace_id": "workspace-1",
        "bot_id": "bot-1",
    }
    queue = [
        (401, {}, b'{"error":"invalid_client","private":"DO-NOT-RENDER"}'),
        (200, {}, json.dumps(response).encode()),
        (
            200,
            {},
            json.dumps({**response, "access_token": "next", "refresh_token": "next-r"}).encode(),
        ),
        (200, {}, b'{"request_id":"synthetic-revoke-receipt"}'),
        (200, {}, json.dumps({**response, "workspace_id": "workspace-2"}).encode()),
    ]
    with (
        _disposable_database() as (dsn, roles, passwords),
        mock_source(queue) as (endpoint, requests),
    ):

        def connect():
            conn = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(conn, tenant)
            return conn

        store = PostgresSourceConnectionStoreV1(connect, tenant_id=tenant)

        def make_app(**overrides):
            return NotionAppCredentialStoreV1(
                appconfig,
                tenant_id=overrides.get("tenant_id", tenant),
                connector_installation_id=connector if known_workspace else None,
                installation_generation=generation,
                origin=overrides.get("origin", "https://trial.example"),
                store=store,
                patch_secret=patch,
            )

        app = make_app()
        with pytest.raises(NotionAppConfigurationError):
            app.load()
        with pytest.raises(NotionAppConfigurationError):
            app.configure(client_id="placeholder", client_secret=SecretStr("bad"))
        assert not patches and not requests
        app.configure(client_id=CLIENT, client_secret=SecretStr("wrong-secret"))
        (app_mount / "credential").write_bytes(patches["notion-app"])
        (app_mount / "credential").chmod(0o600)
        assert app.load().client_id == CLIENT
        wrong = app.load().binding
        tokens = KubernetesSlackNotionTokenStoreV1(
            configuration=config,
            patch_secret=patch,
            credential_versions=lambda provider, identity: store.credential_version_store(
                source_key=provider,
                connector_installation_id=identity,
                installation_generation=generation,
            ),
        )

        def coordinator(binding):
            states = TrialOAuthStateStore(
                durable_stores={
                    provider: store.oauth_state_store(
                        source_key=provider,
                        connector_installation_id=connector,
                        installation_generation=generation,
                    )
                    for provider in ("slack", "notion")
                }
            )
            return TrialOAuthCoordinator(
                config.oauth_settings("https://trial.example").model_copy(
                    update={"notion_api_origin": endpoint}
                ),
                states,
                tokens,
                # Must NEVER use environment fallback in opted-in mode.
                resolve_client_secret=lambda _: pytest.fail("legacy app secret fallback"),
                notion_app=make_app().load,
            )

        old = coordinator(wrong)
        url = old.begin("notion")
        query = parse_qs(urlsplit(url).query)
        state = query["state"][0]
        assert query["client_id"] == [CLIENT]
        assert query["redirect_uri"] == ["https://trial.example/oauth/notion/callback"]
        assert wrong not in url and "wrong-secret" not in url
        with pytest.raises(NotionOAuthAuthorizationError, match="Correct app setup") as failed:
            old.complete("notion", state=state, code="wrong-app-code")
        assert failed.value.code == "invalid_client" and "DO-NOT" not in str(failed.value)
        stale_state = parse_qs(urlsplit(old.begin("notion")).query)["state"][0]
        app.configure(client_id=CLIENT, client_secret=SecretStr("correct-secret"))
        with pytest.raises(SourceCredentialProjectionPendingError):
            app.load()
        assert len(requests) == 1
        (app_mount / "credential").write_bytes(patches["notion-app"])
        corrected = app.load().binding
        restarted = coordinator(corrected)
        with pytest.raises(TrialOAuthError, match="invalid"):
            restarted.complete("notion", state=stale_state, code="old-code")
        assert len(requests) == 1
        fresh = parse_qs(urlsplit(restarted.begin("notion")).query)["state"][0]
        result = coordinator(corrected).complete("notion", state=fresh, code="fresh-code")
        assert result.external_installation_id == "workspace-1"
        assert tokens.versions("notion").pending() is not None
        (tmp_path / "notion" / "credential").write_bytes(patches["notion-token"])
        (tmp_path / "notion" / "credential").chmod(0o600)
        bundle = tokens.resolve_bundle("notion")
        assert tokens.versions("notion").active() is not None
        rotated = coordinator(corrected).refresh(bundle)
        assert json.loads(rotated.get_secret_value())["refresh_token"] == "next-r"
        coordinator(corrected).revoke_notion(SecretStr("next"))
        assert len(requests) == 4
        assert all(
            header == "Basic " + base64.b64encode(f"{CLIENT}:correct-secret".encode()).decode()
            for _, header in requests[1:]
        )
        with pytest.raises(TrialOAuthError, match="invalid"):
            coordinator(corrected).complete("notion", state=fresh, code="replay")
        original_mount = (app_mount / "credential").read_bytes()
        altered = json.loads(original_mount)
        altered["client_secret"] = "unacknowledged-app"
        (app_mount / "credential").write_text(json.dumps(altered))
        with pytest.raises(NotionAppConfigurationError):
            app.load()
        (app_mount / "credential").write_bytes(original_mount)
        pointer = appconfig.state_directory / "generation-3" / "current"
        original_pointer = pointer.read_bytes()
        pointer.write_text("../outside")
        with pytest.raises(NotionAppConfigurationError):
            app.load()
        pointer.write_bytes(original_pointer)
        for changed in (make_app(tenant_id="foreign"), make_app(origin="https://other.example")):
            with pytest.raises(NotionAppConfigurationError):
                changed.load()
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=connector,
            installation_generation=generation,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        lifecycle.record_authorization_ready(
            installation_generation=generation, secret_reference=tokens.references["notion"]
        )
        # Persisted native authority locks the provider realm even for an initially unbound app.
        new_state = parse_qs(urlsplit(coordinator(corrected).begin("notion")).query)["state"][0]
        with pytest.raises(TrialOAuthError, match="unexpected workspace"):
            coordinator(corrected).complete("notion", state=new_state, code="foreign-workspace")
        assert tokens.versions("notion").pending() is None
        with pytest.raises(NotionAppConfigurationError, match="reconnect"):
            app.configure(client_id=CLIENT, client_secret=SecretStr("must-not-overwrite"))
        lifecycle.disconnect(installation_generation=generation)
        store.start_successor(
            connector_installation_id=connector, predecessor_generation=generation
        )
        with pytest.raises(NotionAppConfigurationError, match="older"):
            coordinator(corrected).refresh(bundle)
        assert len(requests) == 5


@pytest.mark.postgres
def test_b0_native_http_secret_correction_restart_and_explicit_successor_app_reuse(
    tmp_path, monkeypatch
):
    from urllib.parse import urlencode

    from fyralis.app import source_onboarding_slack_notion_runtime as runtime
    from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1

    tenant = "tenant-app-native-http"
    config = configuration(tmp_path).model_copy(update={"expected_notion_workspace_id": None})
    for name in ("slack", "notion", "app"):
        (tmp_path / name).mkdir(mode=0o700)
    appconfig = NotionAppCredentialConfigV1(
        secret_target=KubernetesSecretTargetV1("fyralis", "notion-app", "credential"),
        secret_mount_root=tmp_path / "app",
        state_directory=tmp_path / "app-state",
    )
    config = config.model_copy(update={"notion_app": appconfig})
    patches = {}
    unavailable = [False]

    def patch(*, target, merge_patch):
        if unavailable[0]:
            from fyralis.app.source_onboarding_credential_custody import (
                SourceCredentialCustodyError,
            )

            raise SourceCredentialCustodyError("DO-NOT-RENDER-API-BODY")
        patches[target.secret_name] = base64.b64decode(
            json.loads(merge_patch)["data"][target.secret_key]
        )

    response = {
        "token_type": "bearer",
        "access_token": "synthetic-native-access",
        "refresh_token": "synthetic-native-refresh",
        "workspace_id": "workspace-1",
        "bot_id": "bot-1",
    }
    queue = [
        (401, {}, b'{"error":"invalid_client","private":"PRIVATE-PROVIDER-BODY"}'),
        (200, {}, json.dumps(response).encode()),
        (
            200,
            {},
            json.dumps(
                {**response, "access_token": "new-generation", "refresh_token": "new-generation-r"}
            ).encode(),
        ),
    ]
    with (
        _disposable_database() as (dsn, roles, passwords),
        mock_source(queue) as (endpoint, requests),
    ):
        original = runtime.SlackNotionSourceOnboardingRuntimeConfigV1.oauth_settings
        monkeypatch.setattr(
            runtime.SlackNotionSourceOnboardingRuntimeConfigV1,
            "oauth_settings",
            lambda self, origin: original(self, origin).model_copy(
                update={"notion_api_origin": endpoint}
            ),
        )

        def connect():
            conn = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(conn, tenant)
            return conn

        store = PostgresSourceConnectionStoreV1(connect, tenant_id=tenant)

        def compose():
            return runtime.SlackNotionSourceOnboardingRuntimeV1(
                config,
                tenant_id=tenant,
                origin="https://trial.example",
                environment={},
                store=store,
                patch_secret=patch,
                _providers=("notion",),
            ).mounted_apps["notion"]

        app = compose()
        headers = {
            "origin": "https://trial.example",
            "content-type": "application/x-www-form-urlencoded",
        }

        def post(path, *, generation=3, csrf="csrf", **fields):
            return app.handle(
                "POST",
                path,
                headers,
                urlencode({"csrf_token": csrf, "generation": str(generation), **fields}).encode(),
                csrf_token="csrf",
            )

        def get(path):
            return app.handle("GET", path, {}, b"", csrf_token="csrf")

        initial = get("/")
        assert initial.status == 200 and b'type="password"' in initial.body
        assert b"https://trial.example/oauth/notion/callback" in initial.body
        assert b"Save app credentials" in initial.body
        assert b"App credentials saved" not in initial.body
        assert b"/sources/notion/setup/oauth/start" not in initial.body
        assert get("/oauth/start").status == 400 and not requests
        for token in ("", "wrong"):
            assert post(
                "/app/configure", csrf=token, client_id=CLIENT, client_secret="DO-NOT-ECHO"
            ).status in {400, 403}
        forbidden = app.handle(
            "POST",
            "/app/configure",
            {**headers, "origin": "https://foreign.example"},
            urlencode(
                {
                    "csrf_token": "csrf",
                    "generation": "3",
                    "client_id": CLIENT,
                    "client_secret": "DO-NOT-ECHO",
                }
            ).encode(),
            csrf_token="csrf",
        )
        assert forbidden.status == 403 and not patches
        bad = post("/app/configure", client_id="placeholder", client_secret="DO-NOT-ECHO")
        assert bad.status == 409 and b"DO-NOT-ECHO" not in bad.body
        assert not patches
        unavailable[0] = True
        failed_target = post("/app/configure", client_id=CLIENT, client_secret="wrong-app")
        assert (
            failed_target.status == 409 and b"provision its configured target" in failed_target.body
        )
        assert b"DO-NOT-RENDER" not in failed_target.body and not requests
        unavailable[0] = False
        assert post("/app/configure", client_id=CLIENT, client_secret="wrong-app").status == 303

        def project():
            path = tmp_path / "app" / "credential"
            path.write_bytes(patches["notion-app"])
            path.chmod(0o600)

        assert get("/oauth/start").status == 400 and not requests
        pending = get("/")
        assert b"App credentials saved" not in pending.body
        assert b"/sources/notion/setup/oauth/start" not in pending.body
        project()

        def assert_ready_navigation():
            page = get("/")
            assert page.headers["Cache-Control"] == "no-store"
            body = page.body
            assert b"App credentials saved" in body
            assert body.count(b"/sources/notion/setup/oauth/start") == 1
            assert body.index(b"/sources/notion/setup/oauth/start") < body.index(
                b"Create the customer-owned Notion"
            )
            assert body.index(b"/sources/notion/setup/oauth/start") < body.index(
                b'name="client_secret"'
            )
            assert b"Change app credentials (optional)" in body
            assert b"Leave this form blank" in body
            for value in (CLIENT.encode(), b"wrong-app", b"fixed-app"):
                assert value not in body

        assert_ready_navigation()
        start = get("/oauth/start")
        state = parse_qs(urlsplit(start.headers["Location"]).query)["state"][0]
        failed = get("/oauth/callback?" + urlencode({"state": state, "code": "bad-app"}))
        assert failed.status == 400 and b"Correct app setup" in failed.body
        assert b"PRIVATE-PROVIDER-BODY" not in failed.body and b"wrong-app" not in failed.body
        assert post("/app/configure", client_id=CLIENT, client_secret="fixed-app").status == 303
        # The durable receipt rejects the still-old projected pair even after process restart.
        app = compose()
        assert get("/oauth/start").status == 400 and len(requests) == 1
        assert b"/sources/notion/setup/oauth/start" not in get("/").body
        project()
        app = compose()
        assert_ready_navigation()
        start = get("/oauth/start")
        state = parse_qs(urlsplit(start.headers["Location"]).query)["state"][0]
        assert (
            get("/oauth/callback?" + urlencode({"state": state, "code": "corrected"})).status == 303
        )
        connector = "trial-notion-workspace-1"
        assert (
            store.load(
                connector_installation_id=connector, installation_generation=3
            ).snapshot.state
            is SourceConnectionStateV1.AUTHORIZATION_READY
        )
        assert post("/app/configure", client_id=CLIENT, client_secret="blocked-edit").status == 409
        # Native reviewed reconnect retires pending grant, allocates SETUP, then explicit app reuse.
        assert post("/reconnect").status == 303
        assert (
            store.credential_version_store(
                source_key="notion", connector_installation_id=connector, installation_generation=3
            ).pending()
            is None
        )
        assert post("/app/reuse", generation=4).status == 303
        assert len(requests) == 2
        assert b"/sources/notion/setup/oauth/start" not in get("/").body
        project()
        app = compose()
        assert_ready_navigation()
        state = parse_qs(urlsplit(get("/oauth/start").headers["Location"]).query)["state"][0]
        assert (
            get("/oauth/callback?" + urlencode({"state": state, "code": "fresh-successor"})).status
            == 303
        )
        assert (
            store.load(
                connector_installation_id=connector, installation_generation=4
            ).snapshot.state
            is SourceConnectionStateV1.AUTHORIZATION_READY
        )
        assert len(requests) == 3
        assert all(b"fixed-app" not in body for body in (initial.body, failed.body))
        assert all(
            value.headers.get("Cache-Control") == "no-store" for value in (initial, bad, failed)
        )
