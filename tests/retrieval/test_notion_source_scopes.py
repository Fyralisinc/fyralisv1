"""Registered Notion roots and native block sections keep distinct frozen scopes."""

import asyncio
import hashlib
import json
from datetime import UTC, datetime

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentOccurrence
from fyralis.foundation import RunId, SourceInstanceId
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.retrieval import (
    BootstrapMode,
    PostgresRetrieval,
    RetrievalBudget,
    RetrievalNotFound,
    RetrievalStaleSnapshot,
    SearchAnchorSet,
    SearchRequest,
)
from tests.retrieval.test_document_retrieval import _section_blocks
from tests.support.retrieval_document_retrieval import (
    _entitlement,
    _ledger,
    _occurrence,
    _principal,
)

PAGE_ID = "374901ba000f80008533f5d2590d27d6"
ROOT = f"https://app.notion.com/p/Architecture-{PAGE_ID}"
ALIASES = (
    ROOT,
    f"https://www.notion.so/{PAGE_ID}?source=copy#section",
    f"notion://workspace/{PAGE_ID}",
)


def _document(tenant, *, second="Second complete detail.", revision=1, prior_sections=()):
    occurrence = _occurrence(
        tenant,
        _entitlement("reader"),
        document_key="notion-native-block-scope",
        blocks=_section_blocks(
            ("First section", "First complete detail."), ("Second section", second)
        ),
    )
    payload = occurrence.model_dump(mode="json")
    payload.update(
        source_locator=ROOT,
        revision_key=f"r{revision}",
        predecessor_revision_key=f"r{revision - 1}" if revision > 1 else None,
        revision_order=revision,
        raw_content_digest=hashlib.sha256(
            f"native-notion-{revision}-{second}".encode()
        ).hexdigest(),
    )
    return normalize_document(
        DocumentOccurrence.model_validate_json(json.dumps(payload)), prior_sections=prior_sections
    )


def test_native_notion_root_aliases_and_registered_sections_keep_exact_scope(
    connection_factory, tenant
):
    ledger = _ledger(connection_factory, tenant)
    revision = _document(tenant)
    ledger.append_document_revision(revision, "native-notion-r1")
    assert len(revision.sections) == 2
    assert all(section.source_locator.startswith(ROOT + "#block=") for section in revision.sections)
    viewer = _principal(tenant, "reader")
    manifest = ledger.document_manifest(
        tenant, SourceInstanceId("knowledge-docs"), revision.occurrence.document_key, viewer
    )
    assert manifest is not None
    expected = {section.evidence_id for section in manifest.sections}
    retrieval = PostgresRetrieval(connection_factory)
    snapshot = retrieval.freeze_snapshot(tenant, viewer, RunId("native-notion-scopes"))

    def read(payload):
        assert payload["seed_id"] == "native-notion"
        return retrieval.read_source_page(
            tenant, viewer, snapshot, payload["source_locator"], offset=payload.get("offset", 0)
        ).model_dump(mode="json")

    with CodexSearchMcpServer(None, learning_pass_tools={"read_learning_source": read}) as server:

        async def exercise():
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                root_scopes = []
                for locator in ALIASES:
                    result = await session.call_tool(
                        "read_learning_source",
                        {"seed_id": "native-notion", "source_locator": locator},
                    )
                    assert not result.is_error, result
                    page = result.structured_content
                    assert page["total_records"] == 2 and page["next_offset"] is None
                    assert set(page["evidence_ids"]) == expected
                    assert [e["section_ordinal"] for e in page["context"]["evidence"]] == [1, 2]
                    root_scopes.append(page["source_scope_id"])
                assert root_scopes[0] and len(set(root_scopes)) == 1
                section_scopes = []
                for section in manifest.sections:
                    result = await session.call_tool(
                        "read_learning_source",
                        {"seed_id": "native-notion", "source_locator": section.source_locator},
                    )
                    assert not result.is_error, result
                    page = result.structured_content
                    assert page["total_records"] == 1 and page["next_offset"] is None
                    assert page["evidence_ids"] == [section.evidence_id]
                    section_scopes.append(page["source_scope_id"])
                assert len(set(section_scopes)) == 2
                assert not set(section_scopes) & set(root_scopes)

        asyncio.run(exercise())
    with pytest.raises(RetrievalNotFound):
        retrieval.read_source_page(tenant, viewer, snapshot, ROOT + "#block=unavailable")
    assert set(retrieval.read_source_page(tenant, viewer, snapshot, ROOT).evidence_ids) == expected


