"""One current authorization of recalled merge families preserves directional semantics."""

from psycopg.rows import dict_row

from fyralis.foundation import ObjectId, TenantId
from fyralis.objects import CorrectIdentityRequest, ObjectKind
from fyralis.objects.identity_family import (
    _visible_identity_families,
    visible_identity_family_members,
    visible_identity_representatives,
)
from tests.retrieval.conftest import commit_evidence, principal, register_object
from tests.semantic_loop.test_identity_continuity import world as world


def _directional_oracle(cursor, tenant, viewer, requested, cutoff=None, evidence_cutoff=None):
    """The previous two-authorization, directed-backtracking algorithm."""
    representatives = visible_identity_representatives(
        cursor,
        tenant,
        viewer,
        requested,
        cutoff,
        evidence_cutoff,
    )
    if not representatives:
        return ()
    cursor.execute(
        """WITH RECURSIVE family(object_id) AS (
          SELECT unnest(%s::text[]) UNION
          SELECT m.source_object_id FROM objects.object_merges m JOIN family f
            ON m.target_object_id=f.object_id WHERE m.tenant_id=%s
              AND (%s::bigint IS NULL OR m.object_registry_version<=%s)
        ) SELECT object_id FROM family ORDER BY object_id""",
        (sorted(set(representatives.values())), str(tenant), cutoff, cutoff),
    )
    members = tuple(ObjectId(row["object_id"]) for row in cursor.fetchall())
    visible = visible_identity_representatives(
        cursor,
        tenant,
        viewer,
        members,
        cutoff,
        evidence_cutoff,
    )
    wanted = set(representatives.values())
    return tuple(item for item in members if visible.get(item) in wanted)


def test_family_union_preserves_full_directional_results_through_cutoffs_and_private_branches(
    world,
):
    w = world
    initial_version = w.registry.object_registry_version(w.tenant)
    branch = register_object(
        w.registry,
        w.tenant,
        "Branch origin",
        "union-branch",
        kind=ObjectKind.PERSON,
    )
    final = register_object(
        w.registry,
        w.tenant,
        "Final owner",
        "union-final",
        kind=ObjectKind.PERSON,
    )
    unrelated = register_object(w.registry, w.tenant, "Unrelated", "union-unrelated")
    w.merge()
    first_merge_version = w.registry.object_registry_version(w.tenant)
    w.merge(branch, w.target, "union-branch-merge")
    w.merge(w.target, final, "union-final-merge")
    current = w.registry.object_registry_version(w.tenant)
    private = commit_evidence(
        w.ledger,
        w.tenant,
        source="union-private",
        item="1",
        content="Private branch identity",
        compartments=frozenset({"secret"}),
    )
    with w.connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(w.tenant), str(branch.object_id), [str(private.evidence_id)]),
        )
    requests = (
        (),
        (w.source.object_id,),
        (w.target.object_id,),
        (final.object_id,),
        (branch.object_id,),
        (unrelated.object_id,),
        (ObjectId("missing"),),
        (w.source.object_id, branch.object_id, unrelated.object_id),
        (branch.object_id, final.object_id, ObjectId("missing")),
    )
    for viewer in (w.viewer, principal(w.tenant, "secret")):
        for cutoff in (initial_version, first_merge_version, current, None):
            with w.connection_factory() as connection, connection.cursor(row_factory=dict_row) as c:
                for requested in requests:
                    expected = _directional_oracle(c, w.tenant, viewer, requested, cutoff)
                    members, representatives = _visible_identity_families(
                        c,
                        w.tenant,
                        viewer,
                        requested,
                        cutoff,
                    )
                    assert members == expected
                    assert set(representatives) == set(expected)
                    assert representatives == visible_identity_representatives(
                        c,
                        w.tenant,
                        viewer,
                        expected,
                        cutoff,
                    )
    # An unreadable intermediate blocks every origin behind it; visible head
    # access must not tunnel through that identity or reveal its other ancestors.
    with w.connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(w.tenant), str(w.target.object_id), [str(private.evidence_id)]),
        )
    with w.connection_factory() as connection, connection.cursor(row_factory=dict_row) as c:
        for requested in (
            (w.source.object_id,),
            (final.object_id,),
            (w.target.object_id, final.object_id),
        ):
            assert _visible_identity_families(c, w.tenant, w.viewer, requested, current)[0] == (
                _directional_oracle(c, w.tenant, w.viewer, requested, current)
            )
        assert visible_identity_family_members(
            c,
            w.tenant,
            w.viewer,
            (final.object_id,),
            current,
        ) == (final.object_id,)
    with w.connection_factory() as connection:
        connection.execute(
            "DELETE FROM objects.identity_definition_support WHERE tenant_id=%s AND object_id=%s",
            (str(w.tenant), str(w.target.object_id)),
        )
    # Revocation never moves across an otherwise visible family's representative.
    with w.connection_factory() as connection, connection.cursor(row_factory=dict_row) as c:
        assert (
            visible_identity_family_members(
                c,
                w.tenant,
                w.viewer,
                (branch.object_id,),
                current,
            )
            == ()
        )
    with w.connection_factory() as connection:
        connection.execute(
            "DELETE FROM objects.identity_definition_support WHERE tenant_id=%s AND object_id=%s",
            (str(w.tenant), str(branch.object_id)),
        )
    with w.connection_factory() as connection, connection.cursor(row_factory=dict_row) as c:
        restored = visible_identity_family_members(
            c,
            w.tenant,
            w.viewer,
            (branch.object_id,),
            current,
        )
        assert set(restored) == {
            w.source.object_id,
            w.target.object_id,
            branch.object_id,
            final.object_id,
        }


