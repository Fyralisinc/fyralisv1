"""Durable digest-only state for source credential projection and rotation."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, cast

from psycopg import Connection
from pydantic import SecretStr

ConnectionFactory = Callable[[], Connection[tuple[Any, ...]]]
CredentialVersionState = Literal["pending_projection", "active", "superseded", "reconnect_required"]
_SOURCE_KEY = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class SourceCredentialVersionError(RuntimeError):
    """A credential-version transition was stale, unsafe, or unavailable."""


@dataclass(frozen=True, slots=True)
class SourceCredentialVersionV1:
    credential_version: int
    credential_digest: str
    state: CredentialVersionState
    provider_expires_at: datetime | None
    refresh_lease_owner: str | None
    refresh_lease_expires_at: datetime | None


class PostgresSourceCredentialVersionStoreV1:
    """Coordinate projection and refresh without storing provider credential bytes."""

    def __init__(
        self,
        connection_factory: ConnectionFactory,
        *,
        tenant_id: str,
        source_key: str,
        connector_installation_id: str,
        installation_generation: int,
    ) -> None:
        if not tenant_id.strip() or not connector_installation_id.strip():
            raise ValueError("source credential version authority must not be blank")
        if _SOURCE_KEY.fullmatch(source_key) is None:
            raise ValueError("source credential version key is invalid")
        if type(installation_generation) is not int or installation_generation < 1:
            raise ValueError("source credential version generation must be positive")
        self._connection_factory = connection_factory
        self._tenant_id = tenant_id
        self._source_key = source_key
        self._connector_installation_id = connector_installation_id
        self._installation_generation = installation_generation

    def stage_projection(
        self,
        credential: SecretStr,
        *,
        now: datetime,
        provider_expires_at: datetime | None,
        expected_active_version: int | None = None,
        expected_refresh_owner: str | None = None,
    ) -> SourceCredentialVersionV1:
        """Record intent before an external secret write; identical retries are idempotent."""

        digest = _credential_digest(credential)
        if (expected_active_version is None) != (expected_refresh_owner is None):
            raise ValueError("refresh staging requires both version and owner")
        if expected_refresh_owner is not None:
            _validate_owner(expected_refresh_owner)
        _validate_time(now, "credential version time")
        if provider_expires_at is not None:
            _validate_time(provider_expires_at, "provider expiration")
            if provider_expires_at <= now:
                raise ValueError("provider credential expiration must be in the future")
        with self._connection_factory() as connection:
            self._lock(connection)
            rows = connection.execute(
                f"""
                SELECT credential_version, credential_digest, state,
                       provider_expires_at, refresh_lease_owner, refresh_lease_expires_at
                FROM connector_runtime.source_credential_versions
                WHERE {self._authority_where}
                ORDER BY credential_version DESC
                LIMIT 2
                """,
                self._authority_values,
            ).fetchall()
            if expected_active_version is not None:
                active = next((_version(row) for row in rows if row[2] == "active"), None)
                if (
                    active is None
                    or active.credential_version != expected_active_version
                    or active.refresh_lease_owner != expected_refresh_owner
                    or active.refresh_lease_expires_at is None
                    or active.refresh_lease_expires_at <= now
                ):
                    raise SourceCredentialVersionError(
                        "refresh staging ownership is no longer valid"
                    )
            for row in rows:
                current = _version(row)
                if current.state in {"pending_projection", "active"}:
                    if current.credential_digest == digest:
                        return current
                    if current.state == "pending_projection":
                        raise SourceCredentialVersionError(
                            "an unresolved credential projection already exists"
                        )
            latest_version = rows[0][0] if rows else 0
            if type(latest_version) is not int:
                raise SourceCredentialVersionError("stored credential version is invalid")
            version = latest_version + 1
            inserted = connection.execute(
                """
                INSERT INTO connector_runtime.source_credential_versions (
                    tenant_id, source_key, connector_installation_id,
                    installation_generation, credential_version, credential_digest,
                    state, provider_expires_at, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, 'pending_projection', %s, %s)
                RETURNING credential_version, credential_digest, state,
                          provider_expires_at, refresh_lease_owner, refresh_lease_expires_at
                """,
                (*self._authority_values, version, digest, provider_expires_at, now),
            ).fetchone()
        assert inserted is not None
        return _version(inserted)

    def confirm_projection(
        self,
        credential_version: int,
        mounted_credential: SecretStr,
        *,
        now: datetime,
    ) -> SourceCredentialVersionV1:
        """Activate only when the mounted bytes match the staged digest."""

        digest = _credential_digest(mounted_credential)
        _validate_time(now, "credential projection time")
        with self._connection_factory() as connection:
            self._lock(connection)
            row = connection.execute(
                f"""
                SELECT credential_version, credential_digest, state,
                       provider_expires_at, refresh_lease_owner, refresh_lease_expires_at
                FROM connector_runtime.source_credential_versions
                WHERE {self._authority_where} AND credential_version = %s
                FOR UPDATE
                """,
                (*self._authority_values, credential_version),
            ).fetchone()
            if row is None:
                raise SourceCredentialVersionError("credential projection is unavailable")
            current = _version(row)
            if current.credential_digest != digest:
                raise SourceCredentialVersionError("credential projection digest does not match")
            if current.state == "active":
                return current
            if current.state != "pending_projection":
                raise SourceCredentialVersionError("credential projection is no longer pending")
            connection.execute(
                f"""
                UPDATE connector_runtime.source_credential_versions
                SET state = 'superseded', terminal_at = %s,
                    refresh_lease_owner = NULL, refresh_lease_expires_at = NULL
                WHERE {self._authority_where} AND state = 'active'
                """,
                (now, *self._authority_values),
            )
            activated = connection.execute(
                f"""
                UPDATE connector_runtime.source_credential_versions
                SET state = 'active', activated_at = %s
                WHERE {self._authority_where}
                  AND credential_version = %s
                  AND state = 'pending_projection'
                RETURNING credential_version, credential_digest, state,
                          provider_expires_at, refresh_lease_owner, refresh_lease_expires_at
                """,
                (now, *self._authority_values, credential_version),
            ).fetchone()
        if activated is None:
            raise SourceCredentialVersionError("credential projection changed concurrently")
        return _version(activated)

    def active(self) -> SourceCredentialVersionV1 | None:
        with self._connection_factory() as connection:
            row = connection.execute(
                f"""
                SELECT credential_version, credential_digest, state,
                       provider_expires_at, refresh_lease_owner, refresh_lease_expires_at
                FROM connector_runtime.source_credential_versions
                WHERE {self._authority_where} AND state = 'active'
                """,
                self._authority_values,
            ).fetchone()
        return None if row is None else _version(row)

    def pending(self) -> SourceCredentialVersionV1 | None:
        """Read the existing unique projection intent without touching credential bytes."""
        with self._connection_factory() as connection:
            row = connection.execute(
                f"""SELECT credential_version, credential_digest, state,
                           provider_expires_at, refresh_lease_owner, refresh_lease_expires_at
                    FROM connector_runtime.source_credential_versions
                    WHERE {self._authority_where} AND state = 'pending_projection'""",
                self._authority_values,
            ).fetchone()
        return None if row is None else _version(row)

    def confirm_mounted_projection(
        self,
        mounted_credential: SecretStr,
        *,
        now: datetime,
    ) -> SourceCredentialVersionV1:
        """Confirm a pending mount, or verify it still matches the active version."""

        digest = _credential_digest(mounted_credential)
        with self._connection_factory() as connection:
            row = connection.execute(
                f"""
                SELECT credential_version, credential_digest, state,
                       provider_expires_at, refresh_lease_owner, refresh_lease_expires_at
                FROM connector_runtime.source_credential_versions
                WHERE {self._authority_where}
                  AND state IN ('pending_projection', 'active')
                ORDER BY CASE state WHEN 'pending_projection' THEN 0 ELSE 1 END
                LIMIT 1
                """,
                self._authority_values,
            ).fetchone()
        if row is None:
            raise SourceCredentialVersionError("credential projection is unavailable")
        current = _version(row)
        if current.credential_digest != digest:
            raise SourceCredentialVersionError("credential projection digest does not match")
        if current.state == "active":
            return current
        return self.confirm_projection(current.credential_version, mounted_credential, now=now)

    def claim_refresh(
        self,
        credential_version: int,
        *,
        owner: str,
        now: datetime,
        lease_expires_at: datetime,
    ) -> bool:
        _validate_owner(owner)
        _validate_time(now, "refresh lease time")
        _validate_time(lease_expires_at, "refresh lease expiration")
        if lease_expires_at <= now:
            raise ValueError("refresh lease expiration must be in the future")
        with self._connection_factory() as connection:
            claimed = connection.execute(
                f"""
                UPDATE connector_runtime.source_credential_versions
                SET refresh_lease_owner = %s, refresh_lease_expires_at = %s
                WHERE {self._authority_where}
                  AND credential_version = %s
                  AND state = 'active'
                  AND (
                      refresh_lease_owner IS NULL
                      OR refresh_lease_expires_at <= %s
                      OR refresh_lease_owner = %s
                  )
                """,
                (
                    owner,
                    lease_expires_at,
                    *self._authority_values,
                    credential_version,
                    now,
                    owner,
                ),
            )
        return claimed.rowcount == 1

    def release_refresh(
        self,
        credential_version: int,
        *,
        owner: str,
    ) -> None:
        _validate_owner(owner)
        with self._connection_factory() as connection:
            released = connection.execute(
                f"""
                UPDATE connector_runtime.source_credential_versions
                SET refresh_lease_owner = NULL, refresh_lease_expires_at = NULL
                WHERE {self._authority_where}
                  AND credential_version = %s
                  AND state = 'active'
                  AND refresh_lease_owner = %s
                """,
                (*self._authority_values, credential_version, owner),
            )
        if released.rowcount != 1:
            raise SourceCredentialVersionError("refresh lease is not owned by this worker")

    def require_reconnect(
        self,
        credential_version: int,
        *,
        now: datetime,
        expected_refresh_owner: str | None = None,
    ) -> None:
        _validate_time(now, "credential reconnect time")
        if expected_refresh_owner is not None:
            _validate_owner(expected_refresh_owner)
        lease_guard = (
            " AND refresh_lease_owner = %s AND refresh_lease_expires_at > %s"
            if expected_refresh_owner is not None
            else ""
        )
        with self._connection_factory() as connection:
            changed = connection.execute(
                f"""
                UPDATE connector_runtime.source_credential_versions
                SET state = 'reconnect_required', terminal_at = %s,
                    refresh_lease_owner = NULL, refresh_lease_expires_at = NULL
                WHERE {self._authority_where}
                  AND credential_version = %s
                  AND state IN ('pending_projection', 'active')
                  {lease_guard}
                """,
                (
                    now,
                    *self._authority_values,
                    credential_version,
                    *((expected_refresh_owner, now) if expected_refresh_owner is not None else ()),
                ),
            )
        if changed.rowcount != 1:
            raise SourceCredentialVersionError("credential version cannot require reconnect")

    @property
    def _authority_values(self) -> tuple[str, str, str, int]:
        return (
            self._tenant_id,
            self._source_key,
            self._connector_installation_id,
            self._installation_generation,
        )

    @property
    def _authority_where(self) -> str:
        return """tenant_id = %s
            AND source_key = %s
            AND connector_installation_id = %s
            AND installation_generation = %s"""

    def _lock(self, connection: Connection[tuple[Any, ...]]) -> None:
        authority = "\x1f".join(str(value) for value in self._authority_values)
        connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (authority,))


def _credential_digest(credential: SecretStr) -> str:
    if not isinstance(credential, SecretStr):
        raise TypeError("credential version requires a secret-wrapped credential")
    raw = credential.get_secret_value().encode("utf-8")
    if not raw or len(raw) > 65_536:
        raise ValueError("credential version byte length is invalid")
    return hashlib.sha256(raw).hexdigest()


def _validate_time(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")


def _validate_owner(owner: str) -> None:
    if not owner.strip() or len(owner) > 512:
        raise ValueError("refresh lease owner is invalid")


def _version(row: tuple[object, ...]) -> SourceCredentialVersionV1:
    credential_version = row[0]
    state = row[2]
    if type(credential_version) is not int or state not in {
        "pending_projection",
        "active",
        "superseded",
        "reconnect_required",
    }:
        raise SourceCredentialVersionError("stored credential version is invalid")
    return SourceCredentialVersionV1(
        credential_version=credential_version,
        credential_digest=str(row[1]),
        state=cast(CredentialVersionState, state),
        provider_expires_at=row[3] if isinstance(row[3], datetime) else None,
        refresh_lease_owner=str(row[4]) if row[4] is not None else None,
        refresh_lease_expires_at=row[5] if isinstance(row[5], datetime) else None,
    )


__all__ = [
    "PostgresSourceCredentialVersionStoreV1",
    "SourceCredentialVersionError",
    "SourceCredentialVersionV1",
]
