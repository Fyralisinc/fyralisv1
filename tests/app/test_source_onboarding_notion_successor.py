"""Notion reviewed successor through actual HTTP and the exact nonowner runtime role."""

import base64
import json
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from pydantic import SecretStr

from fyralis.app import source_onboarding_slack_notion_runtime as runtime
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import TrialOnboardingError
from tests.app.test_source_onboarding_slack_notion_runtime import configuration, provider_responses
from tests.connectors.test_source_http import mock_source


@pytest.mark.postgres
@pytest.mark.parametrize("revoked", [False, True])
def test_notion_native_successor_fences_old_grant_and_completes_after_correction(
    tmp_path, monkeypatch, revoked
):
    """Actual nonowner HTTP correction preserves predecessor receipts and fences old callbacks."""
    from datetime import UTC, datetime, timedelta

    import psycopg

    from fyralis.app.database_access import bind_tenant_session
    from tests.deployment.test_database_access_postgres import _disposable_database

    config = configuration(tmp_path).model_copy(update={"expected_notion_workspace_id": None})
    for name in ("slack", "notion"):
        (tmp_path / name).mkdir()
    exchange, discovery, probe, resource = provider_responses("notion")
    probe[-1] = {
        "results": [
            {
                "id": "sample-block",
                "type": "paragraph",
                "has_children": False,
                "paragraph": {"rich_text": [{"plain_text": "Reviewed sample work"}]},
            }
        ],
        "has_more": False,
        "next_cursor": None,
    }
    queue = []

    def enqueue(*values):
        queue.extend((200, {}, json.dumps(value).encode()) for value in values)

    with _disposable_database() as (dsn, roles, passwords), mock_source(queue) as (url, requests):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, "tenant-notion-successor")
            return connection

        with connect() as connection:
            assert connection.execute("SELECT current_user").fetchone() == (
                roles["source-runtime"],
            )
        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-notion-successor")
        original = runtime.SlackNotionSourceOnboardingRuntimeConfigV1.oauth_settings
        monkeypatch.setattr(
            runtime.SlackNotionSourceOnboardingRuntimeConfigV1,
            "oauth_settings",
            lambda self, origin: original(self, origin).model_copy(
                update={"notion_api_origin": url}
            ),
        )
        patches = []

        def patch(*, target, merge_patch):
            if target.secret_name == "notion-token":
                patches.append(merge_patch)
                (tmp_path / "notion" / "credential").write_bytes(
                    base64.b64decode(json.loads(merge_patch)["data"]["credential"])
                )

        def compose():
            return runtime.SlackNotionSourceOnboardingRuntimeV1(
                config,
                tenant_id="tenant-notion-successor",
                origin="https://fyralis.example",
                environment={
                    "NOTION_CLIENT_SECRET": "client-secret",
                },
                store=store,
                patch_secret=patch,
            )

        composed = compose()

        def post(path, generation, **extra):
            return composed.mounted_apps["notion"].handle(
                "POST",
                path,
                {
                    "origin": "https://fyralis.example",
                    "content-type": "application/x-www-form-urlencoded",
                },
                urlencode({"csrf_token": "csrf", "generation": str(generation), **extra}).encode(),
                csrf_token="csrf",
            )

        def begin():
            response = composed.mounted_apps["notion"].handle(
                "GET", "/oauth/start", {}, b"", csrf_token="csrf"
            )
            assert response.status == 303
            return parse_qs(urlsplit(response.headers["Location"]).query)["state"][0]

        def callback(state):
            return composed.mounted_apps["notion"].handle(
                "GET", f"/oauth/callback?state={state}&code=code", {}, b"", csrf_token=""
            )

        def approve(generation):
            enqueue(*discovery)
            assert post("/verify", generation).status == 303
            if generation == 3:
                # Explicit legacy component caller remains supported; the product's successor
                # picker uses the managed, namespaced contract.
                composed.bridge.save_notion_selection(
                    installation_generation=generation,
                    page_ids=frozenset({resource}),
                    page_compartments={resource: frozenset()},
                )
            else:
                scope = f"page:{resource}"
                assert (
                    post(
                        "/selection",
                        generation,
                        resource_id=scope,
                        **{f"access.{scope}": "company-wide"},
                    ).status
                    == 303
                )
            if generation == 3:
                enqueue(
                    *probe[:-1],
                    {"results": [{"id": "bad-block"}], "has_more": False, "next_cursor": None},
                )
                assert post("/canary", generation).status == 400
                assert (
                    composed.bindings["notion"].current_lifecycle().snapshot.state
                    is SourceConnectionStateV1.SCOPE_SELECTED
                )
            enqueue(*probe)
            assert post("/canary", generation).status == 303
            assert post("/ready", generation).status == 303
            assert post("/activate", generation).status == 303

        enqueue(exchange)
        assert callback(begin()).status == 303
        approve(3)
        old_bridge = composed.bridge
        if revoked:
            queue.extend(
                [
                    (401, {}, b'{"message":"private-denial-body"}'),
                    (400, {}, b'{"error":"invalid_grant","message":"private-denial-body"}'),
                ]
            )
            composed = compose()
            assert (
                composed.bindings["notion"].current_lifecycle().snapshot.state
                is SourceConnectionStateV1.ACTION_REQUIRED
            )
            seen = len(requests)
            page = composed.mounted_apps["notion"].handle("GET", "/", {}, b"", csrf_token="csrf")
            assert page.status == 200 and b"Start reviewed reconnect" in page.body
            assert b"private-denial-body" not in page.body
            assert (
                composed.mounted_apps["slack"].handle("GET", "/", {}, b"", csrf_token="csrf").status
                == 200
            )
            composed = compose()
            assert len(requests) == seen
        old_active = (config.activation_directory / "notion-installation.json").read_bytes()
        old_approved = (
            config.disabled_configuration_directory / "notion-installation.json"
        ).read_bytes()
        old_receipts = store.load(
            connector_installation_id="trial-notion-workspace-1", installation_generation=3
        ).receipts
        before = len(requests), len(patches)
        versions = store.credential_version_store(
            source_key="notion",
            connector_installation_id="trial-notion-workspace-1",
            installation_generation=3,
        )
        if not revoked:
            active = versions.active()
            now = datetime.now(UTC)
            assert versions.claim_refresh(
                active.credential_version,
                owner="source-runtime-test-worker",
                now=now,
                lease_expires_at=now + timedelta(minutes=1),
            )
            blocked = post("/reconnect", 3)
            assert blocked.status == 400 and b"in flight" in blocked.body
            assert (len(requests), len(patches)) == before
            versions.release_refresh(active.credential_version, owner="source-runtime-test-worker")
            versions.stage_projection(
                SecretStr(
                    (tmp_path / "notion" / "credential")
                    .read_text()
                    .replace("synthetic-token", "pending-unprojected")
                ),
                now=now,
                provider_expires_at=now + timedelta(hours=1),
            )
        else:
            assert versions.active() is None and versions.pending() is None
        assert post("/reconnect", 3).status == 303
        assert (len(requests), len(patches)) == before
        prior = store.load(
            connector_installation_id="trial-notion-workspace-1", installation_generation=3
        )
        assert prior.snapshot.state is SourceConnectionStateV1.DISCONNECTED
        assert prior.receipts[:-1] == old_receipts
        assert (
            store.credential_version_store(
                source_key="notion",
                connector_installation_id="trial-notion-workspace-1",
                installation_generation=3,
            ).active()
            is None
        )
        assert versions.pending() is None
        assert composed.bindings["notion"].current_lifecycle().snapshot.installation_generation == 4
        assert (
            composed.bindings["notion"].current_lifecycle().snapshot.state
            is SourceConnectionStateV1.SETUP
        )
        assert post("/activate", 3).status == 400
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge.begin_oauth("notion", installation_generation=3)
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge.verify_authority("notion", installation_generation=3)
        for action in (
            old_bridge.run_canary,
            old_bridge.mark_ready,
            old_bridge.activate,
            old_bridge.disconnect,
        ):
            with pytest.raises(TrialOnboardingError, match="stale"):
                action("notion", installation_generation=3)
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge.complete_oauth(
                "notion", installation_generation=3, state="stale", code="stale"
            )
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge.save_notion_selection(
                installation_generation=3,
                page_ids=frozenset({resource}),
                page_compartments={resource: frozenset()},
            )
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge._service._secrets.resolve("FYRALIS_COMPANY_NOTION_TOKEN")
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge._service._credential_refresh["notion"]()
        assert (len(requests), len(patches)) == before
        # Floor configured no workspace, but successor still pins the original discovered realm.
        wrong = dict(exchange, workspace_id="workspace-other")
        enqueue(wrong)
        mistaken = begin()
        assert callback(mistaken).status == 400
        assert len(patches) == 1
        assert callback(mistaken).status == 400
        assert len(patches) == 1
        enqueue(exchange)
        corrected = begin()
        composed = compose()  # Fresh one-use state is durable across a native runtime restart.
        assert callback(corrected).status == 303
        assert post("/activate", 4).status == 400
        assert len(patches) == 2
        approve(4)
        effective = runtime.notion_runtime_generation_v1(config, 4)
        assert effective.activation_directory == config.activation_directory / "generation-4"
        assert (effective.activation_directory / "notion-installation.json").exists()
        assert (config.activation_directory / "notion-installation.json").read_bytes() == old_active
        assert (
            config.disabled_configuration_directory / "notion-installation.json"
        ).read_bytes() == old_approved
        requests_before_restart = len(requests)
        composed = compose()
        assert len(requests) == requests_before_restart
        assert (
            composed.bindings["notion"].current_lifecycle().snapshot.state
            is SourceConnectionStateV1.ACTIVE
        )
        assert composed.bindings["notion"].current_lifecycle().snapshot.installation_generation == 4
        assert composed.bindings["slack"].current_lifecycle().snapshot.installation_generation == 3
        assert not queue
        assert all("apps.uninstall" not in path for path, _ in requests)
