"""Batch lexical preparation preserves independent SQL ranking and bounded common work."""

import psycopg
from psycopg.rows import dict_row

import fyralis.semantic_loop.object_states as states
from tests.retrieval.conftest import principal, register_object
from tests.support.lexical_before_query import original_rows
from tests.support.semantic_loop_state_discovery import answer_snapshot, seed


def population(connect, ledger, registry, tenant):
    owners = [
        register_object(registry, tenant, name, f"lexical-{i}")
        for i, name in enumerate(("Atlas", "Boreal", "Cobalt", "Delta", "Ember", "Fjord"))
    ]
    for owner in owners:
        seed(
            connect,
            ledger,
            registry,
            tenant,
            owner,
            f"{owner.canonical_name} is waiting for its receiving reviewer.",
        )
    return owners


def test_lexical_batch_matches_original_sql_order_and_independent_single_results(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    owners = population(connection_factory, evidence_ledger, object_registry, tenant)
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    store = states.PostgresObjectLocalStateStore(connection_factory)
    questions = (
        "Atlas",
        "Boreal",
        "waiting receiving reviewer",
        "What changed recently at the company?",
    )
    seeds = (owners[2].object_id,)
    with connection_factory() as c, c.cursor(row_factory=dict_row) as cursor:
        before = [original_rows(cursor, tenant, viewer, snapshot, q, seeds) for q in questions]
        after = states._lexical_candidate_rows(
            cursor, tenant, viewer, snapshot, questions, seeds, ()
        )
    for ordinal, expected in enumerate(before):
        actual = [
            {
                key: value
                for key, value in row.items()
                if key not in {"question_ordinal", "question_rank"}
            }
            for row in after
            if row["question_ordinal"] == ordinal
        ]
        assert actual == expected
    expected = tuple(
        store.search(tenant, viewer, snapshot, q, seed_object_ids=seeds) for q in questions
    )
    actual = store.search_many(tenant, viewer, snapshot, questions, seed_object_ids=seeds)
    assert actual == expected
    assert actual[0].targets[0].object_id == owners[0].object_id
    assert actual[1].targets[0].object_id == owners[1].object_id


def test_lexical_batch_shares_candidate_support_and_membership_work(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
):
    owners = population(connection_factory, evidence_ledger, object_registry, tenant)
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    captured = []
    head_reads = []

    class CountingCursor(psycopg.Cursor):
        def execute(self, query, params=None, **kwargs):
            if "WITH query_inputs AS MATERIALIZED" in str(query):
                captured.append((query, params))
            if str(query).startswith("SELECT * FROM semantic_runs.object_local_state_effects "):
                head_reads.append(params[-1])
            return super().execute(query, params, **kwargs)

    def connect():
        connection = connection_factory()
        connection.cursor_factory = CountingCursor
        return connection

    reads = []
    original = states._visible_entry_records_at_snapshot

    def support(*args, **kwargs):
        reads.append(args[-1])
        return original(*args, **kwargs)

    monkeypatch.setattr(states, "_visible_entry_records_at_snapshot", support)
    store = states.PostgresObjectLocalStateStore(connect)
    actual = store.search_many(tenant, viewer, snapshot, ("Atlas", "Boreal", "reviewer", "Fjord"))
    assert all(result.targets for result in actual)
    assert len(captured) == 1
    assert len(reads) == 1
    assert len(head_reads) == 1
    assert len(head_reads[0]) <= len(owners)
    assert len(head_reads[0]) == len(set(head_reads[0]))
    assert len(reads[0]) == len(set(reads[0]))
    query, params = captured[0]
    with connection_factory() as c:
        plan = c.execute("EXPLAIN (ANALYZE,VERBOSE,FORMAT JSON) " + query, params).fetchone()[0][0][
            "Plan"
        ]

    def walk(node):
        yield node
        for child in node.get("Plans", []):
            yield from walk(child)

    common_identity = [n for n in walk(plan) if n.get("Subplan Name") == "CTE visible_objects"]
    assert len(common_identity) == 1 and common_identity[0]["Actual Loops"] == 1
    latest = next(n for n in walk(plan) if n.get("Subplan Name") == "CTE latest")
    assert not any("formation_context" in value or "summary" in value for value in latest["Output"])
    expansion = [n for n in walk(plan) if n.get("Function Name") == "unnest"]
    assert expansion
    assert sum(n["Actual Loops"] for n in expansion) <= len(owners)
    assert sum(n["Actual Loops"] * n["Actual Rows"] for n in expansion) <= len(owners)


def test_lexical_batch_reauthorizes_support_after_revoke_and_restore(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    owners = population(connection_factory, evidence_ledger, object_registry, tenant)
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    store = states.PostgresObjectLocalStateStore(connection_factory)
    before = store.search_many(tenant, viewer, snapshot, ("Atlas", "Boreal"))
    support = before[0].targets[0].current.active_entries[0].full_support_evidence_ids
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
            "WHERE tenant_id=%s AND evidence_id=ANY(%s)",
            (str(tenant), list(support)),
        )
    after = store.search_many(tenant, viewer, snapshot, ("Atlas", "Boreal"))
    assert not any(t.object_id == owners[0].object_id for t in after[0].targets)
    assert after[1] == before[1]
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=ANY(%s)",
            (str(tenant), list(support)),
        )
    assert store.search_many(tenant, viewer, snapshot, ("Atlas", "Boreal")) == before


def test_lexical_packing_shares_identity_projection_but_keeps_question_context(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
):
    from fyralis.objects import ObjectKind

    owners = [
        register_object(object_registry, tenant, name, f"packing-owner-{i}")
        for i, name in enumerate(("Atlas", "Boreal", "Cobalt"))
    ]
    people = [
        register_object(
            object_registry, tenant, name, f"packing-person-{i}", kind=ObjectKind.PERSON
        )
        for i, name in enumerate(("Ada", "Basil", "Clara"))
    ]
    for owner, person in zip(owners, people, strict=True):
        seed(
            connection_factory,
            evidence_ledger,
            object_registry,
            tenant,
            owner,
            f"{owner.canonical_name} is waiting for {person.canonical_name} to review delivery.",
            participants=(person,),
        )
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    store = states.PostgresObjectLocalStateStore(connection_factory)
    questions = tuple(owner.canonical_name for owner in owners)
    expected = tuple(
        store.search(tenant, viewer, snapshot, question, max_objects=1, max_entries=1)
        for question in questions
    )
    reads = []
    reps = []
    original_context = states._state_context_objects
    original_representatives = states.visible_identity_representatives

    def context(*args, **kwargs):
        reads.append(states._state_context_object_ids(args[3]))
        return original_context(*args, **kwargs)

    def representatives(*args, **kwargs):
        reps.append(args[3])
        return original_representatives(*args, **kwargs)

    monkeypatch.setattr(states, "_state_context_objects", context)
    monkeypatch.setattr(states, "visible_identity_representatives", representatives)
    actual = store._search_lexical_many(
        tenant,
        viewer,
        snapshot,
        questions,
        max_objects=1,
        max_entries=1,
    )
    assert actual == expected
    assert len(reads) == 1
    # One union authorization read and one union packing projection, independent of questions.
    assert len(reps) == 2
    assert set(reads[0]) == {obj.object_id for obj in (*owners, *people)}
    for result, owner, person in zip(actual, owners, people, strict=True):
        assert result.targets[0].object_id == owner.object_id
        assert {obj.object_id for obj in result.context_objects} == {
            owner.object_id,
            person.object_id,
        }
