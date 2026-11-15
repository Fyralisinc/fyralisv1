"""Credential custody wrappers that bind external secret projection to durable versions."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_credential_versions import (
    PostgresSourceCredentialVersionStoreV1,
    SourceCredentialVersionError,
)
from fyralis.app.source_onboarding_credential_custody import (
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
    SourceCredentialStore,
)
from fyralis.connectors.http import SourceAuthenticationError
from fyralis.foundation import Clock, SystemClock

CredentialExpiration = Callable[[SecretStr, datetime], datetime | None]
ResolveCredential = Callable[[SourceSecretReferenceV1], SecretStr]


class VersionedSourceCredentialStoreV1:
    """Stage a digest before writing secret bytes to the external custody boundary."""

    def __init__(
        self,
        store: SourceCredentialStore,
        versions: PostgresSourceCredentialVersionStoreV1,
        *,
        source_key: str,
        connector_installation_id: str,
        installation_generation: int,
        credential_expiration: CredentialExpiration,
        clock: Clock | None = None,
    ) -> None:
        self._store = store
        self._versions = versions
        self._source_key = source_key
        self._connector_installation_id = connector_installation_id
        self._installation_generation = installation_generation
        self._credential_expiration = credential_expiration
        self._clock = clock or SystemClock()

    def put(
        self,
        *,
        source_key: str,
        connector_installation_id: str,
        installation_generation: int,
        credential: SecretStr,
        expected_active_version: int | None = None,
        expected_refresh_owner: str | None = None,
    ) -> SourceSecretReferenceV1:
        if (
            source_key != self._source_key
            or connector_installation_id != self._connector_installation_id
            or installation_generation != self._installation_generation
        ):
            raise SourceCredentialCustodyError(
                "credential projection authority does not match its durable version store"
            )
        now = self._clock.now()
        pending = self._versions.stage_projection(
            credential,
            now=now,
            provider_expires_at=self._credential_expiration(credential, now),
            expected_active_version=expected_active_version,
            expected_refresh_owner=expected_refresh_owner,
        )
        try:
            return self._store.put(
                source_key=source_key,
                connector_installation_id=connector_installation_id,
                installation_generation=installation_generation,
                credential=credential,
            )
        except Exception:
            self._versions.require_reconnect(pending.credential_version, now=now)
            raise


class VersionedSourceCredentialResolverV1:
    """Read only the mounted secret and promote its matching pending digest."""

    def __init__(
        self,
        resolve: ResolveCredential,
        versions: PostgresSourceCredentialVersionStoreV1,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._resolve = resolve
        self._versions = versions
        self._clock = clock or SystemClock()

    def resolve(self, reference: SourceSecretReferenceV1) -> SecretStr:
        try:
            credential = self._resolve(reference)
            self._versions.confirm_mounted_projection(credential, now=self._clock.now())
        except (SourceCredentialCustodyError, SourceCredentialVersionError) as error:
            raise SourceCredentialProjectionPendingError(
                "source credential projection has not reached the mounted boundary"
            ) from error
        return credential

    def confirm_pending(self, reference: SourceSecretReferenceV1) -> None:
        """Finish mounted rotation on a managed tick, without another provider exchange."""
        pending = self._versions.pending()
        if pending is None:
            return
        now = self._clock.now()
        if pending.provider_expires_at is not None and pending.provider_expires_at <= now:
            self._versions.require_reconnect(pending.credential_version, now=now)
            raise SourceAuthenticationError("pending source credential expired before confirmation")
        self.resolve(reference)


__all__ = [
    "CredentialExpiration",
    "VersionedSourceCredentialResolverV1",
    "VersionedSourceCredentialStoreV1",
]
