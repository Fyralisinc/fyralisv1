"""Goal producers bind novelty bookkeeping at the canonical proposal scope."""

import json

import pytest

from fyralis.providers.codex_cli import _parse_transport_response
from fyralis.semantic_loop.inquiry_lookup import (
    InquiryReviewRequired,
    InvestigationLookupItem,
    rank_open_inquiries,
    review_inquiry_opening,
)
from fyralis.semantic_loop.types import QuestionUncertainty
from tests.providers.test_goal_gap_answer import answer, metadata
from tests.providers.test_goal_gap_answer import request as gap_request
from tests.providers.test_goal_next_answer import raw
from tests.providers.test_goal_next_answer import request as next_request


@pytest.mark.parametrize("producer", ["gap", "next"])
@pytest.mark.parametrize("reuse", [False, True])
def test_goal_review_binding_matches_canonical_candidates_and_preserves_reuse(producer, reuse):
    inquiries = (
        QuestionUncertainty(
            investigation_id="related",
            question="Certificate issuance timing?",
            materiality="Launch is blocked",
            resolution_need="Issuer confirmation",
        ),
        QuestionUncertainty(
            investigation_id="unrelated",
            question="Bridge operator chart access?",
            materiality="Deployment",
            resolution_need="Artifact credentials",
        ),
    )
    turn = (gap_request() if producer == "gap" else next_request()).model_copy(
        update={"question_uncertainties": inquiries}
    )
    value = answer(metadata()) if producer == "gap" else raw("question")
    proposal = (
        value["calls"][0]["goal_gap"]["supporting_inquiries"][0]
        if producer == "gap"
        else value["calls"][0]["goal_next"]["recommendation"]
    )
    proposal.update(
        question="When is certificate issuance possible?",
        resolution_need="Issuer confirmation",
        novelty_reason=None if reuse else "Distinct deadline",
    )
    proposal.pop("reviewed_investigation_ids")
    proposal["reuse_investigation_id"] = "related" if reuse else None
    call = _parse_transport_response(turn, json.dumps(value).encode()).calls[0]
    decoded = (
        call.goal_gap.supporting_inquiries[0]
        if producer == "gap"
        else call.goal_next.recommendation
    )
    assert decoded.reviewed_investigation_ids == (
        ("related", "unrelated") if reuse else ("related",)
    )
    delivered = tuple(
        InvestigationLookupItem(
            investigation_id=i.investigation_id,
            question=i.question,
            resolution_need=i.resolution_need,
            focus_object_ids=(),
        )
        for i in inquiries
    )
    candidates = rank_open_inquiries(
        delivered,
        "" if reuse else proposal["question"],
        "" if reuse else proposal["resolution_need"],
        (),
    )
    arguments = dict(
        reviewed_ids=decoded.reviewed_investigation_ids,
        novelty_reason=decoded.novelty_reason,
        reuse_id=decoded.reuse_investigation_id,
        access_compartments=(),
    )
    assert review_inquiry_opening(candidates, **arguments) == ("related" if reuse else None)
    # A closed/withdrawn candidate still fails at the canonical writer.
    with pytest.raises(InquiryReviewRequired, match="unavailable"):
        review_inquiry_opening((), **arguments)
    if reuse:
        restricted = tuple(
            i.model_copy(update={"access_compartments": ("private",)}) for i in candidates
        )
        with pytest.raises(InquiryReviewRequired, match="same access scope"):
            review_inquiry_opening(restricted, **arguments)
    else:
        # Reproduce the old host's ambient-ID injection; explicit bad metadata is
        # still rejected rather than silently repaired at canonical admission.
        with pytest.raises(InquiryReviewRequired, match="unavailable"):
            review_inquiry_opening(
                candidates,
                **{
                    **arguments,
                    "reviewed_ids": ("related", "unrelated"),
                },
            )
