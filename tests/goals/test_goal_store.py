from concurrent.futures import ThreadPoolExecutor

import pytest

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId, TenantId
from fyralis.objects import MergeObjectsRequest, ObjectKind, ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import PostgresRunJournal
from fyralis.semantic_loop.goal_store import PostgresGoalStore
from fyralis.semantic_loop.goals import GoalOperation, GoalStoreConflict
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_object_states import _start_run


@pytest.fixture
def scenario(connection_factory, instant):
    tenant = TenantId("goal-store")
    viewer = principal(tenant, "private")
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    owner = register_object(registry, tenant, "Rook", "owner", kind=ObjectKind.ORGANIZATION)
    project = register_object(registry, tenant, "Atlas", "project")
    sources = []
    for index, content in enumerate(
        (
            "Rook will launch Atlas by September 30.",
            "Rook moves Atlas launch to October 15.",
            "Rook launched Atlas on October 16.",
        )
    ):
        evidence = commit_evidence(
            ledger, tenant, source="goal-source", item=str(index), content=content
        )
        bind_objects(registry, evidence, (owner, project), viewer)
        sources.append(evidence)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    context = _start_run(retrieval, journal, tenant, viewer, sources[0], "first")
    store = PostgresGoalStore(connection_factory, clock=FrozenClock(instant))

    def run(name, index=0, reader=viewer):
        return _start_run(retrieval, journal, tenant, reader, sources[index], name)

    def op(**changes):
        fields = dict(
            goal_id="goal-atlas",
            operation="add",
            ordinal=1,
            expected_version=0,
            owner_object_id=owner.object_id,
            desired_state=sources[0].candidate.content,
            grounded_object_ids=(owner.object_id, project.object_id),
            operation_evidence_ids=(sources[0].evidence_id,),
            supporting_evidence_ids=(sources[0].evidence_id,),
            reason="Explicit owner declaration",
            access_scope_digest=context.snapshot.access_scope_digest,
        )
        return GoalOperation(**(fields | changes))

    return tenant, viewer, sources, context, store, run, op, retrieval, registry, ledger


def test_current_goal_head_cost_is_independent_of_history(
    scenario, connection_factory, record_property
):
    from fyralis.app import compose_runtime
    from fyralis.providers import ScriptedProvider
    from tests.semantic_loop.test_inquiry_lookup_visibility_work import _CountConnection

    tenant, viewer, sources, context, store, run, op, *_ = scenario
    initial = store.apply(
        tenant, RunId("first"), viewer, (op(),), expected_publication_sequence=0
    ).versions[0]
    queries = []
    runtime = compose_runtime(
        lambda: _CountConnection(connection_factory(), queries),
        ScriptedProvider(()),
        goal_gap_reader_authorizer=lambda principal, goal: principal == viewer,
    )

    def read_head(expected):
        queries.clear()
        assert runtime.goal_gaps.read_goal(viewer, expected.goal_id) == expected
        return list(queries)

    read_head(initial)
    head = initial
    versions = [head]
    for version in range(2, 10):
        run_id = RunId(f"revision-{version}")
        run(str(run_id), 1)
        revision = op(
            operation="revise",
            expected_version=head.version,
            desired_state=f"Target {version}",
            operation_evidence_ids=(sources[1].evidence_id,),
            supporting_evidence_ids=(sources[0].evidence_id, sources[1].evidence_id),
            inherit_prior_support=True,
        )
        head = store.apply(
            tenant,
            run_id,
            viewer,
            (revision,),
            expected_publication_sequence=head.publication_sequence,
        ).versions[0]
        versions.append(head)
        if version == 2:
            short_history = read_head(head)
    long_history = read_head(head)
    assert head.supporting_evidence_ids == (sources[0].evidence_id, sources[1].evidence_id)
    assert store.load(
        tenant,
        viewer,
        context.snapshot,
        goal_ids=(initial.goal_id,),
        publication_sequence=initial.publication_sequence,
    ).goals == (initial,)
    assert store.history(
        tenant,
        viewer,
        context.snapshot,
        goal_id=initial.goal_id,
        publication_sequence=head.publication_sequence,
        limit=20,
    ) == tuple(reversed(versions))
    record_property("two_version_query_count", len(short_history))
    record_property("nine_version_query_count", len(long_history))
    goal_queries = [query for query in long_history if "semantic_runs.goal_versions" in query]
    record_property("head_goal_query_count", len(goal_queries))
    assert len(short_history) == len(long_history)
    assert len(goal_queries) == 1 and "current_version" in goal_queries[0]
    assert all(
        "publication_sequence" not in query and "LATERAL" not in query for query in goal_queries
    )
    with runtime.database_scope.publication(repeatable_read=True):
        assert runtime.goal_gaps.read_goal(viewer, head.goal_id) == head


