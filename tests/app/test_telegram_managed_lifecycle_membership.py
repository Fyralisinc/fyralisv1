"""Topic controls restrict exact current membership, preserving historical evidence."""

from datetime import timedelta
from types import SimpleNamespace

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.telegram_managed_lifecycle import TelegramManagedLifecycleControlHandlerV2
from fyralis.app.telegram_native_authority import telegram_native_chat_authority_v2
from fyralis.connectors.runtime import PostgresAcquisitionState
from fyralis.connectors.telegram import telegram_acquisition_installation_v1
from fyralis.connectors.telegram.lifecycle import (
    TelegramLifecycleDimensionV1,
    TelegramLifecycleMutationV1,
    TelegramLifecycleResourceV1,
)
from fyralis.connectors.telegram.managed import TelegramManagedControlV2
from fyralis.ingestion import deserialize_normalized_envelope
from tests.app.test_telegram_current import _lifecycle
from tests.app.test_telegram_managed_native import NOW, VERSIONS, _coordinate, _coordinator, _output
from tests.connectors.test_telegram_normalization import _configuration, _provider


def test_topic_closure_does_not_revoke_message_that_moved_to_another_topic(connection_factory):
    config = _configuration()
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id=config.tenant_id)
    source_runtime = SimpleNamespace(
        canary_item_limit=10,
        session_secret_reference=SourceSecretReferenceV1(secret_id="secret://telegram/session"),
    )
    lifecycle = _lifecycle(source_runtime, config, commit_transition=store.commit_transition)
    PostgresAcquisitionState(connection_factory).register_installation(
        telegram_acquisition_installation_v1(config), now=NOW
    )
    coordinator, descriptor = _coordinator(connection_factory)
    provider = _provider()
    provider["messages"] = [item for item in provider["messages"] if item["id"] == 7002]
    first = _output(config, provider=provider)
    original, _ = _coordinate(coordinator, descriptor, config, first, offset=0)
    assert original.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    provider["messages"][0]["topic_root_message_id"] = 6901
    latest = _output(config, provider=provider, index=1)
    moved, _ = _coordinate(coordinator, descriptor, config, latest, offset=1)
    assert moved.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert moved.evidence_id != original.evidence_id
    envelope = deserialize_normalized_envelope(latest.payload)
    authority = telegram_native_chat_authority_v2(
        config, lifecycle.snapshot, session_reference="secret://telegram/session"
    )
    control = TelegramManagedControlV2(
        authority_assertion=envelope.authority_assertion,
        authority_digest=authority.authority_digest,
        raw_digest=envelope.root.raw_lineage.raw_content_digest,
        raw_lineage=envelope.root.raw_lineage,
        captured_at=NOW + timedelta(seconds=2),
        producer_versions=VERSIONS,
        mutations=(
            TelegramLifecycleMutationV1(
                account_user_id=config.expected_account_user_id,
                resource_kind=TelegramLifecycleResourceV1.TOPIC,
                chat_id=-100103,
                resource_id=6900,
                dimension=TelegramLifecycleDimensionV1.STATE,
                collection_version=5,
                lifecycle_state="closed",
                basis="exact_update",
                fact_digest="a" * 64,
            ),
        ),
    )
    handler = TelegramManagedLifecycleControlHandlerV2(connection_factory, lambda: authority)
    handler(control.model_dump_json().encode())
    with connection_factory() as c:
        row = c.execute(
            "SELECT access_state FROM ingestion.scope_authorization_heads WHERE tenant_id=%s "
            "AND source_instance_id=%s AND scope_kind='item' AND reference_value=%s",
            (config.tenant_id, config.source_instance_id, envelope.root.payload.source_item_key),
        ).fetchone()
    assert row is None
    current_topic = control.model_copy(
        update={"mutations": (control.mutations[0].model_copy(update={"resource_id": 6901}),)}
    )
    handler(current_topic.model_dump_json().encode())
    with connection_factory() as c:
        row = c.execute(
            "SELECT access_state FROM ingestion.scope_authorization_heads WHERE tenant_id=%s "
            "AND source_instance_id=%s AND scope_kind='item' AND reference_value=%s",
            (config.tenant_id, config.source_instance_id, envelope.root.payload.source_item_key),
        ).fetchone()
    assert row == ("revoked",)
