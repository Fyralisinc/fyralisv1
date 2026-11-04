import json
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

import pytest
from psycopg.types.json import Jsonb

from fyralis.answering import PostgresGoalGapStore
from fyralis.app.goal_gap_worker import GoalGapChangeRouter, GoalGapWorker, GoalGapWorkerDenied
from fyralis.foundation import FrozenClock
from tests.goals.test_goal_gap_store import gap as gap
from tests.goals.test_goal_store import scenario as scenario
from tests.retrieval.conftest import bind_objects, commit_evidence


def drain(router, principal):
    for _ in range(20):
        if not router.dispatch(principal.tenant_id, limit=1024):
            break
    while router.deliver(principal, limit=1024)[0]:
        pass


def insert_change(conn, goal, key):
    return conn.execute(
        """INSERT INTO semantic_runs.goal_gap_changes
           (tenant_id,producer_key,watch_keys,evidence_ids) VALUES (%s,%s,%s,%s)
           RETURNING change_id""",
        (
            str(goal.tenant_id),
            key,
            Jsonb([{"kind": "goal", "key": goal.goal_id}]),
            list(goal.supporting_evidence_ids),
        ),
    ).fetchone()[0]


def test_worker_default_deny_and_idle_does_not_call_model(gap, connection_factory, instant):
    store, goal, principal, freeze, _ = gap

    class Service:
        calls = 0

        def request_automatic_refresh(self, principal, goal_id, command):
            assert goal_id == goal.goal_id
            return store.enqueue(principal, goal, command)

        def run_refresh(self, principal, refresh_id):
            refresh = store.get_refresh(principal, refresh_id)
            _, lease, _, released = freeze(refresh.command_id)
            self.calls += 1
            return store.publish(principal, lease, released, watches=())

    service = Service()
    with pytest.raises(GoalGapWorkerDenied):
        GoalGapWorker(connection_factory, service).run_once(principal)
    worker = GoalGapWorker(
        connection_factory, service, authorizer=lambda _: True, clock=FrozenClock(instant)
    )
    first = worker.run_once(principal)
    assert first.processed == service.calls == 1
    second = worker.run_once(principal)
    assert second.processed == 0 and service.calls == 1
    with connection_factory() as conn:
        conn.execute(
            "UPDATE semantic_runs.goal_gap_views SET next_due_at=%s",
            (instant + timedelta(hours=1),),
        )
    later = GoalGapWorker(
        connection_factory,
        service,
        authorizer=lambda _: True,
        clock=FrozenClock(instant + timedelta(hours=2)),
    )
    assert later.run_once(principal).processed == 1
    assert service.calls == 2
    assert later.run_once(principal).processed == 0


def test_unexpected_bound_evidence_dirties_only_authorized_scope(gap, connection_factory):
    store, goal, private, _, scenario = gap
    public = private.model_copy(update={"compartments": frozenset()})
    store.ensure_view(private, goal)
    public_view = store.ensure_view(public, goal)
    router = GoalGapChangeRouter(connection_factory)
    drain(router, private)
    drain(router, public)
    before = store.get_view(public, goal.version_id).requested_generation
    private_before = store.get_view(private, goal.version_id).requested_generation
    registry, ledger = scenario[8:10]
    owner = registry.get(goal.tenant_id, goal.owner_object_id, private)
    project = registry.get(goal.tenant_id, goal.grounded_object_ids[1], private)
    source = commit_evidence(
        ledger,
        goal.tenant_id,
        source="new-blocker",
        item="private",
        content="Rook cannot launch Atlas until procurement approves.",
        compartments=frozenset({"private"}),
    )
    bind_objects(registry, source, (owner, project), private)
    drain(router, private)
    drain(router, public)
    assert store.get_view(public, goal.version_id).requested_generation == before
    assert store.get_view(private, goal.version_id).requested_generation > private_before
    with connection_factory() as conn:
        assert (
            conn.execute(
                "SELECT count(*) FROM semantic_runs.goal_gap_deliveries WHERE view_id=%s "
                "AND acknowledged AND affected=false",
                (public_view.view_id,),
            ).fetchone()[0]
            > 0
        )
    source = commit_evidence(
        ledger,
        goal.tenant_id,
        source="new-blocker",
        item="public",
        content="Rook cannot launch Atlas until procurement approves.",
    )
    bind_objects(registry, source, (owner, project), private)
    drain(router, public)
    assert store.get_view(public, goal.version_id).requested_generation > before


