"""Fireflies signed webhook to durable raw-custody composition."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.webhook_ingress import WebhookIngressRequestV1
from fyralis.connectors import (
    FirefliesInstallationConfigV1,
    RawBroker,
    RawObjectStore,
    SourceRuntimeCredentialV1,
    accept_fireflies_webhook_v2,
)


class FirefliesWebhookCustodyHandlerV1:
    """Reload active authority, verify exact bytes, and acknowledge only after custody."""

    def __init__(
        self,
        *,
        load_configuration: Callable[[], FirefliesInstallationConfigV1],
        load_lifecycle: Callable[
            [FirefliesInstallationConfigV1], SourceConnectionLifecycleV1 | None
        ],
        resolve_signing_secret: Callable[[], SecretStr],
        objects: RawObjectStore,
        broker: RawBroker,
        now: Callable[[], datetime],
    ) -> None:
        self._load_configuration = load_configuration
        self._load_lifecycle = load_lifecycle
        self._resolve_signing_secret = resolve_signing_secret
        self._objects = objects
        self._broker = broker
        self._now = now

    def __call__(self, request: WebhookIngressRequestV1) -> None:
        configuration = self._load_configuration()
        reference = configuration.webhook_signing_secret_reference
        if not configuration.enabled or not configuration.webhook_enabled or reference is None:
            raise ValueError("Fireflies webhook authority is unavailable")
        lifecycle = self._load_lifecycle(configuration)
        if lifecycle is None or lifecycle.snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            raise ValueError("Fireflies webhook lifecycle authority is unavailable")
        signature = _header(request.headers, "x-hub-signature")
        secret = self._resolve_signing_secret()
        accept_fireflies_webhook_v2(
            configuration,
            request.body,
            signature,
            SourceRuntimeCredentialV1(secret=secret),
            current_configuration=self._load_configuration,
            objects=self._objects,
            broker=self._broker,
            captured_at=self._now(),
        )
        current_lifecycle = self._load_lifecycle(configuration)
        if current_lifecycle is None or current_lifecycle.snapshot != lifecycle.snapshot:
            raise ValueError("Fireflies webhook lifecycle changed after custody")


def _header(headers: Mapping[str, str], name: str) -> str:
    matches = [value for key, value in headers.items() if key.casefold() == name]
    if len(matches) != 1:
        raise ValueError("Fireflies webhook signature header is unavailable")
    return matches[0]


__all__ = ["FirefliesWebhookCustodyHandlerV1"]