def test_goal_lifecycle_preserves_support_history_and_exact_replay(scenario):
    tenant, viewer, sources, context, store, run, op, *_ = scenario
    first = store.apply(tenant, RunId("first"), viewer, (op(),), expected_publication_sequence=0)
    assert first.versions[0].version == 1
    assert (
        store.apply(tenant, RunId("first"), viewer, (op(),), expected_publication_sequence=999)
        == first
    )
    with pytest.raises(GoalStoreConflict, match="replay changed"):
        store.apply(
            tenant,
            RunId("first"),
            viewer,
            (op(desired_state="changed"),),
            expected_publication_sequence=0,
        )
    run("revision", 1)
    revision = op(
        operation="revise",
        expected_version=1,
        desired_state="Launch October 15",
        operation_evidence_ids=(sources[1].evidence_id,),
        supporting_evidence_ids=(sources[0].evidence_id, sources[1].evidence_id),
        inherit_prior_support=True,
    )
    second = store.apply(
        tenant,
        RunId("revision"),
        viewer,
        (revision,),
        expected_publication_sequence=first.versions[0].publication_sequence,
    )
    assert second.versions[0].predecessor_version_id == first.versions[0].version_id
    old = store.load(
        tenant,
        viewer,
        context.snapshot,
        goal_ids=("goal-atlas",),
        publication_sequence=first.versions[0].publication_sequence,
    )
    assert old.goals[0].desired_state.endswith("September 30.")
    assert (
        store.load_versions(tenant, viewer, context.snapshot, (first.versions[0].version_id,))
        == first.versions
    )
    run("close", 2)
    close = op(
        operation="close",
        expected_version=2,
        status="closed",
        close_reason="achieved",
        desired_state="Launch October 15",
        operation_evidence_ids=(sources[2].evidence_id,),
        supporting_evidence_ids=tuple(s.evidence_id for s in sources),
        inherit_prior_support=True,
    )
    third = store.apply(tenant, RunId("close"), viewer, (close,), expected_publication_sequence=0)
    run("reopen")
    reopened = close.model_copy(
        update={
            "operation": "reopen",
            "expected_version": 3,
            "status": "active",
            "close_reason": None,
        }
    )
    fourth = store.apply(
        tenant, RunId("reopen"), viewer, (reopened,), expected_publication_sequence=0
    )
    history = store.history(
        tenant,
        viewer,
        context.snapshot,
        goal_id="goal-atlas",
        publication_sequence=fourth.versions[0].publication_sequence,
    )
    assert [v.version for v in history] == [4, 3, 2, 1]
    assert third.versions[0].close_reason == "achieved"


def test_goal_contextual_participant_is_retrievable_without_source_binding(scenario):
    tenant, viewer, _, _, store, run, op, _, registry, _ = scenario
    other = register_object(registry, tenant, "OL", "other")
    context = run("contextual")
    accepted = store.apply(
        tenant,
        RunId("contextual"),
        viewer,
        (op(contextual_object_ids=(other.object_id,)),),
        expected_publication_sequence=0,
    )
    assert accepted.versions[0].contextual_object_ids == (other.object_id,)
    found = store.load(tenant, viewer, context.snapshot, object_ids=(other.object_id,))
    assert len(found.goals) == 1
    assert found.goals[0].contextual_object_ids == (other.object_id,)
    assert other.object_id not in found.goals[0].grounded_object_ids
    successor = register_object(registry, tenant, "OL successor", "goal-context-merge")
    registry.merge(
        MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=other.object_id,
            target_object_id=successor.object_id,
            expected_object_registry_version=registry.object_registry_version(tenant),
        ),
        "goal-context-merge-command",
    )
    refreshed = run("after-context-merge")
    merged = store.load(
        tenant, viewer, refreshed.snapshot, goal_ids=(accepted.versions[0].goal_id,)
    )
    assert len(merged.goals) == 1
    assert merged.goals[0].contextual_object_ids == (other.object_id,)


