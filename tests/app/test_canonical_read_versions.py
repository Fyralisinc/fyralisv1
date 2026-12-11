"""Transactional freshness without rescanning immutable company history."""

import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import psycopg
import pytest

from fyralis.app.database_scope import RuntimeDatabaseScope
from fyralis.evidence import EvidenceLedger
from fyralis.workflows.batch_store import PostgresAssimilationBatches
from tests.retrieval.conftest import commit_evidence, principal


def _stamp(scope, tenant):
    with scope.publication(repeatable_read=True):
        return scope.canonical_read_stamp(str(tenant))


def test_route_lease_renewal_preserves_read_stamp_and_release_invalidates(
    connection_factory,
    tenant,
):
    scope = RuntimeDatabaseScope(connection_factory)
    ledger = EvidenceLedger(connection_factory)
    source = commit_evidence(
        ledger, tenant, source="lease-renewal", item="one", content="An issued original."
    )
    with connection_factory() as connection:
        (event_id,) = connection.execute(
            "SELECT event_id FROM evidence.route_outbox WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(source.evidence_id)),
        ).fetchone()
    owner = "native-author"
    until = scope.lease_deadline(timedelta(minutes=5))
    assert PostgresAssimilationBatches(connection_factory).claim_tenant(tenant, owner, until)
    assert len(ledger.claim_outbox_events(tenant, (event_id,), owner, until)) == 1

    with scope.owned(str(tenant), owner):
        before = _stamp(scope, tenant)
        scope.renew_owned(timedelta(minutes=10))
        with scope.connect() as connection:
            owner_until, route_until = connection.execute(
                "SELECT l.lease_until,o.lease_until FROM workflow_assimilation.tenant_leases l "
                "JOIN evidence.route_outbox o USING(tenant_id) "
                "WHERE o.tenant_id=%s AND o.event_id=%s AND o.claimed_by=%s",
                (str(tenant), event_id, owner),
            ).fetchone()
        assert owner_until == route_until and route_until > until
        assert _stamp(scope, tenant) == before
        ledger.release_outbox_batch(tenant, (event_id,), owner)
        assert _stamp(scope, tenant) != before


def test_revision_catches_insert_same_count_update_tenant_move_and_delete(
    connection_factory,
    tenant,
):
    scope = RuntimeDatabaseScope(connection_factory)
    other = str(tenant) + "-other"
    initial = _stamp(scope, tenant)
    untouched = _stamp(scope, other)
    with connection_factory() as connection:
        connection.execute("INSERT INTO objects.registry_versions VALUES (%s,1)", (str(tenant),))
    inserted = _stamp(scope, tenant)
    assert inserted != initial
    assert _stamp(scope, other) == untouched
    with connection_factory() as connection:
        connection.execute(
            "UPDATE objects.registry_versions SET last_object_version=1 WHERE tenant_id=%s",
            (str(tenant),),
        )
    updated = _stamp(scope, tenant)
    assert updated != inserted
    with connection_factory() as connection:
        connection.execute(
            "UPDATE objects.registry_versions SET tenant_id=%s WHERE tenant_id=%s",
            (other, str(tenant)),
        )
    assert _stamp(scope, tenant) != updated
    moved = _stamp(scope, other)
    assert moved != untouched
    with connection_factory() as connection:
        connection.execute("DELETE FROM objects.registry_versions WHERE tenant_id=%s", (other,))
    assert _stamp(scope, other) != moved


def test_uncommitted_and_rolled_back_mutations_do_not_escape_but_late_commit_does(
    connection_factory,
    tenant,
):
    scope = RuntimeDatabaseScope(connection_factory)
    initial = _stamp(scope, tenant)
    connection = connection_factory()
    try:
        connection.execute("INSERT INTO objects.registry_versions VALUES (%s,1)", (str(tenant),))
        assert _stamp(scope, tenant) == initial
        connection.rollback()
        assert _stamp(scope, tenant) == initial
        connection.execute("INSERT INTO objects.registry_versions VALUES (%s,1)", (str(tenant),))
        # Freeze the old view before the already-running writer commits.
        with scope.publication(repeatable_read=True):
            assert scope.canonical_read_stamp(str(tenant)) == initial
            connection.commit()
            assert scope.canonical_read_stamp(str(tenant)) == initial
        assert _stamp(scope, tenant) != initial
    finally:
        connection.close()


