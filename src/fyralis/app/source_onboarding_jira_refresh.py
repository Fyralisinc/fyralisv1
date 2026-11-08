"""Jira specialization of the shared rotating OAuth credential manager."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_credential_projection import VersionedSourceCredentialStoreV1
from fyralis.app.source_credential_versions import PostgresSourceCredentialVersionStoreV1
from fyralis.app.source_oauth_credential_manager import (
    SourceOAuthCredentialManagerV1,
    SourceOAuthCredentialRefreshError,
    SourceOAuthTokenRotator,
)
from fyralis.app.source_onboarding_jira_oauth import (
    jira_access_token_from_bundle,
    jira_token_bundle_expiration,
)
from fyralis.foundation import Clock

JiraTokenRotator = SourceOAuthTokenRotator
JiraOAuthRefreshError = SourceOAuthCredentialRefreshError


class JiraOAuthCredentialManagerV1(SourceOAuthCredentialManagerV1):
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
        super().__init__(
            provider_name="Jira",
            oauth=oauth,
            access_token=jira_access_token_from_bundle,
            token_expiration=jira_token_bundle_expiration,
            versions=versions,
            custody=custody,
            resolve_bundle=resolve_bundle,
            secret_reference=secret_reference,
            source_key=source_key,
            connector_installation_id=connector_installation_id,
            installation_generation=installation_generation,
            worker_id=worker_id,
            clock=clock,
            refresh_window=refresh_window,
            lease_ttl=lease_ttl,
        )


__all__ = [
    "JiraOAuthCredentialManagerV1",
    "JiraOAuthRefreshError",
    "JiraTokenRotator",
]
