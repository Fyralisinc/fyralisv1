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
