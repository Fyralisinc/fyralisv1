"""Acquisition issues the same authoritative pages without rehydrating delivered bodies."""

from unittest.mock import patch

import pytest

from fyralis.retrieval import BootstrapMode, RetrievalBudget, SearchAnchorSet, SearchRequest
from tests.retrieval.conftest import commit_evidence, principal
from tests.retrieval.test_learning_handoffs import snapshot


@pytest.mark.parametrize("records,large", [(3, False), (25, False), (2, True)])
def test_search_page_proofs_match_direct_reader_and_retain_partial_scope(
    evidence_ledger, retrieval, tenant, records, large
):
    root = "jira://offline/PROOF-1"
    for index in range(records):
        commit_evidence(
            evidence_ledger,
            tenant,
            source="proof",
            item=str(index),
            locator=root if index == 0 else f"{root}/comment/{index:03}",
            content=("Exact complete qualification. " * 1600)
            if large and index == 0
            else f"Observation {index}: release requires a staging test.",
        )
    commit_evidence(
        evidence_ledger,
        tenant,
        source="proof",
        item="hidden",
        locator=f"{root}/comment/hidden",
        content="An inaccessible observation.",
        compartments=frozenset({"private"}),
    )
    cutoff = snapshot(retrieval, tenant)
    request = SearchRequest(
        questions=("release staging",),
        source_reads=(root,),
        snapshot=cutoff,
        anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
        budget=RetrievalBudget(max_results=8, max_characters=100_000),
    )
    before = retrieval.search(tenant, principal(tenant), request)
    with patch.object(
        retrieval, "hydrate_evidence", side_effect=AssertionError("Duplicate hydration")
    ):
        result, pages = retrieval.search_with_source_pages(tenant, principal(tenant), request)
    assert result == before
    emitted = {item.handle: item for item in result.results.visible_evidence}
    offset = 0
    for page in pages:
        assert page.offset == offset and page.total_records == records
        assert all(emitted[item.handle] == item for item in page.context.evidence)
        assert page == retrieval.read_source_page(
            tenant, principal(tenant), cutoff, root, offset=offset
        )
        offset = page.next_offset
    if records <= 3:
        assert pages and offset is None
        if large:
            assert len(pages[0].context.evidence) == 1
            assert pages[0].next_offset == 1
    else:
        assert not pages or offset is not None


def test_ordinary_discovery_does_not_enumerate_source_families(evidence_ledger, retrieval, tenant):
    commit_evidence(
        evidence_ledger, tenant, source="proof", item="one", content="Release staging failed."
    )
    request = SearchRequest(
        questions=("release staging",),
        snapshot=snapshot(retrieval, tenant),
        anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
    )
    with patch.object(
        retrieval, "read_source_page", side_effect=AssertionError("Implicit family read")
    ):
        _, pages = retrieval.search_with_source_pages(tenant, principal(tenant), request)
    assert pages == ()
