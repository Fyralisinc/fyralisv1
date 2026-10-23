from datetime import timedelta

import pytest

from fyralis.foundation import RunId
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    RetrievalBudget,
    SearchRequest,
    anchors_from_contexts,
)
from fyralis.retrieval.execution import _lexical_focus_query, _lexical_websearch_query
from fyralis.retrieval.query import compile_questions
from tests.retrieval.conftest import commit_evidence, principal


@pytest.mark.parametrize(
    "clause",
    [
        "sources published on 2026-08-09",
        "source created at 2026-08-09T12:00:00Z",
        "source modified before 2026-08-09",
        "evidence recorded after 2026-08-09",
        "sources published between 2026-08-01 and 2026-08-09",
        "source updated from 2026-08-01 to 2026-08-09",
        "evidence recorded in the last 7 days",
    ],
)
def test_temporal_rank_focus_preserves_the_topic_and_original_recall(clause, instant):
    from fyralis.retrieval import SearchAnchorSet

    question = f"Find the plan for 25 million in {clause}."
    frame = compile_questions(
        (question,), SearchAnchorSet(mode=BootstrapMode.ANSWER), frozen_at=instant
    )[0]
    assert frame.time_constraints
    recall = _lexical_websearch_query(frame.full_text)
    assert _lexical_focus_query(frame.full_text, has_time_constraint=True) == (
        '"plan" OR "25" OR "million"'
    )
    assert frame.full_text == question and _lexical_websearch_query(frame.full_text) == recall


def test_temporal_rank_focus_keeps_names_and_leaves_event_dates_alone():
    assert (
        _lexical_focus_query(
            "Find Vega in a source published on 2026-08-09", has_time_constraint=True
        )
        == '"vega"'
    )
    question = "What happened in the plan on 2026-08-09?"
    assert _lexical_focus_query(question) is None
    assert '"2026"' in _lexical_websearch_query(question)
    assert _lexical_focus_query("Find a source published on 2026-99-99") is None


def test_dated_topical_search_prefers_meaning_over_publication_syntax(
    evidence_ledger, retrieval, tenant, instant
):
    viewer = principal(tenant)
    day = instant.date().isoformat()
    target = commit_evidence(
        evidence_ledger,
        tenant,
        source="temporal-focus",
        item="operational-plan",
        content="mainnet operational plan ownership and authority remain proposed.",
        source_created_at=instant,
    )
    commit_evidence(
        evidence_ledger,
        tenant,
        source="temporal-focus",
        item="command-date-noise",
        content=f"Find sources published {day.replace('-', ' ')} mainnet.",
        source_created_at=instant,
    )
    for index in range(5):
        commit_evidence(
            evidence_ledger,
            tenant,
            source="temporal-focus",
            item=f"heartbeat-{index}",
            content="mainnet routine heartbeat status notification.",
            source_created_at=instant,
        )
    for item, date, compartments in (
        ("different-day", instant + timedelta(days=1), frozenset()),
        ("private-same-day", instant, frozenset({"private"})),
    ):
        commit_evidence(
            evidence_ledger,
            tenant,
            source="temporal-focus",
            item=item,
            content="mainnet operational plan ownership authority ownership authority.",
            source_created_at=date,
            compartments=compartments,
        )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("dated-focus-native"),
            question="unrelated preparation",
            budget=RetrievalBudget(max_results=1, max_characters=256),
        ),
    )
    result = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=(
                f"Find the mainnet operational plan ownership in a source published on {day}.",
            ),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
            budget=RetrievalBudget(max_results=1, max_characters=256),
        ),
    )
    assert [item.content for item in result.results.visible_evidence] == [target.candidate.content]
    assert result.budget_consumed.consumed_results == 1
    original = evidence_ledger.get(tenant, target.evidence_id, viewer)
    assert original.candidate.content == result.results.visible_evidence[0].content