def test_hidden_contextual_object_cannot_select_a_public_goal(scenario, connection_factory):
    tenant, viewer, sources, _, store, _, op, retrieval, registry, ledger = scenario
    hidden = register_object(registry, tenant, "Private partner", "private-partner")
    private = commit_evidence(
        ledger,
        tenant,
        source="goal-private-partner",
        item="one",
        content="Private partner is under review.",
        compartments=frozenset({"private"}),
    )
    bind_objects(registry, private, (hidden,), viewer)
    with connection_factory() as connection:
        connection.execute(
            """INSERT INTO objects.identity_definition_support
            (tenant_id, object_id, evidence_ids) VALUES (%s,%s,%s)""",
            (str(tenant), str(hidden.object_id), [str(private.evidence_id)]),
        )
    accepted = store.apply(
        tenant,
        RunId("first"),
        viewer,
        (op(contextual_object_ids=(hidden.object_id,)),),
        expected_publication_sequence=0,
    )
    public = principal(tenant)
    context = retrieval.bootstrap(
        tenant,
        public,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("public-contextual"),
            trigger_evidence_id=sources[0].evidence_id,
        ),
    )
    by_goal = store.load(tenant, public, context.snapshot, goal_ids=(accepted.versions[0].goal_id,))
    assert len(by_goal.goals) == 1
    assert by_goal.goals[0].contextual_object_ids == ()
    by_hidden = store.load(tenant, public, context.snapshot, object_ids=(hidden.object_id,))
    assert by_hidden.goals == ()


def test_hidden_unbound_outcome_participant_hides_goal_from_public_reader(
    scenario, connection_factory
):
    tenant, viewer, sources, _, store, _, op, retrieval, registry, ledger = scenario
    hidden = register_object(registry, tenant, "Private participant", "private-goal-participant")
    private = commit_evidence(
        ledger,
        tenant,
        source="goal-private-participant",
        item="one",
        content="Private participant is under review.",
        compartments=frozenset({"private"}),
    )
    bind_objects(registry, private, (hidden,), viewer)
    with connection_factory() as connection:
        connection.execute(
            """INSERT INTO objects.identity_definition_support
            (tenant_id, object_id, evidence_ids) VALUES (%s,%s,%s)""",
            (str(tenant), str(hidden.object_id), [str(private.evidence_id)]),
        )
    accepted = store.apply(
        tenant,
        RunId("first"),
        viewer,
        (op(grounded_object_ids=(*op().grounded_object_ids, hidden.object_id)),),
        expected_publication_sequence=0,
    )
    public = principal(tenant)
    context = retrieval.bootstrap(
        tenant,
        public,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("public-grounded"),
            trigger_evidence_id=sources[0].evidence_id,
        ),
    )
    by_goal = store.load(tenant, public, context.snapshot, goal_ids=(accepted.versions[0].goal_id,))
    assert by_goal.goals == ()


def test_goal_revision_can_remove_inferred_context_without_losing_source_support(scenario):
    tenant, viewer, sources, _, store, run, op, _, registry, _ = scenario
    partner = register_object(registry, tenant, "OL", "context-to-correct")
    first = store.apply(
        tenant,
        RunId("first"),
        viewer,
        (op(contextual_object_ids=(partner.object_id,)),),
        expected_publication_sequence=0,
    )
    run("remove-context", 1)
    revised = op(
        operation="revise",
        expected_version=1,
        operation_evidence_ids=(sources[1].evidence_id,),
        supporting_evidence_ids=(sources[0].evidence_id, sources[1].evidence_id),
        inherit_prior_support=True,
        contextual_object_ids=(),
    )
    second = store.apply(
        tenant,
        RunId("remove-context"),
        viewer,
        (revised,),
        expected_publication_sequence=first.versions[0].publication_sequence,
    )
    assert second.versions[0].contextual_object_ids == ()
    assert set(second.versions[0].supporting_evidence_ids) == {
        sources[0].evidence_id,
        sources[1].evidence_id,
    }


