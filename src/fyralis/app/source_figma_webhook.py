"""Figma Webhooks V2 custody and bounded selected-root reconciliation wakeups."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.webhook_ingress import WebhookIngressRequestV1
from fyralis.connectors.figma import FigmaAuthorityV1, custody_figma_webhook_v1
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    PostgresAcquisitionState,
    RawBroker,
    RawObjectStore,
)


class FigmaWebhookWakeHandlerV1:
    """Verify and custody first; webhook content only wakes selected REST roots."""

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_enabled_authority: Callable[[], FigmaAuthorityV1 | None],
        load_prepared_authority: Callable[[], FigmaAuthorityV1 | None],
        load_lifecycle: Callable[[FigmaAuthorityV1], SourceConnectionLifecycleV1 | None],
        resolve_passcode: Callable[[str], SecretStr],
        objects: RawObjectStore,
        broker: RawBroker,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._state = state
        self._load_enabled = load_enabled_authority
        self._load_prepared = load_prepared_authority
        self._load_lifecycle = load_lifecycle
        self._resolve_passcode = resolve_passcode
        self._objects = objects
        self._broker = broker
        self._now = now

    def __call__(self, request: WebhookIngressRequestV1) -> None:
        authority = self._load_enabled() or self._load_prepared()
        if type(authority) is not FigmaAuthorityV1:
            raise ValueError("Figma webhook authority is unavailable")
        lifecycle = self._load_lifecycle(authority)
        allowed_states = (
            {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
            if authority.enabled
            else {
                SourceConnectionStateV1.SCOPE_SELECTED,
                SourceConnectionStateV1.CANARY_PASSED,
                SourceConnectionStateV1.READY,
            }
        )
        if lifecycle is None or lifecycle.snapshot.state not in allowed_states:
            raise ValueError("Figma webhook lifecycle authority is unavailable")
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Figma webhook clock must be timezone-aware")
        wakeup, _receipt = custody_figma_webhook_v1(
            authority,
            request.body,
            self._resolve_passcode,
            captured_at=observed_at,
            objects=self._objects,
            broker=self._broker,
        )
        current = self._load_enabled() if authority.enabled else self._load_prepared()
        current_lifecycle = self._load_lifecycle(authority)
        if (
            current != authority
            or current_lifecycle is None
            or current_lifecycle.snapshot != lifecycle.snapshot
        ):
            raise ValueError("Figma webhook authority changed after custody")
        if wakeup.action == "ping":
            return
        installation = authority.acquisition_installation()
        for resource_id in (*authority.file_keys, *authority.project_ids):
            self._state.wake_resource(
                installation,
                AcquisitionResourceV1(
                    tenant_id=installation.tenant_id,
                    source_instance_id=installation.source_instance_id,
                    connector_installation_id=installation.connector_installation_id,
                    installation_generation=installation.installation_generation,
                    resource_id=resource_id,
                    lane=AcquisitionLaneV1.LIVE,
                ),
                now=observed_at,
            )


__all__ = ["FigmaWebhookWakeHandlerV1"]
