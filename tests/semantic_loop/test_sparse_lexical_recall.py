"""Sparse database nomination preserves the independent pre-optimization SQL oracle."""

from psycopg.rows import dict_row

import fyralis.semantic_loop.object_states as states
from tests.retrieval.conftest import principal, register_object
from tests.support.lexical_before_query import original_rows
from tests.support.semantic_loop_state_discovery import answer_snapshot, seed


def test_sparse_sql_keeps_compounds_stopwords_names_seeds_and_retained_rows(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    owners = tuple(
        register_object(object_registry, tenant, name, f"sparse-{n}")
        for n, name in enumerate(("Copper", "Kiln-42", "Mill B", "River Gate"))
    )
    for owner, text in zip(
        owners,
        (
            "Cooling delivery is waiting for the receiving reviewer.",
            "Pressure reached 42 units and production remains unknown.",
            "Copper inspection requires acceptance at gate 17.",
            "All batches are received and held for release.",
        ),
        strict=True,
    ):
        seed(connection_factory, evidence_ledger, object_registry, tenant, owner, text)
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    questions = (
        "Copper",
        "delivery",
        "Kiln-42",
        "copper-42",
        "pressure-42",
        "receiving reviews",
        "and the",
        "unknown",
        "Mill B gate",
        "What changed recently at the company?",
        "no-such-12345",
        "River Gate",
        "batches received",
    )
    with connection_factory() as c, c.cursor(row_factory=dict_row) as cursor:
        for seeds, retained in (
            ((), ()),
            ((owners[0].object_id,), ()),
            ((), (f"{owners[2].object_id}-role-v1",)),
        ):
            expected = [
                original_rows(cursor, tenant, viewer, snapshot, q, seeds, retained)
                for q in questions
            ]
            actual = states._lexical_candidate_rows(
                cursor,
                tenant,
                viewer,
                snapshot,
                questions,
                seeds,
                retained,
            )
            assert [
                [
                    {
                        key: value
                        for key, value in row.items()
                        if key not in {"question_ordinal", "question_rank"}
                    }
                    for row in actual
                    if row["question_ordinal"] == ordinal
                ]
                for ordinal in range(len(questions))
            ] == expected


def test_priority_prefix_keeps_entire_boundary_peer_group_before_exact_ranking(
    connection_factory,
    tenant,
    monkeypatch,
):
    import tests.support.lexical_before_query as oracle
    from tests.app.test_catalog_state_lookup_flow import _seed_state
    from tests.retrieval.conftest import commit_evidence
    from tests.support.app_shared_identity_batch import staged

    monkeypatch.setattr(states, "MAX_QUESTION_STATE_ENTRIES", 1)  # Existing shortlist cap is four.
    monkeypatch.setattr(oracle, "MAX_QUESTION_STATE_ENTRIES", 1)
    app, _, viewer = staged(connection_factory, tenant, ())
    owners = tuple(
        register_object(app.objects, tenant, name, f"prefix-{n}")
        for n, name in enumerate(("Atlas", "Boreal"))
    )
    for owner, count in zip(owners, (3, 6), strict=True):
        source = commit_evidence(
            app.evidence,
            tenant,
            source=owner.canonical_name,
            item="controls",
            content=f"{owner.canonical_name} baseline controls remain.",
        )
        _seed_state(app, tenant, viewer, owner, source, count)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    questions, seeds = ("baseline control", "Boreal"), (owners[0].object_id,)
    captured = []

    class Capture:
        def __init__(self, cursor):
            self.cursor = cursor

        def execute(self, query, params=None):
            if "WITH query_inputs AS MATERIALIZED" in query:
                captured.append((query, params))
            return self.cursor.execute(query, params)

        def fetchall(self):
            return self.cursor.fetchall()

    with connection_factory() as c, c.cursor(row_factory=dict_row) as cursor:
        expected = [original_rows(cursor, tenant, viewer, snapshot, q, seeds) for q in questions]
        actual = states._lexical_candidate_rows(
            Capture(cursor),
            tenant,
            viewer,
            snapshot,
            questions,
            seeds,
            (),
        )
        for ordinal, rows in enumerate(expected):
            assert [
                {
                    key: value
                    for key, value in row.items()
                    if key not in {"question_ordinal", "question_rank"}
                }
                for row in actual
                if row["question_ordinal"] == ordinal
            ] == rows
        query, params = captured[-1]
        plan = c.execute("EXPLAIN (ANALYZE,VERBOSE,FORMAT JSON) " + query, params).fetchone()[0][0][
            "Plan"
        ]

    def nodes(node):
        yield node
        for child in node.get("Plans", ()):
            yield from nodes(child)

    eligible = next(n for n in nodes(plan) if n.get("Subplan Name") == "CTE eligible_candidates")
    scored = next(n for n in nodes(plan) if n.get("Subplan Name") == "CTE scored_candidates")
    assert eligible["Actual Rows"] == 18
    # First question keeps three seeded rows and the whole six-row boundary group
    # whose rank starts at four. Second keeps six named rows, omitting lower seeds.
    assert scored["Actual Rows"] == 15
    assert len(actual) == 8


def test_question_packing_validates_union_heads_once_before_selected_states(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
):
    from tests.semantic_loop.test_lexical_batch_preparation import population

    owners = population(connection_factory, evidence_ledger, object_registry, tenant)
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    original = states._state_record
    validated = []

    def record(row, *args, **kwargs):
        validated.append(row["object_id"])
        return original(row, *args, **kwargs)

    monkeypatch.setattr(states, "_state_record", record)
    result = states.PostgresObjectLocalStateStore(connection_factory)._search_lexical_many(
        tenant,
        viewer,
        snapshot,
        ("waiting receiving reviewer", "Atlas"),
        max_objects=1,
        max_entries=1,
    )
    assert len(result) == 2 and all(len(found.targets) == 1 for found in result)
    assert result[1].targets[0].object_id == owners[0].object_id
    assert len(validated) == len(owners) + sum(len(found.targets) for found in result)
