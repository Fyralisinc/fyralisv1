"""Bound explicit watch SQL without changing registration/publication race semantics."""

from contextlib import contextmanager

import psycopg
import pytest
from psycopg.types.json import Jsonb

from fyralis.answering import GapWatch, PostgresGoalGapStore
from fyralis.answering.goal_gap_types import GoalGapConflict
from fyralis.app.goal_gap_worker import GoalGapChangeRouter
from fyralis.foundation import PrincipalId, TenantId
from tests.goals.test_goal_gap_store import gap as gap
from tests.goals.test_goal_store import scenario as scenario


@contextmanager
def counted_store(connection_factory):
    """Observe actual psycopg execute calls, including inside borrowed transactions."""
    statements = []

    class Cursor(psycopg.Cursor):
        def execute(self, query, params=None, **kwargs):
            statements.append(" ".join(str(query).split()))
            return super().execute(query, params, **kwargs)

    with connection_factory() as connection, connection.transaction():
        connection.cursor_factory = Cursor

        @contextmanager
        def borrowed():
            yield connection

        yield PostgresGoalGapStore(borrowed), GoalGapChangeRouter(borrowed), statements


def watch_inserts(statements):
    return [
        statement
        for statement in statements
        if statement.startswith("INSERT INTO semantic_runs.goal_gap_watches")
    ]


def watch_rows(connection_factory, view_id):
    with connection_factory() as connection:
        return set(
            connection.execute(
                "SELECT kind,key FROM semantic_runs.goal_gap_watches WHERE view_id=%s",
                (view_id,),
            ).fetchall()
        )


def insert_change(connection, goal, key, watches, *, evidence_ids=None):
    return connection.execute(
        """INSERT INTO semantic_runs.goal_gap_changes
        (tenant_id,producer_key,watch_keys,evidence_ids,dispatched)
        VALUES (%s,%s,%s,%s,true) RETURNING change_id""",
        (
            str(goal.tenant_id),
            key,
            Jsonb([watch.model_dump(mode="json") for watch in watches]),
            list(goal.supporting_evidence_ids if evidence_ids is None else evidence_ids),
        ),
    ).fetchone()[0]


@pytest.mark.parametrize("watch_count", [1, 2134])
def test_bulk_watch_publication_current_saved_replay_and_rollback(
    gap, connection_factory, watch_count
):
    store, goal, principal, freeze, _ = gap
    refresh, lease, frozen, released = freeze()
    old = GapWatch(kind="source", key="old assessment dependency")
    store.add_watches(principal, lease.view_id, (old,))
    before = watch_rows(connection_factory, lease.view_id)
    kinds = ("source", "state_entry", "object", "investigation")
    # These are dependency keys, not a claim of 2,134 semantic source inputs.
    watches = (
        *(
            GapWatch(kind=kinds[index % len(kinds)], key=f"dependency:{index}:[], ü")
            for index in range(watch_count)
        ),
        GapWatch(kind="evidence", key=str(goal.supporting_evidence_ids[0])),
    )
    inquiries = tuple(GapWatch(kind="investigation", key=f"inquiry-{n}") for n in range(3))

    # Wrong released snapshot remains actionable: the exact original release can retry.
    wrong = released.model_copy(
        update={
            "answer": released.answer.model_copy(
                update={
                    "snapshot": released.answer.snapshot.model_copy(update={"scope_id": "wrong"})
                }
            )
        }
    )
    with pytest.raises(GoalGapConflict, match="does not match the frozen request"):
        store.publish(principal, lease, wrong, watches=watches)

    def publish(transactional, router, statements):
        start = len(statements)
        transactional.add_watches(
            principal,
            lease.view_id,
            (*watches, *watches),
            change_snapshot=frozen.change_snapshot,
        )
        first = watch_inserts(statements[start:])
        assert len(first) == 2 and "unnest(" in first[0]
        assert router.deliver(principal, view_id=lease.view_id) == (0, 0)
        assert not router.has_pending_deliveries(principal, lease.view_id)
        start = len(statements)
        assessment = transactional.publish(principal, lease, released, watches=watches)
        replacement = watch_inserts(statements[start:])
        assert len(replacement) == 2 and "unnest(" in replacement[0]
        start = len(statements)
        transactional.add_watches(
            principal, lease.view_id, inquiries, change_snapshot=frozen.change_snapshot
        )
        assert len(watch_inserts(statements[start:])) == 1
        return assessment

    with (
        pytest.raises(RuntimeError, match="after all watch phases"),
        counted_store(connection_factory) as (transactional, router, statements),
    ):
        publish(transactional, router, statements)
        raise RuntimeError("after all watch phases")
    assert watch_rows(connection_factory, lease.view_id) == before
    assert store.history(principal, goal.goal_id).assessments == ()
    assert store.get_refresh(principal, refresh.refresh_id).status == "running"
    assert store.get_view(principal, goal.version_id).latest_assessment_id is None

    with counted_store(connection_factory) as (transactional, router, statements):
        assessment = publish(transactional, router, statements)
        assert len(watch_inserts(statements)) == 5
        assert assessment.outcome == "published"
    expected = (before - {(old.kind, old.key)}) | {
        (watch.kind, watch.key) for watch in (*watches, *inquiries)
    }
    assert watch_rows(connection_factory, lease.view_id) == expected
    current = store.get_view(principal, goal.version_id)
    assert current.latest_assessment_id == assessment.assessment_id
    assert current.completed_generation == current.requested_generation == 1
    assert store.get_assessment(principal, assessment.assessment_id) == assessment
    assert store.history(principal, goal.goal_id).assessments == (assessment,)

    # A fresh read-only connection proves exact durable replay does not register again.
    def read_only():
        connection = connection_factory()
        connection.execute("SET default_transaction_read_only=on")
        connection.commit()
        return connection

    with counted_store(read_only) as (replaying, _, statements):
        assert replaying.publish(principal, lease, released, watches=watches) == assessment
        assert watch_inserts(statements) == []
    with pytest.raises(GoalGapConflict, match="replay changed"):
        store.publish(principal, lease, released, watches=(*watches, old))


