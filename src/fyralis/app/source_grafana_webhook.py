"""Grafana Alerting signed webhook to durable raw custody."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.webhook_ingress import WebhookIngressRequestV1
from fyralis.connectors import (
    GrafanaInstallationConfigV1,
    RawBroker,
    RawObjectStore,
    capture_grafana_webhook_v1,
    verify_grafana_webhook_v1,
)
from fyralis.connectors.grafana import GrafanaWebhookReplayGuard


class GrafanaWebhookCustodyHandlerV1:
    """Reload current authority, verify HMAC/replay state, and custody before ack."""

    def __init__(
        self,
        *,
        load_configuration: Callable[[], GrafanaInstallationConfigV1],
        load_lifecycle: Callable[
            [GrafanaInstallationConfigV1], SourceConnectionLifecycleV1 | None
        ],
        resolve_signing_secret: Callable[[], SecretStr],
        replay_guard: Callable[[GrafanaInstallationConfigV1], GrafanaWebhookReplayGuard],
        objects: RawObjectStore,
        broker: RawBroker,
        now: Callable[[], datetime],
    ) -> None:
        self._load_configuration = load_configuration
        self._load_lifecycle = load_lifecycle
        self._resolve_signing_secret = resolve_signing_secret
        self._replay_guard = replay_guard
        self._objects = objects
        self._broker = broker
        self._now = now

    def __call__(self, request: WebhookIngressRequestV1) -> None:
        configuration = self._load_configuration()
        lifecycle = self._load_lifecycle(configuration)
        if lifecycle is None or lifecycle.snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            raise ValueError("Grafana webhook lifecycle authority is unavailable")
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Grafana webhook clock must be timezone-aware")
        ingress_id = hashlib.sha256(
            request.body
            + b"\0"
            + _header(request, configuration.webhook.timestamp_header).encode()
            + b"\0"
            + _header(request, configuration.webhook.signature_header).encode()
        ).hexdigest()
        verified = verify_grafana_webhook_v1(
            configuration,
            headers=request.headers,
            raw_body=request.body,
            received_at_seconds=int(observed_at.timestamp()),
            ingress_request_id=ingress_id,
            signing_secret=self._resolve_signing_secret(),
            replay_guard=self._replay_guard(configuration),
        )
        capture_grafana_webhook_v1(
            configuration,
            verified,
            current_configuration=self._load_configuration,
            objects=self._objects,
            broker=self._broker,
        )
        current_lifecycle = self._load_lifecycle(configuration)
        if current_lifecycle is None or current_lifecycle.snapshot != lifecycle.snapshot:
            raise ValueError("Grafana webhook lifecycle changed after custody")


def _header(request: WebhookIngressRequestV1, name: str) -> str:
    matches = [value for key, value in request.headers.items() if key.casefold() == name.casefold()]
    if len(matches) != 1:
        raise ValueError("Grafana webhook security header is unavailable")
    return matches[0]


__all__ = ["GrafanaWebhookCustodyHandlerV1"]
