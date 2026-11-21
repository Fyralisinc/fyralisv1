"""Actual Slack HTTP correction composes with native rotating custody and managed ticks."""

import hashlib
import json
from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.app.source_activation_supervisor import (
    SourceAcquisitionBindingV1,
    SourceActivationSupervisorV1,
)
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1, SourceSecretReferenceV1
from fyralis.app.source_credential_projection import (
    VersionedSourceCredentialResolverV1,
    VersionedSourceCredentialStoreV1,
)
from fyralis.app.source_credential_versions import PostgresSourceCredentialVersionStoreV1
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialManagerV1
from fyralis.app.trial_onboarding_oauth import (
    TrialOAuthCoordinator,
    TrialOAuthStateStore,
    _slack_token_bundle,
    slack_access_token_from_bundle,
    slack_token_bundle_expiration,
)
from fyralis.connectors.slack import (
    SlackResourceClientV1,
    slack_acquisition_installation_v1,
    slack_initial_public_resources_v1,
)
from fyralis.foundation import FrozenClock
from tests.app.test_source_activation_supervisor import Runner, lifecycle
from tests.app.test_trial_onboarding_oauth import secret_store, settings
from tests.connectors.test_slack_governed_acquisition import NOW, _config
from tests.connectors.test_source_http import mock_source


