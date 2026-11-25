"""A cheap necessary substring guard keeps exact Notion regex authority unchanged."""

import itertools
import re
from datetime import UTC, datetime

import pytest

from fyralis.connectors import normalize_document
from fyralis.foundation import PrincipalContext, RunId, TenantId
from fyralis.retrieval import (
    BootstrapMode,
    PostgresRetrieval,
    RetrievalBudget,
    RetrievalNotFound,
    RetrievalSnapshot,
    SearchAnchorSet,
    SearchRequest,
)
from fyralis.retrieval.postgres import _exact_source_reads
from tests.support.retrieval_document_retrieval import (
    _entitlement,
    _ledger,
    _occurrence,
    _principal,
)

PAGE = "3a7901ba000f80f6955ef634fa965120"
URL = f"https://app.notion.com/p/fee-model-{PAGE}"


def _issued_query(reference=URL):
    class NoRows:
        def execute(self, query, params):
            self.query, self.params = query, params

        def fetchall(self):
            return []

    tenant = TenantId("notion-work-unit")
    principal = PrincipalContext(tenant_id=tenant, principal_id="reader", policy_version=1)
    request = SearchRequest(
        questions=("Read the selected source",),
        source_reads=(reference,),
        snapshot=RetrievalSnapshot(
            scope_id=RunId("notion-query-work"),
            frozen_at=datetime(2026, 11, 3, tzinfo=UTC),
            evidence_cutoff_sequence=100,
            semantic_cutoff_version=0,
            object_cutoff_version=0,
            binding_cutoff_sequence=0,
            access_policy_version=1,
            access_scope_digest="0" * 64,
        ),
        anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
        budget=RetrievalBudget(max_results=8, max_characters=4000),
    )
    cursor = NoRows()
    with pytest.raises(RetrievalNotFound):
        _exact_source_reads(cursor, tenant, principal, request)
    return cursor.query, cursor.params


def test_exact_notion_lookup_does_not_regex_scan_unrelated_locators():
    query, params = _issued_query()
    assert "CASE WHEN strpos(lower(item.source_locator), %s::text)>0" in query
    assert params[6] == PAGE[:8]
    assert "THEN item.source_locator ~* %s ELSE false END" in query
    # The unchanged full alias regex remains the deciding predicate.
    assert re.search(params[7], URL, re.IGNORECASE)
    unrelated = [f"slack://company/channel/message-{index}" for index in range(1000)]
    regex_calls = 0
    for locator in unrelated:
        if params[6] in locator.lower():
            regex_calls += 1
            re.search(params[7], locator, re.IGNORECASE)
    assert regex_calls == 0


def test_notion_prefilter_preserves_every_supported_optional_hyphen_alias_and_case():
    _query, params = _issued_query()
    prefix, pattern = params[6], params[7]
    groups = (PAGE[:8], PAGE[8:12], PAGE[12:16], PAGE[16:20], PAGE[20:])
    for hyphens in itertools.product(("", "-"), repeat=4):
        identifier = "".join(
            group + (hyphens[index] if index < 4 else "") for index, group in enumerate(groups)
        )
        for host in (
            "https://app.notion.com/p/",
            "https://notion.so/",
            "https://www.notion.so/",
            "https://team.notion.site/",
            "notion://workspace/",
            "http://app.notion.com/p/",
        ):
            for case in (str.lower, str.upper):
                for suffix in ("", "#block=abc", "?source=copy", "/subpage"):
                    locator = case(host + "fee-model-" + identifier) + suffix
                    assert re.search(pattern, locator, re.IGNORECASE)
                    assert prefix in locator.lower()
    for locator in (
        f"https://evil.example/{PAGE}",
        f"https://app.notion.com.evil/p/{PAGE}",
        f"https://app.notion.com/p/a{PAGE[1:]}",
        f"https://app.notion.com/p/{PAGE[:8]}unrelated",
        f"jira://other/{PAGE}",
        "notion://workspace/unrelated",
    ):
        old_match = bool(re.search(pattern, locator, re.IGNORECASE))
        assert old_match == (prefix in locator.lower() and old_match)
    # Native block locators remain exact reads, never page-alias fallbacks.
    _query, block_params = _issued_query(URL + "#block=unavailable")
    assert block_params[6] is None


def test_native_notion_partial_hyphen_uppercase_alias_keeps_registered_section_scope(
    connection_factory,
    tenant,
):
    stored = "https://app.notion.com/p/FEE-MODEL-3A7901BA-000F80F6-955EF634FA965120"
    occurrence = _occurrence(tenant, _entitlement("reader")).model_copy(
        update={"source_locator": stored}
    )
    revision = normalize_document(occurrence)
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(revision, "partial-hyphen-uppercase")
    viewer = _principal(tenant, "reader")
    manifest = ledger.document_manifest(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        viewer,
    )
    assert manifest is not None
    retrieval = PostgresRetrieval(connection_factory)
    snapshot = retrieval.freeze_snapshot(tenant, viewer, RunId("partial-hyphen-prefilter"))
    root = retrieval.read_source_page(tenant, viewer, snapshot, URL)
    assert set(root.evidence_ids) == {s.evidence_id for s in manifest.sections}
    section = manifest.sections[0]
    selected = retrieval.read_source_page(tenant, viewer, snapshot, section.source_locator)
    assert selected.evidence_ids == (section.evidence_id,)
    with pytest.raises(RetrievalNotFound):
        retrieval.read_source_page(tenant, viewer, snapshot, URL + "#block=unavailable")