def test_bulk_watch_conflicts_catch_up_only_newly_inserted_keys(gap, connection_factory):
    store, goal, principal, freeze, _ = gap
    _, lease, frozen, _ = freeze()
    existing = GapWatch(kind="source", key="already watched")
    added = GapWatch(kind="source", key="newly watched")
    store.add_watches(principal, lease.view_id, (existing,))
    with connection_factory() as connection:
        old_change = insert_change(connection, goal, "existing-only", (existing,))
        new_change = insert_change(connection, goal, "new-only", (added,))
    with counted_store(connection_factory) as (transactional, _, statements):
        transactional.add_watches(
            principal, lease.view_id, (existing, existing), change_snapshot=frozen.change_snapshot
        )
        assert len(watch_inserts(statements)) == 1
        assert not any("SHOW transaction_isolation" in statement for statement in statements)
        assert not any("c.change_id" in statement for statement in statements)
        transactional.add_watches(
            principal,
            lease.view_id,
            (existing, added, added),
            change_snapshot=frozen.change_snapshot,
        )
    with connection_factory() as connection:
        delivered = connection.execute(
            "SELECT change_id FROM semantic_runs.goal_gap_deliveries WHERE view_id=%s",
            (lease.view_id,),
        ).fetchall()
    assert delivered == [(new_change,)] and old_change != new_change


def test_bulk_watch_catches_late_lower_and_out_of_order_snapshot_commits(gap, connection_factory):
    store, goal, principal, freeze, _ = gap
    late_watch = GapWatch(kind="source", key="late low change")
    early_watch = GapWatch(kind="source", key="early high change")
    with connection_factory() as late:
        low = insert_change(late, goal, "open-at-snapshot", (late_watch,))
        _, lease, frozen, _ = freeze()
        with connection_factory() as early:
            high = insert_change(early, goal, "committed-after-snapshot", (early_watch,))
        assert low < high
    filler = tuple(GapWatch(kind="source", key=f"unrelated-{n}") for n in range(2134))
    with counted_store(connection_factory) as (transactional, router, statements):
        transactional.add_watches(
            principal,
            lease.view_id,
            (*filler, late_watch, early_watch),
            change_snapshot=frozen.change_snapshot,
        )
        assert len(watch_inserts(statements)) == 1
        assert router.deliver(principal, view_id=lease.view_id) == (2, 1)
        assert router.deliver(principal, view_id=lease.view_id) == (0, 0)
    assert store.get_view(principal, goal.version_id).requested_generation == 2


@pytest.mark.parametrize("changes", [1024, 1025])
def test_bulk_watch_catchup_limit_preserves_atomic_registration(gap, connection_factory, changes):
    store, goal, principal, freeze, _ = gap
    _, lease, frozen, _ = freeze()
    watch = GapWatch(kind="source", key="catch-up limit")
    before = watch_rows(connection_factory, lease.view_id)
    with connection_factory() as connection:
        connection.execute(
            """INSERT INTO semantic_runs.goal_gap_changes
            (tenant_id,producer_key,watch_keys,evidence_ids,dispatched)
            SELECT %s,'limit-'||n,%s,%s,true FROM generate_series(1,%s) n""",
            (
                str(goal.tenant_id),
                Jsonb([watch.model_dump(mode="json")]),
                list(goal.supporting_evidence_ids),
                changes,
            ),
        )
    if changes > 1024:
        with pytest.raises(GoalGapConflict, match="catch-up exceeded budget"):
            store.add_watches(
                principal, lease.view_id, (watch,), change_snapshot=frozen.change_snapshot
            )
        assert watch_rows(connection_factory, lease.view_id) == before
    else:
        store.add_watches(
            principal, lease.view_id, (watch,), change_snapshot=frozen.change_snapshot
        )
        assert (watch.kind, watch.key) in watch_rows(connection_factory, lease.view_id)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_gap_deliveries WHERE view_id=%s",
            (lease.view_id,),
        ).fetchone() == ((0 if changes > 1024 else 1024),)