def test_visible_outcome_participant_does_not_need_own_source_binding(scenario):
    tenant, viewer, _, _, store, run, op, _, registry, _ = scenario
    partner = register_object(registry, tenant, "OL", "goal-outcome-participant")
    grounded = (*op().grounded_object_ids, partner.object_id)
    receipt = store.apply(
        tenant,
        RunId("first"),
        viewer,
        (op(grounded_object_ids=grounded),),
        expected_publication_sequence=0,
    )
    assert partner.object_id in receipt.versions[0].grounded_object_ids
    current = run("visible-participant").snapshot
    visible = store.load(tenant, viewer, current, goal_ids=("goal-atlas",))
    assert partner.object_id in visible.goals[0].grounded_object_ids


def test_failed_member_rolls_back_entire_goal_group(scenario, connection_factory):
    tenant, viewer, _, _, store, _, op, *_ = scenario
    with pytest.raises(GoalStoreConflict, match="support or grounded"):
        store.apply(
            tenant,
            RunId("first"),
            viewer,
            (
                op(),
                op(
                    goal_id="missing",
                    ordinal=2,
                    operation_evidence_ids=("absent",),
                    supporting_evidence_ids=("absent",),
                ),
            ),
            expected_publication_sequence=0,
        )
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_entries").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone()[0] == 0


def test_concurrent_add_detects_catalog_drift_and_revision_detects_predecessor(scenario):
    tenant, viewer, _, context, store, run, op, *_ = scenario
    run("second")

    def write(name):
        try:
            return store.apply(
                tenant, RunId(name), viewer, (op(goal_id=name),), expected_publication_sequence=0
            )
        except GoalStoreConflict as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(write, ("first", "second")))
    assert sum(isinstance(result, GoalStoreConflict) for result in results) == 1
    snapshot = store.load(
        tenant, viewer, context.snapshot, owner_object_ids=(op().owner_object_id,)
    )
    assert len(snapshot.goals) == 1
    current = snapshot.goals[0]
    run("stale")
    with pytest.raises(GoalStoreConflict, match="predecessor version"):
        store.apply(
            tenant,
            RunId("stale"),
            viewer,
            (op(goal_id=current.goal_id, operation="revise", expected_version=2),),
            expected_publication_sequence=snapshot.publication_sequence,
        )


def test_support_replacement_and_scope_filters_do_not_fall_back(scenario):
    tenant, viewer, sources, context, store, run, op, retrieval, registry, ledger = scenario
    first = store.apply(tenant, RunId("first"), viewer, (op(),), expected_publication_sequence=0)
    private = commit_evidence(
        ledger,
        tenant,
        source="goal-source",
        item="private",
        content="Rook wants Atlas delayed privately.",
        compartments=frozenset({"private"}),
    )
    objects = tuple(
        registry.get(tenant, object_id, viewer) for object_id in op().grounded_object_ids
    )
    bind_objects(registry, private, objects, viewer)
    run("private-revision")
    revised = op(
        operation="revise",
        expected_version=1,
        desired_state="Private launch target",
        operation_evidence_ids=(private.evidence_id,),
        supporting_evidence_ids=(private.evidence_id,),
    )
    second = store.apply(
        tenant,
        RunId("private-revision"),
        viewer,
        (revised,),
        expected_publication_sequence=first.versions[0].publication_sequence,
    )
    public = principal(tenant)
    public_context = retrieval.bootstrap(
        tenant,
        public,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("public"),
            trigger_evidence_id=sources[0].evidence_id,
        ),
    )
    hidden = store.load(tenant, public, public_context.snapshot, goal_ids=("goal-atlas",))
    assert not hidden.goals
    assert not hidden.complete
    page = store.load_page(tenant, public, public_context.snapshot, goal_ids=("goal-atlas",))
    assert not page.snapshot.goals and not page.access_complete
    assert page.next_goal_id is None and not page.snapshot.complete
    scoped = store.load(
        tenant, public, public_context.snapshot, object_ids=op().grounded_object_ids
    )
    assert not scoped.complete
    assert not store.history(
        tenant,
        public,
        public_context.snapshot,
        goal_id="goal-atlas",
        publication_sequence=second.versions[0].publication_sequence,
    )
    assert not store.load(tenant, viewer, context.snapshot, goal_ids=("goal-atlas",)).goals
    with pytest.raises(GoalStoreConflict, match="scope"):
        store.load(tenant, public, context.snapshot, goal_ids=("goal-atlas",))


