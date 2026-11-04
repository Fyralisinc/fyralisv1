import copy

from fyralis.providers.state_review_session import StateReviewSession
from tests.support.providers_state_change_review import case


def test_rejected_stage_does_not_freeze_and_can_be_corrected():
    request, payload = case("LNS-22 is in progress.", "LNS-22 is Done.", existing=True)
    checked = []

    def validate(value, context):
        checked.append(copy.deepcopy(value))
        return ("ambiguous_object[bridge]",) if len(checked) == 1 else ()

    session = StateReviewSession(lambda: request, validator=validate)
    rejected = session.stage(payload)
    assert rejected["admission_errors"] == ("ambiguous_object[bridge]",)
    assert "draft_digest" not in rejected
    assert not session._core.has_draft
    accepted = session.amend({"repair_digest": rejected["repair_digest"], "replacements": []})
    assert "draft_digest" in accepted
    assert session._core.has_draft


def test_rejected_amend_preserves_prior_draft():
    request, payload = case("LNS-22 is in progress.", "LNS-22 is Done.", existing=True)
    allow = True

    def validate(value, context):
        return () if allow else ("citation_admission_failed",)

    session = StateReviewSession(lambda: request, validator=validate)
    staged = session.stage(payload)
    original = session._core.proposal()
    allow = False
    rejected = session.amend(
        {
            "digest": staged["draft_digest"],
            "replacements": [],
        }
    )
    assert rejected["admission_errors"] == ("citation_admission_failed",)
    assert session._core.proposal() == original
    assert session._core.finish(staged["draft_digest"]) == original


def test_rejected_full_restage_preserves_valid_proposal():
    request, payload = case("LNS-22 open.", "LNS-22 done.", existing=True)
    allow = True

    def validate(value, context):
        return () if allow else ("unissued_reference",)

    session = StateReviewSession(lambda: request, validator=validate)
    accepted = session.stage(payload)
    invalid = copy.deepcopy(payload)
    invalid["source_reviews"][0]["candidates"][0]["object"] = "unissued"
    allow = False
    rejected = session.stage(invalid)
    assert rejected["admission_errors"] == ("unissued_reference",)
    assert session._core.finish(accepted["draft_digest"]) == payload
