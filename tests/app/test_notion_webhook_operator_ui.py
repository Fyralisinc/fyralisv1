"""Guided webhook UI uses operator authentication, exact native approval and no provider writes."""

import base64
import html
import json
import re
from datetime import UTC, datetime
from urllib.parse import urlencode, urlsplit

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app import source_onboarding_slack_notion_runtime as runtime
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.notion_webhook_configuration import NotionWebhookRuntimeConfigV1
from fyralis.app.notion_webhook_runtime import compose_notion_webhook_runtime_v1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import build_notion_trial_configuration, write_private_contract
from fyralis.app.source_onboarding_admin import SourceOnboardingAdminService
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpApp
from fyralis.app.source_onboarding_credential_custody import KubernetesSecretTargetV1
from fyralis.app.trial_onboarding_oauth import notion_token_bundle_v1
from fyralis.app.webhook_ingress import WebhookIngressRequestV1
from fyralis.connectors.notion.types import NotionDiscoveredPageV1, NotionDiscoveryResultV1
from tests.app.test_notion_managed_onboarding_sample import ME
from tests.app.test_source_onboarding_slack_notion_runtime import MemoryStore, configuration
from tests.connectors.test_notion_discovery_data_sources import page, search
from tests.connectors.test_notion_signed_event_signals import (
    INTEGRATION,
    PAGE,
    SUBSCRIPTION,
    TOKEN,
    WORKSPACE,
    payload,
    signed,
)
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


def webhook_config(tmp_path, settings):
    options = NotionWebhookRuntimeConfigV1(
        state_directory=tmp_path / "webhook-state",
        secret_target=KubernetesSecretTargetV1(
            settings.notion_token.secret_namespace, "notion-webhook-signing", "verification_token"
        ),
        secret_mount_root=tmp_path / "webhook-signing",
    )
    value = settings.model_dump(mode="json")
    value["notion_webhook"] = options.model_dump(mode="json")
    return runtime.SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(
        json.dumps(value), strict=True
    )


def test_optional_config_and_local_origin_keep_polling_setup_independent(tmp_path):
    settings = configuration(tmp_path)
    assert settings.notion_webhook is None
    configured = webhook_config(tmp_path, settings)
    for field, target in (
        ("secret_name", settings.notion_token.secret_name),
        ("namespace", "foreign-namespace"),
    ):
        value = configured.model_dump(mode="json")
        value["notion_webhook"]["secret_target"][field] = target
        with pytest.raises(ValueError):
            runtime.SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(
                json.dumps(value), strict=True
            )
    value = configured.model_dump(mode="json")
    value["notion_webhook"]["secret_mount_root"] = str(settings.slack_token.secret_mount_root)
    with pytest.raises(ValueError):
        runtime.SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(
            json.dumps(value), strict=True
        )
    for family in ("slack", "notion"):
        (tmp_path / family).mkdir()
    composed = runtime.SlackNotionSourceOnboardingRuntimeV1(
        configured,
        tenant_id="tenant-ui",
        origin="https://localhost:8790",
        environment={},
        store=MemoryStore(),
        patch_secret=lambda **_: pytest.fail("unexpected PATCH"),
    )
    app = composed.mounted_apps["notion"]
    unavailable = app.handle("GET", "/webhook", {}, b"", csrf_token="operator")
    assert unavailable.status == 200 and b"local-only" in unavailable.body
    assert b"Polling" in unavailable.body and unavailable.headers["Cache-Control"] == "no-store"
    assert app.handle("GET", "/webhook", {}, b"", csrf_token="").status == 403
    assert app.handle("GET", "/", {}, b"", csrf_token="operator").status == 200


