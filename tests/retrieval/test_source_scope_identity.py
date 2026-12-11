"""Resolved source scopes preserve namespaces and fresh read authority."""

from unittest.mock import patch

import pytest

from fyralis.retrieval import RetrievalHandleError, RetrievalNotFound
from tests.retrieval.conftest import commit_evidence, principal
from tests.retrieval.test_learning_handoffs import snapshot


def test_source_scope_separates_instances_roots_snapshot_and_withdrawn_membership(
    evidence_ledger,
    retrieval,
    tenant,
    connection_factory,
):
    root = "jira://one/SCOPE-21"
    first = commit_evidence(
        evidence_ledger,
        tenant,
        source="scope-one",
        item="root",
        locator=root,
        content="Release root; readiness remains unknown.",
    )
    child = commit_evidence(
        evidence_ledger,
        tenant,
        source="scope-one",
        item="comment",
        locator=f"{root}/comment/1",
        content="Qualification requires a rollback owner.",
    )
    foreign = commit_evidence(
        evidence_ledger,
        tenant,
        source="foreign",
        item="foreign",
        locator=f"{root}/comment/2",
        content="A different connected source instance must not join this family.",
    )
    cutoff = snapshot(retrieval, tenant)
    page = retrieval.read_source_page(tenant, principal(tenant), cutoff, "SCOPE-21")
    assert set(page.evidence_ids) == {first.evidence_id, child.evidence_id}
    assert foreign.evidence_id not in page.evidence_ids
    exact_child = retrieval.read_source_page(tenant, principal(tenant), cutoff, f"{root}/comment/1")
    assert exact_child.evidence_ids == (child.evidence_id,)
    assert exact_child.source_scope_id != page.source_scope_id
    commit_evidence(
        evidence_ledger,
        tenant,
        source="scope-one",
        item="unrelated",
        locator="jira://one/UNRELATED-5",
        content="A later independent source.",
    )
    later = snapshot(retrieval, tenant)
    assert (
        retrieval.read_source_page(tenant, principal(tenant), later, root).source_scope_id
        != page.source_scope_id
    )

    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private']::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(child.evidence_id)),
        )
    withdrawn = retrieval.read_source_page(
        tenant,
        principal(tenant),
        cutoff,
        root,
        _issued_pages=(page,),
    )
    assert withdrawn.evidence_ids == (first.evidence_id,)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private']::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(first.evidence_id)),
        )
    with pytest.raises(RetrievalNotFound):
        retrieval.read_source_page(tenant, principal(tenant), cutoff, root, _issued_pages=(page,))
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=ANY(%s::text[])",
            (str(tenant), [str(first.evidence_id), str(child.evidence_id)]),
        )
    with patch.object(retrieval, "hydrate_evidence", side_effect=AssertionError("Repeated body")):
        restored = retrieval.read_source_page(
            tenant,
            principal(tenant),
            cutoff,
            root,
            _issued_pages=(page,),
        )
    assert restored.evidence_ids == page.evidence_ids
    assert restored.source_scope_id == page.source_scope_id

    commit_evidence(
        evidence_ledger,
        tenant,
        source="scope-two",
        item="root",
        locator="jira://two/SCOPE-21",
        content="Another instance has the same issue key.",
    )
    ambiguous = snapshot(retrieval, tenant)
    with pytest.raises(RetrievalHandleError, match="ambiguous"):
        retrieval.read_source_page(tenant, principal(tenant), ambiguous, "SCOPE-21")
    other = retrieval.read_source_page(tenant, principal(tenant), ambiguous, "jira://two/SCOPE-21")
    assert other.source_scope_id != restored.source_scope_id


def test_workspace_artifact_read_uses_exact_custody_and_current_access(
    evidence_ledger,
    retrieval,
    tenant,
    connection_factory,
):
    locator = "workspace-artifact:erp-receivables:accepted:1"
    accepted = commit_evidence(
        evidence_ledger,
        tenant,
        source="workspace-custody",
        item="accepted",
        locator=locator,
        content="Receipt allocation ALLOC-14 cleared on the dated finance export.",
    )
    commit_evidence(
        evidence_ledger,
        tenant,
        source="other-workspace",
        item="nested",
        locator=f"fyralis://unrelated/{locator}",
        content="A locator resembling a suffix must not join exact custody.",
    )
    cutoff = snapshot(retrieval, tenant)
    issued = retrieval.read_source_page(tenant, principal(tenant), cutoff, locator)
    assert issued.source_locator == locator
    assert issued.evidence_ids == (accepted.evidence_id,)
    assert "ALLOC-14 cleared" in issued.context.evidence[0].content
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private']::text[] "
            "WHERE evidence_id=%s",
            (str(accepted.evidence_id),),
        )
    with pytest.raises(RetrievalNotFound):
        retrieval.read_source_page(tenant, principal(tenant), cutoff, locator)
