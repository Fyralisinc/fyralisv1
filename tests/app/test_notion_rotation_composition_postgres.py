"""Notion HTTP rotation through real nonowner custody, projection and lifecycle fences."""

import hashlib
import json
from dataclasses import replace

import psycopg
import pytest

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_activation_supervisor import (
    SourceAcquisitionBindingV1,
    SourceActivationSupervisorV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_credential_projection import (
    VersionedSourceCredentialResolverV1,
    VersionedSourceCredentialStoreV1,
)
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialManagerV1
from fyralis.app.trial_onboarding_oauth import (
    TrialOAuthCoordinator,
    TrialOAuthStateStore,
    notion_access_token_from_bundle,
    notion_token_bundle_expiration,
    notion_token_bundle_v1,
)
from fyralis.connectors.notion import (
    NotionResourceClientV1,
    NotionRuntimeCredentialV1,
    notion_acquisition_installation_v1,
    notion_selected_page_resources_v1,
)
from fyralis.foundation import FrozenClock
from tests.app.test_source_activation_supervisor import Runner, lifecycle
from tests.app.test_trial_onboarding_oauth import secret_store, settings
from tests.connectors.test_notion_governed_acquisition import NOW, _config
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("boundary", ["cold-identity", "cached-page"])
def test_notion_401_rotation_mount_restart_and_reviewed_successor(tmp_path, boundary):
    """Only the HTTP provider and external Secret projection are simulated."""
    config = _config("https://api.notion.com")
    authority = config.authority
    tenant, connector = str(authority.tenant_id), authority.connector_installation_id
    reference = SourceSecretReferenceV1(secret_id="secret://kubernetes/fixture/notion/pair")
    clock = FrozenClock(NOW)
    mounted = [
        notion_token_bundle_v1(
            "prior-access",
            "prior-refresh",
            workspace_id=authority.workspace_id,
            bot_id="bot-synthetic",
        )
    ]
    projected, pages = [], []
    success = b'{"object":"page","id":"page-root"}'
    identity = json.dumps(
        {
            "object": "user",
            "type": "bot",
            "id": "bot-synthetic",
            "bot": {"owner": {"workspace": True}},
        }
    ).encode()
    rejected = (401, {}, b'{"object":"error","code":"unauthorized","message":"REJECTED-RAW"}')

    def ok(value):
        return (200, {}, value)

    responses = (
        [rejected, ok(identity), ok(success)]
        if boundary == "cold-identity"
        else [ok(identity), ok(success), rejected, ok(success)]
    )
    # Restart freshly verifies identity; terminal denial has no successful page.
    responses += [ok(identity), ok(success), rejected, ok(identity), ok(success)]
    token_responses = [
        ok(
            json.dumps(
                {
                    "token_type": "bearer",
                    "access_token": "rotated-access",
                    "refresh_token": "rotated-refresh",
                    "workspace_id": authority.workspace_id,
                    "bot_id": "bot-synthetic",
                }
            ).encode()
        ),
        (401, {}, b'{"error":"invalid_grant","private":"DO-NOT-ECHO"}'),
    ]
    with (
        _disposable_database() as (dsn, roles, passwords),
        mock_source(token_responses) as (oauth_origin, exchanges),
        mock_source(responses) as (origin, requests),
    ):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, tenant)
            return connection

        with connect() as connection:
            assert connection.execute("SELECT current_user").fetchone() == (
                roles["source-runtime"],
            )
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=tenant)
        source = SourceConnectionLifecycleV1(
            connector_installation_id=connector,
            installation_generation=2,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )

        def approve(value):
            generation = value.snapshot.installation_generation
            value.record_authorization_ready(
                installation_generation=generation, secret_reference=reference
            )
            value.record_authority_verified(
                installation_generation=generation, authority_reference=authority.workspace_id
            )
            value.record_scope_selected(
                installation_generation=generation, scope_ids=("page-root",)
            )
            value.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            value.record_ready(installation_generation=generation)
            value.activate(installation_generation=generation)
            value.record_initial_sync_healthy(installation_generation=generation)

        approve(source)
        versions = store.credential_version_store(
            source_key="notion", connector_installation_id=connector, installation_generation=2
        )
        versions.stage_projection(mounted[0], now=NOW, provider_expires_at=None)
        versions.confirm_projection(1, mounted[0], now=NOW)

        class SecretProjection:
            def put(self, **kwargs):
                value = kwargs["credential"]
                pending = versions_for_projection[0].pending()
                assert pending is not None
                assert (
                    pending.credential_digest
                    == hashlib.sha256(value.get_secret_value().encode()).hexdigest()
                )
                projected.append(value)
                return reference

        versions_for_projection = [versions]
        oauth = TrialOAuthCoordinator(
            settings(oauth_origin),
            TrialOAuthStateStore(),
            secret_store(tmp_path / "unused-vault"),
            resolve_client_secret=lambda _: "fixture-secret",
            clock=clock,
        )
        config = replace(config, base_url=origin, expected_bot_id="bot-synthetic")

        def compose(generation):
            current_versions = store.credential_version_store(
                source_key="notion",
                connector_installation_id=connector,
                installation_generation=generation,
            )
            resolver = VersionedSourceCredentialResolverV1(
                lambda _: mounted[0], current_versions, clock=clock
            )
            custody = VersionedSourceCredentialStoreV1(
                SecretProjection(),
                current_versions,
                source_key="notion",
                connector_installation_id=connector,
                installation_generation=generation,
                credential_expiration=notion_token_bundle_expiration,
                clock=clock,
            )
            manager = SourceOAuthCredentialManagerV1(
                provider_name="Notion",
                oauth=oauth,
                access_token=notion_access_token_from_bundle,
                token_expiration=notion_token_bundle_expiration,
                versions=current_versions,
                custody=custody,
                resolve_bundle=resolver.resolve,
                secret_reference=reference,
                source_key="notion",
                connector_installation_id=connector,
                installation_generation=generation,
                clock=clock,
            )
            selected = replace(
                config,
                authority=authority.model_copy(update={"installation_generation": generation}),
            )

            def current_authority():
                current = store.load(
                    connector_installation_id=connector, installation_generation=generation
                )
                assert current is not None
                if store.latest_generation(
                    connector_installation_id=connector, minimum_generation=2
                ) != generation or current.snapshot.state not in {
                    SourceConnectionStateV1.ACTIVE,
                    SourceConnectionStateV1.HEALTHY,
                }:
                    raise PermissionError("Notion generation is not currently approved")
                return selected.authority

            def credential(*, force_refresh=False):
                current_authority()
                return manager.credential(force_refresh=force_refresh)

            client = NotionResourceClientV1(
                selected,
                NotionRuntimeCredentialV1(secret=credential().secret),
                current_authority=current_authority,
                credential_refresh=lambda: credential(force_refresh=True),
            )
            installation = notion_acquisition_installation_v1(
                selected.authority,
                authority_digest="a" * 64,
                credential_reference=reference.secret_id,
            )
            resource = notion_selected_page_resources_v1(
                installation, authority=selected.authority
            )[0]

            class Read:
                def process_once(self, *, on_initial_backfill_complete):
                    pages.append(client.fetch(resource, cursor=None).raw_response)

            return resolver, Read(), credential

        resolver, read, old_credential = compose(2)
        other, other_runner = lifecycle(state=SourceConnectionStateV1.HEALTHY), Runner()
        tick = [0.0]

        def supervise(value, resolver, runner):
            return SourceActivationSupervisorV1(
                [
                    SourceAcquisitionBindingV1(
                        value,
                        runner,
                        confirm_credential_projection=lambda: resolver.confirm_pending(reference),
                    ),
                    SourceAcquisitionBindingV1(other, other_runner),
                ],
                monotonic=lambda: tick[0],
            )

        supervisor = supervise(source, resolver, read)
        supervisor.process_once()
        if boundary == "cached-page":
            supervisor.process_once()
        assert pages and set(pages) == {success}
        assert len(projected) == len(exchanges) == 1 and versions.pending().credential_version == 2
        before = len(requests)
        other_before = other_runner.calls
        supervisor.process_once()
        assert len(requests) == before and other_runner.calls == other_before + 1
        assert source.snapshot.state is SourceConnectionStateV1.HEALTHY
        mounted[0] = projected[0]
        resolver, read, _ = compose(2)  # Rebuilt resolver confirms durable pending on restart.
        supervisor = supervise(source, resolver, read)
        supervisor.process_once()
        assert versions.active().credential_version == 2 and versions.pending() is None
        assert len(exchanges) == 1
        assert requests[-1][1] == "Bearer rotated-access"
        count = len(pages)
        supervisor.process_once()
        assert len(pages) == count and len(exchanges) == 2
        assert versions.active() is None
        assert (
            store.load(
                connector_installation_id=connector, installation_generation=2
            ).snapshot.state
            is SourceConnectionStateV1.ACTION_REQUIRED
        )
        before = len(requests)
        supervisor.process_once()
        assert len(requests) == before

        source.disconnect(installation_generation=2)
        corrected = store.start_successor(
            connector_installation_id=connector, predecessor_generation=2
        )
        mounted[0] = notion_token_bundle_v1(
            "corrected-access",
            "corrected-refresh",
            workspace_id=authority.workspace_id,
            bot_id="bot-synthetic",
        )
        successor = store.credential_version_store(
            source_key="notion", connector_installation_id=connector, installation_generation=3
        )
        successor.stage_projection(mounted[0], now=NOW, provider_expires_at=None)
        successor.confirm_projection(1, mounted[0], now=NOW)
        with pytest.raises(PermissionError):
            old_credential(force_refresh=True)
        approve(corrected)  # Same selected page, explicit native review transitions.
        versions_for_projection[0] = successor
        resolver, read, _ = compose(3)
        supervise(corrected, resolver, read).process_once()
        assert pages == [success] * (count + 1)
        assert requests[-1][1] == "Bearer corrected-access" and len(exchanges) == 2
        assert corrected.snapshot.state is SourceConnectionStateV1.HEALTHY
        assert all(b"REJECTED-RAW" not in page for page in pages)