def test_savepoint_rollback_restores_revision_and_invalidates_handoff(
    connection_factory,
    tenant,
):
    scope = RuntimeDatabaseScope(connection_factory)
    with scope.publication(repeatable_read=True):
        initial = scope.canonical_read_stamp(str(tenant))
        token = scope.publication_token
        with (
            pytest.raises(RuntimeError, match="rollback mutation"),
            scope.connect() as connection,
        ):
            connection.execute(
                "INSERT INTO objects.registry_versions VALUES (%s,1)", (str(tenant),)
            )
            assert scope.canonical_read_stamp(str(tenant)) != initial
            raise RuntimeError("rollback mutation")
        assert scope.publication_token is not token
        assert scope.canonical_read_stamp(str(tenant)) == initial
    assert _stamp(scope, tenant) == initial


def test_late_commit_below_newer_transaction_id_changes_visible_stamp(connection_factory, tenant):
    scope = RuntimeDatabaseScope(connection_factory)
    with connection_factory() as first, connection_factory() as second:
        second.execute("SET LOCAL statement_timeout='1s'")
        first.execute("INSERT INTO objects.registry_versions VALUES (%s,1)", (str(tenant),))
        older = first.execute("SELECT txid_current()").fetchone()[0]
        second.execute("INSERT INTO objects.binding_sequences VALUES (%s,1)", (str(tenant),))
        newer = second.execute("SELECT txid_current()").fetchone()[0]
        second.commit()
        assert older < newer
        baseline = _stamp(scope, tenant)
        first.commit()
    assert _stamp(scope, tenant) != baseline
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT max(transaction_id) FROM semantic_runs.canonical_read_versions "
            "WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone() == (newer,)


def test_later_mutations_in_one_transaction_change_its_single_marker(connection_factory, tenant):
    scope = RuntimeDatabaseScope(connection_factory)
    with scope.publication(repeatable_read=True):
        initial = scope.canonical_read_stamp(str(tenant))
        with scope.connect() as connection:
            connection.execute(
                "INSERT INTO objects.registry_versions VALUES (%s,1)", (str(tenant),)
            )
        first = scope.canonical_read_stamp(str(tenant))
        assert first != initial
        with scope.connect() as connection:
            connection.execute(
                "INSERT INTO objects.binding_sequences VALUES (%s,1)", (str(tenant),)
            )
            assert connection.execute(
                "SELECT count(*),sum(revision) FROM semantic_runs.canonical_read_versions "
                "WHERE tenant_id=%s",
                (str(tenant),),
            ).fetchone() == (1, 2)
        assert scope.canonical_read_stamp(str(tenant)) != first


def test_truncate_invalidates_other_tenants_and_replication_role_cannot_bypass_updates(
    connection_factory,
    tenant,
):
    scope = RuntimeDatabaseScope(connection_factory)
    other = str(tenant) + "-other"
    initial = _stamp(scope, tenant)
    with connection_factory() as connection:
        connection.execute("SET LOCAL session_replication_role=replica")
        connection.execute("INSERT INTO objects.registry_versions VALUES (%s,1)", (str(tenant),))
    assert _stamp(scope, tenant) != initial
    other_initial = _stamp(scope, other)
    with connection_factory() as connection:
        connection.execute("TRUNCATE objects.registry_versions")
    assert _stamp(scope, other) != other_initial