def test_dropped_inherited_support_owner_change_and_invalid_lifecycle_fail(scenario):
    tenant, viewer, sources, _, store, run, op, *_ = scenario
    store.apply(tenant, RunId("first"), viewer, (op(),), expected_publication_sequence=0)
    run("bad")
    for changes, message in (
        (
            {
                "inherit_prior_support": True,
                "operation_evidence_ids": (sources[1].evidence_id,),
                "supporting_evidence_ids": (sources[1].evidence_id,),
            },
            "complete support",
        ),
        ({"owner_object_id": op().grounded_object_ids[1]}, "ownership"),
        ({"operation": "reopen"}, "closed Goal"),
    ):
        mutation = op(**({"operation": "revise", "expected_version": 1} | changes))
        with pytest.raises(GoalStoreConflict, match=message):
            store.apply(tenant, RunId("bad"), viewer, (mutation,), expected_publication_sequence=0)


def test_bounded_catalog_reports_truncation_and_unscoped_is_incomplete(scenario):
    tenant, viewer, _, context, store, _, op, *_ = scenario
    store.apply(
        tenant,
        RunId("first"),
        viewer,
        (op(), op(goal_id="goal-second", ordinal=2)),
        expected_publication_sequence=0,
    )
    result = store.load(
        tenant, viewer, context.snapshot, owner_object_ids=(op().owner_object_id,), limit=1
    )
    assert len(result.goals) == 1
    assert not result.complete
    assert not store.load(tenant, viewer, context.snapshot).complete
    assert not store.load_page(tenant, viewer, context.snapshot).access_complete


def test_document_entitlement_revocation_hides_frozen_goal_and_blocks_new_revision(
    scenario, connection_factory
):
    from datetime import UTC, datetime

    from fyralis.connectors import normalize_document
    from fyralis.evidence import DocumentBlock, DocumentBlockKind
    from fyralis.foundation import SourceInstanceId
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    tenant, viewer, _, _, store, _, op, retrieval, registry, _ = scenario
    documents = _ledger(connection_factory, tenant)
    receipt = documents.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement(str(viewer.principal_id)),
                blocks=(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        text="Rook pursues the Atlas launch.",
                        native_block_id="goal",
                    ),
                ),
            )
        ),
        "goal-document",
    )
    evidence = receipt.inserted_evidence[0]
    objects = tuple(
        registry.get(tenant, object_id, viewer) for object_id in op().grounded_object_ids
    )
    bind_objects(registry, evidence, objects, viewer)
    context = _start_run(
        retrieval, PostgresRunJournal(connection_factory), tenant, viewer, evidence, "document-goal"
    )
    mutation = op(
        operation_evidence_ids=(evidence.evidence_id,),
        supporting_evidence_ids=(evidence.evidence_id,),
    )
    published = store.apply(
        tenant, RunId("document-goal"), viewer, (mutation,), expected_publication_sequence=0
    )
    assert store.load(tenant, viewer, context.snapshot, goal_ids=(mutation.goal_id,)).goals
    documents.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("other", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "revoke",
    )
    assert not store.load(tenant, viewer, context.snapshot, goal_ids=(mutation.goal_id,)).goals
    assert not store.load_versions(
        tenant, viewer, context.snapshot, (published.versions[0].version_id,)
    )
    assert not store.history(
        tenant,
        viewer,
        context.snapshot,
        goal_id=mutation.goal_id,
        publication_sequence=published.versions[0].publication_sequence,
    )
    # An ADD must not rely on a previously complete catalog after entitlement revocation.
    with pytest.raises(GoalStoreConflict, match="catalog access changed"):
        store.apply(
            tenant,
            RunId("blocked-add"),
            viewer,
            (op(goal_id="public-new-goal"),),
            expected_publication_sequence=published.versions[0].publication_sequence,
            catalog_versions=published.versions,
        )
    # Receipt recovery is idempotent but does not make it eligible for user-facing release.
    assert (
        store.apply(
            tenant, RunId("document-goal"), viewer, (mutation,), expected_publication_sequence=0
        )
        == published
    )
    with pytest.raises(GoalStoreConflict, match="predecessor is no longer accessible"):
        store.apply(
            tenant,
            RunId("blocked"),
            viewer,
            (mutation.model_copy(update={"operation": "revise", "expected_version": 1}),),
            expected_publication_sequence=0,
        )

    documents.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement(str(viewer.principal_id), observed_at=datetime(2026, 8, 14, tzinfo=UTC)),
        "restore",
    )
    assert (
        store.load(tenant, viewer, context.snapshot, goal_ids=(mutation.goal_id,)).goals
        == published.versions
    )