def test_family_union_keeps_future_correction_support_out_and_uses_two_queries(world):
    w = world
    cutoff = w.native[0].evidence_sequence
    mapping, _ = w.context("union-later-mapping", w.target)
    with w.connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(w.tenant), str(w.source.object_id), [str(w.initial[0].evidence_id)]),
        )
    w.registry.merge(
        CorrectIdentityRequest(
            tenant_id=w.tenant,
            principal=w.viewer,
            source_object_id=w.source.object_id,
            target_object_id=w.target.object_id,
            expected_object_registry_version=w.registry.object_registry_version(w.tenant),
            evidence_id=mapping.evidence_id,
            quote=mapping.candidate.content,
            reason="Later identity mapping remains later",
        ),
        "union-later-correction",
    )
    version = w.registry.object_registry_version(w.tenant)
    queries = []

    class Count:
        def __init__(self, cursor):
            self.cursor = cursor

        def execute(self, query, params):
            queries.append(query)
            return self.cursor.execute(query, params)

        def fetchall(self):
            return self.cursor.fetchall()

    with w.connection_factory() as connection, connection.cursor(row_factory=dict_row) as c:
        members, reps = _visible_identity_families(
            Count(c),
            w.tenant,
            w.viewer,
            (w.target.object_id,),
            version,
            cutoff,
        )
        assert members == (w.target.object_id,)
        assert reps == {w.target.object_id: w.target.object_id}
        assert len(queries) == 2
        assert sum("WITH RECURSIVE paths" in query for query in queries) == 1
        for requested in (
            (w.source.object_id,),
            (w.target.object_id,),
            (w.source.object_id, w.target.object_id),
        ):
            for at in (cutoff, mapping.evidence_sequence, None):
                actual = _visible_identity_families(
                    c,
                    w.tenant,
                    w.viewer,
                    requested,
                    version,
                    at,
                )[0]
                assert actual == _directional_oracle(
                    c,
                    w.tenant,
                    w.viewer,
                    requested,
                    version,
                    at,
                )
        queries.clear()
        assert _visible_identity_families(
            Count(c),
            TenantId("other"),
            w.viewer,
            (w.source.object_id,),
            version,
        ) == ((), {})
        assert queries == []
