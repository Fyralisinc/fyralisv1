"""Offline Markdown -> canonical sections -> bounded exact source -> selective passage."""

import pytest

from fyralis.app.source_trial import TrialSourceImporterV1
from fyralis.connectors.documents import normalize_document
from fyralis.connectors.offline_company import _markdown_blocks
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, PrincipalContext, PrincipalId, RunId
from fyralis.ingestion.trial_adapter import adapt_trial_notion_document_v1
from fyralis.providers.evidence_navigation import EvidenceNavigation
from fyralis.retrieval import (
    BootstrapMode,
    PostgresRetrieval,
    RetrievalBudget,
    SearchAnchorSet,
    SearchRequest,
)
from tests.support.app_source_trial_postgres import _spool
from tests.support.ingestion_trial_adapter import notion_observation


def test_corrected_notion_occurrence_preserves_old_citations_and_selective_reads(
    connection_factory, postgres_database_url, tmp_path
):
    old = notion_observation()
    page_id = "374901ba-000f-8000-8533-f5d2590d27d6"
    old = old.model_copy(
        update={
            "provider_item_id": page_id,
            "immutable_event_id": old.immutable_event_id.replace("page-root", page_id),
            "payload": old.payload.model_copy(update={"page_id": page_id}),
            "container_claim": old.container_claim.model_copy(update={"reference_value": page_id}),
            "source_locator": "https://app.notion.com/p/Architecture-" + page_id.replace("-", ""),
        }
    )
    markdown = (
        "## Purpose\nFirst body.\n## Design\n"
        + "Checkpoint rule detail.\n" * 1800
        + "## End\nFinal body."
    )
    blocks, truncated = _markdown_blocks(markdown, "notion:page-root", 500_000)
    new = old.model_copy(
        update={
            "normalizer_version": "notion-offline-normalizer-v2",
            "payload": old.payload.model_copy(update={"blocks": blocks, "truncated": truncated}),
        }
    )
    importer = TrialSourceImporterV1(connection_factory)
    importer.run((_spool(tmp_path / "old", (old,)),), tmp_path / "old.json")
    with connection_factory() as c:
        original_ids = {
            r[0] for r in c.execute("SELECT evidence_id FROM evidence.items").fetchall()
        }
    tenant = old.authority_assertion.tenant_id
    unrelated = adapt_trial_notion_document_v1(old, AccessLabel(tenant_id=tenant)).model_copy(
        update={
            "document_key": "unrelated-pending",
            "source_locator": "https://notion.invalid/unrelated",
        }
    )
    unrelated_receipt = EvidenceLedger(connection_factory).append_document_revision(
        normalize_document(unrelated), "unrelated-pending"
    )
    with connection_factory() as c:
        pending_before = c.execute(
            "SELECT to_jsonb(t) FROM evidence.document_route_outbox t WHERE event_id=%s",
            (unrelated_receipt.route_event_id,),
        ).fetchone()

    viewer = PrincipalContext(
        tenant_id=tenant, principal_id=PrincipalId("reader"), policy_version=1
    )
    retrieval = PostgresRetrieval(connection_factory)
    before = retrieval.freeze_snapshot(tenant, viewer, RunId("before-recovery"))
    spool = _spool(tmp_path / "new", (new,))
    first = importer.run((spool,), tmp_path / "new.json")
    replay = importer.run((spool,), tmp_path / "replay.json")
    assert first == replay
    assert first.evidence_count > 3
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT to_jsonb(t) FROM evidence.document_route_outbox t WHERE event_id=%s",
                (unrelated_receipt.route_event_id,),
            ).fetchone()
            == pending_before
        )
    with connection_factory() as c:
        old_rows = c.execute(
            "SELECT evidence_id FROM evidence.items WHERE evidence_id=ANY(%s)",
            (list(original_ids),),
        ).fetchall()
        assert {r[0] for r in old_rows} == original_ids
        assert c.execute(
            "SELECT count(*) FROM objects.object_source_refs "
            "WHERE reference_namespace='notion.page.id' AND reference_value=%s",
            (page_id,),
        ).fetchone() == (1,)
    after = retrieval.freeze_snapshot(tenant, viewer, RunId("after-recovery"))
    from fyralis.retrieval import RetrievalStaleSnapshot

    with pytest.raises(RetrievalStaleSnapshot):
        retrieval.search(
            tenant,
            viewer,
            SearchRequest(
                questions=(f"read {old.source_locator}",),
                snapshot=before,
                anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
            ),
        )
    assert all(
        EvidenceLedger(connection_factory).get(tenant, eid, viewer) is not None
        for eid in original_ids
    )
    request = SearchRequest(
        questions=(f"read {new.source_locator} about Checkpoint rule",),
        snapshot=after,
        anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
        budget=RetrievalBudget(max_results=2, max_characters=10000),
    )
    result = retrieval.search(tenant, viewer, request)
    assert 0 < len(result.results.visible_evidence) <= 2
    assert result.results.budget_report.consumed_characters <= 10000
    assert all(len(e.content) <= 8000 for e in result.results.visible_evidence)
    for locator in (
        f"https://app.notion.com/p/{page_id.replace('-', '')}",
        f"https://www.notion.so/{page_id}?source=copy#section",
        f"notion://workspace/{page_id}",
    ):
        variant = retrieval.search(
            tenant,
            viewer,
            request.model_copy(
                update={
                    "questions": (f"read {locator} about Checkpoint rule",),
                }
            ),
        )
        assert variant.results.visible_evidence == result.results.visible_evidence
    records = [
        {"handle": e.handle.token, "content": e.content, "document_key": e.document_key}
        for e in result.results.visible_evidence
    ]
    neighbor_ids = retrieval.document_neighbor_ids(
        tenant, viewer, after, (result.results.visible_evidence[0].handle,)
    )
    adjacent = retrieval.hydrate_evidence(tenant, viewer, after, next(iter(neighbor_ids.values())))
    assert len(adjacent.evidence) <= 2
    assert all(e.document_key.endswith(":notion-offline-normalizer-v2") for e in adjacent.evidence)
    current = {"evidence": records}
    nav = EvidenceNavigation({"evidence": []}, lambda: current)
    nav.questions = ("Checkpoint rule",)
    preview = next(
        p
        for p in nav.project({"evidence": {"upsert": records}})["evidence"]["upsert"]
        if p["content"] is None
    )
    assert preview["content"] is None and preview["partial_view"]
    match = preview["navigation"]["match_locations"][0]
    read = {"evidence": preview["handle"], "start": match["start"], "end": match["end"]}
    passage = nav.read([read])["reads"][0]
    assert "Checkpoint rule" in passage["passages"][0]["text"]
    assert sum(len(p["text"]) for p in passage["passages"]) < len(
        next(r["content"] for r in records if r["handle"] == preview["handle"])
    )
    assert nav.read([read])["reads"][0]["already_read"]
    assert PostgresRetrieval(connection_factory).search(tenant, viewer, request) == result
    current["evidence"] = []
    with pytest.raises(ValueError, match="authorized"):
        nav.read([read])
