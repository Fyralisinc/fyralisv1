"""Source identity and explicit backlinks share existing snapshot, access and budget checks."""

from datetime import UTC, datetime

import pytest

from fyralis.connectors import normalize_document
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, RunId, SourceInstanceId
from fyralis.retrieval import (
    BootstrapMode,
    PostgresRetrieval,
    RetrievalBudget,
    RetrievalNotFound,
    RetrievalStaleSnapshot,
    SearchAnchorSet,
    SearchRequest,
)
from tests.support.retrieval_document_retrieval import (
    _entitlement,
    _ledger,
    _occurrence,
    _principal,
)

PAGE = "374901ba000f80008533f5d2590d27d6"
URL = f"https://app.notion.com/p/Architecture-{PAGE}"


def test_named_document_and_backlinks_preserve_scope_bounds_and_replay(connection_factory, tenant):
    ledger = _ledger(connection_factory, tenant)
    occurrence = _occurrence(
        tenant, _entitlement("reader"), title="VK(Predicate) Upgrade Architecture"
    )
    receipt = ledger.append_document_revision(
        normalize_document(occurrence.model_copy(update={"source_locator": URL})), "architecture"
    )
    for i in range(12):
        ledger.append_document_revision(
            normalize_document(
                _occurrence(
                    tenant,
                    _entitlement("reader"),
                    document_key=f"distraction-{i}",
                    title="Unrelated predicate format",
                )
            ),
            f"distraction-{i}",
        )
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("jira"),
            descriptor_version=1,
            source_type="jira",
            semantic_role="issues",
            authority_notes="fixture",
            freshness_notes="fixture",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    reader = _principal(tenant, "reader")
    r = PostgresRetrieval(connection_factory)
    before = r.freeze_snapshot(tenant, reader, RunId("before-backlinks"))
    for key, link in (
        ("real", f"https://www.notion.so/{PAGE}?source=copy#detail"),
        ("pretty", URL),
        ("noise", f"https://app.notion.com.evil/p/{PAGE}"),
        ("opaque", PAGE),
    ):
        ledger.append(
            EvidenceCandidate(
                tenant_id=tenant,
                source_instance_id=SourceInstanceId("jira"),
                source_item_key=key,
                revision_key="r1",
                kind=EvidenceKind.MESSAGE,
                content=f"Issue {key}. References: {link}",
                source_created_at=datetime(2026, 8, 12, tzinfo=UTC),
                source_locator=f"jira://offline/{key}",
                access=AccessLabel(tenant_id=tenant),
            ),
            f"issue-{key}",
        )
    snapshot = r.freeze_snapshot(tenant, reader, RunId("reference-proof"))
    request = SearchRequest(
        questions=("VK Predicate Upgrade Architecture",),
        snapshot=snapshot,
        anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
        budget=RetrievalBudget(max_results=3, max_characters=4000),
    )
    named = r.search(tenant, reader, request)
    assert any(e.document_title == occurrence.title for e in named.results.visible_evidence)
    for url in (URL, f"https://app.notion.com/p/{PAGE}", f"notion://offline/{PAGE}"):
        exact = r.search(tenant, reader, request.model_copy(update={"questions": (f"read {url}",)}))
        assert {e.evidence_id for e in r.expose(tenant, reader, exact.results).evidence} == {
            e.evidence_id for e in receipt.inserted_evidence
        }
    citing = request.model_copy(update={"questions": (f"issues citing {URL}",)})
    result = r.search(tenant, reader, citing)
    assert {e.source_locator for e in result.results.visible_evidence} == {
        "jira://offline/real",
        "jira://offline/pretty",
    }
    assert result.results.budget_report.consumed_characters <= 4000
    assert PostgresRetrieval(connection_factory).search(tenant, reader, citing) == result
    with pytest.raises(RetrievalNotFound):
        r.search(tenant, reader, citing.model_copy(update={"snapshot": before}))
    with pytest.raises(RetrievalNotFound):
        r.search(
            tenant,
            reader,
            request.model_copy(update={"questions": (f"read https://evil.example/{PAGE}",)}),
        )
    outsider = _principal(tenant, "outsider")
    outside = r.freeze_snapshot(tenant, outsider, RunId("no-document-access"))
    with pytest.raises(RetrievalNotFound):
        r.search(
            tenant,
            outsider,
            request.model_copy(update={"snapshot": outside, "questions": (f"read {URL}",)}),
        )
    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _entitlement("other", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "revoke",
    )
    with pytest.raises(RetrievalStaleSnapshot):
        r.search(tenant, reader, request)