def test_mid_publication_database_failure_rolls_back_and_retry_preserves_sequence(
    scenario, connection_factory
):
    from psycopg.errors import RaiseException

    tenant, viewer, _, context, store, _, op, *_ = scenario
    with connection_factory() as conn:
        conn.execute("""CREATE FUNCTION semantic_runs.fail_second_goal() RETURNS trigger
            LANGUAGE plpgsql AS $$ BEGIN
            IF NEW.goal_id='goal-second' THEN
                RAISE EXCEPTION 'injected publication failure'; END IF;
            RETURN NEW; END $$""")
        conn.execute("""CREATE TRIGGER fail_second_goal BEFORE INSERT
            ON semantic_runs.goal_versions FOR EACH ROW
            EXECUTE FUNCTION semantic_runs.fail_second_goal()""")
    operations = (op(), op(goal_id="goal-second", ordinal=2))
    with pytest.raises(RaiseException, match="injected publication failure"):
        store.apply(tenant, RunId("first"), viewer, operations, expected_publication_sequence=0)
    assert (
        store.load(tenant, viewer, context.snapshot, goal_ids=("goal-atlas",)).publication_sequence
        == 0
    )
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_entries").fetchone()[0] == 0
        conn.execute("DROP TRIGGER fail_second_goal ON semantic_runs.goal_versions")
    receipt = store.apply(
        tenant, RunId("first"), viewer, operations, expected_publication_sequence=0
    )
    assert receipt.versions[0].publication_sequence > 1
    assert len(receipt.versions) == 2
    assert (
        store.apply(tenant, RunId("first"), viewer, operations, expected_publication_sequence=0)
        == receipt
    )