def test_current_rights_revoke_restore_and_backdating_change_revisions(
    connection_factory,
    tenant,
):
    scope = RuntimeDatabaseScope(connection_factory)
    ledger = EvidenceLedger(connection_factory)
    evidence = commit_evidence(
        ledger, tenant, source="revision-rights", item="1", content="Mill capacity is 12 tph."
    )
    viewer = principal(tenant)
    ids = (evidence.evidence_id,)
    assert ledger.visible_ids(tenant, ids, viewer) == frozenset(ids)
    before = _stamp(scope, tenant)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['engineering'],"
            "source_updated_at='2000-01-01' WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(evidence.evidence_id)),
        )
    assert _stamp(scope, tenant) != before
    assert ledger.visible_ids(tenant, ids, viewer) == frozenset()
    revoked = _stamp(scope, tenant)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(evidence.evidence_id)),
        )
    assert _stamp(scope, tenant) != revoked
    assert ledger.visible_ids(tenant, ids, viewer) == frozenset(ids)


def test_unscoped_table_mutation_invalidates_every_tenant(connection_factory, tenant):
    scope = RuntimeDatabaseScope(connection_factory)
    with connection_factory() as connection:
        connection.execute("CREATE TABLE memory.unscoped_fixture (value integer)")
        for operation, referencing in (
            ("insert", "REFERENCING NEW TABLE AS changed_rows"),
            ("delete", "REFERENCING OLD TABLE AS previous_rows"),
            ("update", "REFERENCING OLD TABLE AS previous_rows NEW TABLE AS changed_rows"),
            ("truncate", ""),
        ):
            connection.execute(
                f"CREATE TRIGGER canonical_read_revision_{operation} AFTER {operation} "
                f"ON memory.unscoped_fixture {referencing} FOR EACH STATEMENT "
                "EXECUTE FUNCTION semantic_runs.bump_canonical_read_version('global')"
            )
            connection.execute(
                f"ALTER TABLE memory.unscoped_fixture ENABLE ALWAYS TRIGGER "
                f"canonical_read_revision_{operation}"
            )
    before = _stamp(scope, tenant)
    with connection_factory() as connection:
        connection.execute("INSERT INTO memory.unscoped_fixture VALUES (1)")
    assert _stamp(scope, tenant) != before


def test_independent_writers_keep_canonical_lock_order_without_shared_marker_lock(
    connection_factory,
    tenant,
):
    scope = RuntimeDatabaseScope(connection_factory)
    with connection_factory() as connection:
        connection.execute("INSERT INTO objects.registry_versions VALUES (%s,1)", (str(tenant),))
        connection.execute("INSERT INTO objects.binding_sequences VALUES (%s,1)", (str(tenant),))
    initial = _stamp(scope, tenant)
    second_started, second_finished = threading.Event(), threading.Event()
    with connection_factory() as first, connection_factory() as second:
        for connection in (first, second):
            connection.execute("SET LOCAL statement_timeout='3s'")
            connection.execute("SET LOCAL deadlock_timeout='50ms'")
        first.execute(
            "UPDATE objects.registry_versions SET last_object_version=2 WHERE tenant_id=%s",
            (str(tenant),),
        )

        def write_second():
            second_started.set()
            second.execute(
                "UPDATE objects.binding_sequences SET last_binding_sequence=2 WHERE tenant_id=%s",
                (str(tenant),),
            )
            second.commit()
            second_finished.set()

        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(write_second)
            assert second_started.wait(1)
            # With a shared epoch row the second writer holds binding_sequences while
            # waiting for the first writer's epoch. Detect that precise wait before
            # the first writer needs binding_sequences, exposing the real lock cycle.
            deadline = time.monotonic() + 1
            with connection_factory() as observer:
                while not second_finished.is_set() and time.monotonic() < deadline:
                    wait = observer.execute(
                        "SELECT wait_event_type FROM pg_stat_activity WHERE pid=%s",
                        (second.info.backend_pid,),
                    ).fetchone()
                    if wait == ("Lock",):
                        break
                    time.sleep(0.005)
            first.execute(
                "UPDATE objects.binding_sequences SET last_binding_sequence=3 WHERE tenant_id=%s",
                (str(tenant),),
            )
            first.commit()
            future.result(timeout=4)
    assert second_finished.is_set()
    assert _stamp(scope, tenant) != initial
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT last_object_version,last_binding_sequence FROM objects.registry_versions "
            "JOIN objects.binding_sequences USING (tenant_id) WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone() == (2, 3)
        assert (
            connection.execute(
                "SELECT count(*) FROM semantic_runs.canonical_read_versions WHERE tenant_id=%s",
                (str(tenant),),
            ).fetchone()[0]
            >= 3
        )


