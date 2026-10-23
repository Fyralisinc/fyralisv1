"""Complete direct scopes must remain accessible past ranked Search envelopes."""

import pytest

from tests.retrieval.conftest import commit_evidence, principal
from tests.retrieval.test_learning_handoffs import snapshot


def test_source_pages_reconstruct_all_visible_comments_and_freeze_membership(
    evidence_ledger, retrieval, tenant
):
    root = "jira://offline/DEP-31"
    expected = {}
    for index in range(25):
        locator = root if index == 0 else f"{root}/comment/{index:03}"
        text = f"Complete record {index}; distinct result and qualification."
        commit_evidence(
            evidence_ledger,
            tenant,
            source="issues",
            item=str(index),
            locator=locator,
            content=text,
        )
        expected[locator] = text
    commit_evidence(
        evidence_ledger,
        tenant,
        source="issues",
        item="private",
        locator=f"{root}/comment/private",
        content="Private exception.",
        compartments=frozenset({"private"}),
    )
    cutoff = snapshot(retrieval, tenant)
    commit_evidence(
        evidence_ledger,
        tenant,
        source="issues",
        item="later",
        locator=f"{root}/comment/later",
        content="After the frozen cutoff.",
    )
    offset = 0
    delivered = []
    while True:
        page = retrieval.read_source_page(tenant, principal(tenant), cutoff, root, offset=offset)
        assert page.total_records == 25
        assert (
            retrieval.read_source_page(tenant, principal(tenant), cutoff, root, offset=offset)
            == page
        )
        delivered.extend(page.context.evidence)
        if page.next_offset is None:
            break
        assert page.next_offset == offset + len(page.context.evidence)
        offset = page.next_offset
    assert len(delivered) == len({item.handle for item in delivered}) == 25
    assert {item.source_locator: item.content for item in delivered} == expected
    assert delivered[0].source_locator == root
    with pytest.raises(ValueError, match="beyond"):
        retrieval.read_source_page(tenant, principal(tenant), cutoff, root, offset=25)


def test_large_single_source_record_is_preserved_and_followed_by_continuation(
    evidence_ledger, retrieval, tenant
):
    root = "jira://offline/DEP-32"
    original = "Exact complete qualification. " * 1600
    commit_evidence(
        evidence_ledger,
        tenant,
        source="issues",
        item="large",
        locator=root,
        content=original,
    )
    commit_evidence(
        evidence_ledger,
        tenant,
        source="issues",
        item="comment",
        locator=f"{root}/comment/001",
        content="A later contrary observation.",
    )
    cutoff = snapshot(retrieval, tenant)
    page = retrieval.read_source_page(tenant, principal(tenant), cutoff, root)
    assert page.context.evidence[0].content == original
    assert len(page.context.evidence) == 1 and page.next_offset == 1
    assert (
        retrieval.read_source_page(tenant, principal(tenant), cutoff, root, offset=1).next_offset
        is None
    )


def test_document_pages_preserve_every_active_section_and_recheck_revocation(
    connection_factory, tenant
):
    from datetime import UTC, datetime

    from fyralis.connectors import normalize_document
    from fyralis.foundation import RunId, SourceInstanceId
    from fyralis.retrieval import (
        BootstrapMode,
        BootstrapRequest,
        PostgresRetrieval,
        RetrievalStaleSnapshot,
    )
    from tests.retrieval.test_document_retrieval import _section_blocks
    from tests.support.retrieval_document_retrieval import (
        _entitlement,
        _ledger,
        _occurrence,
        _principal,
    )

    ledger = _ledger(connection_factory, tenant)
    manifest = ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("reader"),
                document_key="complete-doc",
                blocks=_section_blocks(
                    *tuple((f"Section {i}", f"Full qualification {i}.") for i in range(25))
                ),
            )
        ),
        "complete-r1",
    )
    reader = _principal(tenant, "reader")
    retrieval = PostgresRetrieval(connection_factory)
    cutoff = retrieval.bootstrap(
        tenant,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("complete-doc"),
            question="qualification",
        ),
    ).snapshot
    offset = 0
    pages = []
    while True:
        page = retrieval.read_source_page(
            tenant, reader, cutoff, "https://docs.example/complete-doc", offset=offset
        )
        pages.append(page)
        if page.next_offset is None:
            break
        offset = page.next_offset
    delivered = tuple(e for p in pages for e in p.context.evidence)
    assert len(delivered) == len(manifest.inserted_evidence) == 25
    assert [e.section_ordinal for e in delivered] == list(range(1, 26))
    assert {item for p in pages for item in p.evidence_ids} == {
        e.evidence_id for e in manifest.inserted_evidence
    }
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "complete-doc",
        _entitlement("outsider", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "complete-doc-revoke",
    )
    with pytest.raises(RetrievalStaleSnapshot, match="entitlement"):
        retrieval.read_source_page(tenant, reader, cutoff, "https://docs.example/complete-doc")