def test_processing_warning_requires_scoped_complete_authorized_trigger_support(
    scenario, connection_factory
):
    from psycopg.types.json import Jsonb

    from fyralis.semantic_loop.goals import GoalDisposition, GoalRejection

    tenant, viewer, sources, context, store, run, op, retrieval, _, ledger = scenario
    published = store.apply(
        tenant, RunId("first"), viewer, (op(),), expected_publication_sequence=0
    )
    goal = published.versions[0]
    private = commit_evidence(
        ledger,
        tenant,
        source="goal-warning",
        item="private",
        content="A private Goal correction.",
        compartments=frozenset({"private"}),
    )
    public = principal(tenant)
    public_context = retrieval.bootstrap(
        tenant,
        public,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("warnings-public"),
            trigger_evidence_id=sources[0].evidence_id,
        ),
    )
    future = commit_evidence(
        ledger,
        tenant,
        source="goal-warning",
        item="future",
        content="A Goal correction after the frozen Evidence cutoff.",
    )

    def reject(name, triggers, scope, visibility=None):
        run(name)
        disposition = GoalDisposition(
            scope_object_ids=scope,
            trigger_evidence_ids=triggers,
            visibility_evidence_ids=triggers if visibility is None else visibility,
            rejection=GoalRejection(error_code="goal_proposal_invalid", proposal_digest="a" * 64),
        )
        with connection_factory() as connection:
            connection.execute(
                "UPDATE semantic_runs.runs SET goal_disposition=%s,updated_at=clock_timestamp() "
                "WHERE tenant_id=%s AND semantic_run_id=%s",
                (Jsonb(disposition.model_dump(mode="json")), str(tenant), name),
            )

    reject("unrelated-warning", (sources[0].evidence_id,), ("other-owner",))
    reject("absent-warning", ("missing-evidence",), goal.grounded_object_ids)
    reject("future-warning", (future.evidence_id,), goal.grounded_object_ids)
    reject(
        "private-warning",
        (sources[0].evidence_id,),
        goal.grounded_object_ids,
        visibility=(sources[0].evidence_id, private.evidence_id),
    )
    reject("legacy-warning", (sources[0].evidence_id,), goal.grounded_object_ids, visibility=())
    assert not store.processing_warnings(tenant, public, public_context.snapshot, goal)
    assert not store.processing_warnings(tenant, viewer, context.snapshot, goal)

    # A late rejected interpretation of already-visible Evidence is current operational
    # uncertainty even when the question's factual Evidence snapshot is pinned earlier.
    reject("authorized-warning", (sources[1].evidence_id,), goal.grounded_object_ids)
    warnings = store.processing_warnings(tenant, public, public_context.snapshot, goal)
    assert warnings == (
        "A Goal update in this pursuit scope was rejected; "
        "the stored target may be incomplete or stale.",
    )
    run("unrelated-new-goal")
    store.apply(
        tenant,
        RunId("unrelated-new-goal"),
        viewer,
        (op(goal_id="another-pursuit"),),
        expected_publication_sequence=published.versions[0].publication_sequence,
    )
    assert store.processing_warnings(tenant, public, public_context.snapshot, goal) == warnings


def test_goal_pages_traverse_omitted_heads_at_frozen_publication(scenario):
    tenant, viewer, _, context, store, run, op, *_ = scenario
    operations = tuple(op(goal_id=f"goal-{i:03}", ordinal=i + 1) for i in range(35))
    receipt = store.apply(
        tenant, RunId("first"), viewer, operations, expected_publication_sequence=0
    )
    watermark = receipt.versions[-1].publication_sequence
    first = store.load_page(
        tenant, viewer, context.snapshot, owner_object_ids=(op().owner_object_id,)
    )
    assert len(first.snapshot.goals) == 32
    assert first.next_goal_id == "goal-031"
    assert first.access_complete and not first.snapshot.complete
    run("later-page-goal")
    store.apply(
        tenant,
        RunId("later-page-goal"),
        viewer,
        (op(goal_id="goal-999"),),
        expected_publication_sequence=watermark,
    )
    second = store.load_page(
        tenant,
        viewer,
        context.snapshot,
        owner_object_ids=(op().owner_object_id,),
        publication_sequence=first.snapshot.publication_sequence,
        after_goal_id=first.next_goal_id,
    )
    assert tuple(g.goal_id for g in second.snapshot.goals) == ("goal-032", "goal-033", "goal-034")
    assert second.next_goal_id is None and second.snapshot.complete
    assert second.access_complete
    assert (
        store.load_page(
            tenant,
            viewer,
            context.snapshot,
            owner_object_ids=(op().owner_object_id,),
            publication_sequence=watermark,
            after_goal_id=first.next_goal_id,
        )
        == second
    )
    with pytest.raises(GoalStoreConflict, match="publication snapshot"):
        store.load_page(tenant, viewer, context.snapshot, after_goal_id="goal-031")
    with pytest.raises(GoalStoreConflict, match="page limit"):
        store.load_page(tenant, viewer, context.snapshot, limit=33)


