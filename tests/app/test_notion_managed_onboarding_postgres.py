"""Native mixed Notion correction uses exact nonowner custody and durable review."""

import base64
import json
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlencode, urlsplit

import psycopg
import pytest

from fyralis.app import source_onboarding_slack_notion_runtime as runtime
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.notion_configuration import read_notion_configuration_v1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import (
    TrialOnboardingError,
    build_notion_trial_configuration,
    write_private_contract,
)
from fyralis.app.source_onboarding_notion_canary import validate_notion_canary_review_v2
from fyralis.app.trial_onboarding_oauth import notion_token_bundle_v1
from fyralis.connectors.notion.managed_types import ManagedNotionInstallationConfigV2
from tests.app.test_notion_managed_onboarding_sample import ME, inventory, values
from tests.app.test_source_onboarding_slack_notion_runtime import configuration
from tests.connectors.test_notion_discovery_data_sources import database, page, search, source
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("invalid_review_at", ["ready", "activate"])
def test_mixed_native_ui_corrects_legacy_successor_and_restores_sealed_scope_without_search(
    tmp_path, monkeypatch, invalid_review_at
):
    tenant, connector = "tenant-notion-mixed-ui", "trial-notion-workspace-a"
    config = configuration(tmp_path).model_copy(
        update={"installation_generation": 4, "expected_notion_workspace_id": None}
    )
    for family in ("slack", "notion"):
        (tmp_path / family).mkdir()
    queue = []

    def enqueue(*items):
        queue.extend((200, {}, json.dumps(item).encode()) for item in items)

    discovery = [
        ME,
        search(
            page("page-a"),
            page("row-a", {"type": "data_source_id", "data_source_id": "ds-0"}),
            *[source(f"ds-{number}") for number in range(6)],
        ),
        database(sources=tuple(f"ds-{number}" for number in range(6))),
    ]
    exchange = {
        "access_token": "corrected-access",
        "refresh_token": "corrected-refresh",
        "token_type": "bearer",
        "workspace_id": "workspace-a",
        "bot_id": "bot-a",
    }
    with (
        _disposable_database() as (dsn, roles, passwords),
        mock_source(queue) as (origin, requests),
    ):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, tenant)
            return connection

        with connect() as connection:
            assert (
                connection.execute("SELECT current_user").fetchone()[0] == roles["source-runtime"]
            )
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=tenant)
        legacy = build_notion_trial_configuration(
            inventory(),
            selected_page_ids=frozenset({"page-a"}),
            page_compartments={"page-a": frozenset()},
            tenant_id=tenant,
            source_instance_id=connector,
            connector_installation_id=connector,
            installation_generation=4,
            credential_variable_name=runtime.NOTION_TOKEN_VARIABLE,
            base_url=origin,
            notion_version="2022-06-28",
        )
        # Match the provider's legacy title exactly, without rewriting this artifact later.
        legacy = legacy.model_copy(
            update={
                "selected_pages": (
                    legacy.selected_pages[0].model_copy(update={"display_name": "A page"}),
                )
            }
        )
        disabled = config.disabled_configuration_directory / "notion-installation.json"
        enabled = config.activation_directory / "notion-installation.json"
        write_private_contract(disabled, legacy)
        write_private_contract(enabled, legacy.model_copy(update={"enabled": True}))
        original_files = disabled.read_bytes(), enabled.read_bytes()
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=connector,
            installation_generation=4,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        lifecycle.record_authorization_ready(
            installation_generation=4,
            secret_reference=SourceSecretReferenceV1(
                secret_id="secret://kubernetes/fyralis/notion-token/credential"
            ),
        )
        lifecycle.record_authority_verified(
            installation_generation=4, authority_reference="workspace-a"
        )
        lifecycle.record_scope_selected(installation_generation=4, scope_ids=("page-a",))
        lifecycle.record_bounded_canary_passed(installation_generation=4, item_count=1)
        lifecycle.record_ready(installation_generation=4)
        lifecycle.activate(installation_generation=4)
        lifecycle.record_initial_sync_healthy(installation_generation=4)
        old_receipts = lifecycle.receipts
        pair = notion_token_bundle_v1(
            "legacy-access", "legacy-refresh", workspace_id="workspace-a", bot_id="bot-a"
        )
        mount = tmp_path / "notion" / "credential"
        mount.write_text(pair.get_secret_value())
        mount.chmod(0o600)
        versions = store.credential_version_store(
            source_key="notion", connector_installation_id=connector, installation_generation=4
        )
        now = datetime.now(UTC)
        versions.stage_projection(pair, now=now, provider_expires_at=None)
        versions.confirm_projection(1, pair, now=now)
        settings = runtime.SlackNotionSourceOnboardingRuntimeConfigV1.oauth_settings
        monkeypatch.setattr(
            runtime.SlackNotionSourceOnboardingRuntimeConfigV1,
            "oauth_settings",
            lambda self, public: settings(self, public).model_copy(
                update={"notion_api_origin": origin}
            ),
        )
        projected = []

        def patch(*, target, merge_patch):
            assert target.secret_name == "notion-token"
            projected.append(base64.b64decode(json.loads(merge_patch)["data"]["credential"]))

        environment = {"NOTION_CLIENT_SECRET": "loopback-client-secret"}

        def compose():
            return runtime.SlackNotionSourceOnboardingRuntimeV1(
                config,
                tenant_id=tenant,
                origin="https://fyralis.example",
                environment=environment,
                store=store,
                patch_secret=patch,
            )

        enqueue(ME, search(page("page-a")))
        composed = compose()

        def get(path="/"):
            return composed.mounted_apps["notion"].handle("GET", path, {}, b"", csrf_token="csrf")

        def post(path, generation, **fields):
            return composed.mounted_apps["notion"].handle(
                "POST",
                path,
                {
                    "origin": "https://fyralis.example",
                    "content-type": "application/x-www-form-urlencoded",
                },
                urlencode(
                    {"csrf_token": "csrf", "generation": str(generation), **fields}, doseq=True
                ).encode(),
                csrf_token="csrf",
            )

        def current():
            return composed.bindings["notion"].current_lifecycle().snapshot

        assert current().state is SourceConnectionStateV1.HEALTHY
        assert (disabled.read_bytes(), enabled.read_bytes()) == original_files
        old_bridge = composed.bridge
        before = len(requests)
        assert post("/reconnect", 4).status == 303
        assert len(requests) == before
        assert (
            current().installation_generation == 5
            and current().state is SourceConnectionStateV1.SETUP
        )
        assert versions.active() is None
        assert (
            store.load(connector_installation_id=connector, installation_generation=4).receipts[:-1]
            == old_receipts
        )
        environment.clear()
        blocked = get("/oauth/start")
        assert blocked.status == 400 and b"NOTION_CLIENT_SECRET" in blocked.body
        assert len(requests) == before
        environment["NOTION_CLIENT_SECRET"] = "loopback-client-secret"
        # Each composition receives a fixed environment snapshot; deployment correction restarts it.
        composed = compose()
        rejected_csrf = composed.mounted_apps["notion"].handle(
            "POST",
            "/verify",
            {
                "origin": "https://fyralis.example",
                "content-type": "application/x-www-form-urlencoded",
            },
            b"csrf_token=wrong&generation=5",
            csrf_token="csrf",
        )
        assert rejected_csrf.status == 403 and len(requests) == before
        state = parse_qs(urlsplit(get("/oauth/start").headers["Location"]).query)["state"][0]
        enqueue(exchange)
        callback_path = f"/oauth/callback?state={state}&code=loopback-code"
        assert get(callback_path).status == 303
        assert (
            len(projected) == 1 and current().state is SourceConnectionStateV1.AUTHORIZATION_READY
        )
        assert post("/verify", 5).status == 409
        mount.write_bytes(projected[-1])
        enqueue(*discovery)
        assert post("/verify", 5).status == 303
        assert get(callback_path).status == 400 and len(projected) == 1
        assert current().state is SourceConnectionStateV1.AUTHORITY_VERIFIED
        # Restart does not treat the indexed Search response as a durable authority inventory.
        seen = len(requests)
        composed = compose()
        assert get().status == 200 and b"Refresh discovered pages and tables" in get().body
        assert len(requests) == seen
        enqueue(*discovery)
        assert post("/refresh-discovery", 5).status == 303
        selection = ["page:page-a", *[f"data_source:ds-{number}" for number in range(6)]]
        missing = post(
            "/selection", 5, resource_id=selection, **{"access.page:page-a": "company-wide"}
        )
        assert missing.status == 400 and b"Choose company-wide" in missing.body
        assert (
            b'value="page:page-a" checked' in missing.body
            and b'value="company-wide"' in missing.body
        )
        effective = runtime.notion_runtime_generation_v1(config, 5)
        selected_path = effective.disabled_configuration_directory / "notion-installation.json"
        assert (
            not selected_path.exists()
            and current().state is SourceConnectionStateV1.AUTHORITY_VERIFIED
        )
        overlap = post(
            "/selection",
            5,
            resource_id=["page:row-a", "data_source:ds-0"],
            **{"access.page:row-a": "company-wide", "access.data_source:ds-0": "team:product"},
        )
        assert overlap.status == 400 and b"included by a selected table" in overlap.body
        assert not selected_path.exists()
        labels = {
            f"access.{scope}": "team:product" if scope == "data_source:ds-1" else "company-wide"
            for scope in selection
        }
        assert post("/selection", 5, resource_id=selection, **labels).status == 303
        selected = read_notion_configuration_v1(selected_path)
        assert isinstance(selected, ManagedNotionInstallationConfigV2)
        assert selected.notion_version == "2025-09-03" and len(selected.scope_ids) == 7
        assert (
            selected.authorized_bot_id == "bot-a"
            and selected.expected_workspace_identity == "workspace-a"
        )
        assert selected.selected_data_sources[1].access.required_compartments == frozenset(
            {"team:product"}
        )
        # The known sampled limit is actionable; no resource is silently omitted.
        failed = values()
        if invalid_review_at == "ready":
            failed[2] = {
                "object": "list",
                "results": [
                    {
                        "id": "equation-block",
                        "type": "equation",
                        "has_children": False,
                        "equation": {"expression": "x^2"},
                    }
                ],
                "has_more": False,
                "next_cursor": None,
            }
            enqueue(*failed[:3])
            expected_type = b"equation"
        else:
            failed[3]["properties"]["Files"] = {"id": "files", "type": "files", "files": {}}
            enqueue(*failed[:4])
            expected_type = b"files"
        limited = post("/canary", 5)
        assert limited.status == 400 and expected_type in limited.body
        assert (
            b"known coverage limit" in limited.body and b"dedicated supported page" in limited.body
        )
        assert b"do not need to delete" in limited.body
        if invalid_review_at == "activate":
            assert b"table-schema limit" in limited.body
        assert current().state is SourceConnectionStateV1.SCOPE_SELECTED
        assert current().canary_item_count is None
        assert not (selected_path.parent / "notion-canary-review-v2.json").exists()
        # Fresh actual supported capture completes under the same generation and grant.
        enqueue(*values())
        assert post("/canary", 5).status == 303
        review = validate_notion_canary_review_v2(selected_path, selected, expected_count=2)
        assert review.selected_count == 7 and len(review.sampled_scope_ids) == 2
        assert review.sampled_row_count == 1 and review.rendered_body_block_count == 1
        coverage = get()
        assert coverage.status == 200 and b"2 of 7" in coverage.body
        seen = len(requests)
        composed = compose()
        assert current().state is SourceConnectionStateV1.CANARY_PASSED
        assert get().status == 200 and len(requests) == seen
        if invalid_review_at == "activate":
            assert post("/ready", 5).status == 303
        pointer = selected_path.parent / "notion-canary-review-v2.json"
        pointer_bytes = pointer.read_bytes()
        pointer.write_text("{}")
        assert post(f"/{invalid_review_at}", 5).status == 400
        assert not (effective.activation_directory / "notion-installation.json").exists()
        # A lost/tampered review is localized to this source; fresh consent is explicit.
        composed = compose()
        assert current().state is SourceConnectionStateV1.ACTION_REQUIRED
        assert b"Start reviewed reconnect" in get().body
        assert (
            composed.mounted_apps["slack"].handle("GET", "/", {}, b"", csrf_token="csrf").status
            == 200
        )
        assert len(requests) == seen
        composed = compose()
        assert current().state is SourceConnectionStateV1.ACTION_REQUIRED and len(requests) == seen
        rejected_bridge = composed.bridge
        assert post("/reconnect", 5).status == 303
        assert (
            current().installation_generation == 6
            and current().state is SourceConnectionStateV1.SETUP
        )
        assert (
            pointer.read_bytes() == b"{}"
        )  # Failed review/capture is preserved, never repaired in place.
        assert pointer_bytes != pointer.read_bytes()
        state = parse_qs(urlsplit(get("/oauth/start").headers["Location"]).query)["state"][0]
        enqueue(exchange)
        assert get(f"/oauth/callback?state={state}&code=fresh-code").status == 303
        mount.write_bytes(projected[-1])
        enqueue(*discovery)
        assert post("/verify", 6).status == 303
        # The reviewed correction narrows scope; the failed predecessor is not reused.
        corrected_scope = ["page:page-a", "data_source:ds-0"]
        assert (
            post(
                "/selection",
                6,
                resource_id=corrected_scope,
                **{f"access.{scope}": "company-wide" for scope in corrected_scope},
            ).status
            == 303
        )
        enqueue(*values())
        assert post("/canary", 6).status == 303
        assert post("/ready", 6).status == 303
        assert post("/activate", 6).status == 303
        corrected = runtime.notion_runtime_generation_v1(config, 6)
        seen = len(requests)
        composed = compose()
        assert current().state is SourceConnectionStateV1.ACTIVE
        assert get().status == 200 and len(requests) == seen
        assert read_notion_configuration_v1(
            corrected.activation_directory / "notion-installation.json"
        ).enabled
        assert (disabled.read_bytes(), enabled.read_bytes()) == original_files
        with pytest.raises(SourceConnectionGenerationError, match="generation"):
            rejected_bridge.activate("notion", installation_generation=5)
        for action in (old_bridge.run_canary, old_bridge.mark_ready, old_bridge.activate):
            with pytest.raises(TrialOnboardingError, match="stale"):
                action("notion", installation_generation=4)
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge._service._credential_refresh["notion"]()
        assert post("/activate", 4).status == 400 and len(requests) == seen
        assert not queue
