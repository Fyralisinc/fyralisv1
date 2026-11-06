"""Source-specific semantic/control/DLQ outcomes through the shared delivery core."""

import hashlib
import json
from datetime import UTC, datetime

import pytest

from fyralis.connectors.discord.normalization import DiscordRawNormalizerV1
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    InMemoryRawOffsetStore,
    RawCaptureCommandV2,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v2,
    capture_raw_page_v3,
    deliver_raw_message_v1,
    deserialize_raw_capture_message,
)
from fyralis.connectors.signal.normalization import SignalRawNormalizerV1
from fyralis.connectors.telegram.custody import telegram_raw_page_bundle_v1
from fyralis.connectors.telegram.transport import TelegramNativeControlV1, TelegramRawNormalizerV1
from fyralis.connectors.telegram.types import TelegramDialogPageResponseV1
from fyralis.ingestion import ProducerVersionsV1, deserialize_normalized_envelope
from tests.connectors.test_discord_native_ingestion import FIXTURES as DISCORD_FIXTURES
from tests.connectors.test_discord_native_ingestion import authority as discord_authority
from tests.connectors.test_signal_native_ingestion import authority as signal_authority
from tests.connectors.test_signal_native_ingestion import raw as signal_raw
from tests.connectors.test_telegram_lifecycle import _lifecycle_bundle
from tests.connectors.test_telegram_normalization import _bundle, _configuration, _provider

NOW = datetime(2026, 11, 6, tzinfo=UTC)
VERSIONS = ProducerVersionsV1(
    connector_version="native-v1", parser_version="v1", normalizer_version="v1"
)


class Page:
    def __init__(self, generation: int, raw: bytes) -> None:
        self.installation_generation = generation
        self.raw_response = raw
        self.raw_digest = hashlib.sha256(raw).hexdigest()


def captured(source: str, raw: bytes, *, ingress: str, resource_kind: str, resource_id: str):
    authority = {
        "discord": discord_authority,
        "signal": signal_authority,
        "telegram": _configuration,
    }[source]()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    fields = dict(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(raw).hexdigest()[:32],
        ingress_kind=ingress,
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name=f"fyralis.v1.raw.{source}",
    )
    if source == "telegram":
        capture_raw_page_v2(
            RawCaptureCommandV2(**fields),
            Page(authority.installation_generation, raw),
            objects=objects,
            broker=broker,
        )
    else:
        capture_raw_page_v3(
            RawCaptureCommandV3(**fields, captured_at=NOW),
            Page(authority.installation_generation, raw),
            objects=objects,
            broker=broker,
        )
    encoded = broker.messages[0]
    delivery = RawDeliveryV1(
        stream_name=f"fyralis.v1.raw.{source}", partition=0, offset=3, message=encoded
    )
    return authority, objects, delivery


@pytest.mark.parametrize(
    "fixture,outcome",
    [
        ("incoming_message.json", "normalized"),
        ("sent_edit.json", "normalized"),
        ("typing.json", "control"),
        ("remote_delete.json", "control"),
        ("reaction.json", "control"),
    ],
)
def test_signal_strict_replay_semantics_controls_and_private_access(fixture, outcome):
    raw = signal_raw(fixture)
    authority, objects, delivery = captured(
        "signal",
        raw,
        ingress="signal_linked_device_event",
        resource_kind="signal_cli_receive_notification",
        resource_id=hashlib.sha256(raw).hexdigest(),
    )
    normalizer = SignalRawNormalizerV1(authority, producer_versions=VERSIONS)
    broker, offsets = InMemoryNormalizationBroker(), InMemoryRawOffsetStore()
    receipt = deliver_raw_message_v1(
        delivery, objects=objects, broker=broker, offsets=offsets, normalizer=normalizer
    )
    assert receipt.outcome == outcome
    message = deserialize_raw_capture_message(delivery.message)
    outputs = normalizer(message, raw, delivery)
    assert outputs == normalizer(message, raw, delivery)
    if outcome == "normalized":
        payload = deserialize_normalized_envelope(outputs[0].payload).root.payload
        assert payload.access_assertion.required_compartments == frozenset(
            {f"signal:account:{authority.account_aci}:owner:{authority.account_owner_principal_id}"}
        )
        assert payload.primary_object_claim.reference_namespace == "signal.conversation.identity.v1"


