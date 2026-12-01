"""Source identity and parent context survive authorized, frozen retrieval."""

import pytest

from fyralis.foundation import HandleKind, RunId, TenantId
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    RetrievalBudget,
    RetrievalHandleError,
    RetrievalNotFound,
    SearchAnchorSet,
    SearchRequest,
    anchors_from_contexts,
    make_run_handle,
)
from tests.retrieval.conftest import commit_evidence, principal


def snapshot(retrieval, tenant):
    return retrieval.bootstrap(
        tenant,
        principal(tenant),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("handoffs"),
            question="Inspect sources",
        ),
    ).snapshot


def search(retrieval, tenant, cutoff, question, anchors=None, source_reads=()):
    return retrieval.search(
        tenant,
        principal(tenant),
        SearchRequest(
            questions=(question,),
            source_reads=source_reads,
            snapshot=cutoff,
            anchors=anchors or SearchAnchorSet(mode=BootstrapMode.ANSWER),
            budget=RetrievalBudget(max_results=8, max_characters=8000),
        ),
    )


def test_exact_locator_key_and_followup_keep_identity(evidence_ledger, retrieval, tenant):
    record = commit_evidence(
        evidence_ledger,
        tenant,
        source="issues",
        item="one",
        locator="jira://offline/DEMO-112",
        content="The rare requirement.",
    )
    cutoff = snapshot(retrieval, tenant)
    for query in ("Read jira://offline/DEMO-112", "Read DEMO-112"):
        result = search(retrieval, tenant, cutoff, query)
        assert record.candidate.source_locator in {
            e.source_locator for e in result.results.visible_evidence
        }
    item = next(
        e
        for e in result.results.visible_evidence
        if e.source_locator == record.candidate.source_locator
    )
    follow = search(
        retrieval, tenant, cutoff, f"Read {item.handle}", anchors_from_contexts(result.results)
    )
    assert item.handle in {e.handle for e in follow.results.visible_evidence}
    with pytest.raises(RetrievalNotFound):
        search(retrieval, tenant, cutoff, "Read jira://offline/DEMO-999")


def test_bare_issued_evidence_read_corrects_unknown_reference_without_topical_padding(
    evidence_ledger, retrieval, tenant, monkeypatch
):
    source = commit_evidence(
        evidence_ledger, tenant, source="basis", item="one", content="The exact original."
    )
    commit_evidence(
        evidence_ledger,
        tenant,
        source="basis",
        item="distractor",
        content="Evidence evidence evidence for another unrelated record.",
    )
    cutoff = snapshot(retrieval, tenant)
    reference = make_run_handle(tenant, cutoff, HandleKind.EVIDENCE, str(source.evidence_id))
    anchors = SearchAnchorSet(
        mode=BootstrapMode.ANSWER,
        shown_handles=(reference,),
        shown_evidence_handles=(reference,),
    )
    with pytest.raises(RetrievalHandleError, match="issued Evidence"):
        search(retrieval, tenant, cutoff, "evidence:h_unknown", anchors)

    def no_candidate_discovery(*args, **kwargs):
        raise AssertionError("An exact source read must not run candidate discovery")

    monkeypatch.setattr(retrieval, "_backend_candidates", no_candidate_discovery)
    result = search(retrieval, tenant, cutoff, "evidence:" + reference.token, anchors)
    assert [(e.handle, e.content) for e in result.results.visible_evidence] == [
        (reference, source.candidate.content)
    ]
    assert result.information_needs[0].relevant_handles == (reference,)


@pytest.mark.parametrize("restriction", ["private", "future", "other_tenant"])
def test_bare_evidence_reference_does_not_grant_source_read_authority(
    evidence_ledger, retrieval, tenant, restriction
):
    cutoff = snapshot(retrieval, tenant) if restriction == "future" else None
    source = commit_evidence(
        evidence_ledger,
        TenantId("another") if restriction == "other_tenant" else tenant,
        source="basis",
        item="restricted",
        content="Restricted exact original.",
        compartments=frozenset({"secret"}) if restriction == "private" else frozenset(),
    )
    cutoff = cutoff or snapshot(retrieval, tenant)
    reference = make_run_handle(tenant, cutoff, HandleKind.EVIDENCE, str(source.evidence_id))
    anchors = SearchAnchorSet(
        mode=BootstrapMode.ANSWER,
        shown_handles=(reference,),
        shown_evidence_handles=(reference,),
    )
    result = search(retrieval, tenant, cutoff, "evidence:" + reference.token, anchors)
    assert result.results.visible_evidence == ()
    assert result.information_needs[0].relevant_handles == ()


