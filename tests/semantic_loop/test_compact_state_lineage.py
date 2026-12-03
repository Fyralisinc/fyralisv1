"""Current-body reads retain complete EXTEND proof without historical payloads."""

from datetime import UTC, datetime

from fyralis.foundation import EvidenceId, ObjectId, TenantId
from fyralis.semantic_loop.object_states import _active_entry_rows, _entry_record


def test_full_current_body_reconstructs_thousand_revision_support_using_compact_ancestors():
    now = datetime(2026, 10, 28, tzinfo=UTC)
    lineage = [
        {
            "tenant_id": "test",
            "entry_id": "status",
            "entry_version_id": f"version-{n}",
            "object_id": "owner",
            "access_scope_digest": "a" * 64,
            "operation": "add" if n == 0 else "revise",
            "dimension": "status",
            "basis_state_entry_version_ids": [],
            "basis_evidence_ids": ["source"],
            "grounded_object_ids": ["owner"],
            "predecessor_version_id": None if n == 0 else f"version-{n - 1}",
            "support_mode": "replace" if n == 0 else "extend",
            "formation_mode": "observed",
            "has_statement": True,
        }
        for n in range(1000)
    ]
    root = {
        **lineage[-1],
        "entry_version": 1000,
        "statement": "Current supported wording.",
        "entry_version_digest": "b" * 64,
        "created_at": now,
    }
    queries = []

    class Cursor:
        def execute(self, query, params=None):
            queries.append(query)
            if query.startswith("WITH RECURSIVE"):
                assert "UNION\n" in query and "UNION ALL" not in query
                assert "entry.statement IS NOT NULL AS has_statement" in query
                assert "entry.statement," not in query and "entry.capability" not in query
                assert "entry.entry_version_digest" not in query
                self.result = lineage
            elif "FROM evidence.items" in query:
                self.result = [
                    {
                        "evidence_id": "source",
                        "source_created_at": now,
                        "source_updated_at": None,
                        "attributes": [],
                    }
                ]
            else:
                self.result = [root]

        def fetchall(self):
            return self.result

    current = _entry_record(_active_entry_rows(Cursor(), TenantId("test"), ("version-999",))[0])
    assert current.statement == "Current supported wording."
    assert current.full_support_evidence_ids == (EvidenceId("source"),)
    assert current.full_support_grounded_object_ids == (ObjectId("owner"),)
    assert len(queries) == 3  # History depth changes rows, never full-body or query count.
