"""HiBob v2 signed wake-up custody and bounded reconciliation composition."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.webhook_ingress import (
    WebhookIngressRequestV1,
    WebhookIngressResponseV1,
)
from fyralis.connectors.hibob import HiBobInstallationV1, capture_employee_wakeup
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    PostgresAcquisitionState,
    RawBroker,
    RawObjectStore,
)

_PING_BODIES = frozenset((b"Ping test", b'{"text":"Ping test"}'))


class HiBobWebhookWakeHandlerV1:
    """Accept Bob's setup ping; otherwise verify, custody, then wake exact authority."""

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_authority: Callable[[], HiBobInstallationV1],
        load_lifecycle: Callable[[HiBobInstallationV1], SourceConnectionLifecycleV1 | None],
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

    def __call__(
        self, request: WebhookIngressRequestV1
    ) -> WebhookIngressResponseV1 | None:
        # Bob validates the endpoint before revealing the generated signing secret. This
        # exact, side-effect-free response is the only request accepted without authority.
        if request.body in _PING_BODIES:
            return WebhookIngressResponseV1(status=200, headers={})
        authority = self._load_authority()
        if type(authority) is not HiBobInstallationV1 or not authority.enabled:
            raise ValueError("HiBob webhook authority is unavailable")
        lifecycle = self._load_lifecycle(authority)
        if lifecycle is None or lifecycle.snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            raise ValueError("HiBob webhook lifecycle authority is unavailable")
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("HiBob webhook clock must be timezone-aware")
        capture_employee_wakeup(
            authority,
            request.body,
            signature=_header(request.headers, "bob-signature"),
            secret=self._resolve_signing_secret(),
            received_at=observed_at,
            objects=self._objects,
            broker=self._broker,
        )
        current_lifecycle = self._load_lifecycle(authority)
        if (
            self._load_authority() != authority
            or current_lifecycle is None
            or current_lifecycle.snapshot != lifecycle.snapshot
        ):
            raise ValueError("HiBob webhook authority changed after custody")
        installation = authority.acquisition_installation()
        self._state.wake_resource(
            installation,
            AcquisitionResourceV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                connector_installation_id=installation.connector_installation_id,
                installation_generation=installation.installation_generation,
                resource_id="selected-people",
                lane=AcquisitionLaneV1.LIVE,
            ),
            now=observed_at,
        )
        return None


def _header(headers: Mapping[str, str], name: str) -> str:
    matches = [value for key, value in headers.items() if key.casefold() == name]
    if len(matches) != 1 or not matches[0]:
        raise ValueError("HiBob webhook signature header is unavailable")
    return matches[0]


__all__ = ["HiBobWebhookWakeHandlerV1"]
