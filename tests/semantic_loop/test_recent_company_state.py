"""A recent company overview must reach recent authorized knowledge across subjects."""

from datetime import UTC, datetime

import pytest

from fyralis.semantic_loop import PostgresObjectLocalStateStore
from fyralis.semantic_loop.question_intent import (
    broader_state_requested,
    recent_company_question,
    state_retrieval_question,
)
from tests.retrieval.conftest import principal, register_object
from tests.support.semantic_loop_state_discovery import answer_snapshot, seed


@pytest.mark.parametrize(
    "question",
    [
        "what's the most important thing that happened in the company recently?",
        "What's new in the business?",
        "What happened lately?",
    ],
)
def test_recent_company_intent(question):
    assert recent_company_question(question)


@pytest.mark.parametrize(
    "question",
    [
        "What is the latest on Vega?",
        "Compare September 10 and 17.",
        "What is the company insurance status?",
        "Is the new company insurance active?",
    ],
)
def test_topical_questions_keep_their_ranking(question):
    assert not recent_company_question(question)


def test_broader_followup_keeps_user_scope_and_excludes_assistant_anchoring():
    question = (
        "why dont you search across more state entries?\n\n"
        "Reading context (Conversation):\n"
        "Question: what's the most important thing that happened in the company recently?\n"
        "Answer: Mosaic testing was most important.\n"
    )
    assert broader_state_requested(question)
    assert recent_company_question(question)
    assert "Mosaic" not in state_retrieval_question(question)
    assert "company recently" in state_retrieval_question(question)
    assert not broader_state_requested("How does search work?")
    assert not broader_state_requested("Don't search more; just explain the last answer.")


def test_recent_source_time_not_processing_time_nomination_or_word_similarity(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    viewer = principal(tenant)
    old = register_object(object_registry, tenant, "Old Plan", "old-plan")
    new = register_object(object_registry, tenant, "Launch", "launch")
    partner = register_object(object_registry, tenant, "Partners", "partners")
    private = register_object(object_registry, tenant, "Private", "private")
    for owner, text, date, author in (
        (old, "Most important recent company news: a test is planned.", "2024-08-01", viewer),
        (new, "Production validation remains conditional on safety checks.", "2026-09-17", viewer),
        (partner, "Partner-specific deployment loadouts are being prepared.", "2026-09-16", viewer),
        (
            private,
            "Confidential financing announcement.",
            "2026-09-18",
            principal(tenant, "private"),
        ),
    ):
        seed(
            connection_factory,
            evidence_ledger,
            object_registry,
            tenant,
            owner,
            text,
            viewer=author,
            source_created_at=datetime.fromisoformat(date).replace(tzinfo=UTC),
        )
    question = "what's the most important thing that happened in the company recently?"
    snapshot = answer_snapshot(connection_factory, tenant, viewer, question)
    store = PostgresObjectLocalStateStore(connection_factory)
    found = store.search(
        tenant,
        viewer,
        snapshot,
        question,
        candidate_entry_version_ids=(f"{old.object_id}-role-v1",),
        max_entries=2,
    )
    entries = [e for t in found.targets if t.current for e in t.current.active_entries]
    assert [e.entry_version_id for e in entries] == [
        f"{new.object_id}-role-v1",
        f"{partner.object_id}-role-v1",
    ]
    assert found.selection_truncated
    assert private.object_id not in {t.object_id for t in found.targets}
    # The changed global ordering must not displace an explicitly requested old topic.
    topical = store.search(tenant, viewer, snapshot, "What is Old Plan's status?", max_entries=1)
    assert topical.targets[0].object_id == old.object_id


def test_recent_large_original_does_not_crowd_out_other_company_events(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    viewer = principal(tenant)
    for i in range(4):
        owner = register_object(object_registry, tenant, f"Component {i}", f"component-{i}")
        seed(
            connection_factory,
            evidence_ledger,
            object_registry,
            tenant,
            owner,
            f"Reference manual describes component {i}.",
            source_created_at=datetime(2026, 9, 20, tzinfo=UTC),
            source_locator="https://example.test/reference-manual",
        )
    launch = register_object(object_registry, tenant, "Launch", "launch")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        launch,
        "Launch validation has started, with readiness gaps still open.",
        source_created_at=datetime(2026, 9, 17, tzinfo=UTC),
    )
    question = "What happened in the company recently?"
    snapshot = answer_snapshot(connection_factory, tenant, viewer, question)
    result = PostgresObjectLocalStateStore(connection_factory).search(
        tenant,
        viewer,
        snapshot,
        question,
        max_entries=2,
    )
    assert launch.object_id in {t.object_id for t in result.targets}
