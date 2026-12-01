"""Provider-neutral lease-fenced rotating OAuth credential management."""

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
from fyralis.connectors import SourceRuntimeCredentialV1
from fyralis.foundation import Clock, SystemClock

AccessToken = Callable[[SecretStr], SecretStr]
TokenExpiration = Callable[[SecretStr, datetime], datetime]


class SourceOAuthTokenRotator(Protocol):
    def refresh(self, token_bundle: SecretStr) -> SecretStr: ...


class SourceOAuthCredentialRefreshTransientError(ConnectionError):
    """A retryable credential-service outage; do not retire the active grant."""


class SourceOAuthCredentialRefreshError(RuntimeError):
    """A rotating credential is pending or needs administrator reconnect."""


class SourceOAuthCredentialManagerV1:
    """Refresh one provider generation exactly once and stage its successor before use."""

    def __init__(
        self,
        *,
        provider_name: str,
        oauth: SourceOAuthTokenRotator,
        access_token: AccessToken,
        token_expiration: TokenExpiration,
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
        if not provider_name.strip():
            raise ValueError("OAuth provider name is required")
        if refresh_window < timedelta() or lease_ttl <= timedelta():
            raise ValueError("OAuth refresh timing is invalid")
        self._provider_name = provider_name
        self._oauth = oauth
        self._access_token = access_token
        self._token_expiration = token_expiration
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
            raise SourceOAuthCredentialRefreshError(
                f"{self._provider_name} credential mount returned an invalid value"
            )
        active = self._versions.active()
        if active is None:
            raise SourceOAuthCredentialRefreshError(
                f"{self._provider_name} credential requires administrator reconnect"
            )
        if not force_refresh and self._token_expiration(bundle, now) > now + self._refresh_window:
            return SourceRuntimeCredentialV1(secret=self._access_token(bundle))
        if not self._versions.claim_refresh(
            active.credential_version,
            owner=self._worker_id,
            now=now,
            lease_expires_at=now + self._lease_ttl,
        ):
            raise SourceOAuthCredentialRefreshError(
                f"{self._provider_name} credential refresh is already in progress"
            )
        try:
            successor = self._oauth.refresh(bundle)
            self._custody.put(
                source_key=self._source_key,
                connector_installation_id=self._connector_installation_id,
                installation_generation=self._installation_generation,
                credential=successor,
                expected_active_version=active.credential_version,
                expected_refresh_owner=self._worker_id,
            )
            return SourceRuntimeCredentialV1(secret=self._access_token(successor))
        except SourceOAuthCredentialRefreshTransientError:
            raise
        except Exception as error:
            with suppress(SourceCredentialVersionError):
                self._versions.require_reconnect(active.credential_version, now=now)
            raise SourceOAuthCredentialRefreshError(
                f"{self._provider_name} credential refresh failed; "
                "administrator reconnect is required"
            ) from error
        finally:
            current = self._versions.active()
            if current is not None and current.credential_version == active.credential_version:
                with suppress(SourceCredentialVersionError):
                    self._versions.release_refresh(active.credential_version, owner=self._worker_id)


__all__ = [
    "SourceOAuthCredentialManagerV1",
    "SourceOAuthCredentialRefreshError",
    "SourceOAuthTokenRotator",
]
