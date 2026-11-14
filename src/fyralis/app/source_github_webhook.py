"""GitHub webhook verification and native acquisition wake composition."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from pydantic import SecretStr

from fyralis.app.github_installation_authority import github_authority_digest_v1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.webhook_ingress import WebhookIngressRequestV1
from fyralis.connectors.github import (
    GitHubInstallationAuthorityV1,
    custody_github_webhook_v1,
    github_acquisition_installation_v1,
    wake_github_webhook_v1,
)
from fyralis.connectors.runtime import PostgresAcquisitionState, RawBroker, RawObjectStore


class GitHubWebhookWakeHandlerV1:
    """Verify one enabled generation and wake its exact native API resources."""

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_authority: Callable[[], GitHubInstallationAuthorityV1],
        load_lifecycle: Callable[
            [GitHubInstallationAuthorityV1], SourceConnectionLifecycleV1 | None
        ],
        resolve_webhook_secret: Callable[[GitHubInstallationAuthorityV1], SecretStr],
        credential_reference: str,
        objects: RawObjectStore,
        broker: RawBroker,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not credential_reference.startswith("secret://"):
            raise ValueError("GitHub webhook credential reference must be opaque")
        self._state = state
        self._load_authority = load_authority
        self._load_lifecycle = load_lifecycle
        self._resolve_webhook_secret = resolve_webhook_secret
        self._credential_reference = credential_reference
        self._objects = objects
        self._broker = broker
        self._now = now

    def __call__(self, request: WebhookIngressRequestV1) -> None:
        authority = self._load_authority()
        if type(authority) is not GitHubInstallationAuthorityV1 or not authority.enabled:
            raise ValueError("GitHub webhook authority is unavailable")
        lifecycle = self._load_lifecycle(authority)
        if lifecycle is None or lifecycle.snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            raise ValueError("GitHub webhook lifecycle authority is unavailable")
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("GitHub webhook clock must be timezone-aware")
        delivery, _receipt = custody_github_webhook_v1(
            authority,
            headers=request.headers,
            body=request.body,
            secret=self._resolve_webhook_secret(authority),
            captured_at=observed_at,
            objects=self._objects,
            broker=self._broker,
        )
        authority_digest = github_authority_digest_v1(authority)
        installation = github_acquisition_installation_v1(
            authority,
            authority_digest=authority_digest,
            credential_reference=self._credential_reference,
        )
        current_lifecycle = self._load_lifecycle(authority)
        if (
            self._load_authority() != authority
            or current_lifecycle is None
            or current_lifecycle.snapshot != lifecycle.snapshot
        ):
            raise ValueError("GitHub webhook lifecycle changed before wake")
        wake_github_webhook_v1(
            self._state,
            installation,
            authority,
            delivery,
            authority_digest=authority_digest,
            credential_reference=self._credential_reference,
            now=observed_at,
        )
        final_lifecycle = self._load_lifecycle(authority)
        if final_lifecycle is None or final_lifecycle.snapshot != lifecycle.snapshot:
            raise ValueError("GitHub webhook lifecycle changed during wake")


__all__ = ["GitHubWebhookWakeHandlerV1"]
