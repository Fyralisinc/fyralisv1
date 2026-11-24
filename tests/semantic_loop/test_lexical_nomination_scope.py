"""Nominate before costly native labels without losing named non-owner relationships."""

import pytest
from psycopg.rows import dict_row

import fyralis.semantic_loop.object_states as states
from fyralis.foundation import ObjectId
from fyralis.objects import ObjectKind
from tests.app.test_catalog_state_lookup_flow import _seed_state
from tests.retrieval.conftest import commit_evidence, principal, register_object
from tests.support.app_shared_identity_batch import staged
from tests.support.lexical_before_query import original_rows
from tests.support.semantic_loop_state_discovery import answer_snapshot, seed


def _nodes(plan):
    yield plan
    for child in plan.get("Plans", ()):
        yield from _nodes(child)


def test_identity_projection_excludes_unrelated_registry_and_detects_broad_mutation(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    owner = register_object(object_registry, tenant, "Atlas", "narrow-atlas")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Atlas awaits inspection.",
    )
    for i in range(48):
        register_object(object_registry, tenant, f"Unrelated label {i}", f"unrelated-{i}")
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    captured = []

    class Capture:
        def __init__(self, cursor, broad=False):
            self.cursor, self.broad = cursor, broad

        def execute(self, query, params=None):
            if "WITH query_inputs AS MATERIALIZED" in query:
                if self.broad:
                    query = query.replace(
                        "AND object.object_id IN (\n"
                        "                  SELECT object_id FROM latest UNION SELECT object_id "
                        "FROM name_candidates\n              )",
                        "",
                    )
                captured.append((query, params))
            return self.cursor.execute(query, params)

        def fetchall(self):
            return self.cursor.fetchall()

    plans, results = [], []
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        for broad in (False, True):
            results.append(
                states._lexical_candidate_rows(
                    Capture(cursor, broad),
                    tenant,
                    viewer,
                    snapshot,
                    ("Atlas",),
                    (),
                    (),
                )
            )
            query, params = captured[-1]
            plans.append(
                connection.execute(
                    "EXPLAIN (ANALYZE,VERBOSE,FORMAT JSON) " + query,
                    params,
                ).fetchone()[0][0]["Plan"]
            )
    assert results[0] == results[1] and results[0]

    def bounded(plan):
        identities = next(
            node for node in _nodes(plan) if node.get("Subplan Name") == "CTE identity_objects"
        )
        assert identities["Actual Rows"] <= 1, "unrelated identities entered expensive projection"

    bounded(plans[0])
    with pytest.raises(AssertionError, match="unrelated identities"):
        bounded(plans[1])


def test_named_native_label_without_own_state_still_discovers_related_owner(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    owner = register_object(object_registry, tenant, "Kiln A", "related-kiln")
    person = register_object(
        object_registry, tenant, "native-user-17", "related-person", kind=ObjectKind.PERSON
    )
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "The inspection requires confirmation.",
        participants=(person,),
    )
    label = commit_evidence(
        evidence_ledger,
        tenant,
        source="directory",
        item="17",
        content="Maya Engineer is native-user-17.",
    )
    with connection_factory() as connection:
        for kind, key in (("object", str(person.object_id)), ("label", "Maya Engineer")):
            connection.execute(
                "INSERT INTO objects.native_identity_support VALUES (%s,%s,%s,%s,%s)",
                (str(tenant), str(person.object_id), kind, key, str(label.evidence_id)),
            )
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    question = "Maya Engineer"
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        old = original_rows(cursor, tenant, viewer, snapshot, question, ())
        current = states._lexical_candidate_rows(
            cursor,
            tenant,
            viewer,
            snapshot,
            (question,),
            (),
            (),
        )
    assert [
        {k: v for k, v in row.items() if k not in {"question_ordinal", "question_rank"}}
        for row in current
    ] == old
    assert {ObjectId(row["object_id"]) for row in current} == {owner.object_id}
    found = states.PostgresObjectLocalStateStore(connection_factory).search(
        tenant,
        viewer,
        snapshot,
        question,
    )
    assert {target.object_id for target in found.targets} == {owner.object_id}
    assert any(item.canonical_name == "Maya Engineer" for item in found.context_objects)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(label.evidence_id)),
        )
    revoked = states.PostgresObjectLocalStateStore(connection_factory).search(
        tenant,
        viewer,
        snapshot,
        question,
    )
    assert not revoked.targets


def test_per_question_shortlist_precedes_window_projection_with_exact_old_boundary(
    connection_factory,
    tenant,
):
    app, _, viewer = staged(connection_factory, tenant, ())
    owner = register_object(app.objects, tenant, "Atlas", "lexical-limit-owner")
    source = commit_evidence(
        app.evidence,
        tenant,
        source="lexical-limit",
        item="controls",
        content="Atlas baseline controls remain in effect.",
    )
    count = states.MAX_QUESTION_STATE_ENTRIES * 4 + 7
    _seed_state(app, tenant, viewer, owner, source, count)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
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

    questions = ("Atlas", "baseline control")
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        expected = [original_rows(cursor, tenant, viewer, snapshot, q, ()) for q in questions]
        actual = states._lexical_candidate_rows(
            Capture(cursor),
            tenant,
            viewer,
            snapshot,
            questions,
            (),
            (),
        )
        for ordinal, rows in enumerate(expected):
            assert [
                {k: v for k, v in row.items() if k not in {"question_ordinal", "question_rank"}}
                for row in actual
                if row["question_ordinal"] == ordinal
            ] == rows
        query, params = captured[-1]
        plan = connection.execute(
            "EXPLAIN (ANALYZE,VERBOSE,FORMAT JSON) " + query,
            params,
        ).fetchone()[0][0]["Plan"]
    windows = [
        node
        for node in _nodes(plan)
        if node["Node Type"] == "WindowAgg"
        and any("row_number()" in output for output in node.get("Output", ()))
    ]
    # One global partitioned window replaces the old per-question lateral window.
    # Exact original rows/order above still bind each question's old shortlist;
    # the executor must cap every partition and join compact candidates only once.
    cap = states.MAX_QUESTION_STATE_ENTRIES * 4
    assert len(windows) == 1 and windows[0]["Actual Loops"] == 1
    assert windows[0]["Actual Rows"] == len(questions) * cap
    assert str(cap) in windows[0]["Run Condition"]
    assert all(
        sum(row["question_ordinal"] == ordinal for row in actual) == cap
        for ordinal in range(len(questions))
    )
    eligible = next(
        node for node in _nodes(plan) if node.get("Subplan Name") == "CTE eligible_candidates"
    )
    assert eligible["Actual Loops"] == 1
    scans = [node for node in _nodes(eligible) if node.get("CTE Name") in {"candidate_ids", "base"}]
    assert {node["CTE Name"] for node in scans} == {"candidate_ids", "base"}
    assert all(node["Actual Loops"] == 1 for node in scans)