def test_committed_markers_reject_direct_compensating_writes_and_restore_guard(
    connection_factory,
    tenant,
):
    scope = RuntimeDatabaseScope(connection_factory)
    with connection_factory() as connection:
        connection.execute("INSERT INTO objects.registry_versions VALUES (%s,1)", (str(tenant),))
    initial = _stamp(scope, tenant)
    for statement in (
        "UPDATE semantic_runs.canonical_read_versions SET revision=revision",
        "DELETE FROM semantic_runs.canonical_read_versions",
        "TRUNCATE semantic_runs.canonical_read_versions",
        "INSERT INTO semantic_runs.canonical_read_versions "
        "(tenant_id,transaction_id,revision) VALUES ('unowned',1,1)",
    ):
        with (
            pytest.raises(psycopg.errors.RaiseException, match="maintained only"),
            connection_factory() as connection,
        ):
            connection.execute(statement)
        assert _stamp(scope, tenant) == initial
    with connection_factory() as connection:
        connection.execute(
            "ALTER TABLE semantic_runs.canonical_read_versions "
            "DISABLE TRIGGER canonical_read_marker_immutable"
        )
    with pytest.raises(RuntimeError, match="marker protection is not current"):
        _stamp(scope, tenant)
    with connection_factory() as connection:
        connection.execute(
            "ALTER TABLE semantic_runs.canonical_read_versions "
            "ENABLE ALWAYS TRIGGER canonical_read_marker_immutable"
        )
    assert _stamp(scope, tenant)


def test_new_tables_disabled_triggers_and_replaced_helper_fail_closed_then_recover(
    connection_factory,
    tenant,
):
    scope = RuntimeDatabaseScope(connection_factory)
    assert _stamp(scope, tenant)
    with connection_factory() as connection:
        original = connection.execute(
            "SELECT pg_get_functiondef('semantic_runs.bump_canonical_read_version()'::regprocedure)"
        ).fetchone()[0]
        original_trigger = connection.execute(
            "SELECT pg_get_triggerdef(oid) FROM pg_trigger WHERE "
            "tgrelid='objects.registry_versions'::regclass "
            "AND tgname='canonical_read_revision_update'"
        ).fetchone()[0]
        connection.execute("CREATE TABLE memory.untracked_read_fixture (tenant_id text)")
    with pytest.raises(RuntimeError, match=r"coverage.*memory\.untracked_read_fixture"):
        _stamp(scope, tenant)
    with connection_factory() as connection:
        connection.execute("DROP TABLE memory.untracked_read_fixture")
        connection.execute(
            "ALTER TABLE objects.registry_versions DISABLE TRIGGER canonical_read_revision_update"
        )
    with pytest.raises(RuntimeError, match=r"coverage.*objects\.registry_versions"):
        _stamp(scope, tenant)
    with connection_factory() as connection:
        connection.execute(
            "ALTER TABLE objects.registry_versions ENABLE ALWAYS TRIGGER "
            "canonical_read_revision_update"
        )
    assert _stamp(scope, tenant)
    with connection_factory() as connection:
        connection.execute(
            "CREATE OR REPLACE TRIGGER canonical_read_revision_update AFTER UPDATE "
            "ON objects.registry_versions REFERENCING OLD TABLE AS previous_rows "
            "NEW TABLE AS changed_rows FOR EACH STATEMENT WHEN (false) "
            "EXECUTE FUNCTION semantic_runs.bump_canonical_read_version('tenant')"
        )
        connection.execute(
            "ALTER TABLE objects.registry_versions ENABLE ALWAYS TRIGGER "
            "canonical_read_revision_update"
        )
    with pytest.raises(RuntimeError, match=r"coverage.*objects\.registry_versions"):
        _stamp(scope, tenant)
    with connection_factory() as connection:
        connection.execute(original_trigger.replace("CREATE TRIGGER", "CREATE OR REPLACE TRIGGER"))
        connection.execute(
            "ALTER TABLE objects.registry_versions ENABLE ALWAYS TRIGGER "
            "canonical_read_revision_update"
        )
    assert _stamp(scope, tenant)
    with connection_factory() as connection:
        connection.execute(
            "CREATE OR REPLACE FUNCTION semantic_runs.bump_canonical_read_version() "
            "RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN NULL; END $$"
        )
    with pytest.raises(RuntimeError, match="migration/function is not current"):
        _stamp(scope, tenant)
    with connection_factory() as connection:
        connection.execute(original)
    assert _stamp(scope, tenant)


