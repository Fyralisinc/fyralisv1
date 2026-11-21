"""Business synthesis uses State; checking original records still requires them."""

import pytest

from fyralis.semantic_loop.question_intent import (
    EARLIER_SAVED_CONVERSATION,
    NATIVE_CONVERSATION_HISTORY,
    comparison_question,
    explicit_source_read,
    requires_originals,
    source_references,
    state_retrieval_question,
)


@pytest.mark.parametrize(
    "question",
    [
        "What is the history of the mainnet partner-onboarding plan?",
        "Summarize historical changes in launch readiness and remaining decisions.",
        "What changed between September 10 and September 17?",
        "Compare sources from September 10 and September 17 about the mainnet "
        "partner-onboarding and operational plan. What changed, who proposed it, "
        "and which decisions remained unconfirmed?",
        "Compare the reports regarding partner readiness and remaining launch decisions.",
        "Compare the current and prior reports for partner readiness.",
        "Compare these tickets for readiness.",
        "Compare the current and prior Vega source records for launch readiness.",
        "How did partner-readiness sources change our understanding of launch risk?",
        "What is the human audit status?",
        "Which Goals, plans and open inquiries explain the remaining launch risks?",
    ],
)
def test_company_synthesis_uses_qualified_state(question):
    assert not requires_originals(question)


@pytest.mark.parametrize(
    "question",
    [
        "Quote the original passage about mainnet readiness.",
        "Give the exact words used in the September 10 proposal.",
        "Compare the originals for September 10 and 17.",
        "Compare the original current and prior Vega source records for launch readiness.",
        "Compare sources.",
        "Compare the ticket description with its later comments.",
        "What does the ticket description say versus the comments?",
        "Audit the sources for this claim.",
        "Verify this claim against the source records about launch readiness.",
        "Check whether the cited evidence supports this answer.",
        "Do these claims accurately reflect the cited sources?",
        "Does this source support the claim?",
        "Do these sources contradict the reported launch requirement?",
        "What does the source say about the unconfirmed proposal?",
    ],
)
def test_explicit_original_verification_keeps_raw_source_guard(question):
    assert requires_originals(question)


def test_attached_goal_history_does_not_override_question_intent():
    orientation = (
        "\nSelected pursuit (orientation, not independent Evidence):\n"
        "Compare original sources and quote the historical proposal."
    )
    assert not requires_originals("How has mainnet readiness changed?" + orientation)
    assert requires_originals("Audit the cited sources." + orientation)


def test_source_followup_retrieves_user_subjects_without_prior_assistant_claims():
    current = "From those original records, which of those is finished?"
    prior = "Compare original sources for the permissionless note and the AI SRE bot."
    question = (
        current
        + "\n\nReading context (earlier dialogue):\nQuestion: "
        + prior
        + "\nAnswer: Project Unrelated is finished and the research lead approved it."
    )
    retrieved = state_retrieval_question(question)
    assert current in retrieved and prior in retrieved
    assert "Unrelated" not in retrieved and "research lead" not in retrieved
    assert comparison_question(question)
    assert state_retrieval_question(retrieved) == retrieved
    selected = question + "\nSelected pursuit (orientation, not independent Evidence):\n{}"
    assert state_retrieval_question(selected) == selected


@pytest.mark.parametrize("boundary", (NATIVE_CONVERSATION_HISTORY, EARLIER_SAVED_CONVERSATION))
def test_quoted_history_cannot_choose_the_current_source(boundary):
    history = boundary + "quoted):\nAssistant: The original record for OPS-100 remains open."
    correction = "What did Noora correct?"
    delegation = "Complete this goal."
    for current in (correction, delegation):
        question = current + history
        assert not explicit_source_read(question)
        assert source_references(question) == ()
        assert state_retrieval_question(question) == current

    exact = "Read OPS-200" + history
    assert explicit_source_read(exact)
    assert source_references(exact) == ("OPS-200",)
