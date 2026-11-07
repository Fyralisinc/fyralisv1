"""Exact lookup selects candidates first and saved page batches reuse one fresh membership."""

from unittest.mock import patch

import pytest
from psycopg import sql

from fyralis.retrieval import RetrievalHandleError
from fyralis.semantic_loop import SemanticRunConflict, learning_compat
from tests.retrieval.conftest import commit_evidence, principal
from tests.retrieval.test_learning_handoffs import snapshot
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_exact_source_authorizes_only_matching_candidates_and_keeps_known_ids(
    connection_factory, evidence_ledger, retrieval, tenant
):
    root = "jira://scope/BOUND-1"
    first = commit_evidence(
        evidence_ledger,
        tenant,
        source="bound",
        item="root",
        locator=root,
        content="The release remains subject to an explicit owner check.",
    )
    unrelated = commit_evidence(
        evidence_ledger,
        tenant,
        source="bound",
        item="unrelated",
        locator="jira://scope/OTHER-2",
        content="Unrelated company knowledge.",
    )
    cutoff = snapshot(retrieval, tenant)
    # A real SQL fault at the expensive permission boundary detects a corpus-wide
    # visibility pass, not merely a bounded result packet or a tiny-fixture timer.
    with connection_factory() as connection:
        connection.execute(
            "ALTER FUNCTION evidence.document_evidence_visible_at"
            "(text,text,text,text[],bigint,bigint) "
            "RENAME TO original_document_visibility_for_work_test"
        )
        connection.execute(
            sql.SQL("""
            CREATE FUNCTION evidence.document_evidence_visible_at(
                t text,e text,p text,g text[],c bigint,v bigint
            ) RETURNS boolean LANGUAGE plpgsql STABLE AS $body$
            BEGIN
                IF e = {unrelated} THEN
                    RAISE EXCEPTION 'Visibility checked an unrelated source candidate';
                END IF;
                RETURN evidence.original_document_visibility_for_work_test(t,e,p,g,c,v);
            END
            $body$
        """).format(unrelated=sql.Literal(str(unrelated.evidence_id)))
        )
    with patch(
        "fyralis.retrieval.postgres._resolve_context_handles",
        side_effect=AssertionError("Authorized source IDs were reverse-discovered"),
    ):
        scope, members = retrieval._resolve_source_read(tenant, principal(tenant), cutoff, root)
    assert scope and members == (first.evidence_id,)
    assert (
        retrieval.read_source_page(tenant, principal(tenant), cutoff, root).evidence_ids == members
    )


def test_hidden_locator_duplicate_is_filtered_before_source_ambiguity(
    connection_factory, evidence_ledger, retrieval, tenant
):
    root = "jira://one/BOUND-2"
    first = commit_evidence(
        evidence_ledger,
        tenant,
        source="one",
        item="root",
        locator=root,
        content="Visible release scope.",
    )
    hidden = commit_evidence(
        evidence_ledger,
        tenant,
        source="two",
        item="root",
        locator="jira://two/BOUND-2",
        content="An inaccessible independent source.",
        compartments=frozenset({"private"}),
    )
    cutoff = snapshot(retrieval, tenant)
    assert retrieval.read_source_page(
        tenant, principal(tenant), cutoff, "BOUND-2"
    ).evidence_ids == (first.evidence_id,)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(hidden.evidence_id)),
        )
    with pytest.raises(RetrievalHandleError, match="ambiguous"):
        retrieval.read_source_page(tenant, principal(tenant), cutoff, "BOUND-2")
    # Correcting the ambiguous locator completes the same read without an authority bypass.
    exact = retrieval.read_source_page(tenant, principal(tenant), cutoff, root)
    assert exact.evidence_ids == (first.evidence_id,)


def test_learning_page_batch_resolves_once_and_rechecks_withdrawn_membership(
    connection_factory, evidence_ledger, object_registry, instant, tenant
):
    root = "jira://scope/BOUND-3"
    records = []
    for index in range(25):
        records.append(
            commit_evidence(
                evidence_ledger,
                tenant,
                source="pages",
                item=str(index),
                locator=root if index == 0 else f"{root}/comment/{index:03}",
                content=f"Observation {index}; ownership and readiness stay separately qualified.",
            )
        )
    model = ScientificModel()
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    sid = learning_compat.run_frontier_once(loop, frontier).seed_ids[0]
    request = seed.model_copy(update={"seed_id": sid})
    learning_compat.run_next_seed(loop, request)
    pages = []
    offset = 0
    while True:
        page = loop._retrieval.read_source_page(
            tenant,
            request.principal,
            request.snapshot,
            root,
            offset=offset,
        )
        pages.append(page)
        if page.next_offset is None:
            break
        offset = page.next_offset
    assert len(pages) > 1 and sum(len(p.evidence_ids) for p in pages) == 25
    context = model.hypothesis_requests[-1].model_copy(
        update={
            "source_read_pages": tuple(pages),
            "search_rounds": (),
        }
    )
    # Two contexts with overlapping pages and different offsets still need one complete
    # source membership check; saved bodies and semantic contexts remain untouched.
    before = context.model_dump_json()
    with (
        patch.object(
            loop._retrieval, "_resolve_source_read", wraps=loop._retrieval._resolve_source_read
        ) as resolve,
        patch.object(
            loop._retrieval,
            "hydrate_evidence",
            side_effect=AssertionError("Rehydrated unchanged saved page"),
        ),
    ):
        loop._authorize_source_searches_many(request, (context, context))
    assert resolve.call_count == 1
    assert context.model_dump_json() == before
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private']::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(records[-1].evidence_id)),
        )
    with pytest.raises(SemanticRunConflict, match="changed snapshot or visibility"):
        loop._authorize_source_searches_many(request, (context,))
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(records[-1].evidence_id)),
        )
    with patch.object(
        loop._retrieval, "_resolve_source_read", wraps=loop._retrieval._resolve_source_read
    ) as resolve:
        loop._authorize_source_searches_many(request, (context,))
    assert resolve.call_count == 1
    assert context.model_dump_json() == before
