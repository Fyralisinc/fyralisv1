"""Native Discord correction and current positive scope under the source owner role."""

import hashlib
import json
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.pq import TransactionStatus
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.discord_sourceauthority import load_current_discord_selection_v1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_discord_runtime import (
    compose_discord_source_onboarding_runtime_v1,
)
from fyralis.connectors.discord import DiscordOnboardingRestClientV1
from fyralis.connectors.discord.normalization import DiscordRawNormalizerV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
    deserialize_raw_capture_message,
)
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.ingestion import (
    AdaptedEvidenceCommandV1,
    RejectedNormalizedEnvelopeV1,
    adapt_native_chat_snapshot_v1,
    deserialize_normalized_envelope,
)
from tests.app.test_source_onboarding_discord_runtime import (
    ENGINEERING,
    GUILD,
    ORIGIN,
    _config,
    _discovery_responses,
    _identity_responses,
    _message,
    _post,
    _project_token,
)
from tests.connectors.test_chat_native_transport import NOW, VERSIONS
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_discord_native_body_correction_cold_scope_and_adapter_under_exact_role(tmp_path):
    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            assert connection.info.transaction_status == TransactionStatus.IDLE
            bind_tenant_session(connection, "tenant-atlas")
            assert connection.info.transaction_status == TransactionStatus.IDLE
            return connection

        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-atlas")
        responses = _discovery_responses() + _identity_responses()
        for page in ([{"id": "300000000000000001"}], [_message()]):
            responses += _identity_responses()
            responses.append((200, {"Content-Type": "application/json"}, json.dumps(page).encode()))
        body = json.dumps([_message()]).encode()
        responses.append((200, {"Content-Type": "application/json"}, body))
        with mock_source(responses) as (base_url, requests):
            config = _config(tmp_path, base_url)
            runtime = compose_discord_source_onboarding_runtime_v1(
                config,
                tenant_id="tenant-atlas",
                origin=ORIGIN,
                store=store,
                patch_secret=_project_token(config.secret_mount_root),
            )
            app = runtime.mounted_app
            assert _post(app, "/connect", "csrf", bot_token="synthetic-token").status == 303
            assert _post(app, "/guild", "csrf", guild_id=GUILD).status == 303
            assert _post(app, "/selection", "csrf", channel_id=[ENGINEERING]).status == 303
            failed = _post(app, "/canary", "csrf")
            assert failed.status == 400 and b"Message Content" in failed.body
            assert (
                load_current_discord_selection_v1(config, store=store, tenant_id="tenant-atlas")
                is None
            )
            assert _post(app, "/canary", "csrf").status == 303
            assert _post(app, "/ready", "csrf").status == 303
            assert _post(app, "/activate", "csrf").status == 303
            cold = compose_discord_source_onboarding_runtime_v1(
                config, tenant_id="tenant-atlas", origin=ORIGIN, store=store
            )
            current = load_current_discord_selection_v1(
                config, store=store, tenant_id="tenant-atlas"
            )
            assert current is not None
            outside = "200000000000000077"
            count = len(requests)
            with pytest.raises(PermissionError):
                current.message_request(channel_id=outside)
            assert len(requests) == count
            client = DiscordOnboardingRestClientV1(
                SecretStr("synthetic-token"),
                base_url=base_url,
                request_budget=1,
                limits=config.http_limits,
            )
            exchange = client.execute(current.message_request(channel_id=ENGINEERING))
            assert exchange.status_code == 200 and exchange.body == body
            authority = current.authority
            objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
            capture_raw_page_v3(
                RawCaptureCommandV3(
                    tenant_id=authority.tenant_id,
                    source_instance_id=authority.source_instance_id,
                    connector_installation_id=authority.connector_installation_id,
                    installation_generation=authority.installation_generation,
                    capture_id=hashlib.sha256(body).hexdigest()[:32],
                    captured_at=NOW,
                    ingress_kind="discord_rest",
                    resource_kind="channel_messages",
                    resource_id=ENGINEERING + "/start",
                    stream_name="fyralis.v1.raw.discord",
                ),
                SimpleNamespace(
                    installation_generation=authority.installation_generation,
                    raw_response=body,
                    raw_digest=hashlib.sha256(body).hexdigest(),
                ),
                objects=objects,
                broker=broker,
            )
            delivery = RawDeliveryV1(
                stream_name="fyralis.v1.raw.discord",
                partition=0,
                offset=0,
                message=broker.messages[0],
            )
            (output,) = DiscordRawNormalizerV1(authority, producer_versions=VERSIONS)(
                deserialize_raw_capture_message(delivery.message), body, delivery
            )
            envelope = deserialize_normalized_envelope(output.payload)
            descriptor = SourceDescriptor(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                source_type="discord",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                descriptor_version=1,
                semantic_role="reviewed channel message",
                authority_notes="native exact-role scope proof",
                freshness_notes="fixture",
            )
            assert isinstance(
                adapt_native_chat_snapshot_v1(
                    envelope, authority=current.trusted_authority(), active_descriptor=descriptor
                ),
                AdaptedEvidenceCommandV1,
            )
            changed = type(current)(authority, (outside,))
            assert isinstance(
                adapt_native_chat_snapshot_v1(
                    envelope, authority=changed.trusted_authority(), active_descriptor=descriptor
                ),
                RejectedNormalizedEnvelopeV1,
            )
            cold.binding.lifecycle.pause(installation_generation=3)
            assert (
                load_current_discord_selection_v1(config, store=store, tenant_id="tenant-atlas")
                is None
            )
        assert not responses
