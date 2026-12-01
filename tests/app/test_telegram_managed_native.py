from __future__ import annotations

import hashlib
import json
from datetime import timedelta

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.native_chat_authority import NativeChatAuthorityObserverV1
from fyralis.app.telegram_native_authority import telegram_native_chat_authority_v2
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
    deserialize_raw_capture_message,
)
from fyralis.connectors.telegram import TelegramAcquisitionError
from fyralis.connectors.telegram.managed import TelegramManagedRawNormalizerV2
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock
from fyralis.ingestion import (
    IngestionCoordinator,
    NormalizedDeliveryV1,
    ProducerVersionsV1,
    deserialize_normalized_envelope,
)
from tests.app.test_source_activation_telegram import _active_lifecycle
from tests.connectors.test_chat_native_transport import NOW, Page
from tests.connectors.test_telegram_normalization import _bundle, _configuration, _provider

VERSIONS = ProducerVersionsV1(
    connector_version="native-v1", parser_version="v1", normalizer_version="telegram-native-v2"
)


def _captured(configuration, *, index=0, provider=None):
    raw = _bundle(configuration=configuration, provider=provider)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    capture_raw_page_v3(
        RawCaptureCommandV3(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            capture_id=f"{index + 1:032x}",
            ingress_kind="telegram_process",
            resource_kind="telegram_history_page",
            resource_id="account:900000001:chat:-100103:history",
            stream_name="fyralis.v1.raw.telegram",
            captured_at=NOW + timedelta(seconds=index),
        ),
        Page(configuration.installation_generation, raw),
        objects=objects,
        broker=broker,
    )
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.telegram",
        partition=0,
        offset=3 + index,
        message=broker.messages[0],
    )
    message = deserialize_raw_capture_message(delivery.message)
    return raw, message, delivery


def _output(configuration, *, index=0, provider=None):
    raw, message, delivery = _captured(configuration, index=index, provider=provider)
    return TelegramManagedRawNormalizerV2(configuration, producer_versions=VERSIONS)(
        message, raw, delivery
    )[0]


def _coordinator(connection_factory):
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    descriptor = SourceDescriptor(
        tenant_id="tenant-synthetic",
        source_instance_id="telegram:synthetic",
        source_type="telegram",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        descriptor_version=1,
        semantic_role="selected Telegram dialog",
        authority_notes="disposable provider-free successor gate",
        freshness_notes="same original provider body",
    )
    ledger.register_source(descriptor)
    return IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        accepted_normalizer_version=VERSIONS.normalizer_version,
    ), descriptor


def _coordinate(coordinator, descriptor, configuration, output, *, offset):
    authority = telegram_native_chat_authority_v2(
        configuration,
        _active_lifecycle(configuration).snapshot,
        session_reference="secret://telegram/session",
    )
    result = coordinator.coordinate_native_chat_v1(
        NormalizedDeliveryV1(
            cluster_id="telegram-successor-native-v2",
            stream_name="fyralis.v1.normalized.telegram",
            partition=0,
            offset=offset,
            envelope_bytes=output.payload,
        ),
        authority=authority,
        active_descriptor=descriptor,
    )
    return result, authority


def test_managed_successor_preserves_one_canonical_identity_head_and_original_provenance(
    connection_factory,
):
    coordinator, descriptor = _coordinator(connection_factory)
    identifiers = []
    for index, generation in enumerate((7, 8)):
        config = _configuration(generation=generation)
        output = _output(config, index=index)
        result, authority = _coordinate(coordinator, descriptor, config, output, offset=index)
        assert result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING", result
        identifiers.append(result.evidence_id)
        NativeChatAuthorityObserverV1(AuthorizationCoordinator(connection_factory))(
            deserialize_normalized_envelope(output.payload), authority
        )
    assert identifiers[0] == identifiers[1]
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM ingestion.item_lifecycle_heads"
        ).fetchone() == (1,)
        original = connection.execute(
            "SELECT installation_generation,recovery_pointer "
            "FROM ingestion.grounding_readiness_work"
        ).fetchone()
        receipts = connection.execute(
            "SELECT validated_authority->>'installation_generation',raw_lineage->>'raw_object_key' "
            "FROM ingestion.normalized_delivery_receipts ORDER BY offset_id"
        ).fetchall()
        assert original[0] == 7
        assert [row[0] for row in receipts] == ["7", "8"]
        assert original[1] == receipts[0][1] != receipts[1][1]
        assert connection.execute("SELECT count(*) FROM evidence.source_items").fetchone() == (1,)


