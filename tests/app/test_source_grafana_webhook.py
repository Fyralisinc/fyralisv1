from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import SecretStr

import fyralis.app.source_grafana_webhook as subject
from fyralis.app.source_grafana_webhook import GrafanaWebhookCustodyHandlerV1
from fyralis.app.webhook_ingress import WebhookIngressRequestV1

NOW = datetime(2026, 11, 8, 12, 0, tzinfo=UTC)


def test_handler_verifies_durable_replay_and_custodies_before_ack(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configuration = type(
        "Configuration",
        (),
        {
            "webhook": type(
                "Webhook",
                (),
                {
                    "timestamp_header": "X-Grafana-Alerting-Signature-Timestamp",
                    "signature_header": "X-Grafana-Alerting-Signature",
                },
            )()
        },
    )()
    verified = object()
    observed: dict[str, Any] = {}
    loads = 0

    def load() -> object:
        nonlocal loads
        loads += 1
        return configuration

    def verify(value: object, **kwargs: object) -> object:
        observed["configuration"] = value
        observed.update(kwargs)
        return verified

    def capture(value: object, delivery: object, **kwargs: object) -> None:
        observed["capture_configuration"] = value
        observed["delivery"] = delivery
        observed.update({f"capture_{key}": item for key, item in kwargs.items()})

    monkeypatch.setattr(subject, "verify_grafana_webhook_v1", verify)
    monkeypatch.setattr(subject, "capture_grafana_webhook_v1", capture)
    guard = object()
    objects = object()
    broker = object()
    request = WebhookIngressRequestV1(
        path="/webhooks/grafana",
        headers={
            "X-Grafana-Alerting-Signature": "a" * 64,
            "X-Grafana-Alerting-Signature-Timestamp": "1794139200",
        },
        body=b'{"status":"firing"}',
    )
    handler = GrafanaWebhookCustodyHandlerV1(
        load_configuration=load,  # type: ignore[arg-type]
        resolve_signing_secret=lambda: SecretStr("signing-secret"),
        replay_guard=lambda value: guard,  # type: ignore[arg-type,return-value]
        objects=objects,  # type: ignore[arg-type]
        broker=broker,  # type: ignore[arg-type]
        now=lambda: NOW,
    )

    assert handler(request) is None
    assert observed["configuration"] is configuration
    assert observed["delivery"] is verified
    assert observed["replay_guard"] is guard
    assert observed["capture_objects"] is objects
    assert observed["capture_broker"] is broker
    assert len(str(observed["ingress_request_id"])) == 64
    assert loads == 1
