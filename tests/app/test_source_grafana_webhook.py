from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr

import fyralis.app.source_grafana_webhook as subject
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_grafana_webhook import GrafanaWebhookCustodyHandlerV1
from fyralis.app.webhook_ingress import WebhookIngressRequestV1

NOW = datetime(2026, 11, 8, 12, 0, tzinfo=UTC)


def _lifecycle(state: SourceConnectionStateV1 = SourceConnectionStateV1.ACTIVE) -> Any:
    return SimpleNamespace(snapshot=SimpleNamespace(state=state))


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
        load_lifecycle=lambda _configuration: _lifecycle(),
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


def test_lifecycle_fences_before_grafana_verification(monkeypatch: pytest.MonkeyPatch) -> None:
    verified: list[bool] = []
    monkeypatch.setattr(
        subject,
        "verify_grafana_webhook_v1",
        lambda *_args, **_kwargs: verified.append(True),
    )
    configuration = SimpleNamespace(webhook=SimpleNamespace())
    handler = GrafanaWebhookCustodyHandlerV1(
        load_configuration=lambda: configuration,  # type: ignore[arg-type]
        load_lifecycle=lambda _configuration: _lifecycle(
            SourceConnectionStateV1.DISCONNECTED
        ),
        resolve_signing_secret=lambda: SecretStr("signing-secret"),
        replay_guard=lambda _configuration: object(),  # type: ignore[return-value]
        objects=object(),  # type: ignore[arg-type]
        broker=object(),  # type: ignore[arg-type]
        now=lambda: NOW,
    )
    with pytest.raises(ValueError, match="lifecycle authority"):
        handler(WebhookIngressRequestV1(path="/webhooks/grafana", headers={}, body=b"{}"))
    assert verified == []


def test_lifecycle_change_after_grafana_custody_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configuration = SimpleNamespace(
        webhook=SimpleNamespace(
            timestamp_header="X-Timestamp",
            signature_header="X-Signature",
        )
    )
    captured: list[bool] = []
    monkeypatch.setattr(
        subject,
        "verify_grafana_webhook_v1",
        lambda *_args, **_kwargs: object(),
    )
    monkeypatch.setattr(
        subject,
        "capture_grafana_webhook_v1",
        lambda *_args, **_kwargs: captured.append(True),
    )
    lifecycles = iter(
        (
            _lifecycle(SourceConnectionStateV1.ACTIVE),
            _lifecycle(SourceConnectionStateV1.ACTION_REQUIRED),
        )
    )
    handler = GrafanaWebhookCustodyHandlerV1(
        load_configuration=lambda: configuration,  # type: ignore[arg-type]
        load_lifecycle=lambda _configuration: next(lifecycles),
        resolve_signing_secret=lambda: SecretStr("signing-secret"),
        replay_guard=lambda _configuration: object(),  # type: ignore[return-value]
        objects=object(),  # type: ignore[arg-type]
        broker=object(),  # type: ignore[arg-type]
        now=lambda: NOW,
    )
    request = WebhookIngressRequestV1(
        path="/webhooks/grafana",
        headers={"X-Timestamp": "1", "X-Signature": "signature"},
        body=b"{}",
    )
    with pytest.raises(ValueError, match="changed after custody"):
        handler(request)
    assert captured == [True]
