from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from pydantic import SecretStr

import fyralis.app.source_fireflies_webhook as subject
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_fireflies_webhook import FirefliesWebhookCustodyHandlerV1
from fyralis.app.webhook_ingress import WebhookIngressRequestV1
from fyralis.connectors import (
    EnvironmentSecretReferenceV1,
    FirefliesCoverageModeV1,
    FirefliesInstallationConfigV1,
)
from fyralis.foundation import SourceInstanceId, TenantId

NOW = datetime(2026, 11, 8, tzinfo=UTC)


def _lifecycle(state: SourceConnectionStateV1 = SourceConnectionStateV1.ACTIVE) -> Any:
    return SimpleNamespace(snapshot=SimpleNamespace(state=state))


def _configuration(*, enabled: bool = True) -> FirefliesInstallationConfigV1:
    return FirefliesInstallationConfigV1(
        tenant_id=TenantId("tenant-test"),
        source_instance_id=SourceInstanceId("fireflies:test"),
        connector_installation_id="fireflies-test",
        installation_generation=3,
        enabled=enabled,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FIREFLIES_API_KEY"
        ),
        webhook_enabled=True,
        webhook_resend_on_change=True,
        webhook_signing_secret_reference=EnvironmentSecretReferenceV1(
            variable_name="FIREFLIES_WEBHOOK_SIGNING_SECRET"
        ),
        expected_user_id="user-1",
        coverage_mode=FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE,
    )


def test_handler_reloads_authority_and_acks_only_after_shared_custody(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configuration = _configuration()
    loads = 0
    observed: dict[str, object] = {}

    def load() -> FirefliesInstallationConfigV1:
        nonlocal loads
        loads += 1
        return configuration

    def accept(*args: object, **values: object) -> None:
        observed["args"] = args
        observed.update(values)

    monkeypatch.setattr(subject, "accept_fireflies_webhook_v2", accept)
    objects = object()
    broker = object()
    handler = FirefliesWebhookCustodyHandlerV1(
        load_configuration=load,
        load_lifecycle=lambda _configuration: _lifecycle(),
        resolve_signing_secret=lambda: SecretStr("webhook-secret"),
        objects=objects,  # type: ignore[arg-type]
        broker=broker,  # type: ignore[arg-type]
        now=lambda: NOW,
    )
    request = WebhookIngressRequestV1(
        path="/webhooks/fireflies",
        headers={"X-Hub-Signature": "sha256=" + "a" * 64},
        body=b'{"event":"meeting.transcribed"}',
    )

    handler(request)

    args = cast(tuple[Any, ...], observed["args"])
    assert args[:3] == (
        configuration,
        request.body,
        "sha256=" + "a" * 64,
    )
    assert args[3].secret.get_secret_value() == "webhook-secret"
    assert observed["current_configuration"] is load
    assert observed["objects"] is objects
    assert observed["broker"] is broker
    assert observed["captured_at"] == NOW
    assert loads == 1


def test_handler_rejects_disabled_or_unsigned_authority_before_custody(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = False

    def accept(*args: object, **values: object) -> None:
        nonlocal called
        called = True

    monkeypatch.setattr(subject, "accept_fireflies_webhook_v2", accept)
    handler = FirefliesWebhookCustodyHandlerV1(
        load_configuration=lambda: _configuration(enabled=False),
        load_lifecycle=lambda _configuration: _lifecycle(),
        resolve_signing_secret=lambda: SecretStr("webhook-secret"),
        objects=object(),  # type: ignore[arg-type]
        broker=object(),  # type: ignore[arg-type]
        now=lambda: NOW,
    )

    with pytest.raises(ValueError, match="authority"):
        handler(
            WebhookIngressRequestV1(
                path="/webhooks/fireflies", headers={}, body=b"{}"
            )
        )
    assert called is False


def test_lifecycle_fences_before_and_after_fireflies_custody(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    accepted: list[bool] = []
    monkeypatch.setattr(
        subject,
        "accept_fireflies_webhook_v2",
        lambda *_args, **_kwargs: accepted.append(True),
    )
    request = WebhookIngressRequestV1(
        path="/webhooks/fireflies",
        headers={"X-Hub-Signature": "sha256=" + "a" * 64},
        body=b"{}",
    )
    disconnected = FirefliesWebhookCustodyHandlerV1(
        load_configuration=_configuration,
        load_lifecycle=lambda _configuration: _lifecycle(
            SourceConnectionStateV1.DISCONNECTED
        ),
        resolve_signing_secret=lambda: SecretStr("webhook-secret"),
        objects=object(),  # type: ignore[arg-type]
        broker=object(),  # type: ignore[arg-type]
        now=lambda: NOW,
    )
    with pytest.raises(ValueError, match="lifecycle authority"):
        disconnected(request)
    assert accepted == []

    lifecycles = iter(
        (
            _lifecycle(SourceConnectionStateV1.ACTIVE),
            _lifecycle(SourceConnectionStateV1.ACTION_REQUIRED),
        )
    )
    changed = FirefliesWebhookCustodyHandlerV1(
        load_configuration=_configuration,
        load_lifecycle=lambda _configuration: next(lifecycles),
        resolve_signing_secret=lambda: SecretStr("webhook-secret"),
        objects=object(),  # type: ignore[arg-type]
        broker=object(),  # type: ignore[arg-type]
        now=lambda: NOW,
    )
    with pytest.raises(ValueError, match="changed after custody"):
        changed(request)
    assert accepted == [True]