def test_notion_root_scope_tracks_active_revision_and_fresh_entitlement(connection_factory, tenant):
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(_document(tenant), "notion-first")
    viewer = _principal(tenant, "reader")
    first = ledger.document_manifest(
        tenant, SourceInstanceId("knowledge-docs"), "notion-native-block-scope", viewer
    )
    assert first is not None
    retrieval = PostgresRetrieval(connection_factory)
    before = retrieval.freeze_snapshot(tenant, viewer, RunId("notion-before-revision"))
    ledger.append_document_revision(
        _document(
            tenant,
            second="Changed second detail.",
            revision=2,
            prior_sections=ledger.prior_document_sections(
                tenant, SourceInstanceId("knowledge-docs"), "notion-native-block-scope", "r1"
            ),
        ),
        "notion-second",
    )
    second = ledger.document_manifest(
        tenant, SourceInstanceId("knowledge-docs"), "notion-native-block-scope", viewer
    )
    assert second is not None
    frozen = retrieval.read_source_page(tenant, viewer, before, ROOT)
    assert set(frozen.evidence_ids) == {section.evidence_id for section in first.sections}
    current = retrieval.freeze_snapshot(tenant, viewer, RunId("notion-current-revision"))
    page = retrieval.read_source_page(tenant, viewer, current, ALIASES[1])
    assert page.source_scope_id != frozen.source_scope_id
    assert set(page.evidence_ids) == {section.evidence_id for section in second.sections}
    assert set(page.evidence_ids) != {section.evidence_id for section in first.sections}
    assert [e.content for e in page.context.evidence] == [
        section.content
        for section in _document(tenant, second="Changed second detail.", revision=2).sections
    ]
    for section in second.sections:
        selected = retrieval.read_source_page(tenant, viewer, current, section.source_locator)
        assert selected.evidence_ids == (section.evidence_id,)
    request = SearchRequest(
        questions=(f"read {ALIASES[1]}",),
        snapshot=current,
        anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
        budget=RetrievalBudget(max_results=8, max_characters=16000),
    )
    result = retrieval.search(tenant, viewer, request)
    assert {
        e.evidence_id for e in retrieval.expose(tenant, viewer, result.results).evidence
    } == set(page.evidence_ids)

    outsider = _principal(tenant, "outsider")
    outside = retrieval.freeze_snapshot(tenant, outsider, RunId("notion-outside"))
    with pytest.raises(RetrievalNotFound):
        retrieval.read_source_page(tenant, outsider, outside, ROOT)
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "notion-native-block-scope",
        _entitlement("other", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "notion-revoke",
    )
    with pytest.raises(RetrievalStaleSnapshot):
        retrieval.read_source_page(tenant, viewer, current, ROOT)
    denied = retrieval.freeze_snapshot(tenant, viewer, RunId("notion-denied"))
    with pytest.raises(RetrievalNotFound):
        retrieval.read_source_page(tenant, viewer, denied, second.sections[0].source_locator)
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "notion-native-block-scope",
        _entitlement("reader", observed_at=datetime(2026, 8, 14, tzinfo=UTC)),
        "notion-restore",
    )
    restored = retrieval.freeze_snapshot(tenant, viewer, RunId("notion-restored"))
    assert set(retrieval.read_source_page(tenant, viewer, restored, ROOT).evidence_ids) == set(
        page.evidence_ids
    )
