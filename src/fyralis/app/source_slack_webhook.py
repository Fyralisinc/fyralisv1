"""Slack signed Events API requests to durable raw custody."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from pydantic import SecretStr

from fyralis.app.source_activation_slack import slack_installation_authority_v1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_slack_control_event import (
    custody_slack_source_control_v1,
    slack_source_control_kind_v1,
)
from fyralis.app.webhook_ingress import (
    WebhookIngressRequestV1,
    WebhookIngressResponseV1,
)
from fyralis.connectors import (
    RawBroker,
    RawObjectStore,
    SlackInstallationConfigV1,
    capture_verified_slack_event_v1,
    slack_request_type_v1,
    verify_slack_url_challenge_v1,
)


class SlackWebhookCustodyHandlerV1:
    """Verify app-level requests; custody active-workspace events before acknowledgment."""

    def __init__(
        self,
        *,
        load_configuration: Callable[[], SlackInstallationConfigV1],
        load_lifecycle: Callable[[SlackInstallationConfigV1], SourceConnectionLifecycleV1 | None],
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

    def __call__(self, request: WebhookIngressRequestV1) -> WebhookIngressResponseV1:
        signing_secret = self._resolve_signing_secret()
        now = self._now()
        if slack_request_type_v1(request.body) == "url_verification":
            challenge = verify_slack_url_challenge_v1(
                headers=request.headers,
                body=request.body,
                signing_secret=signing_secret,
                now=now,
            ).encode()
            return WebhookIngressResponseV1(
                status=200,
                headers={"Content-Type": "text/plain; charset=utf-8"},
                body=challenge,
            )

        configuration = self._load_configuration()
        lifecycle = self._load_lifecycle(configuration)
        if lifecycle is None or lifecycle.snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            raise ValueError("Slack webhook lifecycle authority is unavailable")
        if slack_source_control_kind_v1(request.body) is not None:
            custody_slack_source_control_v1(
                configuration,
                headers=request.headers,
                body=request.body,
                signing_secret=signing_secret,
                now=now,
                current_configuration=self._load_configuration,
                objects=self._objects,
            )
            current_lifecycle = self._load_lifecycle(configuration)
            if current_lifecycle is None or current_lifecycle.snapshot != lifecycle.snapshot:
                raise ValueError("Slack webhook lifecycle changed after control custody")
            return WebhookIngressResponseV1(status=200, headers={}, body=b"")
        authority = slack_installation_authority_v1(configuration)

        def current_authority():  # type: ignore[no-untyped-def]
            return slack_installation_authority_v1(self._load_configuration())

        capture_verified_slack_event_v1(
            authority,
            headers=request.headers,
            body=request.body,
            signing_secret=signing_secret,
            now=now,
            current_authority=current_authority,
            objects=self._objects,
            broker=self._broker,
        )
        current_lifecycle = self._load_lifecycle(configuration)
        if current_lifecycle is None or current_lifecycle.snapshot != lifecycle.snapshot:
            raise ValueError("Slack webhook lifecycle changed after custody")
        return WebhookIngressResponseV1(status=200, headers={}, body=b"")


__all__ = ["SlackWebhookCustodyHandlerV1"]
