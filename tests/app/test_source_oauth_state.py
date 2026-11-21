from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from psycopg import Connection

from fyralis.app.source_oauth_state import (
    MemorySourceOAuthStateStoreV1,
    PostgresSourceOAuthStateStoreV1,
    SourceOAuthStateError,
)

NOW = datetime(2026, 11, 8, 3, 0, tzinfo=UTC)


def test_memory_oauth_state_is_one_use_and_expiry_is_fail_closed() -> None:
    store = MemorySourceOAuthStateStoreV1()
    store.issue("state-a", expires_at=NOW + timedelta(minutes=10))
    store.consume("state-a", now=NOW)

    with pytest.raises(SourceOAuthStateError, match="unavailable"):
        store.consume("state-a", now=NOW)

    store.issue("state-b", expires_at=NOW)
    with pytest.raises(SourceOAuthStateError, match="unavailable"):
        store.consume("state-b", now=NOW)


@pytest.mark.postgres
def test_postgres_oauth_state_survives_restart_without_storing_bearer(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    issued = PostgresSourceOAuthStateStoreV1(
        connection_factory,
        tenant_id="tenant-acme",
        source_key="jira",
        connector_installation_id="jira-acme",
        installation_generation=4,
    )
    state = "sensitive-one-use-state"
    issued.issue(state, expires_at=NOW + timedelta(minutes=10))

    restarted = PostgresSourceOAuthStateStoreV1(
        connection_factory,
        tenant_id="tenant-acme",
        source_key="jira",
        connector_installation_id="jira-acme",
        installation_generation=4,
    )
    restarted.consume(state, now=NOW)

    with pytest.raises(SourceOAuthStateError, match="unavailable"):
        restarted.consume(state, now=NOW)
    with connection_factory() as connection:
        row = connection.execute(
            """
            SELECT state_digest, consumed_at
            FROM connector_runtime.source_oauth_authorization_states
            WHERE tenant_id = 'tenant-acme'
              AND source_key = 'jira'
              AND connector_installation_id = 'jira-acme'
              AND installation_generation = 4
            """
        ).fetchone()
    assert row is not None
    assert row[0] == hashlib.sha256(state.encode()).hexdigest()
    assert row[1] == NOW
    assert state not in repr(row)


@pytest.mark.postgres
def test_postgres_oauth_state_is_tenant_and_generation_bound(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    owner = PostgresSourceOAuthStateStoreV1(
        connection_factory,
        tenant_id="tenant-acme",
        source_key="miro",
        connector_installation_id="miro-acme",
        installation_generation=8,
    )
    owner.issue("state-a", expires_at=NOW + timedelta(minutes=10))

    wrong_generation = PostgresSourceOAuthStateStoreV1(
        connection_factory,
        tenant_id="tenant-acme",
        source_key="miro",
        connector_installation_id="miro-acme",
        installation_generation=9,
    )
    with pytest.raises(SourceOAuthStateError, match="unavailable"):
        wrong_generation.consume("state-a", now=NOW)

    owner.consume("state-a", now=NOW)
