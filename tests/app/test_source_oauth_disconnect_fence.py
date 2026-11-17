"""Disconnect retires native refresh authority before a fallible external Secret write."""

import base64
import json
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_credential_projection import VersionedSourceCredentialStoreV1
from fyralis.app.source_credential_versions import SourceCredentialVersionError
from fyralis.app.source_onboarding_credential_custody import SourceCredentialCustodyError
from fyralis.app.source_onboarding_slack_notion_runtime import (
    KubernetesSlackNotionTokenStoreV1,
    notion_runtime_generation_v1,
)
from fyralis.app.trial_onboarding_oauth import _slack_token_bundle, notion_token_bundle_v1
from fyralis.foundation import FrozenClock
from tests.app.test_source_onboarding_slack_notion_runtime import configuration
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("provider", ["slack", "notion"])
def test_disconnect_failed_patch_denies_late_leased_stage_then_native_successor_custody(
    tmp_path, provider
):
    now = datetime.now(UTC)
    config = configuration(tmp_path)
    workspace = "T-ACME" if provider == "slack" else "workspace-1"
    connector = f"trial-{provider}-{workspace}"
    for name in ("slack", "notion"):
        (tmp_path / name).mkdir()
    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, "tenant-disconnect")
            return connection

        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-disconnect")
        writes = []
        fail = [True]

        def patch(*, target, merge_patch):
            writes.append(target)
            if fail[0]:
                raise OSError("synthetic external Secret write failure")
            (tmp_path / provider / "credential").write_bytes(
                base64.b64decode(json.loads(merge_patch)["data"]["credential"])
            )

        def tokens_for(configuration):
            return KubernetesSlackNotionTokenStoreV1(
                configuration=configuration,
                patch_secret=patch,
                credential_versions=lambda source, installation: store.credential_version_store(
                    source_key=source,
                    connector_installation_id=installation,
                    installation_generation=configuration.installation_generation,
                ),
            )

        tokens = tokens_for(config)
        prior = (
            _slack_token_bundle("prior-access", "prior-refresh", expires_in=43200, issued_at=now)
            if provider == "slack"
            else notion_token_bundle_v1(
                "prior-access", "prior-refresh", workspace_id=workspace, bot_id="bot-reviewed"
            )
        )
        versions = tokens.versions(provider)
        versions.stage_projection(prior, now=now, provider_expires_at=now + timedelta(hours=12))
        versions.confirm_projection(1, prior, now=now)
        assert versions.claim_refresh(
            1, owner="late-worker", now=now, lease_expires_at=now + timedelta(minutes=2)
        )
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=connector,
            installation_generation=3,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        lifecycle.disconnect(installation_generation=3)
        with pytest.raises(SourceCredentialCustodyError):
            tokens.retire(provider)
        assert (
            store.load(
                connector_installation_id=connector, installation_generation=3
            ).snapshot.state
            is SourceConnectionStateV1.DISCONNECTED
        )
        assert versions.active() is None and versions.pending() is None
        assert len(writes) == 1
        late = VersionedSourceCredentialStoreV1(
            tokens._store,
            versions,
            source_key=provider,
            connector_installation_id=connector,
            installation_generation=3,
            credential_expiration=lambda *_: now + timedelta(hours=12),
            clock=FrozenClock(now),
        )
        with pytest.raises(SourceCredentialVersionError):
            late.put(
                source_key=provider,
                connector_installation_id=connector,
                installation_generation=3,
                credential=SecretStr("late-successor"),
                expected_active_version=1,
                expected_refresh_owner="late-worker",
            )
        assert len(writes) == 1
        correction = store.start_successor(
            connector_installation_id=connector, predecessor_generation=3
        )
        assert correction.snapshot.installation_generation == 4
        corrected_tokens = tokens_for(notion_runtime_generation_v1(config, 4))
        fail[0] = False
        if provider == "slack":
            corrected_tokens.put(
                "FYRALIS_COMPANY_SLACK_USER_TOKEN",
                _slack_token_bundle(
                    "corrected-access", "corrected-refresh", expires_in=43200, issued_at=now
                ),
            )
            value = corrected_tokens.resolve("FYRALIS_COMPANY_SLACK_USER_TOKEN")
        else:
            corrected_tokens.put_notion_tokens(
                SecretStr("corrected-access"),
                SecretStr("corrected-refresh"),
                workspace_id=workspace,
                bot_id="bot-reviewed",
            )
            value = corrected_tokens.resolve("FYRALIS_COMPANY_NOTION_TOKEN")
        assert value.get_secret_value() == "corrected-access" and len(writes) == 2
        assert corrected_tokens.versions(provider).active().credential_version == 1
        assert versions.active() is None