def test_managed_real_edit_links_original_revision_and_recapture_preserves_payload(
    connection_factory,
):
    coordinator, descriptor = _coordinator(connection_factory)
    first_config = _configuration(generation=7)
    first_output = _output(first_config)
    first, _ = _coordinate(coordinator, descriptor, first_config, first_output, offset=0)
    assert first.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    provider = _provider()
    message = min(provider["messages"], key=lambda item: item["id"])
    message["text"] += " corrected"
    message["edited_at"] = "2026-11-06T00:00:02Z"
    current = _configuration(generation=8)
    changed_output = _output(current, index=2, provider=provider)
    changed, _ = _coordinate(coordinator, descriptor, current, changed_output, offset=2)
    assert changed.outcome == "EVIDENCE_STORED_PENDING_GROUNDING", changed
    recapture, _ = _coordinate(
        coordinator, descriptor, current, _output(current, index=3, provider=provider), offset=3
    )
    assert recapture.outcome == "EVIDENCE_STORED_PENDING_GROUNDING", recapture
    assert changed.evidence_id == recapture.evidence_id != first.evidence_id
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT revision_key,predecessor_revision_key FROM evidence.items "
            "ORDER BY revision_order"
        ).fetchall()
        assert len(rows) == 2 and rows[0][1] is None and rows[1][1] == rows[0][0]
        assert connection.execute(
            "SELECT current_head_evidence_id FROM evidence.source_items"
        ).fetchone() == (str(changed.evidence_id),)


def test_managed_rejects_old_generation_and_changed_scope_and_paused_authority(connection_factory):
    coordinator, descriptor = _coordinator(connection_factory)
    original = _configuration(generation=7)
    output = _output(original)
    current = _configuration(generation=8)
    denied, _ = _coordinate(coordinator, descriptor, current, output, offset=1)
    assert denied.outcome == "QUARANTINED"
    assert denied.reason == "adapter_rejected:stale_installation_generation"
    narrowed = original.model_copy(
        update={
            "selected_dialogs": (original.selected_dialogs[0].model_copy(update={"chat_id": -42}),)
        }
    )
    denied, _ = _coordinate(coordinator, descriptor, narrowed, output, offset=2)
    assert denied.outcome == "QUARANTINED"
    lifecycle = _active_lifecycle(current)
    lifecycle.pause(installation_generation=8)
    with pytest.raises(TelegramAcquisitionError, match="reviewed lifecycle"):
        telegram_native_chat_authority_v2(
            current, lifecycle.snapshot, session_reference="secret://telegram/session"
        )
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)


def test_managed_raw_mutation_rejects_then_exact_corrected_body_completes(connection_factory):
    config = _configuration()
    raw, message, delivery = _captured(config)
    normalizer = TelegramManagedRawNormalizerV2(config, producer_versions=VERSIONS)
    with pytest.raises(ValueError, match="custody authority"):
        normalizer(message, raw + b" ", delivery)
    outputs = normalizer(message, raw, delivery)
    coordinator, descriptor = _coordinator(connection_factory)
    result, _ = _coordinate(coordinator, descriptor, config, outputs[0], offset=0)
    assert result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert hashlib.sha256(raw).hexdigest() == message.object_content_digest


@pytest.mark.parametrize(
    "field", ["content", "generation", "digest", "account", "sender", "author"]
)
def test_managed_envelope_mutation_rejects_then_explicit_correct_retry(connection_factory, field):
    configuration = _configuration()
    original = _output(configuration)
    wire = json.loads(original.payload)
    if field == "content":
        wire["payload"]["content"] += " altered"
    elif field == "author":
        wire["payload"]["author_locator"] = "Telegram user Alice"
    else:
        key, value = {
            "generation": ("telegram_installation_generation", "8"),
            "digest": ("telegram_authority_digest", "0" * 64),
            "account": ("telegram_account_user_id", "42"),
            "sender": ("telegram_sender_kind", "person"),
        }[field]
        wire["payload"]["attributes"] = [
            [name, value if name == key else current]
            for name, current in wire["payload"]["attributes"]
        ]
    coordinator, descriptor = _coordinator(connection_factory)
    denied, _ = _coordinate(
        coordinator,
        descriptor,
        configuration,
        original.model_copy(update={"payload": json.dumps(wire).encode()}),
        offset=0,
    )
    assert denied.outcome == "QUARANTINED"
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
    corrected, _ = _coordinate(coordinator, descriptor, configuration, original, offset=1)
    assert corrected.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
