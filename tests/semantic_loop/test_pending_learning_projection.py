"""Pending support is scoped operational metadata, never a rewritten State version."""

from psycopg.rows import dict_row

from fyralis.semantic_loop.object_states import (
    _access_scope_digest,
    _mark_pending_learning_support,
)
from tests.retrieval.conftest import principal


def test_pending_projection_is_tenant_and_access_scoped_and_clears(connection_factory, tenant):
    viewer = principal(tenant)
    scope = _access_scope_digest(viewer)
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        for target, target_scope in (("visible", scope), ("restricted", "different-scope")):
            cursor.execute(
                """INSERT INTO semantic_runs.learning_pending_work
                (tenant_id,learning_scope,access_scope_digest,work_key,work_kind,
                 source_entry_version_ids,first_sequence,through_sequence,target_entry_id)
                VALUES (%s,'learning',%s,%s,'maintenance','{v1}',1,2,%s)""",
                (str(tenant), target_scope, target, target),
            )
        rows = [
            {"entry_id": target, "formation_mode": "synthesized", "statement": "Unchanged"}
            for target in ("visible", "restricted", "unrelated")
        ]
        _mark_pending_learning_support(cursor, tenant, viewer, rows)
        assert rows[0]["basis_quality_flags"] == ["learning_support_review_pending"]
        assert "basis_quality_flags" not in rows[1] and "basis_quality_flags" not in rows[2]
        assert all(row["statement"] == "Unchanged" for row in rows)
        cursor.execute("DELETE FROM semantic_runs.learning_pending_work WHERE work_key='visible'")
        fresh = [{"entry_id": "visible", "formation_mode": "synthesized"}]
        _mark_pending_learning_support(cursor, tenant, viewer, fresh)
        assert "basis_quality_flags" not in fresh[0]