def test_function_definition_change_invalidates_without_scanning_data(
    connection_factory,
    tenant,
    monkeypatch,
):
    scope = RuntimeDatabaseScope(connection_factory)
    initial = _stamp(scope, tenant)
    with connection_factory() as connection:
        connection.execute(
            "CREATE FUNCTION objects.read_definition_fixture() RETURNS integer LANGUAGE sql "
            "AS $$ SELECT 1 $$"
        )
    defined = _stamp(scope, tenant)
    assert defined != initial
    with connection_factory() as connection:
        connection.execute(
            "CREATE OR REPLACE FUNCTION objects.read_definition_fixture() RETURNS integer "
            "LANGUAGE sql AS $$ SELECT 2 $$"
        )
    statements = []
    execute = psycopg.Connection.execute

    def observe(connection, query, *args, **kwargs):
        statements.append(str(query))
        return execute(connection, query, *args, **kwargs)

    monkeypatch.setattr(psycopg.Connection, "execute", observe)
    assert _stamp(scope, tenant) != defined
    assert sum("FROM semantic_runs.canonical_read_versions" in s for s in statements) == 1
    assert not any("string_agg" in s or "FROM evidence.items" in s for s in statements)


def test_stored_evidence_vectors_preserve_parse_and_rank(connection_factory, tenant):
    ledger = EvidenceLedger(connection_factory)
    for ordinal, content in enumerate(
        (
            "Kiln A heats clinker; Mill B grinds cement.",
            "Clinker clinker: STR-4080, cafés and naïve inputs.",
            '中文 words—emoji 🧱; "quoted" lines\nnew text',
        )
    ):
        evidence = commit_evidence(
            ledger,
            tenant,
            source="stored-vector",
            item=str(ordinal),
            content=content,
        )
        with connection_factory() as connection:
            row = connection.execute(
                "SELECT content_search_document=to_tsvector('simple',content), "
                "ts_rank_cd(content_search_document,"
                "websearch_to_tsquery('simple','clinker OR words'))"
                "=ts_rank_cd(to_tsvector('simple',content),"
                "websearch_to_tsquery('simple','clinker OR words')) "
                "FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(evidence.evidence_id)),
            ).fetchone()
        assert row == (True, True)
    # Bind the known trigger body to the version installed by this migration.
    with connection_factory() as connection:
        body = connection.execute(
            "SELECT prosrc FROM pg_proc WHERE oid="
            "'semantic_runs.bump_canonical_read_version()'::regprocedure"
        ).fetchone()[0]
    assert hashlib.sha256(body.encode()).hexdigest() == (
        "4910745869afc64aad8f5d358232725bf2b810c3325a5288b661a4627794d905"
    )