def test_discord_history_uses_existing_candidate_and_gateway_delete_is_control():
    raw = b"[" + (DISCORD_FIXTURES / "native_message.json").read_bytes() + b"]"
    authority, _objects, delivery = captured(
        "discord",
        raw,
        ingress="discord_rest",
        resource_kind="channel_messages",
        resource_id="300000000000000003/start",
    )
    normalizer = DiscordRawNormalizerV1(authority, producer_versions=VERSIONS)
    outputs = normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)
    payload = deserialize_normalized_envelope(outputs[0].payload).root.payload
    assert payload.source_item_key.startswith("guild:")
    assert (
        payload.primary_object_claim.reference_value
        == '["200000000000000002","300000000000000003"]'
    )
    assert outputs == normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)
    raw = (DISCORD_FIXTURES / "gateway_delete.json").read_bytes()
    authority, _objects, delivery = captured(
        "discord",
        raw,
        ingress="discord_gateway",
        resource_kind="discord_gateway_dispatch",
        resource_id="dispatch",
    )
    outputs = normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)
    control = json.loads(outputs[0].payload)
    assert control["lifecycle"]["deletion"] is True
    assert control["canonical_eligible"] is False


@pytest.mark.parametrize("with_messages", [True, False])
def test_telegram_semantics_and_lifecycle_survive_same_batch(with_messages):
    event = dict(
        chat_id=-100103,
        dimension="existence",
        lifecycle_state="deleted",
        related_chat_id=None,
        resource_id=7999,
        resource_kind="message",
    )
    raw = _lifecycle_bundle([event], messages=_provider()["messages"] if with_messages else None)
    authority, _objects, delivery = captured(
        "telegram",
        raw,
        ingress="telegram_process",
        resource_kind="telegram_update_batch",
        resource_id="account:900000001:updates",
    )
    normalizer = TelegramRawNormalizerV1(
        authority, producer_versions=VERSIONS, normalized_at=NOW, collection_version=31
    )
    outputs = normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)
    assert len(outputs) == (4 if with_messages else 1)
    control = TelegramNativeControlV1.model_validate_json(outputs[-1].payload, strict=True)
    assert control.mutations[0].lifecycle_state == "deleted"
    assert control.mutations[0].resource_id == 7999
    assert outputs == normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)


def test_telegram_inventory_remains_validated_control():
    config = _configuration()
    process_raw = json.dumps(
        dict(
            protocol_version=1,
            method="dialog_page",
            account_user_id=config.expected_account_user_id,
            request_cursor=None,
            next_cursor=None,
            complete=True,
            dialogs=[],
        )
    ).encode()
    page = TelegramDialogPageResponseV1.model_validate_json(process_raw, strict=True).to_page(
        installation_generation=config.installation_generation, raw_response=process_raw
    )
    raw = telegram_raw_page_bundle_v1(config, page)
    authority, _objects, delivery = captured(
        "telegram",
        raw,
        ingress="telegram_process",
        resource_kind="telegram_dialog_inventory_page",
        resource_id="account:900000001:dialogs",
    )
    normalizer = TelegramRawNormalizerV1(
        authority, producer_versions=VERSIONS, normalized_at=NOW, collection_version=31
    )
    (output,) = normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)
    assert TelegramNativeControlV1.model_validate_json(output.payload).mutations == ()


@pytest.mark.parametrize("source", ["signal", "discord", "telegram"])
def test_malformed_record_is_parked_and_following_healthy_record_continues(source):
    if source == "signal":
        raw = signal_raw("typing.json")
        ingress, kind, identity = (
            "signal_linked_device_event",
            "signal_cli_receive_notification",
            hashlib.sha256(raw).hexdigest(),
        )

        def factory(authority):
            return SignalRawNormalizerV1(authority, producer_versions=VERSIONS)
    elif source == "discord":
        raw = b"[]"
        ingress, kind, identity = "discord_rest", "channel_messages", "300000000000000003/start"

        def factory(authority):
            return DiscordRawNormalizerV1(authority, producer_versions=VERSIONS)
    else:
        raw = _bundle()
        ingress, kind, identity = (
            "telegram_process",
            "telegram_history_page",
            "account:900000001:chat:-100103:history",
        )

        def factory(authority):
            return TelegramRawNormalizerV1(
                authority, producer_versions=VERSIONS, normalized_at=NOW, collection_version=31
            )

    authority, objects, delivery = captured(
        source,
        b"malformed",
        ingress=ingress,
        resource_kind=kind,
        resource_id=hashlib.sha256(b"malformed").hexdigest() if source == "signal" else identity,
    )
    broker, offsets = InMemoryNormalizationBroker(), InMemoryRawOffsetStore()
    assert (
        deliver_raw_message_v1(
            delivery, objects=objects, broker=broker, offsets=offsets, normalizer=factory(authority)
        ).outcome
        == "dlq"
    )
    authority, objects, delivery = captured(
        source, raw, ingress=ingress, resource_kind=kind, resource_id=identity
    )
    delivery = delivery.model_copy(update={"offset": delivery.offset + 1})
    assert (
        deliver_raw_message_v1(
            delivery, objects=objects, broker=broker, offsets=offsets, normalizer=factory(authority)
        ).outcome
        != "dlq"
    )