@pytest.mark.parametrize("invalid", ["snapshot", "isolation"])
def test_bulk_watch_invalid_snapshot_or_isolation_rolls_back_then_corrects(
    gap, connection_factory, invalid
):
    store, _, principal, freeze, _ = gap
    _, lease, frozen, _ = freeze()
    watch = GapWatch(kind="source", key="correction")
    before = watch_rows(connection_factory, lease.view_id)
    with (
        pytest.raises(psycopg.Error if invalid == "snapshot" else GoalGapConflict),
        connection_factory() as connection,
        connection.transaction(),
    ):
        if invalid == "isolation":
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")

        @contextmanager
        def borrowed():
            yield connection

        PostgresGoalGapStore(borrowed).add_watches(
            principal,
            lease.view_id,
            (watch,),
            change_snapshot=("not-a-snapshot" if invalid == "snapshot" else frozen.change_snapshot),
        )
    assert watch_rows(connection_factory, lease.view_id) == before
    store.add_watches(principal, lease.view_id, (watch,), change_snapshot=frozen.change_snapshot)
    assert watch_rows(connection_factory, lease.view_id) == before | {(watch.kind, watch.key)}


def test_bulk_watch_document_source_keys_preserve_scoped_delivery(gap, connection_factory):
    from fyralis.connectors import normalize_document
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    store, goal, principal, _, _ = gap
    reader_view = store.ensure_view(principal, goal)
    denied = principal.model_copy(update={"principal_id": PrincipalId("not-document-reader")})
    denied_view = store.ensure_view(denied, goal)
    document = (
        _ledger(connection_factory, goal.tenant_id)
        .append_document_revision(
            normalize_document(
                _occurrence(goal.tenant_id, _entitlement(str(principal.principal_id)))
            ),
            "watch-document",
        )
        .inserted_evidence[0]
    )
    watch = GapWatch(kind="evidence", key=str(document.evidence_id))
    snapshot = store.capture_change_snapshot()
    # Document sections can use distinct native item keys; derive those exact item keys.
    with connection_factory() as connection:
        items = connection.execute(
            """SELECT 'item:'||jsonb_build_array(source_instance_id,source_item_key)::text
            FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s""",
            (str(goal.tenant_id), str(document.evidence_id)),
        ).fetchall()
    expected = {("source", key) for (key,) in items} | {
        ("source", 'document:["knowledge-docs", "annual-plan"]')
    }
    for reader, view in ((principal, reader_view), (denied, denied_view)):
        store.add_watches(reader, view.view_id, (watch, watch), change_snapshot=snapshot)
        assert expected <= watch_rows(connection_factory, view.view_id)
    for other in (
        denied,
        principal.model_copy(update={"tenant_id": TenantId("other-tenant")}),
    ):
        with pytest.raises(GoalGapConflict, match="unavailable in this scope"):
            store.add_watches(
                other, reader_view.view_id, (GapWatch(kind="source", key="forbidden"),)
            )
    source_watch = GapWatch(kind="source", key='document:["knowledge-docs", "annual-plan"]')
    with connection_factory() as connection:
        insert_change(
            connection,
            goal,
            "document-revision",
            (source_watch,),
            evidence_ids=[document.evidence_id],
        )
    for reader, view, affected in ((principal, reader_view, 1), (denied, denied_view, 0)):
        before = store.get_view(reader, goal.version_id).requested_generation
        # The change was already dispatched; registration's source RETURNING catches it.
        with connection_factory() as connection:
            connection.execute(
                "DELETE FROM semantic_runs.goal_gap_watches WHERE view_id=%s AND kind='source' "
                "AND key=%s",
                (view.view_id, source_watch.key),
            )
        store.add_watches(reader, view.view_id, (watch,), change_snapshot=snapshot)
        assert GoalGapChangeRouter(connection_factory).deliver(reader, view_id=view.view_id) == (
            1,
            affected,
        )
        assert store.get_view(reader, goal.version_id).requested_generation == before + affected
