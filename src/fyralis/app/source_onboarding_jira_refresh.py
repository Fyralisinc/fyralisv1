"""Lease-fenced Jira rotating-refresh-token management."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime, timedelta
from typing import Protocol

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_credential_projection import VersionedSourceCredentialStoreV1
from fyralis.app.source_credential_versions import (
    PostgresSourceCredentialVersionStoreV1,
    SourceCredentialVersionError,
)
from fyralis.app.source_onboarding_jira_oauth import (
    JiraOAuthError,
    jira_access_token_from_bundle,
    jira_token_bundle_expiration,
)
from fyralis.connectors import SourceRuntimeCredentialV1
from fyralis.foundation import Clock, SystemClock


class JiraTokenRotator(Protocol):
    def refresh(self, token_bundle: SecretStr) -> SecretStr: ...


class JiraOAuthRefreshError(RuntimeError):
    """Jira credential refresh is pending or requires administrator reconnect."""


class JiraOAuthCredentialManagerV1:
    """Refresh one Jira generation exactly once and stage its successor atomically."""

    def __init__(
        self,
        *,
        oauth: JiraTokenRotator,
        versions: PostgresSourceCredentialVersionStoreV1,
        custody: VersionedSourceCredentialStoreV1,
        resolve_bundle: Callable[[SourceSecretReferenceV1], SecretStr],
        secret_reference: SourceSecretReferenceV1,
        source_key: str,
        connector_installation_id: str,
        installation_generation: int,
        worker_id: str | None = None,
        clock: Clock | None = None,
        refresh_window: timedelta = timedelta(minutes=5),
        lease_ttl: timedelta = timedelta(minutes=2),
    ) -> None:
        if refresh_window < timedelta() or lease_ttl <= timedelta():
            raise ValueError("Jira refresh timing is invalid")
        self._oauth = oauth
        self._versions = versions
        self._custody = custody
        self._resolve_bundle = resolve_bundle
        self._secret_reference = secret_reference
        self._source_key = source_key
        self._connector_installation_id = connector_installation_id
        self._installation_generation = installation_generation
        self._worker_id = worker_id or secrets.token_urlsafe(18)
        self._clock = clock or SystemClock()
        self._refresh_window = refresh_window
        self._lease_ttl = lease_ttl

    def credential(self, *, force_refresh: bool = False) -> SourceRuntimeCredentialV1:
        now = self._clock.now()
        bundle = self._resolve_bundle(self._secret_reference)
        if not isinstance(bundle, SecretStr):
            raise JiraOAuthRefreshError("Jira credential mount returned an invalid value")
        active = self._versions.active()
        if active is None:
            raise JiraOAuthRefreshError("Jira credential requires administrator reconnect")
        if (
            not force_refresh
            and jira_token_bundle_expiration(bundle, now) > now + self._refresh_window
        ):
            return SourceRuntimeCredentialV1(secret=jira_access_token_from_bundle(bundle))
        if not self._versions.claim_refresh(
            active.credential_version,
            owner=self._worker_id,
            now=now,
            lease_expires_at=now + self._lease_ttl,
        ):
            raise JiraOAuthRefreshError("Jira credential refresh is already in progress")
        try:
            successor = self._oauth.refresh(bundle)
            self._custody.put(
                source_key=self._source_key,
                connector_installation_id=self._connector_installation_id,
                installation_generation=self._installation_generation,
                credential=successor,
            )
            return SourceRuntimeCredentialV1(secret=jira_access_token_from_bundle(successor))
        except (JiraOAuthError, SourceCredentialVersionError) as error:
            self._require_reconnect(active.credential_version, now=now)
            raise JiraOAuthRefreshError(
                "Jira credential refresh failed; administrator reconnect is required"
            ) from error
        except Exception:
            self._require_reconnect(active.credential_version, now=now)
            raise
        finally:
            current = self._versions.active()
            if current is not None and current.credential_version == active.credential_version:
                with suppress(SourceCredentialVersionError):
                    self._versions.release_refresh(active.credential_version, owner=self._worker_id)

    def _require_reconnect(self, credential_version: int, *, now: datetime) -> None:
        with suppress(SourceCredentialVersionError):
            self._versions.require_reconnect(credential_version, now=now)


__all__ = [
    "JiraOAuthCredentialManagerV1",
    "JiraOAuthRefreshError",
    "JiraTokenRotator",
]
