from __future__ import annotations

from collections.abc import Callable

import psycopg
import pytest
from psycopg import Connection

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import (
    PostgresSourceConnectionStoreV1,
    SourceConnectionStaleWriterError,
)


def _new_lifecycle(
    store: PostgresSourceConnectionStoreV1,
) -> SourceConnectionLifecycleV1:
    return SourceConnectionLifecycleV1(
        connector_installation_id="installation-acme",
        installation_generation=7,
        canary_item_limit=10,
        commit_transition=store.commit_transition,
    )


@pytest.mark.postgres
def test_load_keeps_snapshot_and_receipts_consistent_during_transition(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    writer = _new_lifecycle(store)
    writer.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source"),
    )
    before = writer.snapshot
    reader = connection_factory()
    execute = Connection.execute
    interleaved = False

    def execute_with_transition(self, query, *args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal interleaved
        cursor = execute(self, query, *args, **kwargs)
        if self is reader and "SELECT snapshot, receipt_sequence" in str(query):
            interleaved = True
            writer.record_authority_verified(
                installation_generation=7, authority_reference="workspace-acme"
            )
        return cursor

    monkeypatch.setattr(Connection, "execute", execute_with_transition)
    pending_reader = [reader]

    def connect_reader():  # type: ignore[no-untyped-def]
        return pending_reader.pop() if pending_reader else connection_factory()

    loaded = PostgresSourceConnectionStoreV1(connect_reader, tenant_id="tenant-acme").load(
        connector_installation_id="installation-acme", installation_generation=7
    )
    assert interleaved and loaded is not None
    assert loaded.snapshot == before and len(loaded.receipts) == 1
    latest = store.load(connector_installation_id="installation-acme", installation_generation=7)
    assert latest is not None
    assert latest.snapshot == writer.snapshot and len(latest.receipts) == 2
    with pytest.raises(SourceConnectionStaleWriterError):
        loaded.record_authority_verified(
            installation_generation=7, authority_reference="stale-workspace"
        )


@pytest.mark.postgres
def test_successor_requires_disconnect_survives_restart_and_preserves_predecessor(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
) -> None:
    from fyralis.app.source_connection_postgres import SourceConnectionStoreError

    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    prior = _new_lifecycle(store)
    prior.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source"),
    )
    with pytest.raises(SourceConnectionStoreError, match="disconnected"):
        store.start_successor(
            connector_installation_id="installation-acme", predecessor_generation=7
        )
    prior.disconnect(installation_generation=7)
    receipts = prior.receipts
    successor = store.start_successor(
        connector_installation_id="installation-acme", predecessor_generation=7
    )
    assert successor.snapshot.installation_generation == 8
    assert successor.snapshot.state is SourceConnectionStateV1.SETUP
    assert successor.receipts == ()
    restarted = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    assert (
        restarted.latest_generation(
            connector_installation_id="installation-acme", minimum_generation=7
        )
        == 8
    )
    same = restarted.start_successor(
        connector_installation_id="installation-acme", predecessor_generation=7
    )
    assert same.snapshot == successor.snapshot
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=3) as executor:
        results = list(
            executor.map(
                lambda _: restarted.start_successor(
                    connector_installation_id="installation-acme", predecessor_generation=7
                ),
                range(3),
            )
        )
    assert all(result.snapshot == successor.snapshot for result in results)
    old = restarted.load(connector_installation_id="installation-acme", installation_generation=7)
    assert old is not None and old.snapshot.state is SourceConnectionStateV1.DISCONNECTED
    assert old.receipts == receipts
    with pytest.raises(ValueError):
        old.record_ready(installation_generation=7)
    other = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-other")
    assert (
        other.latest_generation(connector_installation_id="installation-acme", minimum_generation=7)
        == 7
    )


@pytest.mark.postgres
def test_source_connection_restores_after_restart_and_continues_exact_sequence(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
) -> None:
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    first_process = _new_lifecycle(store)
    first_process.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source"),
    )
    first_process.record_authority_verified(
        installation_generation=7,
        authority_reference="workspace-acme",
    )
    first_process.record_scope_selected(
        installation_generation=7,
        scope_ids=("scope-a", "scope-b"),
    )

    restarted_store = PostgresSourceConnectionStoreV1(
        connection_factory,
        tenant_id="tenant-acme",
    )
    restarted = restarted_store.load(
        connector_installation_id="installation-acme",
        installation_generation=7,
    )
    assert restarted is not None
    assert restarted.snapshot == first_process.snapshot
    assert restarted.receipts == first_process.receipts
    discovered = restarted_store.load_single_with_prefix(
        connector_installation_prefix="installation-",
        installation_generation=7,
    )
    assert discovered is not None
    assert discovered.snapshot == first_process.snapshot

    restarted.record_bounded_canary_passed(installation_generation=7, item_count=2)
    restarted.record_ready(installation_generation=7)
    assert restarted.snapshot.state is SourceConnectionStateV1.READY
    assert [item.sequence for item in restarted.receipts] == [1, 2, 3, 4, 5]

    with psycopg.connect(postgres_database_url) as connection:
        snapshot = connection.execute(
            """
            SELECT snapshot, receipt_sequence
            FROM connector_runtime.source_connection_snapshots
            WHERE tenant_id = 'tenant-acme'
              AND connector_installation_id = 'installation-acme'
              AND installation_generation = 7
            """
        ).fetchone()
        receipts = connection.execute(
            """
            SELECT receipt
            FROM connector_runtime.source_connection_transition_receipts
            WHERE tenant_id = 'tenant-acme'
              AND connector_installation_id = 'installation-acme'
              AND installation_generation = 7
            ORDER BY sequence
            """
        ).fetchall()
    assert snapshot is not None
    assert snapshot[0]["state"] == "ready"
    assert snapshot[1] == 5
    assert [item[0]["sequence"] for item in receipts] == [1, 2, 3, 4, 5]
    assert all("secret_reference" not in item[0] for item in receipts)
    assert all("authority_reference" not in item[0] for item in receipts)
    assert all("selected_scope_ids" not in item[0] for item in receipts)


@pytest.mark.postgres
def test_stale_source_connection_writer_fails_before_local_advancement(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    initial = _new_lifecycle(store)
    initial.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source"),
    )
    first_writer = store.load(
        connector_installation_id="installation-acme",
        installation_generation=7,
    )
    stale_writer = store.load(
        connector_installation_id="installation-acme",
        installation_generation=7,
    )
    assert first_writer is not None and stale_writer is not None

    first_writer.record_authority_verified(
        installation_generation=7,
        authority_reference="workspace-acme",
    )
    with pytest.raises(SourceConnectionStaleWriterError, match="another writer"):
        stale_writer.record_authority_verified(
            installation_generation=7,
            authority_reference="workspace-stale",
        )

    assert stale_writer.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
    assert len(stale_writer.receipts) == 1
    restored = store.load(
        connector_installation_id="installation-acme",
        installation_generation=7,
    )
    assert restored is not None
    assert restored.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert restored.snapshot.authority_reference == "workspace-acme"
    assert len(restored.receipts) == 2
