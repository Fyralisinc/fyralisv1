from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from pydantic import SecretStr

from fyralis.app.source_activation_figma import PersistedFigmaRawNormalizerV1
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_figma_webhook import FigmaWebhookWakeHandlerV1
from fyralis.app.webhook_ingress import WebhookIngressRequestV1
from fyralis.connectors.figma import FigmaAuthorityV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationOutputKindV1,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from fyralis.ingestion import ProducerVersionsV1
from tests.connectors.test_figma_native import authority

NOW = datetime(2026, 11, 14, 12, tzinfo=UTC)
VERSIONS = ProducerVersionsV1(
    connector_version="figma-native-v1",
    parser_version="figma-rest-file-v1",
    normalizer_version="figma-file-snapshot-v1",
)


class State:
    def __init__(self) -> None:
        self.wakes: list[tuple[object, object, datetime]] = []

    def wake_resource(
        self, installation: object, resource: object, *, now: datetime
    ) -> bool:
        self.wakes.append((installation, resource, now))
        return True


def _authority(*, enabled: bool):  # type: ignore[no-untyped-def]
    return authority(
        enabled=enabled,
        webhook_ids=("22",),
        webhook_passcode_reference="secret://kubernetes/fyralis/figma-webhook/passcode",
    )


def _raw(event_type: str) -> bytes:
    return json.dumps(
        {
            "event_type": event_type,
            "file_key": "Selected",
            "file_name": "Design",
            "timestamp": "2026-11-14T12:00:00Z",
            "webhook_id": 22,
            "passcode": "passcode-long-enough",
        },
        separators=(",", ":"),
    ).encode()


def _request(raw: bytes) -> WebhookIngressRequestV1:
    return WebhookIngressRequestV1(path="/webhooks/figma", headers={}, body=raw)


def _handler(
    value: FigmaAuthorityV1,
    state: State,
    objects: InMemoryRawObjectStore,
    broker: InMemoryRawBroker,
    lifecycle_state: SourceConnectionStateV1 | None = None,
) -> FigmaWebhookWakeHandlerV1:
    lifecycle = SimpleNamespace(
        snapshot=SimpleNamespace(
            state=lifecycle_state
            or (
                SourceConnectionStateV1.ACTIVE
                if value.enabled
                else SourceConnectionStateV1.READY
            )
        )
    )
    return FigmaWebhookWakeHandlerV1(
        state=cast(PostgresAcquisitionState, state),
        load_enabled_authority=lambda: value if value.enabled else None,
        load_prepared_authority=lambda: value if not value.enabled else None,
        load_lifecycle=lambda _authority: lifecycle,
        resolve_passcode=lambda _reference: SecretStr("passcode-long-enough"),
        objects=objects,
        broker=broker,
        now=lambda: NOW,
    )


def test_prepared_ping_is_custodied_without_waking_selected_roots() -> None:
    value = _authority(enabled=False)
    state = State()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

    _handler(value, state, objects, broker)(_request(_raw("PING")))

    assert objects.write_count == broker.publish_count == 1
    assert state.wakes == []


def test_enabled_event_custodies_before_idempotent_selected_root_wakeup() -> None:
    value = _authority(enabled=True)
    state = State()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    handler = _handler(value, state, objects, broker)
    raw = _raw("FILE_UPDATE")

    handler(_request(raw))
    handler(_request(raw))

    assert objects.write_count == broker.publish_count == 1
    assert [item[1].resource_id for item in state.wakes] == ["Selected", "Selected"]


def test_disconnected_lifecycle_rejects_event_before_custody() -> None:
    value = _authority(enabled=True)
    state = State()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

    with pytest.raises(ValueError, match="lifecycle authority"):
        _handler(
            value,
            state,
            objects,
            broker,
            lifecycle_state=SourceConnectionStateV1.DISCONNECTED,
        )(_request(_raw("FILE_UPDATE")))

    assert objects.write_count == broker.publish_count == 0


def test_custodied_event_normalizes_only_to_passcode_free_audit_control() -> None:
    value = _authority(enabled=True)
    state = State()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    raw = _raw("FILE_UPDATE")
    _handler(value, state, objects, broker)(_request(raw))
    message = deserialize_raw_capture_message_v3(broker.messages[0])
    normalizer = PersistedFigmaRawNormalizerV1(
        state=cast(PostgresAcquisitionState, object()),
        reader=objects,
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
    assert control["action"] == "reconcile_selected_roots"
    assert "passcode" not in control