def test_late_lower_allocated_change_is_not_lost(gap, connection_factory):
    store, goal, principal, _, _ = gap
    store.ensure_view(principal, goal)
    router = GoalGapChangeRouter(connection_factory)
    drain(router, principal)
    with connection_factory() as late:
        low = insert_change(late, goal, "late-lower")
        with connection_factory() as early:
            high = insert_change(early, goal, "early-higher")
        assert low < high
        drain(router, principal)
        before = store.get_view(principal, goal.version_id).requested_generation
    drain(router, principal)
    assert store.get_view(principal, goal.version_id).requested_generation == before + 1
    assert router.deliver(principal) == (0, 0)


def test_delivery_ack_and_invalidation_rollback_together(gap, connection_factory):
    store, goal, principal, _, _ = gap
    store.ensure_view(principal, goal)
    router = GoalGapChangeRouter(connection_factory)
    drain(router, principal)
    with connection_factory() as conn:
        change = insert_change(conn, goal, "rollback")
    router.dispatch(goal.tenant_id)
    before = store.get_view(principal, goal.version_id).requested_generation
    with (
        pytest.raises(RuntimeError, match="crash"),
        connection_factory() as conn,
        conn.transaction(),
    ):

        @contextmanager
        def borrowed():
            yield conn

        assert GoalGapChangeRouter(borrowed).deliver(principal) == (1, 1)
        raise RuntimeError("crash")
    assert store.get_view(principal, goal.version_id).requested_generation == before
    with connection_factory() as conn:
        assert conn.execute(
            "SELECT acknowledged FROM semantic_runs.goal_gap_deliveries WHERE change_id=%s",
            (change,),
        ).fetchone() == (False,)
    assert router.deliver(principal) == (1, 1)


def test_bounded_fanout_resumes_exact_remaining_views(gap, connection_factory):
    store, goal, principal, _, _ = gap
    viewers = [principal.model_copy(update={"policy_version": i}) for i in range(1, 6)]
    for viewer in viewers:
        store.ensure_view(viewer, goal)
    router = GoalGapChangeRouter(connection_factory)
    for viewer in viewers:
        drain(router, viewer)
    with connection_factory() as conn:
        change = insert_change(conn, goal, "fanout")
    assert router.dispatch(goal.tenant_id, limit=1, fanout_limit=2) == 1
    with connection_factory() as conn:
        assert conn.execute(
            "SELECT count(*) FROM semantic_runs.goal_gap_deliveries WHERE change_id=%s", (change,)
        ).fetchone() == (2,)
    router.dispatch(goal.tenant_id, limit=1, fanout_limit=2)
    router.dispatch(goal.tenant_id, limit=1, fanout_limit=2)
    with connection_factory() as conn:
        assert conn.execute(
            "SELECT count(*) FROM semantic_runs.goal_gap_deliveries WHERE change_id=%s", (change,)
        ).fetchone() == (5,)
        assert conn.execute(
            "SELECT dispatched FROM semantic_runs.goal_gap_changes WHERE change_id=%s", (change,)
        ).fetchone() == (True,)


def test_pending_query_uses_index_after_acknowledged_history(gap, connection_factory):
    _, goal, _, _, _ = gap
    with connection_factory() as conn:
        conn.execute("UPDATE semantic_runs.goal_gap_changes SET dispatched=true")
        conn.execute(
            """INSERT INTO semantic_runs.goal_gap_changes
            (tenant_id,producer_key,watch_keys,dispatched)
            SELECT %s,'historical-'||n,'[]'::jsonb,true FROM generate_series(1,1024) n""",
            (str(goal.tenant_id),),
        )
        insert_change(conn, goal, "pending-plan")
        conn.execute("ANALYZE semantic_runs.goal_gap_changes")
        plan = conn.execute(
            "EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) SELECT change_id "
            "FROM semantic_runs.goal_gap_changes WHERE tenant_id=%s AND NOT dispatched "
            "ORDER BY change_id LIMIT 16",
            (str(goal.tenant_id),),
        ).fetchone()[0]
    assert "goal_gap_changes_pending_idx" in json.dumps(plan)
    assert plan[0]["Plan"]["Actual Rows"] == 1
    output = Path("artifacts/goal-gap-storage-20260916-01")
    output.mkdir(parents=True, exist_ok=True)
    (output / "pending-queue-plan.json").write_text(json.dumps(plan, indent=2) + "\n")