@pytest.mark.postgres
@pytest.mark.parametrize("expiry_boundary", ["cold-auth", "cached-history"])
def test_semantic_expiry_rotates_mount_confirms_and_reconnects_without_failed_page(
    connection_factory, tmp_path, expiry_boundary
):
    success = b'{"ok":true,"messages":[],"has_more":false}'
    auth = b'{"ok":true,"team_id":"T-SYNTHETIC","user_id":"U-OWNER"}'
    failure = b'{"ok":false,"error":"token_expired"}'
    oauth_responses = [
        (
            200,
            {},
            json.dumps(
                {
                    "ok": True,
                    "token_type": "user",
                    "expires_in": 43200,
                    "access_token": "rotated-access",
                    "refresh_token": "rotated-refresh",
                }
            ).encode(),
        ),
        (200, {}, b'{"ok":false,"error":"invalid_refresh_token"}'),
    ]
    if expiry_boundary == "cold-auth":
        responses = [(200, {}, failure), (200, {}, auth), (200, {}, success)]
    else:
        responses = [(200, {}, auth), (200, {}, success), (200, {}, failure), (200, {}, success)]
    # Mounted successor succeeds; its later terminal refresh rejection cannot publish a page.
    responses += [(200, {}, success), (200, {}, failure), (200, {}, auth), (200, {}, success)]
    reference = SourceSecretReferenceV1(secret_id="secret://kubernetes/fyralis/slack/credential")
    mounted = [
        _slack_token_bundle("prior-access", "prior-refresh", expires_in=43200, issued_at=NOW)
    ]
    projected = []
    versions = PostgresSourceCredentialVersionStoreV1(
        connection_factory,
        tenant_id="tenant-synthetic",
        source_key="slack",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
    )
    versions.stage_projection(mounted[0], now=NOW, provider_expires_at=NOW + timedelta(hours=12))
    versions.confirm_projection(1, mounted[0], now=NOW)

    class ExternalSecret:
        def put(self, **kwargs):
            value = kwargs["credential"]
            pending = versions.pending()
            assert pending is not None
            assert (
                pending.credential_digest
                == hashlib.sha256(value.get_secret_value().encode()).hexdigest()
            )
            projected.append(value)
            return reference

    with (
        mock_source(oauth_responses) as (oauth_origin, exchanges),
        mock_source(responses) as (origin, requests),
    ):
        oauth = TrialOAuthCoordinator(
            settings(oauth_origin),
            TrialOAuthStateStore(),
            secret_store(tmp_path / "unused-vault"),
            resolve_client_secret=lambda _: "synthetic-client-secret",
            clock=FrozenClock(NOW),
        )

        def manager_for(store, generation):
            resolver = VersionedSourceCredentialResolverV1(
                lambda _: mounted[0], store, clock=FrozenClock(NOW)
            )
            custody = VersionedSourceCredentialStoreV1(
                ExternalSecret(),
                store,
                source_key="slack",
                connector_installation_id="slack-installation-synthetic",
                installation_generation=generation,
                credential_expiration=slack_token_bundle_expiration,
                clock=FrozenClock(NOW),
            )
            manager = SourceOAuthCredentialManagerV1(
                provider_name="Slack",
                oauth=oauth,
                access_token=slack_access_token_from_bundle,
                token_expiration=slack_token_bundle_expiration,
                versions=store,
                custody=custody,
                resolve_bundle=resolver.resolve,
                secret_reference=reference,
                source_key="slack",
                connector_installation_id="slack-installation-synthetic",
                installation_generation=generation,
                clock=FrozenClock(NOW),
            )
            return manager, resolver

        manager, resolver = manager_for(versions, 3)
        config = _config(origin)
        installation = slack_acquisition_installation_v1(
            config.authority, authority_digest="1" * 64, credential_reference=reference.secret_id
        )
        resource = slack_initial_public_resources_v1(
            installation, authority=config.authority, as_of=NOW
        )[0]
        client = SlackResourceClientV1(
            config,
            manager.credential(),
            current_authority=lambda: config.authority,
            credential_refresh=lambda: manager.credential(force_refresh=True),
        )
        pages = []

        class NativeRead:
            def process_once(self, *, on_initial_backfill_complete):
                pages.append(client.fetch(resource, cursor=None).raw_response)

        source = lifecycle(state=SourceConnectionStateV1.HEALTHY)
        other = lifecycle(state=SourceConnectionStateV1.ACTIVE)
        other_runner = Runner()
        tick = [0.0]
        supervisor = SourceActivationSupervisorV1(
            [
                SourceAcquisitionBindingV1(
                    source,
                    NativeRead(),
                    confirm_credential_projection=lambda: resolver.confirm_pending(reference),
                ),
                SourceAcquisitionBindingV1(other, other_runner),
            ],
            monotonic=lambda: tick[0],
        )
        supervisor.process_once()
        if expiry_boundary == "cached-history":
            supervisor.process_once()
        assert pages == [success] * (1 if expiry_boundary == "cold-auth" else 2)
        assert len(exchanges) == len(projected) == 1 and versions.pending().credential_version == 2
        before = len(requests)
        before_other = other_runner.calls
        supervisor.process_once()
        assert len(requests) == before and other_runner.calls == before_other + 1
        assert source.snapshot.state is SourceConnectionStateV1.HEALTHY
        mounted[0] = projected[0]
        tick[0] += 1
        # Restart still confirms the persisted successor without another OAuth exchange.
        manager, resolver = manager_for(versions, 3)
        supervisor.process_once()
        assert versions.active().credential_version == 2 and versions.pending() is None
        assert len(exchanges) == 1 and pages[-1] == success
        successful = len(pages)
        supervisor.process_once()
        assert source.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        assert len(pages) == successful and len(exchanges) == 2
        before = len(requests)
        supervisor.process_once()
        assert len(requests) == before

        # Explicit verified successor grant: the retired generation stays fenced.
        successor = PostgresSourceCredentialVersionStoreV1(
            connection_factory,
            tenant_id="tenant-synthetic",
            source_key="slack",
            connector_installation_id="slack-installation-synthetic",
            installation_generation=4,
        )
        mounted[0] = _slack_token_bundle(
            "reconnected-access", "reconnected-refresh", expires_in=43200, issued_at=NOW
        )
        successor.stage_projection(
            mounted[0], now=NOW, provider_expires_at=NOW + timedelta(hours=12)
        )
        successor.confirm_projection(1, mounted[0], now=NOW)
        manager, resolver = manager_for(successor, 4)
        config = replace(
            config, authority=config.authority.model_copy(update={"installation_generation": 4})
        )
        installation = slack_acquisition_installation_v1(
            config.authority, authority_digest="2" * 64, credential_reference=reference.secret_id
        )
        resource = slack_initial_public_resources_v1(
            installation, authority=config.authority, as_of=NOW
        )[0]
        client = SlackResourceClientV1(
            config,
            manager.credential(),
            current_authority=lambda: config.authority,
            credential_refresh=lambda: manager.credential(force_refresh=True),
        )
        corrected = lifecycle(state=SourceConnectionStateV1.HEALTHY, generation=4)
        SourceActivationSupervisorV1(
            [SourceAcquisitionBindingV1(corrected, NativeRead())]
        ).process_once()
        assert corrected.snapshot.state is SourceConnectionStateV1.HEALTHY
        assert len(pages) == successful + 1 and set(pages) == {success}
        assert len(exchanges) == 2 and requests[-1][1] == "Bearer reconnected-access"
        assert versions.active() is None
