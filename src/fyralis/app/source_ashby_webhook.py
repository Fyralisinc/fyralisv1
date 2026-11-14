"""Ashby signed job webhooks custody and wake the bounded jobs reconciler."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.webhook_ingress import WebhookIngressRequestV1
from fyralis.connectors.ashby import (
    AshbyAuthorityV1,
    custody_ashby_webhook_wakeup_v1,
    replay_ashby_webhook_wakeup_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    PostgresAcquisitionState,
    RawBroker,
    RawObjectStore,
)


class AshbyWebhookWakeHandlerV1:
    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_authority: Callable[[], AshbyAuthorityV1],
        load_lifecycle: Callable[[AshbyAuthorityV1], SourceConnectionLifecycleV1 | None],
        resolve_signing_secret: Callable[[], SecretStr],
        objects: RawObjectStore,
        broker: RawBroker,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._state = state
        self._load_authority = load_authority
        self._load_lifecycle = load_lifecycle
        self._resolve_signing_secret = resolve_signing_secret
        self._objects = objects
        self._broker = broker
        self._now = now

    def __call__(self, request: WebhookIngressRequestV1) -> None:
        authority = self._load_authority()
        if type(authority) is not AshbyAuthorityV1 or not authority.enabled:
            raise ValueError("Ashby webhook authority is unavailable")
        lifecycle = self._load_lifecycle(authority)
        if lifecycle is None or lifecycle.snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            raise ValueError("Ashby webhook lifecycle authority is unavailable")
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Ashby webhook clock must be timezone-aware")
        receipt = custody_ashby_webhook_wakeup_v1(
            authority,
            request.body,
            signature=_header(request.headers, "ashby-signature"),
            secret=self._resolve_signing_secret(),
            captured_at=observed_at,
            objects=self._objects,
            broker=self._broker,
        )
        control = replay_ashby_webhook_wakeup_v1(
            authority,
            request.body,
            expected_digest=receipt.object_receipt.content_digest,
        )
        current_lifecycle = self._load_lifecycle(authority)
        if (
            self._load_authority() != authority
            or current_lifecycle is None
            or current_lifecycle.snapshot != lifecycle.snapshot
        ):
            raise ValueError("Ashby webhook authority changed after custody")
        if control.action == "ping":
            return
        installation = authority.acquisition_installation()
        self._state.wake_resource(
            installation,
            AcquisitionResourceV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                connector_installation_id=installation.connector_installation_id,
                installation_generation=installation.installation_generation,
                resource_id="jobs",
                lane=AcquisitionLaneV1.LIVE,
            ),
            now=observed_at,
        )


def _header(headers: Mapping[str, str], name: str) -> str:
    matches = [value for key, value in headers.items() if key.casefold() == name]
    if len(matches) != 1 or not matches[0]:
        raise ValueError("Ashby webhook signature header is unavailable")
    return matches[0]


__all__ = ["AshbyWebhookWakeHandlerV1"]