def test_denied_bootstrap_prefix_cannot_starve_later_goal(gap, connection_factory, instant):
    from fyralis.app.goal_gaps import GoalGapDenied
    from fyralis.foundation import RunId

    store, goal, principal, _, scenario = gap
    tenant, _, _, _, goals, run, op, *_ = scenario
    run("earlier-goal")
    goals.apply(
        tenant,
        RunId("earlier-goal"),
        principal,
        (op(goal_id="a-denied"),),
        expected_publication_sequence=goal.publication_sequence,
    )

    class Service:
        def request_automatic_refresh(self, principal, goal_id, command):
            if goal_id != goal.goal_id:
                raise GoalGapDenied("Denied")
            return store.enqueue(principal, goal, command)

    worker = GoalGapWorker(
        connection_factory, Service(), authorizer=lambda _: True, clock=FrozenClock(instant)
    )
    assert worker.run_once(principal, bootstrap_limit=1, max_refreshes=0).enqueued == 0
    assert worker.run_once(principal, bootstrap_limit=1, max_refreshes=0).enqueued == 1


def test_workflow_completion_without_state_change_dirties_view(gap, connection_factory, instant):
    store, goal, principal, _, _ = gap
    store.ensure_view(principal, goal)
    router = GoalGapChangeRouter(connection_factory)
    drain(router, principal)
    with connection_factory() as conn:
        conn.execute(
            """INSERT INTO workflow_assimilation.jobs
           (tenant_id,event_id,workflow_id,evidence_id,event_digest,principal_digest,config_digest,
            status,current_attempt,semantic_run_id,created_at,updated_at)
           VALUES (%s,'gap-job','gap-workflow',%s,%s,%s,%s,'running',1,'gap-job-run',%s,%s)""",
            (
                str(goal.tenant_id),
                str(goal.supporting_evidence_ids[0]),
                "a" * 64,
                "b" * 64,
                "c" * 64,
                instant,
                instant,
            ),
        )
    drain(router, principal)
    before = store.get_view(principal, goal.version_id).requested_generation
    with connection_factory() as conn:
        conn.execute(
            """UPDATE workflow_assimilation.jobs SET status='complete',terminal_outcome='{}',
                     completed_at=%s,updated_at=%s WHERE event_id='gap-job'""",
            (instant, instant),
        )
        assert conn.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_effects"
        ).fetchone() == (0,)
    drain(router, principal)
    assert store.get_view(principal, goal.version_id).requested_generation == before + 1


def test_support_only_state_change_routes_exact_state_scope(gap, connection_factory, instant):
    store, goal, principal, _, scenario = gap
    public = principal.model_copy(update={"compartments": frozenset()})
    store.ensure_view(principal, goal)
    store.ensure_view(public, goal)
    router = GoalGapChangeRouter(connection_factory)
    drain(router, principal)
    drain(router, public)
    with connection_factory() as conn:
        conn.execute(
            """INSERT INTO semantic_runs.object_local_state_effects
           (tenant_id,semantic_run_id,effect_ordinal,effect_id,object_id,access_scope_digest,state_version,
            prior_state_version,object_version,summary,supporting_evidence_ids,effect_digest,created_at)
           VALUES (%s,'first',1,'state-effect',%s,%s,1,0,1,'Pending acceptance',%s,%s,%s)""",
            (
                str(goal.tenant_id),
                str(goal.owner_object_id),
                goal.access_scope_digest,
                list(goal.supporting_evidence_ids),
                "d" * 64,
                instant,
            ),
        )
        conn.execute(
            """INSERT INTO semantic_runs.object_local_state_entry_versions
           (tenant_id,entry_id,entry_version,entry_version_id,object_id,access_scope_digest,
            operation_ordinal,operation,statement,basis_evidence_ids,formation_effect_id,
            entry_version_digest,created_at)
           VALUES (%s,'state-entry',1,'state-entry-v1',%s,%s,1,'add','Pending acceptance',%s,
                   'state-effect',%s,%s)""",
            (
                str(goal.tenant_id),
                str(goal.owner_object_id),
                goal.access_scope_digest,
                list(goal.supporting_evidence_ids),
                "e" * 64,
                instant,
            ),
        )
    drain(router, principal)
    drain(router, public)
    before = store.get_view(principal, goal.version_id).requested_generation
    public_before = store.get_view(public, goal.version_id).requested_generation
    with connection_factory() as conn:
        conn.execute(
            """INSERT INTO semantic_runs.object_local_state_entry_support_edges
           (tenant_id,support_edge_id,entry_version_id,evidence_id,semantic_run_id,operation_ordinal,
            support_digest,created_at)
           VALUES (%s,'support-edge','state-entry-v1',%s,'first',1,%s,%s)""",
            (str(goal.tenant_id), str(scenario[2][1].evidence_id), "f" * 64, instant),
        )
    drain(router, principal)
    drain(router, public)
    assert store.get_view(principal, goal.version_id).requested_generation == before + 1
    assert store.get_view(public, goal.version_id).requested_generation == public_before


