"""Restart-safe, content-free custody for one-use source OAuth state."""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Callable
from datetime import datetime
from typing import Any, Protocol

from psycopg import Connection, errors

ConnectionFactory = Callable[[], Connection[tuple[Any, ...]]]


class SourceOAuthStateError(PermissionError):
    """An OAuth state is unknown, expired, replayed, or otherwise unavailable."""


class SourceOAuthStateStoreV1(Protocol):
    def issue(self, state: str, *, expires_at: datetime) -> None: ...

    def consume(self, state: str, *, now: datetime) -> None: ...


class MemorySourceOAuthStateStoreV1:
    """Process-local test/default implementation with the production one-use semantics."""

    def __init__(self) -> None:
        self._states: dict[str, datetime] = {}
        self._issued: set[str] = set()
        self._lock = threading.Lock()

    def issue(self, state: str, *, expires_at: datetime) -> None:
        _validate(state, expires_at)
        with self._lock:
            if state in self._issued:
                raise SourceOAuthStateError("source OAuth state is unavailable")
            self._issued.add(state)
            self._states[state] = expires_at

    def consume(self, state: str, *, now: datetime) -> None:
        _validate(state, now)
        with self._lock:
            expires_at = self._states.pop(state, None)
        if expires_at is None or now >= expires_at:
            raise SourceOAuthStateError("source OAuth state is unavailable")


class PostgresSourceOAuthStateStoreV1:
    """Tenant- and generation-bound state custody; PostgreSQL retains only token digests."""

    def __init__(
        self,
        connection_factory: ConnectionFactory,
        *,
        tenant_id: str,
        source_key: str,
        connector_installation_id: str,
        installation_generation: int,
    ) -> None:
        values = (tenant_id, source_key, connector_installation_id)
        if any(not value or not value.strip() for value in values):
            raise ValueError("source OAuth state authority must not be blank")
        if type(installation_generation) is not int or installation_generation < 1:
            raise ValueError("source OAuth state generation must be positive")
        self._connection_factory = connection_factory
        self._tenant_id = tenant_id
        self._source_key = source_key
        self._connector_installation_id = connector_installation_id
        self._installation_generation = installation_generation

    def issue(self, state: str, *, expires_at: datetime) -> None:
        _validate(state, expires_at)
        digest = _digest(state)
        try:
            with self._connection_factory() as connection:
                connection.execute(
                    """
                    INSERT INTO connector_runtime.source_oauth_authorization_states (
                        tenant_id,
                        source_key,
                        connector_installation_id,
                        installation_generation,
                        state_digest,
                        expires_at
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        self._tenant_id,
                        self._source_key,
                        self._connector_installation_id,
                        self._installation_generation,
                        digest,
                        expires_at,
                    ),
                )
        except errors.UniqueViolation as error:
            raise SourceOAuthStateError("source OAuth state is unavailable") from error

    def consume(self, state: str, *, now: datetime) -> None:
        _validate(state, now)
        with self._connection_factory() as connection:
            consumed = connection.execute(
                """
                UPDATE connector_runtime.source_oauth_authorization_states
                SET consumed_at = %s
                WHERE tenant_id = %s
                  AND source_key = %s
                  AND connector_installation_id = %s
                  AND installation_generation = %s
                  AND state_digest = %s
                  AND consumed_at IS NULL
                  AND expires_at > %s
                """,
                (
                    now,
                    self._tenant_id,
                    self._source_key,
                    self._connector_installation_id,
                    self._installation_generation,
                    _digest(state),
                    now,
                ),
            )
        if consumed.rowcount != 1:
            raise SourceOAuthStateError("source OAuth state is unavailable")


def _validate(state: str, value: datetime) -> None:
    if not state or len(state) > 1024:
        raise SourceOAuthStateError("source OAuth state is unavailable")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("source OAuth state time must be timezone-aware")


def _digest(state: str) -> str:
    return hashlib.sha256(state.encode()).hexdigest()


__all__ = [
    "MemorySourceOAuthStateStoreV1",
    "PostgresSourceOAuthStateStoreV1",
    "SourceOAuthStateError",
    "SourceOAuthStateStoreV1",
]
