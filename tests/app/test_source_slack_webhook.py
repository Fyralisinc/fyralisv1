from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr

import fyralis.app.source_slack_webhook as subject
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_slack_webhook import SlackWebhookCustodyHandlerV1
from fyralis.app.webhook_ingress import WebhookIngressRequestV1

NOW = datetime(2026, 11, 8, 12, 0, tzinfo=UTC)
SECRET = SecretStr("synthetic-signing-secret")


def _request(body: bytes) -> WebhookIngressRequestV1:
    timestamp = str(int(NOW.timestamp()))
    signature = (
        "v0="
        + hmac.new(
            SECRET.get_secret_value().encode(),
            b"v0:" + timestamp.encode() + b":" + body,
            hashlib.sha256,
        ).hexdigest()
    )
    return WebhookIngressRequestV1(
        path="/webhooks/slack",
        headers={
            "X-Slack-Request-Timestamp": timestamp,
            "X-Slack-Signature": signature,
        },
        body=body,
    )


def test_signed_url_challenge_does_not_require_active_workspace() -> None:
    body = json.dumps(
        {"token": "legacy", "challenge": "challenge-123", "type": "url_verification"},
        separators=(",", ":"),
    ).encode()
    handler = SlackWebhookCustodyHandlerV1(
        load_configuration=lambda: (_ for _ in ()).throw(AssertionError("not loaded")),
        load_lifecycle=lambda _value: (_ for _ in ()).throw(AssertionError("not loaded")),
        resolve_signing_secret=lambda: SECRET,
        objects=object(),  # type: ignore[arg-type]
        broker=object(),  # type: ignore[arg-type]
        now=lambda: NOW,
    )

    response = handler(_request(body))

    assert response.status == 200
    assert response.body == b"challenge-123"


def test_event_reloads_exact_authority_and_acks_only_after_custody(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configuration = object()
    authority = object()
    observed: dict[str, Any] = {}
    lifecycle = SimpleNamespace(snapshot=SimpleNamespace(state=SourceConnectionStateV1.ACTIVE))
    loads = 0

    def load() -> object:
        nonlocal loads
        loads += 1
        return configuration

    monkeypatch.setattr(subject, "slack_installation_authority_v1", lambda value: authority)

    def capture(value: object, **kwargs: object) -> None:
        observed["authority"] = value
        observed.update(kwargs)

    monkeypatch.setattr(subject, "capture_verified_slack_event_v1", capture)
    objects = object()
    broker = object()
    body = b'{"type":"event_callback"}'
    handler = SlackWebhookCustodyHandlerV1(
        load_configuration=load,  # type: ignore[arg-type]
        load_lifecycle=lambda _value: lifecycle,  # type: ignore[arg-type]
        resolve_signing_secret=lambda: SECRET,
        objects=objects,  # type: ignore[arg-type]
        broker=broker,  # type: ignore[arg-type]
        now=lambda: NOW,
    )

    response = handler(_request(body))

    assert response.status == 200
    assert observed["authority"] is authority
    assert observed["objects"] is objects
    assert observed["broker"] is broker
    assert observed["signing_secret"] is SECRET
    assert callable(observed["current_authority"])
    assert loads == 1


def test_event_rejects_disconnected_and_concurrent_lifecycle_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configuration = object()
    active = SimpleNamespace(snapshot=SimpleNamespace(state=SourceConnectionStateV1.ACTIVE))
    disconnected = SimpleNamespace(
        snapshot=SimpleNamespace(state=SourceConnectionStateV1.DISCONNECTED)
    )
    current = disconnected
    captured: list[bool] = []

    monkeypatch.setattr(subject, "slack_installation_authority_v1", lambda _value: object())

    def capture(*_args: object, **_kwargs: object) -> None:
        nonlocal current
        captured.append(True)
        current = disconnected

    monkeypatch.setattr(subject, "capture_verified_slack_event_v1", capture)
    handler = SlackWebhookCustodyHandlerV1(
        load_configuration=lambda: configuration,  # type: ignore[arg-type]
        load_lifecycle=lambda _value: current,  # type: ignore[arg-type]
        resolve_signing_secret=lambda: SECRET,
        objects=object(),  # type: ignore[arg-type]
        broker=object(),  # type: ignore[arg-type]
        now=lambda: NOW,
    )
    body = b'{"type":"event_callback"}'

    with pytest.raises(ValueError, match="lifecycle authority"):
        handler(_request(body))
    assert captured == []

    current = active
    with pytest.raises(ValueError, match="changed after custody"):
        handler(_request(body))
    assert captured == [True]