def test_missing_shorthand_source_is_local_to_its_search_need(evidence_ledger, retrieval, tenant):
    valid_locators = (
        "slack://export/channel/one",
        "jira://offline/DEMO-112",
    )
    for index, locator in enumerate(valid_locators):
        commit_evidence(
            evidence_ledger,
            tenant,
            source="mixed",
            item=str(index),
            locator=locator,
            content=f"Distinct authorized detail {index}.",
        )
    cutoff = snapshot(retrieval, tenant)
    questions = (
        f"read {valid_locators[0]}",
        "read slack://export/channel/nonexistent about restricted details",
        f"read {valid_locators[1]}",
    )
    result = retrieval.search(
        tenant,
        principal(tenant),
        SearchRequest(
            questions=questions,
            snapshot=cutoff,
            anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
            budget=RetrievalBudget(max_results=8, max_characters=8000),
        ),
    )
    assert {item.source_locator for item in result.results.visible_evidence} == set(valid_locators)
    assert tuple(need.question for need in result.information_needs) == questions
    assert result.information_needs[1].relevant_handles == ()
    assert result.information_needs[1].coverage.programs_attempted == 0
    assert "source_read_unavailable" in result.information_needs[1].coverage.omissions
    with pytest.raises(RetrievalNotFound):
        retrieval.search(
            tenant,
            principal(tenant),
            SearchRequest(
                questions=("Compare sources", "Find details"),
                source_reads=(valid_locators[0], "slack://export/channel/nonexistent"),
                snapshot=cutoff,
                anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
            ),
        )


@pytest.mark.parametrize("restriction", ["private", "future", "other_tenant"])
def test_exact_read_cannot_bypass_snapshot_or_access(
    evidence_ledger, retrieval, tenant, restriction
):
    cutoff = snapshot(retrieval, tenant) if restriction == "future" else None
    commit_evidence(
        evidence_ledger,
        TenantId("another") if restriction == "other_tenant" else tenant,
        source="issues",
        item="hidden",
        locator="jira://offline/DEMO-113",
        content="Restricted fact",
        compartments=frozenset({"secret"}) if restriction == "private" else frozenset(),
    )
    cutoff = cutoff or snapshot(retrieval, tenant)
    with pytest.raises(RetrievalNotFound):
        search(retrieval, tenant, cutoff, "Read jira://offline/DEMO-113")


@pytest.mark.parametrize("private", [False, True])
def test_thread_parent_is_expanded_only_if_authorized(evidence_ledger, retrieval, tenant, private):
    root = "slack://export/channel/1"
    commit_evidence(
        evidence_ledger,
        tenant,
        source="chat",
        item="parent",
        locator=root,
        content="The dependency withdrawal affects our project.",
        compartments=frozenset({"secret"}) if private else frozenset(),
    )
    commit_evidence(
        evidence_ledger,
        tenant,
        source="chat",
        item="reply",
        locator="slack://export/channel/2",
        content="PropAMM might replace that dependency.",
        attributes=(("slack_thread_timestamp", "1"),),
    )
    cutoff = snapshot(retrieval, tenant)
    result = search(retrieval, tenant, cutoff, "PropAMM")
    reply = next(e for e in result.results.visible_evidence if e.source_locator.endswith("/2"))
    assert reply.parent_source_locator == root
    assert reply.parent_item_id == "1"
    assert (root in {e.source_locator for e in result.results.visible_evidence}) is not private
    if private:
        with pytest.raises(RetrievalNotFound):
            search(retrieval, tenant, cutoff, f"Read {root}")
    else:
        assert root in {
            e.source_locator
            for e in search(retrieval, tenant, cutoff, f"Read {root}").results.visible_evidence
        }


def test_thread_parent_after_snapshot_is_not_expanded(evidence_ledger, retrieval, tenant):
    commit_evidence(
        evidence_ledger,
        tenant,
        source="chat",
        item="reply",
        locator="slack://export/channel/2",
        content="PropAMM replacement discussion.",
        attributes=(("slack_thread_timestamp", "1"),),
    )
    cutoff = snapshot(retrieval, tenant)
    commit_evidence(
        evidence_ledger,
        tenant,
        source="chat",
        item="parent",
        locator="slack://export/channel/1",
        content="Future parent fact.",
    )
    result = search(retrieval, tenant, cutoff, "PropAMM")
    assert {e.source_locator for e in result.results.visible_evidence} == {
        "slack://export/channel/2"
    }


@pytest.mark.parametrize(
    "query",
    [
        "Retrieve only Jira issue DEMO-112 (Jira Issue 42905) and all of its comments, "
        "especially scope and later cleanup.",
        "For Jira Issue 42905 / DEMO-112, retrieve the issue description, task checklist, "
        "and later comments explaining retention.",
        "Read DEMO-112 and its comments",
        "Return only matching source records, please.",
        "What changed after the apparent shutdown?",
        "Read jira://offline/DEMO-112 and its comments",
    ],
)
def test_structured_issue_family_is_independent_of_wording(
    evidence_ledger, retrieval, tenant, query
):
    root = "jira://offline/DEMO-112"
    for item, locator, content in (
        ("root", root, "Preserve data to avoid days of regeneration."),
        ("early", root + "/comment/early", "Ten pods remain running."),
        ("later", root + "/comment/later", "Closure: zero pods. Automation may restore them."),
        ("noise", "jira://offline/DEMO-113", query * 8),
    ):
        commit_evidence(
            evidence_ledger, tenant, source="issues", item=item, locator=locator, content=content
        )
    cutoff = snapshot(retrieval, tenant)
    result = search(retrieval, tenant, cutoff, query, source_reads=("DEMO-112",))
    locators = {e.source_locator for e in result.results.visible_evidence}
    assert {root, root + "/comment/early", root + "/comment/later"} == locators