@pytest.mark.postgres
def test_native_authenticated_webhook_ui_corrects_projection_reviews_probe_and_restarts(
    tmp_path, monkeypatch
):
    tenant, connector, public = (
        "tenant-webhook-ui",
        f"trial-notion-{WORKSPACE}",
        "https://callbacks.example.test",
    )
    settings = configuration(tmp_path).model_copy(
        update={"expected_notion_workspace_id": WORKSPACE}
    )
    configured = webhook_config(tmp_path, settings)
    for family in ("slack", "notion", "webhook-signing"):
        (tmp_path / family).mkdir(mode=0o700)
    me = {**ME, "bot": {"workspace_id": WORKSPACE}}
    queue = []

    def enqueue_discovery():
        queue.extend((200, {}, json.dumps(value).encode()) for value in (me, search(page(PAGE))))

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
        inventory = NotionDiscoveryResultV1(
            workspace_identity=WORKSPACE,
            workspace_name=None,
            authorized_bot_id="bot-a",
            pages=(
                NotionDiscoveredPageV1(
                    page_id=PAGE, display_name="A page", url=f"https://notion.so/{PAGE}"
                ),
            ),
        )
        artifact = build_notion_trial_configuration(
            inventory,
            selected_page_ids=frozenset({PAGE}),
            page_compartments={PAGE: frozenset()},
            tenant_id=tenant,
            source_instance_id=connector,
            connector_installation_id=connector,
            installation_generation=3,
            credential_variable_name=runtime.NOTION_TOKEN_VARIABLE,
            base_url=origin,
            notion_version="2022-06-28",
        )
        write_private_contract(
            settings.disabled_configuration_directory / "notion-installation.json", artifact
        )
        write_private_contract(
            settings.activation_directory / "notion-installation.json",
            artifact.model_copy(update={"enabled": True}),
        )
        source = SourceConnectionLifecycleV1(
            connector_installation_id=connector,
            installation_generation=3,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        source.record_authorization_ready(
            installation_generation=3,
            secret_reference=SourceSecretReferenceV1(
                secret_id="secret://kubernetes/fyralis/notion-token/credential"
            ),
        )
        source.record_authority_verified(installation_generation=3, authority_reference=WORKSPACE)
        source.record_scope_selected(installation_generation=3, scope_ids=(PAGE,))
        source.record_bounded_canary_passed(installation_generation=3, item_count=1)
        source.record_ready(installation_generation=3)
        source.activate(installation_generation=3)
        before_source = store.load(connector_installation_id=connector, installation_generation=3)
        pair = notion_token_bundle_v1(
            "fixture-access", "fixture-refresh", workspace_id=WORKSPACE, bot_id="bot-a"
        )
        mount = tmp_path / "notion" / "credential"
        mount.write_text(pair.get_secret_value())
        mount.chmod(0o600)
        versions = store.credential_version_store(
            source_key="notion", connector_installation_id=connector, installation_generation=3
        )
        now = datetime.now(UTC)
        versions.stage_projection(pair, now=now, provider_expires_at=None)
        versions.confirm_projection(1, pair, now=now)
        prior_settings = runtime.SlackNotionSourceOnboardingRuntimeConfigV1.oauth_settings
        monkeypatch.setattr(
            runtime.SlackNotionSourceOnboardingRuntimeConfigV1,
            "oauth_settings",
            lambda self, base: prior_settings(self, base).model_copy(
                update={"notion_api_origin": origin}
            ),
        )
        patches = []

        def patch(*, target, merge_patch):
            assert target == configured.notion_webhook.secret_target
            patches.append(base64.b64decode(json.loads(merge_patch)["data"][target.secret_key]))

        def compose():
            # Preserved V1 restart still uses its 2022 discovery.
            enqueue_discovery()
            composed = runtime.SlackNotionSourceOnboardingRuntimeV1(
                configured,
                tenant_id=tenant,
                origin=public,
                environment={},
                store=store,
                patch_secret=patch,
            )
            app = SourceOnboardingAdminHttpApp(
                SourceOnboardingAdminService(bindings=composed.bindings),
                bootstrap_token=SecretStr("fixture-bootstrap"),
                origin=public,
                token_factory=lambda: "operator-session",
                mounted_apps=composed.mounted_apps,
            )
            login = app.handle(
                "POST",
                "/session",
                {"Origin": public, "Content-Type": "application/x-www-form-urlencoded"},
                b"token=fixture-bootstrap",
            )
            assert login.status == 303
            return composed, app, login.headers["Set-Cookie"].split(";", 1)[0]

        _composed, app, cookie = compose()
        route = "/sources/notion/setup/webhook"

        def get():
            return app.handle("GET", route, {"Cookie": cookie}, b"")

        def post(action, *, csrf="operator-session", **fields):
            return app.handle(
                "POST",
                route + "/" + action,
                {
                    "Cookie": cookie,
                    "Origin": public,
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                urlencode({"csrf_token": csrf, "generation": "3", **fields}).encode(),
            )

        def candidate_digest(response):
            return re.search(rb'name="candidate_digest" value="([a-f0-9]{64})"', response.body)[
                1
            ].decode()

        assert app.handle("GET", route, {}, b"").status == 401
        assert app.handle("POST", route + "/begin", {}, b"").status == 401
        assert post("begin", csrf="wrong").status == 403
        assert not (configured.notion_webhook.state_directory / "current").exists()
        started = post("begin")
        assert started.status == 200 and started.headers["Cache-Control"] == "no-store"
        url = html.unescape(re.search(r"<code>(https://[^<]+)</code>", started.body.decode())[1])
        seen = len(requests)
        assert url.encode() not in get().body
        assert b"After verification, delete and recreate" in get().body

        def forbidden_operator():
            pytest.fail("public callback entered an operator method")

        callback = compose_notion_webhook_runtime_v1(
            configuration=configured,
            tenant_id=tenant,
            origin=public,
            store=store,
            require_operator=forbidden_operator,
            patch_secret=patch,
        )
        path = urlsplit(url).path
        verification = json.dumps({"verification_token": TOKEN.get_secret_value()}).encode()
        assert callback.handle(WebhookIngressRequestV1(path, {}, verification)).status == 200
        assert len(patches) == 1
        captured = get()
        assert TOKEN.get_secret_value().encode() not in captured.body
        digest = candidate_digest(captured)
        lag = post("reveal", candidate_digest=digest)
        assert lag.status == 409 and b"Projection may still be pending" in lag.body
        assert TOKEN.get_secret_value().encode() not in lag.body
        signing_mount = (
            configured.notion_webhook.secret_mount_root
            / configured.notion_webhook.secret_target.secret_key
        )
        signing_mount.write_bytes(patches[0])
        signing_mount.chmod(0o600)
        revealed = post("reveal", candidate_digest=digest)
        assert revealed.status == 200 and TOKEN.get_secret_value().encode() in revealed.body
        assert revealed.headers["Cache-Control"] == "no-store"
        assert post("confirm", candidate_digest=digest).status == 400
        assert post("confirm", candidate_digest=digest, provider_verified="yes").status == 303
        assert (
            post("reveal", candidate_digest=digest).status == 409
        )  # Stale candidate cannot reveal.
        probe = json.dumps(payload()).encode()
        with pytest.raises(ValueError):
            callback.handle(
                WebhookIngressRequestV1(path, {"X-Notion-Signature": "sha256" + "0" * 64}, probe)
            )
        assert (
            callback.handle(
                WebhookIngressRequestV1(path, {"X-Notion-Signature": signed(probe)}, probe)
            ).status
            == 200
        )
        pins = get()
        assert INTEGRATION.encode() in pins.body and SUBSCRIPTION.encode() in pins.body
        assert TOKEN.get_secret_value().encode() not in pins.body
        digest = candidate_digest(pins)
        assert post("review", candidate_digest=digest).status == 400
        assert post("review", candidate_digest=digest, reviewed_pins="yes").status == 303
        assert b"pins are reviewed" in get().body and len(requests) == seen
        _composed, app, cookie = compose()
        assert b"pins are reviewed" in get().body and len(patches) == 1
        restored = store.load(connector_installation_id=connector, installation_generation=3)
        assert (
            restored.snapshot == before_source.snapshot
            and restored.receipts == before_source.receipts
        )
        assert mount.read_text() == pair.get_secret_value()
        state_bytes = b"".join(
            p.read_bytes()
            for p in configured.notion_webhook.state_directory.rglob("*")
            if p.is_file()
        )
        assert (
            TOKEN.get_secret_value().encode() not in state_bytes and url.encode() not in state_bytes
        )
        assert not queue
