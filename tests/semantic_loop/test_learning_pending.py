"""Real PostgreSQL claims preserve intervals across coalescing and acknowledgement."""

from psycopg.rows import dict_row

from fyralis.semantic_loop.learning_pending import (
    acknowledge_seed,
    claim_work,
    enqueue_work,
    pending_rows,
)


def test_claim_acknowledges_only_frozen_versions(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    from tests.semantic_loop.test_learning_runtime import _seed_connected_observed_states

    _seed_connected_observed_states(
        connection_factory, instant, evidence_ledger, object_registry, tenant
    )
    scope = (str(tenant), "company", "scope")
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        sources = list(
            cursor.execute(
                "SELECT entry_version_id,learning_sequence FROM "
                "semantic_runs.object_local_state_entry_versions ORDER BY learning_sequence"
            ).fetchall()
        )
        enqueue_work(
            cursor,
            scope,
            key="subject:person",
            kind="subject",
            sources=sources[:2],
            subject="person",
        )
        claim = claim_work(
            cursor,
            scope,
            "run1",
            pending_rows(cursor, scope),
            {row["entry_version_id"]: row for row in sources},
        )[0]
        assert len(claim["claimed_source_ids"]) == 2
        enqueue_work(
            cursor,
            scope,
            key="subject:person",
            kind="subject",
            sources=sources[2:],
            subject="person",
        )
        cursor.execute("UPDATE semantic_runs.learning_pending_work SET seed_id='seed1'")
        acknowledge_seed(connection, str(tenant), "seed1")
        remaining = pending_rows(cursor, scope)
        assert set(remaining[0]["source_entry_version_ids"]) == {
            row["entry_version_id"] for row in sources[2:]
        }
        assert remaining[0]["first_sequence"] == sources[2]["learning_sequence"]
        assert remaining[0]["through_sequence"] == sources[-1]["learning_sequence"]
        acknowledge_seed(connection, str(tenant), "seed1")
        assert pending_rows(cursor, scope) == remaining


def test_fair_claim_freezes_three_maintenance_and_subject_without_dropping_rest(connection_factory):
    scope = ("tenant-a", "company", "scope")
    source = {"entry_version_id": "s1", "learning_sequence": 1}
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        for index in range(7):
            enqueue_work(
                cursor,
                scope,
                key=f"m{index}",
                kind="maintenance",
                sources=[source],
                target=f"t{index}",
            )
        enqueue_work(cursor, scope, key="subject:p", kind="subject", sources=[source], subject="p")
        claims = claim_work(cursor, scope, "run", pending_rows(cursor, scope), {"s1": source})
        assert [row["work_kind"] for row in claims] == ["maintenance"] * 3 + ["subject"]
        assert len(pending_rows(cursor, scope)) == 4
        assert not claim_work(cursor, scope, "run2", [], {"s1": source})


def test_acknowledgement_is_idempotent_for_absent_claim(connection_factory):
    with connection_factory() as connection:
        acknowledge_seed(connection, "tenant-a", "absent")
        acknowledge_seed(connection, "tenant-a", "absent")
