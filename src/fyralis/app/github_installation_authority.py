from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.connectors import GitHubInstallationAuthorityV1
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    AuthorityAssertionV1,
    TrustedGitHubAuthorityV1,
    TrustedGitHubRepositoryAccessV1,
    TrustedSourceAuthorityV1,
)

ConnectionFactory = Callable[[], Connection[Any]]


class GitHubAuthorityError(Exception):
    pass


class GitHubAuthorityConflict(GitHubAuthorityError):
    pass


class GitHubAuthorityUnavailable(GitHubAuthorityError):
    pass


def github_authority_digest_v1(authority: GitHubInstallationAuthorityV1) -> str:
    value = GitHubInstallationAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    return hashlib.sha256(_canonical_bytes(value.model_dump(mode="python"))).hexdigest()


def trusted_github_authority_v1(
    authority: GitHubInstallationAuthorityV1,
) -> TrustedGitHubAuthorityV1:
    value = GitHubInstallationAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    return TrustedGitHubAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=value.enabled,
            tenant_id=value.tenant_id,
            source_instance_id=value.source_instance_id,
            connector_installation_id=value.connector_installation_id,
            installation_generation=value.installation_generation,
            source_type="github",
        ),
        allowed_repository_ids=value.allowed_repository_ids,
        accepted_repository_access=tuple(
            TrustedGitHubRepositoryAccessV1(
                repository_id=repository_id,
                access=AccessLabel(
                    tenant_id=value.tenant_id,
                    required_compartments=frozenset({f"github.repository:{repository_id}"}),
                ),
            )
            for repository_id in value.allowed_repository_ids
        ),
    )


class PostgresGitHubInstallationAuthorityStore:
    """Immutable GitHub authority generations with current-installation fencing."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def record(self, authority: GitHubInstallationAuthorityV1, *, recorded_at: datetime) -> None:
        value = GitHubInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        if recorded_at.tzinfo is None or recorded_at.utcoffset() is None:
            raise ValueError("GitHub authority record clock must be timezone-aware")
        payload = cast(dict[str, object], _canonical_value(value.model_dump(mode="python")))
        digest = hashlib.sha256(_canonical_bytes(payload)).hexdigest()
        key = (value.tenant_id, value.source_instance_id, value.connector_installation_id)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (value.tenant_id,))
            cursor.execute(
                """
                SELECT installation_generation, source_type, authority_digest, enabled
                FROM connector_runtime.ingestion_installations
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s
                FOR SHARE
                """,
                key,
            )
            installation = cursor.fetchone()
            if installation is None:
                raise GitHubAuthorityUnavailable("GitHub installation is not registered")
            if (
                installation["source_type"] != "github"
                or int(installation["installation_generation"]) != value.installation_generation
                or str(installation["authority_digest"]) != digest
                or bool(installation["enabled"]) != value.enabled
            ):
                raise GitHubAuthorityConflict(
                    "GitHub typed authority does not match the current installation generation"
                )
            cursor.execute(
                """
                INSERT INTO connector_runtime.github_installation_authorities (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, authority_digest, authority_payload, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation
                ) DO NOTHING
                """,
                (*key, value.installation_generation, digest, Jsonb(payload), recorded_at),
            )
            cursor.execute(
                """
                SELECT authority_digest, authority_payload
                FROM connector_runtime.github_installation_authorities
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                """,
                (*key, value.installation_generation),
            )
            stored = cursor.fetchone()
            assert stored is not None
            if str(stored["authority_digest"]) != digest or _canonical_bytes(
                stored["authority_payload"]
            ) != _canonical_bytes(payload):
                raise GitHubAuthorityConflict(
                    "GitHub authority generation already contains different authority"
                )

    def load(self, assertion: AuthorityAssertionV1) -> GitHubInstallationAuthorityV1:
        asserted = AuthorityAssertionV1.model_validate(
            assertion.model_dump(mode="python"), strict=True
        )
        if asserted.source_type != "github":
            raise GitHubAuthorityUnavailable("GitHub authority assertion is unavailable")
        key = (
            asserted.tenant_id,
            asserted.source_instance_id,
            asserted.connector_installation_id,
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (asserted.tenant_id,)
            )
            cursor.execute(
                """
                SELECT authority.authority_digest AS typed_authority_digest,
                       authority.authority_payload, installation.enabled,
                       installation.paused, installation.source_type,
                       installation.authority_digest AS installation_authority_digest
                FROM connector_runtime.github_installation_authorities AS authority
                JOIN connector_runtime.ingestion_installations AS installation
                  ON installation.tenant_id = authority.tenant_id
                 AND installation.source_instance_id = authority.source_instance_id
                 AND installation.connector_installation_id = authority.connector_installation_id
                 AND installation.installation_generation = authority.installation_generation
                WHERE authority.tenant_id = %s AND authority.source_instance_id = %s
                  AND authority.connector_installation_id = %s
                  AND authority.installation_generation = %s
                """,
                (*key, asserted.installation_generation),
            )
            row = cursor.fetchone()
        if row is None or row["source_type"] != "github":
            raise GitHubAuthorityUnavailable("GitHub authority assertion is unavailable")
        payload = row["authority_payload"]
        if not isinstance(payload, dict):
            raise GitHubAuthorityConflict("GitHub authority payload is malformed")
        digest = hashlib.sha256(_canonical_bytes(payload)).hexdigest()
        if (
            digest != row["typed_authority_digest"]
            or digest != row["installation_authority_digest"]
        ):
            raise GitHubAuthorityConflict("GitHub authority digest does not match its payload")
        try:
            authority = GitHubInstallationAuthorityV1.model_validate_json(
                _canonical_bytes(payload), strict=True
            )
        except ValueError as error:
            raise GitHubAuthorityConflict("GitHub authority payload is invalid") from error
        if (
            authority.tenant_id != asserted.tenant_id
            or authority.source_instance_id != asserted.source_instance_id
            or authority.connector_installation_id != asserted.connector_installation_id
            or authority.installation_generation != asserted.installation_generation
        ):
            raise GitHubAuthorityConflict("GitHub authority payload does not match its storage key")
        active = authority.enabled and bool(row["enabled"]) and not bool(row["paused"])
        return (
            authority
            if active == authority.enabled
            else authority.model_copy(update={"enabled": active})
        )


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        _canonical_value(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()


def _canonical_value(value: object) -> object:
    if isinstance(value, dict):
        return {str(key): _canonical_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical_value(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted((_canonical_value(item) for item in value), key=repr)
    return value