@pytest.mark.parametrize("restriction", ["private", "future", "other_tenant"])
def test_issue_family_respects_each_comment_access(evidence_ledger, retrieval, tenant, restriction):
    root = "jira://offline/DEMO-112"
    commit_evidence(
        evidence_ledger, tenant, source="issues", item="root", locator=root, content="Issue summary"
    )
    cutoff = snapshot(retrieval, tenant) if restriction == "future" else None
    commit_evidence(
        evidence_ledger,
        TenantId("another") if restriction == "other_tenant" else tenant,
        source="issues",
        item="hidden-comment",
        locator=root + "/comment/hidden",
        content="Restricted later decision",
        compartments=frozenset({"secret"}) if restriction == "private" else frozenset(),
    )
    cutoff = cutoff or snapshot(retrieval, tenant)
    result = search(
        retrieval,
        tenant,
        cutoff,
        "Retrieve only Jira issue DEMO-112 and all comments",
        source_reads=("DEMO-112",),
    )
    assert {e.source_locator for e in result.results.visible_evidence} == {root}


def test_structured_issue_read_rejects_ambiguous_key(evidence_ledger, retrieval, tenant):
    from fyralis.retrieval import RetrievalHandleError

    for instance in ("one", "two"):
        commit_evidence(
            evidence_ledger,
            tenant,
            source=instance,
            item="root",
            locator=f"jira://{instance}/DEMO-112",
            content="Summary",
        )
    with pytest.raises(RetrievalHandleError, match="ambiguous"):
        search(
            retrieval,
            tenant,
            snapshot(retrieval, tenant),
            "Retrieve only Jira issue DEMO-112 and all comments",
            source_reads=("DEMO-112",),
        )


def test_bounded_family_search_reports_omissions_and_complete_pages_recover_all(
    evidence_ledger, retrieval, tenant
):
    locators = set()
    for i in range(3):
        locator = "jira://offline/DEMO-112" + (f"/comment/{i}" if i else "")
        locators.add(locator)
        commit_evidence(
            evidence_ledger,
            tenant,
            source="issues",
            item=str(i),
            locator=locator,
            content="Long original evidence. " * 200,
        )
    cutoff = snapshot(retrieval, tenant)
    bounded = search(
        retrieval,
        tenant,
        cutoff,
        "Retrieve only Jira issue DEMO-112 and all comments",
        source_reads=("DEMO-112",),
    )
    assert bounded.budget_consumed.truncated
    assert bounded.budget_consumed.omitted_results > 0
    assert len(bounded.results.visible_evidence) < 3
    records = []
    offset = 0
    while True:
        page = retrieval.read_source_page(
            tenant, principal(tenant), cutoff, "jira://offline/DEMO-112", offset=offset
        )
        assert page.total_records == 3
        assert page.snapshot == cutoff
        records.extend(page.context.evidence)
        if page.next_offset is None:
            break
        offset = page.next_offset
    assert len(records) == 3
    assert {record.source_locator for record in records} == locators
    assert all(record.content == "Long original evidence. " * 200 for record in records)


def test_structured_read_resolves_multiple_families_and_rejects_wildcards(
    evidence_ledger, retrieval, tenant
):
    from fyralis.retrieval import RetrievalHandleError

    roots = {"jira://offline/DEMO-112", "jira://offline/DEMO-113"}
    for i, root in enumerate(sorted(roots)):
        commit_evidence(
            evidence_ledger, tenant, source="issues", item=f"root-{i}", locator=root, content="Plan"
        )
        commit_evidence(
            evidence_ledger,
            tenant,
            source="issues",
            item=f"comment-{i}",
            locator=root + "/comment/closure",
            content="Later closure",
        )
    cutoff = snapshot(retrieval, tenant)
    result = search(
        retrieval,
        tenant,
        cutoff,
        "Compare the two histories",
        source_reads=("DEMO-112", "jira://offline/DEMO-113"),
    )
    assert {e.source_locator for e in result.results.visible_evidence} == (
        roots | {root + "/comment/closure" for root in roots}
    )
    with pytest.raises((RetrievalHandleError, RetrievalNotFound)):
        search(retrieval, tenant, cutoff, "Open these", source_reads=("DEMO-*",))
