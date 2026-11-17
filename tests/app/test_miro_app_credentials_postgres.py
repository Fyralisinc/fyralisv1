"""MB0: app correction crosses native exact-role state, HTTP exchange and token custody."""

import base64
import json
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.miro_app_credentials import (
    MiroAppConfigurationError,
    MiroAppCredentialConfigV1,
    MiroAppCredentialStoreV1,
    MiroAppProjectionPending,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialManagerV1
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
    SourceCredentialProjectionPendingError,
    SourceOnboardingCredentialEntryV1,
)
from fyralis.app.source_onboarding_miro_oauth import (
    MiroOAuthCoordinatorV1,
    MiroOAuthError,
    miro_access_token_from_bundle,
    miro_token_bundle_expiration,
)
from fyralis.app.source_onboarding_miro_runtime import (
    MiroCredentialResolver,
    MiroVersionedCredentialStore,
)
from fyralis.foundation import FrozenClock
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("mistake", ["client-pair", "nonrotating-app"])
def test_mb0_native_app_correction_rotation_revoke_reuse_and_restart(tmp_path, mistake):
    tenant, source, connector = "tenant-miro-app", "miro:source", "miro-connector"
    origin = "https://trial.example"
    now = datetime.now(UTC)
    clock = FrozenClock(now)
    app_mount = tmp_path / "app"
    app_mount.mkdir(mode=0o700)
    token_mount = tmp_path / "token"
    token_mount.mkdir(mode=0o700)
    appconfig = MiroAppCredentialConfigV1(
        secret_target=KubernetesSecretTargetV1("fyralis", "miro-app", "credential"),
        secret_mount_root=app_mount,
        state_directory=tmp_path / "app-state",
    )
    from fyralis.app.source_onboarding_machine_runtime import MiroSourceOnboardingRuntimeConfigV1

    settings = MiroSourceOnboardingRuntimeConfigV1(
        source_instance_id=source,
        connector_installation_id=connector,
        installation_generation=3,
        canary_item_limit=10,
        secret_namespace="fyralis",
        secret_name="miro-token",
        secret_mount_root=token_mount,
        artifact_directory=tmp_path / "artifacts",
        native_credential_reference="secret-ref:miro/token",
        run_id="byoc-native",
        required_compartments=frozenset({"company"}),
        oauth_app=appconfig,
    )
    assert settings.oauth_client_id is None and settings.oauth_client_secret_reference is None
    appconfig = settings.oauth_app
    assert appconfig is not None
    target = KubernetesSecretTargetV1("fyralis", "miro-token", "credential")
    token_reference = SourceSecretReferenceV1(
        secret_id="secret://kubernetes/fyralis/miro-token/credential"
    )
    patches = {}
    project_token = [False]

    def patch(*, target, merge_patch):
        raw = base64.b64decode(json.loads(merge_patch)["data"][target.secret_key])
        patches[target.secret_name] = raw
        if target.secret_name == "miro-token" and project_token[0]:
            path = token_mount / target.secret_key
            path.write_bytes(raw)
            path.chmod(0o600)

    response = {
        "access_token": "current-access",
        "refresh_token": "current-refresh",
        "expires_in": 3600,
        "team_id": "team-1",
        "user_id": "user-1",
        "token_type": "bearer",
    }
    queue = [
        (401, {}, b'{"private":"NEVER-RENDER-PROVIDER-BODY"}')
        if mistake == "client-pair"
        else (200, {}, json.dumps({**response, "expires_in": 0, "refresh_token": None}).encode()),
        (200, {}, json.dumps(response).encode()),
        (
            200,
            {},
            json.dumps(
                {**response, "access_token": "next-access", "refresh_token": "next-refresh"}
            ).encode(),
        ),
        (204, {}, b""),
        (200, {}, json.dumps({**response, "team_id": "team-other"}).encode()),
        (200, {}, json.dumps({**response, "team_id": "team-other"}).encode()),
        (
            200,
            {},
            json.dumps(
                {
                    **response,
                    "access_token": "successor-access",
                    "refresh_token": "successor-refresh",
                }
            ).encode(),
        ),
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

        def appstore(gen=3, **changes):
            return MiroAppCredentialStoreV1(
                appconfig,
                tenant_id=changes.get("tenant_id", tenant),
                source_instance_id=changes.get("source_instance_id", source),
                connector_installation_id=changes.get("connector_installation_id", connector),
                installation_generation=gen,
                origin=changes.get("origin", origin),
                store=store,
                patch_secret=patch,
            )

        app = appstore()
        with pytest.raises(MiroAppConfigurationError):
            app.load()
        with pytest.raises(MiroAppConfigurationError):
            app.configure(client_id="bad id", client_secret=SecretStr("secret"))
        assert not patches and not requests
        app.configure(client_id="first-client", client_secret=SecretStr("first-secret"))

        def project_app():
            path = app_mount / "credential"
            path.write_bytes(patches["miro-app"])
            path.chmod(0o600)

        with pytest.raises(MiroAppProjectionPending):
            app.load()
        project_app()
        observations = []

        def oauth(gen=3):
            value = MiroOAuthCoordinatorV1(
                public_base_url=origin,
                app_credentials=appstore(gen).load,
                api_origin=endpoint,
                clock=clock,
                states=store.oauth_state_store(
                    source_key="miro",
                    connector_installation_id=connector,
                    installation_generation=gen,
                ),
            )
            actual = value._opener.open

            def observe(request, timeout):
                observations.append(
                    (request.full_url, request.data, request.get_header("Content-type"))
                )
                return actual(request, timeout=timeout)

            value._opener.open = observe
            return value

        def begin(value):
            url = value.begin()
            query = parse_qs(urlsplit(url).query)
            assert (
                "secret" not in url
                and appstore(value._app_credentials().installation_generation).load().binding
                not in url
            )
            assert query["redirect_uri"] == [origin + "/oauth/miro/callback"]
            return query["state"][0]

        def complete(value, state, client="replacement-client"):
            return value.complete(
                state=state,
                code="synthetic-code",
                callback_client_id=client,
                callback_team_id=None,
                callback_user_id=None,
            )

        first = oauth()
        nonce = begin(first)
        with pytest.raises(MiroOAuthError) as failed:
            complete(first, nonce, "first-client")
        message = str(failed.value)
        assert "NEVER-RENDER" not in message
        if mistake == "nonrotating-app":
            assert "selected at creation" in message and "cannot be changed" in message
        else:
            assert "correct app setup" in message
        stale = begin(oauth())
        app.configure(client_id="replacement-client", client_secret=SecretStr("replacement-secret"))
        # A fresh process cannot accept the acknowledged but still-old mount.
        with pytest.raises(MiroAppProjectionPending):
            oauth().begin()
        assert len(requests) == 1
        project_app()
        with pytest.raises(MiroOAuthError, match="invalid"):
            complete(oauth(), stale)
        assert len(requests) == 1
        state = begin(oauth())
        grant = complete(oauth(), state)
        assert (grant.team_id, grant.user_id) == ("team-1", "user-1")
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=connector,
            installation_generation=3,
            canary_item_limit=10,
            commit_transition=store.commit_transition,
        )
        versions = store.credential_version_store(
            source_key="miro", connector_installation_id=connector, installation_generation=3
        )
        raw_store = KubernetesSourceCredentialStoreV1(targets={"miro": target}, patch_secret=patch)
        custody = MiroVersionedCredentialStore(
            raw_store,
            versions,
            source_key="miro",
            connector_installation_id=connector,
            installation_generation=3,
            credential_expiration=miro_token_bundle_expiration,
            clock=clock,
            validate_current=app.load,
        )
        mounted = MountedKubernetesSourceCredentialResolverV1(
            targets={"miro": target}, mount_roots={"miro": token_mount}
        )
        resolver = MiroCredentialResolver(
            mounted.resolve, versions, clock=clock, validate_current=app.load
        )
        entry = SourceOnboardingCredentialEntryV1(
            source_key="miro", lifecycle=lifecycle, store=custody
        )
        entry.submit(installation_generation=3, credential=grant.token_bundle)
        assert (
            store.load(
                connector_installation_id=connector, installation_generation=3
            ).snapshot.state
            is SourceConnectionStateV1.AUTHORIZATION_READY
        )
        assert versions.pending() is not None and versions.active() is None
        with pytest.raises(SourceCredentialProjectionPendingError):
            resolver.resolve(token_reference)
        (token_mount / "credential").write_bytes(patches["miro-token"])
        (token_mount / "credential").chmod(0o600)
        resolver.resolve(token_reference)
        assert versions.active().credential_version == 1
        lifecycle.record_authority_verified(
            installation_generation=3, authority_reference="team:team-1:user:user-1"
        )
        manager = SourceOAuthCredentialManagerV1(
            provider_name="Miro",
            oauth=oauth(),
            access_token=miro_access_token_from_bundle,
            token_expiration=miro_token_bundle_expiration,
            versions=versions,
            custody=custody,
            resolve_bundle=resolver.resolve,
            secret_reference=token_reference,
            source_key="miro",
            connector_installation_id=connector,
            installation_generation=3,
            clock=clock,
        )
        project_token[0] = True
        manager.credential(force_refresh=True)
        rotated = resolver.resolve(token_reference)
        assert json.loads(rotated.get_secret_value())["refresh_token"] == "next-refresh"
        url, body, content_type = observations[-1]
        assert (
            not urlsplit(url).query
            and "replacement-secret" not in url
            and "current-refresh" not in url
        )
        assert content_type == "application/x-www-form-urlencoded"
        assert parse_qs(body.decode()) == {
            "client_id": ["replacement-client"],
            "client_secret": ["replacement-secret"],
            "grant_type": ["refresh_token"],
            "refresh_token": ["current-refresh"],
        }
        oauth().revoke(rotated)
        url, body, _ = observations[-1]
        assert not urlsplit(url).query
        assert json.loads(body) == {
            "clientId": "replacement-client",
            "clientSecret": "replacement-secret",
            "accessToken": "next-access",
        }
        with pytest.raises(MiroOAuthError, match="reviewed Miro team"):
            complete(oauth(), begin(oauth()))
        assert len(requests) == 5
        with pytest.raises(MiroAppConfigurationError, match="reconnect"):
            app.configure(client_id="forbidden", client_secret=SecretStr("forbidden"))
        original = (app_mount / "credential").read_bytes()
        for name, value in (
            ("tenant_id", "foreign"),
            ("source_instance_id", "foreign"),
            ("connector_installation_id", "foreign"),
            ("redirect_uri", "https://foreign.example/oauth/miro/callback"),
        ):
            altered = json.loads(original)
            altered[name] = value
            (app_mount / "credential").write_text(json.dumps(altered))
            with pytest.raises(MiroAppConfigurationError):
                app.load()
        (app_mount / "credential").write_bytes(original)
        lifecycle.disconnect(installation_generation=3)
        for version in (versions.pending(), versions.active()):
            if version is not None:
                versions.require_reconnect(version.credential_version, now=now)
        successor = store.start_successor(
            connector_installation_id=connector, predecessor_generation=3
        )
        assert not successor.snapshot.selected_scope_ids
        with pytest.raises(MiroAppConfigurationError, match="older"):
            oauth().refresh(rotated)
        with pytest.raises(MiroAppConfigurationError, match="older"):
            oauth().revoke(rotated)
        appstore(4).reuse_previous(predecessor_generation=3)
        with pytest.raises(MiroAppProjectionPending):
            appstore(4).load()
        assert len(requests) == 5
        project_app()
        assert appstore(4).load().expected_team_id == "team-1"
        with pytest.raises(MiroOAuthError, match="reviewed Miro team"):
            complete(oauth(4), begin(oauth(4)))
        assert len(requests) == 6
        fresh = oauth(4)
        final = complete(fresh, begin(fresh))
        assert final.team_id == "team-1" and len(requests) == 7
        assert successor.snapshot.state is SourceConnectionStateV1.SETUP
        with pytest.raises(MiroOAuthError, match="invalid"):
            complete(oauth(4), state)