def test_private_alias_does_not_suppress_public_binding_or_other_alias(gap, connection_factory):
    from fyralis.objects import AddAliasRequest

    store, goal, private, _, scenario = gap
    public = private.model_copy(update={"compartments": frozenset()})
    store.ensure_view(public, goal)
    router = GoalGapChangeRouter(connection_factory)
    drain(router, public)
    registry, ledger = scenario[8:10]
    private_source = commit_evidence(
        ledger,
        goal.tenant_id,
        source="alias-support",
        item="private",
        content="Restricted Atlas is the internal alias.",
        compartments=frozenset({"private"}),
    )
    registry.add_alias(
        AddAliasRequest(
            tenant_id=goal.tenant_id, object_id=goal.owner_object_id, alias="Restricted Rook"
        ),
        "private-alias",
    )
    with connection_factory() as conn:
        conn.execute(
            "INSERT INTO objects.identity_alias_support VALUES (%s,%s,%s,%s)",
            (
                str(goal.tenant_id),
                str(goal.owner_object_id),
                "restricted rook",
                [str(private_source.evidence_id)],
            ),
        )
    before = store.get_view(public, goal.version_id).requested_generation
    drain(router, public)
    assert store.get_view(public, goal.version_id).requested_generation == before
    source = commit_evidence(
        ledger,
        goal.tenant_id,
        source="public-change",
        item="new",
        content="Rook reports that Atlas needs procurement approval.",
    )
    owner = registry.get(goal.tenant_id, goal.owner_object_id, public)
    bind_objects(registry, source, (owner,), public)
    drain(router, public)
    assert store.get_view(public, goal.version_id).requested_generation == before + 1
    registry.add_alias(
        AddAliasRequest(
            tenant_id=goal.tenant_id, object_id=goal.owner_object_id, alias="Rook Public Name"
        ),
        "public-alias",
    )
    drain(router, public)
    assert store.get_view(public, goal.version_id).requested_generation == before + 2


def test_new_dependency_watch_catches_already_dispatched_change(gap, connection_factory):
    from fyralis.answering import GapWatch
    from tests.retrieval.conftest import register_object

    store, goal, principal, freeze, scenario = gap
    router = GoalGapChangeRouter(connection_factory)
    store.ensure_view(principal, goal)
    drain(router, principal)
    registry, ledger = scenario[8:10]
    dependency = register_object(registry, goal.tenant_id, "Procurement", "new-dependency")
    _, lease, frozen, released = freeze()
    event = commit_evidence(
        ledger,
        goal.tenant_id,
        source="procurement",
        item="late",
        content="Procurement now reports a blocker.",
    )
    bind_objects(registry, event, (dependency,), principal)
    drain(router, principal)  # There was no dependency watch when routing ran.
    assert (
        store.get_view(principal, goal.version_id).requested_generation
        == lease.requested_generation
    )
    watch = GapWatch(kind="object", key=str(dependency.object_id))
    with connection_factory() as conn, conn.transaction():

        @contextmanager
        def borrowed():
            yield conn

        transactional = PostgresGoalGapStore(borrowed)
        transactional.add_watches(
            principal, lease.view_id, (watch,), change_snapshot=frozen.change_snapshot
        )
        delivery = GoalGapChangeRouter(borrowed)
        assert delivery.has_pending_deliveries(principal, lease.view_id)
        assert delivery.deliver(principal, view_id=lease.view_id)[1] == 1
        assert not delivery.has_pending_deliveries(principal, lease.view_id)
        result = transactional.publish(principal, lease, released, watches=(watch,))
        assert result.outcome == "obsolete"
    assert store.get_view(principal, goal.version_id).latest_assessment_id is None


def test_new_watch_catches_transaction_in_progress_at_snapshot(gap, connection_factory):
    from fyralis.answering import GapWatch

    store, goal, principal, freeze, _ = gap
    store.ensure_view(principal, goal)
    router = GoalGapChangeRouter(connection_factory)
    drain(router, principal)
    with connection_factory() as late:
        late.execute(
            """INSERT INTO semantic_runs.goal_gap_changes
            (tenant_id,producer_key,watch_keys,evidence_ids)
            VALUES (%s,'open-at-snapshot',%s,%s)""",
            (
                str(goal.tenant_id),
                Jsonb([{"kind": "source", "key": "new-source"}]),
                list(goal.supporting_evidence_ids),
            ),
        )
        _, lease, frozen, _ = freeze()
    drain(router, principal)
    store.add_watches(
        principal,
        lease.view_id,
        (GapWatch(kind="source", key="new-source"),),
        change_snapshot=frozen.change_snapshot,
    )
    assert router.deliver(principal, view_id=lease.view_id) == (1, 1)


