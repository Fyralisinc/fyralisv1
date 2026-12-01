"""Current reference rights run on the requested family, not the tenant catalog."""

import json

import psycopg
import pytest

from fyralis.foundation import SourceInstanceId
from fyralis.objects import AddSourceReferenceRequest, MergeObjectsRequest, SourceReferenceInput
from fyralis.objects.identity_context import IdentityContextReader
from tests.support.objects_postgres_registry import _commit_evidence, _principal, _register


def _authority_work(plan, maximum):
    checks = []

    def visit(node):
        predicate = node.get("Filter", "")
        if (
            "objects.identity_visible" in predicate
            or "objects.identity_reference_visible" in predicate
        ):
            checks.append(
                (node["Actual Rows"] + node.get("Rows Removed by Filter", 0)) * node["Actual Loops"]
            )
        for child in node.get("Plans", []):
            visit(child)

    visit(plan[0]["Plan"])
    assert checks, "the actual current-authority predicates must remain in the executed plan"
    assert max(checks) <= maximum, (
        f"reference hydration evaluated {max(checks)} rows, expected {maximum}"
    )
    return checks


def test_native_reference_hydration_limits_current_authority_work_to_merged_family(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    record_property,
):
    principal = _principal(tenant)
    target = _register(object_registry, tenant, "Target engineer", "target").object
    original = _register(object_registry, tenant, "Former engineer", "original").object
    unrelated = _register(object_registry, tenant, "Unrelated engineer", "unrelated").object
    target_proof = _commit_evidence(
        evidence_ledger, tenant, "Target account exists.", "target-proof"
    )
    open_proof = _commit_evidence(evidence_ledger, tenant, "Former account exists.", "open-proof")
    private_proof = _commit_evidence(
        evidence_ledger,
        tenant,
        "Private account exists.",
        "private-proof",
        compartments=frozenset({"private"}),
    )
    trigger = _commit_evidence(evidence_ledger, tenant, "Target engineer has an update.", "trigger")
    future_proof = _commit_evidence(
        evidence_ledger, tenant, "Later account exists.", "future-proof"
    )
    private_trigger = _commit_evidence(
        evidence_ledger,
        tenant,
        "Target engineer has a private update.",
        "private-trigger",
        compartments=frozenset({"private"}),
    )

    def reference(owner, value, proof):
        object_registry.add_source_reference(
            AddSourceReferenceRequest(
                tenant_id=tenant,
                object_id=owner,
                source_reference=SourceReferenceInput(
                    source_instance_id=SourceInstanceId("object-test-source"),
                    namespace="employee.account",
                    value=value,
                ),
            ),
            "reference-" + value,
        )
        with connection_factory() as c:
            c.execute(
                "INSERT INTO objects.native_identity_support "
                "SELECT tenant_id,object_id,'reference',source_reference_id,%s "
                "FROM objects.object_source_refs WHERE tenant_id=%s AND reference_value=%s",
                (str(proof.evidence_id), str(tenant), value),
            )

    reference(target.object_id, "target-public", target_proof)
    reference(original.object_id, "origin-public", open_proof)
    reference(original.object_id, "origin-private", private_proof)
    reference(original.object_id, "origin-future", future_proof)
    object_registry.merge(
        MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=original.object_id,
            target_object_id=target.object_id,
            expected_object_registry_version=object_registry.object_registry_version(tenant),
        ),
        "merge-origin",
    )
    # This population matches the observed reference fanout. It deliberately has
    # native proof checks, so a one-row result cannot hide a catalog-wide predicate.
    with connection_factory() as c:
        c.execute(
            "INSERT INTO objects.object_source_refs "
            "(tenant_id,source_reference_id,object_id,source_instance_id,reference_namespace,"
            "reference_value,created_at,created_registry_version) "
            "SELECT %s,'noise-'||n,%s,'object-test-source','employee.account','noise-'||n,"
            "now(),1 FROM generate_series(1,3214) n",
            (str(tenant), str(unrelated.object_id)),
        )
        c.execute(
            "INSERT INTO objects.native_identity_support "
            "SELECT tenant_id,object_id,'reference',source_reference_id,%s "
            "FROM objects.object_source_refs WHERE tenant_id=%s AND object_id=%s",
            (str(target_proof.evidence_id), str(tenant), str(unrelated.object_id)),
        )
        c.execute("ANALYZE objects.object_source_refs")
        c.execute("ANALYZE objects.native_identity_support")

    captured = []

    class Capture(psycopg.Cursor):
        def execute(self, query, params=None, **kwargs):
            text = query.as_string(self) if hasattr(query, "as_string") else str(query)
            if text.startswith("WITH RECURSIVE family(issued_id,member_id)"):
                captured.append((text, params))
            return super().execute(query, params, **kwargs)

    def connect():
        connection = connection_factory()
        connection.cursor_factory = Capture
        return connection

    reader = IdentityContextReader(connect, evidence_ledger, object_registry)

    def read(viewer=principal, source=trigger, cutoff=None):
        context, _ = reader.read(
            tenant,
            viewer,
            source.evidence_id,
            (),
            cutoff,
            candidate_ids=(target.object_id,),
        )
        assert len(context.candidates) == 1
        assert context.candidates[0].object_id == target.object_id
        return {r.value for r in context.candidates[0].native_references}

    assert read() == {"target-public", "origin-public"}
    query, params = captured[-1]
    assert read(cutoff=private_trigger.evidence_sequence) == {
        "target-public",
        "origin-public",
        "origin-future",
    }
    assert read(_principal(tenant, "private"), private_trigger) == {
        "target-public",
        "origin-public",
        "origin-private",
        "origin-future",
    }
    # Current permission withdrawal and restoration change the same historical
    # read; no earlier successful hydration may become an authorization cache.
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(open_proof.evidence_id)),
        )
    assert read() == {"target-public"}
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(open_proof.evidence_id)),
        )
    assert read() == {"target-public", "origin-public"}

    with connection_factory() as c:
        fixed = c.execute(query, params).fetchall()
        plan = c.execute("EXPLAIN (ANALYZE,FORMAT JSON) " + query, params).fetchone()[0]
        checks = _authority_work(plan, 4)
        unbounded = query.replace(
            "scoped_references AS MATERIALIZED", "scoped_references AS NOT MATERIALIZED"
        )
        # Removing the nomination boundary retains the correct answer, but the
        # plan must expose the renewed full-tenant visibility evaluation.
        assert c.execute(unbounded, params).fetchall() == fixed
        bad_plan = c.execute("EXPLAIN (ANALYZE,FORMAT JSON) " + unbounded, params).fetchone()[0]
        with pytest.raises(AssertionError, match="reference hydration evaluated"):
            _authority_work(bad_plan, 4)
    record_property("identity_reference_authority_rows", json.dumps(checks))
