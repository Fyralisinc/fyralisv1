from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from pydantic import SecretStr

from fyralis.app.source_activation_ashby import PersistedAshbyRawNormalizerV1
from fyralis.app.source_ashby_webhook import AshbyWebhookWakeHandlerV1
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.webhook_ingress import WebhookIngressRequestV1
from fyralis.connectors.ashby import AshbyAuthenticationError
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationOutputKindV1,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from tests.connectors.test_ashby_native import VERSIONS, authority

NOW = datetime(2026, 11, 8, 16, tzinfo=UTC)
ACTION_ID = "75395d87-4044-4dc4-bc29-0cec185e5f06"


class State:
    def __init__(self) -> None:
        self.wakes: list[tuple[object, object, datetime]] = []

    def wake_resource(
        self, installation: object, resource: object, *, now: datetime
    ) -> bool:
        self.wakes.append((installation, resource, now))
        return len(self.wakes) == 1


def _raw(action: str) -> bytes:
    data: dict[str, object] = (
        {"webhookActionType": "ping"}
        if action == "ping"
        else {"job": {"id": "provider-overlay"}}
    )
    return json.dumps(
        {"webhookActionId": ACTION_ID, "action": action, "data": data},
        separators=(",", ":"),
    ).encode()


def _request(raw: bytes, secret: bytes = b"secret") -> WebhookIngressRequestV1:
    signature = "sha256=" + hmac.new(secret, raw, hashlib.sha256).hexdigest()
    return WebhookIngressRequestV1(
        path="/webhooks/ashby",
        headers={"Ashby-Signature": signature},
        body=raw,
    )


def _lifecycle(state: SourceConnectionStateV1 = SourceConnectionStateV1.ACTIVE) -> Any:
    return SimpleNamespace(snapshot=SimpleNamespace(state=state))


def _handler(state: State, objects: InMemoryRawObjectStore, broker: InMemoryRawBroker):  # type: ignore[no-untyped-def]
    return AshbyWebhookWakeHandlerV1(
        state=cast(PostgresAcquisitionState, state),
        load_authority=lambda: authority(enabled=True),
        load_lifecycle=lambda _authority: _lifecycle(),
        resolve_signing_secret=lambda: SecretStr("secret"),
        objects=objects,
        broker=broker,
        now=lambda: NOW,
    )


def test_signed_ping_is_custodied_without_waking_jobs() -> None:
    state = State()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    _handler(state, objects, broker)(_request(_raw("ping")))

    assert objects.write_count == broker.publish_count == 1
    assert state.wakes == []


def test_signed_job_event_custodies_before_waking_jobs() -> None:
    state = State()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    handler = _handler(state, objects, broker)
    raw = _raw("jobUpdate")

    handler(_request(raw))
    assert objects.write_count == broker.publish_count == 1
    assert len(state.wakes) == 1
    assert state.wakes[0][1].resource_id == "jobs"

    with pytest.raises(AshbyAuthenticationError, match="signature"):
        handler(_request(raw, b"wrong"))
    assert len(state.wakes) == 1


def test_disconnected_lifecycle_rejects_before_secret_or_custody() -> None:
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    handler = AshbyWebhookWakeHandlerV1(
        state=cast(PostgresAcquisitionState, State()),
        load_authority=lambda: authority(enabled=True),
        load_lifecycle=lambda _authority: _lifecycle(SourceConnectionStateV1.DISCONNECTED),
        resolve_signing_secret=lambda: (_ for _ in ()).throw(AssertionError("secret read")),
        objects=objects,
        broker=broker,
        now=lambda: NOW,
    )

    with pytest.raises(ValueError, match="lifecycle authority"):
        handler(_request(_raw("jobUpdate")))
    assert objects.write_count == broker.publish_count == 0


def test_lifecycle_change_after_custody_prevents_jobs_wake() -> None:
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    state = State()
    lifecycles = iter(
        (
            _lifecycle(SourceConnectionStateV1.ACTIVE),
            _lifecycle(SourceConnectionStateV1.ACTION_REQUIRED),
        )
    )
    handler = AshbyWebhookWakeHandlerV1(
        state=cast(PostgresAcquisitionState, state),
        load_authority=lambda: authority(enabled=True),
        load_lifecycle=lambda _authority: next(lifecycles),
        resolve_signing_secret=lambda: SecretStr("secret"),
        objects=objects,
        broker=broker,
        now=lambda: NOW,
    )

    with pytest.raises(ValueError, match="changed after custody"):
        handler(_request(_raw("jobUpdate")))
    assert objects.write_count == broker.publish_count == 1
    assert state.wakes == []


def test_custodied_event_normalizes_only_to_audit_control() -> None:
    value = authority(enabled=True)
    raw = _raw("jobCreate")
    state = State()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    _handler(state, objects, broker)(_request(raw))
    message = deserialize_raw_capture_message_v3(broker.messages[0])
    normalizer = PersistedAshbyRawNormalizerV1(
        state=cast(PostgresAcquisitionState, object()),
        load_authority=lambda: value,
        producer_versions=VERSIONS,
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
    assert control["webhook_action_id"] == ACTION_ID
    assert control["disposition"] == "jobs_reconciliation_wakeup"