def test_store_preserves_proposal_standing_and_rejects_implicit_adoption(scenario):
    tenant, viewer, _sources, _context, store, run, op, *_ = scenario
    first = store.apply(
        tenant,
        RunId("first"),
        viewer,
        (op(standing="inferred"),),
        expected_publication_sequence=0,
    )
    assert first.versions[0].standing == "inferred"
    run("promotion", 1)
    promotion = op(operation="revise", expected_version=1, standing="declared")
    with pytest.raises(GoalStoreConflict, match="explicit adoption"):
        store.apply(
            tenant,
            RunId("promotion"),
            viewer,
            (promotion,),
            expected_publication_sequence=first.versions[0].publication_sequence,
        )


@pytest.mark.parametrize("merged_owner", [False, True])
def test_visibility_batches_resolvers_without_borrowing_another_goals_support(
    scenario, connection_factory, monkeypatch, merged_owner
):
    from fyralis.semantic_loop import goal_store

    tenant, viewer, sources, context, store, run, op, _, registry, _ = scenario
    # Atlas is not an organization: each Goal must have its own source binding
    # for owner authority. Another Goal about Atlas cannot supply that authority.
    owner = op().grounded_object_ids[1]
    operations = tuple(
        op(
            goal_id=f"scoped-{index}",
            ordinal=index + 1,
            owner_object_id=owner,
            grounded_object_ids=(owner,),
            operation_evidence_ids=(source.evidence_id,),
            supporting_evidence_ids=(source.evidence_id,),
        )
        for index, source in enumerate(sources)
    )
    store.apply(tenant, RunId("first"), viewer, operations, expected_publication_sequence=0)
    query_owner = owner
    if merged_owner:
        successor = register_object(registry, tenant, "Atlas successor", "owner-successor")
        registry.merge(
            MergeObjectsRequest(
                tenant_id=tenant,
                source_object_id=owner,
                target_object_id=successor.object_id,
                expected_object_registry_version=registry.object_registry_version(tenant),
            ),
            "merge-goal-owner",
        )
        context = run("after-owner-merge")
        query_owner = successor.object_id
    original = goal_store.visible_identity_representatives
    calls = []

    def counted(*args, **kwargs):
        calls.append(args[3])
        return original(*args, **kwargs)

    monkeypatch.setattr(goal_store, "visible_identity_representatives", counted)
    visible = store.load(tenant, viewer, context.snapshot, owner_object_ids=(query_owner,))
    assert {v.goal_id for v in visible.goals} == {"scoped-0", "scoped-1", "scoped-2"}
    assert len(calls) == 1  # One authorized union, retaining every Goal's own support.
    with connection_factory() as c:
        c.execute(
            "DELETE FROM objects.current_evidence_bindings WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(sources[0].evidence_id)),
        )
    calls.clear()
    withdrawn = store.load(tenant, viewer, context.snapshot, owner_object_ids=(query_owner,))
    assert {v.goal_id for v in withdrawn.goals} == {"scoped-1", "scoped-2"}
    assert not withdrawn.complete and len(calls) == 1
    assert withdrawn.goals == tuple(v for v in visible.goals if v.goal_id != "scoped-0")
    assert all(sources[0].evidence_id not in v.supporting_evidence_ids for v in withdrawn.goals)


def test_goal_support_authorizes_current_and_same_snapshot_in_one_read(
    scenario, connection_factory
):
    from tests.semantic_loop.test_inquiry_lookup_visibility_work import _CountConnection

    tenant, viewer, sources, context, store, _, op, *_ = scenario
    operations = tuple(
        op(
            goal_id=f"visible-{index}",
            ordinal=index + 1,
            operation_evidence_ids=(source.evidence_id,),
            supporting_evidence_ids=(source.evidence_id,),
        )
        for index, source in enumerate(sources)
    )
    store.apply(tenant, RunId("first"), viewer, operations, expected_publication_sequence=0)
    reads = []
    counted_store = PostgresGoalStore(lambda: _CountConnection(connection_factory(), reads))
    visible = counted_store.load(
        tenant, viewer, context.snapshot, owner_object_ids=(operations[0].owner_object_id,)
    )
    assert {goal.goal_id for goal in visible.goals} == {"visible-0", "visible-1", "visible-2"}
    assert (
        sum(
            "FROM evidence.items AS item" in query and "item.access_compartments <@" in query
            for query in reads
        )
        == 1
    )