def test_document_grant_routes_through_existing_object_watch(gap, connection_factory):
    from datetime import UTC, datetime

    from fyralis.connectors import normalize_document
    from fyralis.evidence import DocumentBlock, DocumentBlockKind
    from fyralis.foundation import PrincipalId, SourceInstanceId
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    store, goal, reader, _, scenario = gap
    store.ensure_view(reader, goal)
    router = GoalGapChangeRouter(connection_factory)
    documents = _ledger(connection_factory, goal.tenant_id)
    author = reader.model_copy(update={"principal_id": PrincipalId("document-author")})
    evidence = documents.append_document_revision(
        normalize_document(
            _occurrence(
                goal.tenant_id,
                _entitlement(str(author.principal_id)),
                blocks=(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        native_block_id="private-blocker",
                        text="Rook Atlas delivery has a confidential procurement blocker.",
                    ),
                ),
            )
        ),
        "private-blocker",
    ).inserted_evidence[0]
    registry = scenario[8]
    owner = registry.get(goal.tenant_id, goal.owner_object_id, author)
    bind_objects(registry, evidence, (owner,), author)
    drain(router, reader)
    before = store.get_view(reader, goal.version_id).requested_generation
    with connection_factory() as conn:
        assert not conn.execute(
            "SELECT 1 FROM semantic_runs.goal_gap_watches WHERE kind='evidence' AND key=%s",
            (str(evidence.evidence_id),),
        ).fetchone()
    documents.append_document_entitlement(
        goal.tenant_id,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement(str(reader.principal_id), observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "grant-blocker",
    )
    drain(router, reader)
    assert store.get_view(reader, goal.version_id).requested_generation == before + 1


def test_watch_catchup_query_uses_index_with_retained_history(gap, connection_factory):
    store, goal, _, _, _ = gap
    tenant = str(goal.tenant_id)
    matching_key = [{"kind": "source", "key": "catchup-target"}]
    snapshot = store.capture_change_snapshot()
    with connection_factory() as conn:
        # This is a physical-plan fixture, not a replay of producer transactions.
        # Cluster-wide active transactions from parallel DB tests may hold xmin
        # behind newly inserted rows. Model settled historical projections explicitly;
        # separate catch-up tests exercise genuine transaction-visibility behavior.
        historical_xid = conn.execute(
            "SELECT txid_snapshot_xmin(%s::txid_snapshot)-1", (snapshot,)
        ).fetchone()[0]
        conn.execute(
            """INSERT INTO semantic_runs.goal_gap_changes
            (tenant_id,producer_key,watch_keys,dispatched,producer_xid)
            SELECT %s,'old-catchup-'||n,%s,true,%s FROM generate_series(1,16384) n""",
            (tenant, Jsonb(matching_key), historical_xid),
        )
    with connection_factory() as conn:
        conn.execute(
            """INSERT INTO semantic_runs.goal_gap_changes
            (tenant_id,producer_key,watch_keys,dispatched)
            SELECT %s,'unrelated-catchup-'||n,
                   jsonb_build_array(jsonb_build_object('kind','source','key','unrelated-'||n)),true
            FROM generate_series(1,1024) n""",
            (tenant,),
        )
        for n in range(3):
            conn.execute(
                """INSERT INTO semantic_runs.goal_gap_changes
                (tenant_id,producer_key,watch_keys,dispatched) VALUES (%s,%s,%s,true)""",
                (tenant, f"match-catchup-{n}", Jsonb(matching_key)),
            )
        conn.execute("ANALYZE semantic_runs.goal_gap_changes")
        plan = conn.execute(
            """EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON)
            SELECT c.change_id FROM semantic_runs.goal_gap_changes c
            WHERE c.tenant_id=%s AND c.watch_keys @> ANY(%s::jsonb[])
              AND c.producer_xid >= txid_snapshot_xmin(%s::txid_snapshot)
              AND NOT txid_visible_in_snapshot(c.producer_xid,%s::txid_snapshot)
            LIMIT 1025""",
            (tenant, [Jsonb(matching_key)], snapshot, snapshot),
        ).fetchone()[0]
    assert plan[0]["Plan"]["Actual Rows"] == 3
    output = Path("artifacts/goal-gap-storage-20260916-02")
    output.mkdir(parents=True, exist_ok=True)
    (output / "watch-catchup-plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    assert "Index" in json.dumps(plan)
