from __future__ import annotations

import base64
import hmac
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from pydantic import SecretStr

from fyralis.app.source_activation_hibob import PersistedHiBobRawNormalizerV1
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_hibob_webhook import HiBobWebhookWakeHandlerV1
from fyralis.app.webhook_ingress import WebhookIngressRequestV1
from fyralis.connectors.hibob import HiBobRejected
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationOutputKindV1,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from fyralis.ingestion import ProducerVersionsV1
from tests.connectors.test_hibob_native import authority, webhook_raw

NOW = datetime(2026, 11, 8, 15, tzinfo=UTC)


def _lifecycle(state: SourceConnectionStateV1 = SourceConnectionStateV1.ACTIVE) -> Any:
    return SimpleNamespace(snapshot=SimpleNamespace(state=state))


class State:
    def __init__(self) -> None:
        self.wakes: list[tuple[object, object, datetime]] = []

    def wake_resource(
        self, installation: object, resource: object, *, now: datetime
    ) -> bool:
        self.wakes.append((installation, resource, now))
        return len(self.wakes) == 1


def _request(raw: bytes, signature: str) -> WebhookIngressRequestV1:
    return WebhookIngressRequestV1(
        path="/webhooks/hibob",
        headers={"Bob-Signature": signature},
        body=raw,
    )


def test_setup_ping_is_side_effect_free_before_authority_or_secret_exists() -> None:
    state = State()
    handler = HiBobWebhookWakeHandlerV1(
        state=cast(PostgresAcquisitionState, state),
        load_authority=lambda: (_ for _ in ()).throw(AssertionError("authority loaded")),
        load_lifecycle=lambda _authority: (_ for _ in ()).throw(
            AssertionError("lifecycle loaded")
        ),
        resolve_signing_secret=lambda: (_ for _ in ()).throw(AssertionError("secret read")),
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        now=lambda: NOW,
    )

    response = handler(
        WebhookIngressRequestV1(
            path="/webhooks/hibob", headers={}, body=b'{"text":"Ping test"}'
        )
    )

    assert response is not None and response.status == 200
    assert state.wakes == []


def test_signed_event_is_custodied_before_selected_resource_is_woken() -> None:
    value = authority(enabled=True)
    raw = webhook_raw()
    signature = base64.b64encode(hmac.digest(b"secret", raw, "sha512")).decode()
    state = State()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    handler = HiBobWebhookWakeHandlerV1(
        state=cast(PostgresAcquisitionState, state),
        load_authority=lambda: value,
        load_lifecycle=lambda _authority: _lifecycle(),
        resolve_signing_secret=lambda: SecretStr("secret"),
        objects=objects,
        broker=broker,
        now=lambda: NOW,
    )

    assert handler(_request(raw, signature)) is None
    assert objects.write_count == broker.publish_count == 1
    assert len(state.wakes) == 1
    resource = state.wakes[0][1]
    assert resource.resource_id == "selected-people"

    with pytest.raises(HiBobRejected, match="signature"):
        handler(_request(raw, "invalid"))
    assert len(state.wakes) == 1


def test_disconnected_lifecycle_rejects_event_before_secret_or_custody() -> None:
    value = authority(enabled=True)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    handler = HiBobWebhookWakeHandlerV1(
        state=cast(PostgresAcquisitionState, State()),
        load_authority=lambda: value,
        load_lifecycle=lambda _authority: _lifecycle(SourceConnectionStateV1.DISCONNECTED),
        resolve_signing_secret=lambda: (_ for _ in ()).throw(AssertionError("secret read")),
        objects=objects,
        broker=broker,
        now=lambda: NOW,
    )

    with pytest.raises(ValueError, match="lifecycle authority"):
        handler(_request(webhook_raw(), "unused"))
    assert objects.write_count == broker.publish_count == 0


def test_lifecycle_change_after_custody_prevents_resource_wake() -> None:
    value = authority(enabled=True)
    raw = webhook_raw()
    signature = base64.b64encode(hmac.digest(b"secret", raw, "sha512")).decode()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    state = State()
    lifecycles = iter(
        (
            _lifecycle(SourceConnectionStateV1.ACTIVE),
            _lifecycle(SourceConnectionStateV1.DISCONNECTED),
        )
    )
    handler = HiBobWebhookWakeHandlerV1(
        state=cast(PostgresAcquisitionState, state),
        load_authority=lambda: value,
        load_lifecycle=lambda _authority: next(lifecycles),
        resolve_signing_secret=lambda: SecretStr("secret"),
        objects=objects,
        broker=broker,
        now=lambda: NOW,
    )

    with pytest.raises(ValueError, match="changed after custody"):
        handler(_request(raw, signature))
    assert objects.write_count == broker.publish_count == 1
    assert state.wakes == []


def test_custodied_wakeup_normalizes_only_to_audit_control() -> None:
    value = authority(enabled=True)
    raw = webhook_raw()
    signature = base64.b64encode(hmac.digest(b"secret", raw, "sha512")).decode()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    state = State()
    HiBobWebhookWakeHandlerV1(
        state=cast(PostgresAcquisitionState, state),
        load_authority=lambda: value,
        load_lifecycle=lambda _authority: _lifecycle(),
        resolve_signing_secret=lambda: SecretStr("secret"),
        objects=objects,
        broker=broker,
        now=lambda: NOW,
    )(_request(raw, signature))
    message = deserialize_raw_capture_message_v3(broker.messages[0])
    normalizer = PersistedHiBobRawNormalizerV1(
        state=cast(PostgresAcquisitionState, object()),
        load_authority=lambda: value,
        producer_versions=ProducerVersionsV1(
            connector_version="hibob-native-v1",
            parser_version="hibob-profile-v1",
            normalizer_version="hibob-envelope-v1",
        ),
    )

    outputs = normalizer(
        message,
        raw,
        RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=0,
            message=broker.messages[0],
        ),
    )

    assert len(outputs) == 1
    assert outputs[0].kind is NormalizationOutputKindV1.CONTROL
    control: dict[str, Any] = json.loads(outputs[0].payload)
    assert control["employee_id"] == "101"
    assert control["disposition"] == "selected_profile_reconciliation_wakeup"
