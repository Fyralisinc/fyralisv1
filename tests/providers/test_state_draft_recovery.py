"""Rejected proposal edits and interruption recovery never grant publication authority."""

import copy

import pytest

from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from tests.support.providers_state_change_review import case


def test_rejected_candidate_is_corrected_without_regenerating_other_sources():
    request, payload = case("Old answer", "Ambiguous bridge")
    calls = []
    saved = []

    def validate(p, _):
        calls.append(copy.deepcopy(p))
        return (
            ("ambiguous_object[bridge]",)
            if p["source_reviews"][0]["candidates"][0]["current_answer"] == "Ambiguous bridge"
            else ()
        )

    session = StateReviewSession(lambda: request, validator=validate, checkpoint=saved.append)
    rejected = session.stage(payload)
    assert not rejected["settled"]
    assert rejected["admission_errors"] == ("ambiguous_object[bridge]",)
    with pytest.raises(ValueError, match="rejected State proposal is pending"):
        session.finalize({"result": {"reviewed_draft": rejected["repair_digest"]}})
    candidate = copy.deepcopy(payload["source_reviews"][0]["candidates"][0])
    candidate["current_answer"] = "Explicitly attributed report"
    result = session.amend(
        {
            "repair_digest": rejected["repair_digest"],
            "replacements": [
                {
                    "evidence": payload["source_reviews"][0]["evidence"],
                    "candidate_index": 0,
                    "candidate": candidate,
                }
            ],
        }
    )
    assert result["settled"]
    assert len(calls) == 2
    assert (
        session.finalize({"result": {"reviewed_draft": result["draft_digest"]}})["source_reviews"][
            0
        ]["candidates"][0]
        == candidate
    )
    assert saved[-1]["feedback"]["settled"]
    with pytest.raises(ValueError, match="repair digest"):
        session.amend({"repair_digest": rejected["repair_digest"], "replacements": []})


def test_context_issued_during_validation_is_checked_without_rotating_proposal_digest():
    initial, payload = case("Old answer", "New answer")
    retained = initial.model_copy(
        update={
            "required_state_review_entry_handles": (
                ObjectLocalStateEntryHandle(token="newly-visible-entry"),
            )
        }
    )
    current = [initial]
    validated = []

    def validate(_proposal, request):
        validated.append(request)
        current[0] = retained
        return ()

    session = StateReviewSession(lambda: current[0], validator=validate)
    staged = session.stage(payload)
    assert staged["settled"]
    assert validated == [initial, retained]
    initial_digest = StateReviewSession(lambda: initial).stage(payload)["draft_digest"]
    assert staged["draft_digest"] == initial_digest
    assert session.finalize({"result": {"reviewed_draft": staged["draft_digest"]}}) == payload


def test_context_that_keeps_changing_during_validation_cannot_stage():
    initial, payload = case("Old answer", "New answer")
    first = initial.model_copy(update={"protocol_issue_codes": ("first",)})
    second = initial.model_copy(update={"protocol_issue_codes": ("second",)})
    current = [initial]

    def validate(_proposal, _request):
        current[0] = first if current[0] == initial else second
        return ()

    session = StateReviewSession(lambda: current[0], validator=validate)
    staged = session.stage(payload)
    assert not staged["settled"]
    assert "review context changed during validation" in staged["admission_errors"]


def test_restored_previously_valid_proposal_must_pass_current_validator():
    request, payload = case("Old", "New")
    saved = []
    original = StateReviewSession(lambda: request, checkpoint=saved.append)
    accepted = original.stage(payload)
    restored = StateReviewSession(
        lambda: request, restored=saved[-1], validator=lambda *_: ("revoked",)
    )
    with pytest.raises(ValueError):
        restored.finalize({"result": {"reviewed_draft": accepted["draft_digest"]}})
    view = restored.read({"evidence": [payload["source_reviews"][0]["evidence"]]})
    assert set(view["submission"]) == {"source_reviews"}
    rejected = restored.amend({"repair_digest": view["repair_digest"], "replacements": []})
    assert rejected["admission_errors"] == ("revoked",)
    assert not rejected["settled"]


def test_same_session_full_read_is_compact_but_recovery_can_read_full_submission():
    request, payload = case("Old", "Bad")
    saved = []
    session = StateReviewSession(
        lambda: request, validator=lambda *_: ("ambiguous_object[bridge]",), checkpoint=saved.append
    )
    rejected = session.stage(payload)
    compact = session.read({})
    assert compact["repair_digest"] == rejected["repair_digest"]
    assert "submission" not in compact
    assert compact["available_evidence"] == [payload["source_reviews"][0]["evidence"]]
    assert session.read({"evidence": compact["available_evidence"]})["submission"] == {
        "source_reviews": payload["source_reviews"]
    }

    recovered = StateReviewSession(lambda: request, restored=saved[-1])
    assert recovered.read({})["submission"] == payload


def test_missing_response_field_can_be_repaired_by_amendment_or_complete_restage():
    request, payload = case("Old", "New")
    malformed = copy.deepcopy(payload)
    removed = malformed["response"].pop("objects")
    session = StateReviewSession(lambda: request)

    rejected = session.stage(malformed)
    assert not rejected["settled"] and "missing=" in str(rejected["admission_errors"])
    with pytest.raises(ValueError, match="amendment path"):
        session.amend(
            {
                "repair_digest": rejected["repair_digest"],
                "replacements": [{"path": ["identity_batch", "sources"], "value": []}],
            }
        )
    settled = session.amend(
        {
            "repair_digest": rejected["repair_digest"],
            "replacements": [{"path": ["response", "objects"], "value": removed}],
        }
    )
    assert settled["settled"]
    assert session.finalize({"result": {"reviewed_draft": settled["draft_digest"]}}) == payload
    with pytest.raises(ValueError, match="repair digest"):
        session.amend({"repair_digest": rejected["repair_digest"], "replacements": []})

    replacement = StateReviewSession(lambda: request)
    assert not replacement.stage(malformed)["settled"]
    restaged = replacement.stage(payload)
    assert restaged["settled"]
    assert replacement.finalize({"result": {"reviewed_draft": restaged["draft_digest"]}}) == payload


def test_malformed_response_root_is_repairable_without_new_stage():
    request, payload = case("Old", "New")
    malformed = {"response": "not a response"}
    session = StateReviewSession(lambda: request, ordinary=True)
    rejected = session.stage(malformed)
    assert not rejected["settled"]
    settled = session.amend(
        {
            "repair_digest": rejected["repair_digest"],
            "replacements": [{"path": ["response"], "value": payload["response"]}],
        }
    )
    assert settled["settled"]
    assert (
        session.finalize({"result": {"reviewed_draft": settled["draft_digest"]}})["response"]
        == payload["response"]
    )


def test_recovered_rejection_accepts_scoped_path_edit():
    request, payload = case("Old", "Bad")
    saved = []

    def validate(proposal, _):
        answer = proposal["source_reviews"][0]["candidates"][0]["current_answer"]
        return ("ambiguous_object[Bad]",) if answer == "Bad" else ()

    original = StateReviewSession(lambda: request, validator=validate, checkpoint=saved.append)
    rejected = original.stage(payload)
    assert not rejected["settled"]
    recovered = StateReviewSession(lambda: request, validator=validate, restored=saved[-1])
    view = recovered.read({})
    assert view["submission"] == payload
    settled = recovered.amend(
        {
            "repair_digest": view["repair_digest"],
            "replacements": [
                {
                    "path": ["source_reviews", 0, "candidates", 0, "current_answer"],
                    "value": "Good",
                }
            ],
        }
    )
    assert settled["settled"]
    final = recovered.finalize({"result": {"reviewed_draft": settled["draft_digest"]}})
    assert final["source_reviews"][0]["candidates"][0]["current_answer"] == "Good"


def test_settled_draft_path_edit_rotates_digest_and_preserves_other_rows():
    request, payload = case("Old", "Good")
    session = StateReviewSession(lambda: request)
    first = session.stage(payload)
    amended = session.amend(
        {
            "digest": first["draft_digest"],
            "replacements": [
                {
                    "path": ["source_reviews", 0, "candidates", 0, "current_answer"],
                    "value": "Better",
                }
            ],
        }
    )
    assert amended["settled"]
    with pytest.raises(ValueError, match="stale or unknown"):
        session.finalize({"result": {"reviewed_draft": first["draft_digest"]}})
    expected = copy.deepcopy(payload)
    expected["source_reviews"][0]["candidates"][0]["current_answer"] = "Better"
    assert session.finalize({"result": {"reviewed_draft": amended["draft_digest"]}}) == expected


def test_failed_targeted_edit_preserves_previous_valid_draft():
    request, payload = case("Old", "Good")
    session = StateReviewSession(
        lambda: request,
        validator=lambda p, _: (
            ("bad",) if p["source_reviews"][0]["candidates"][0]["current_answer"] == "Bad" else ()
        ),
    )
    good = session.stage(payload)
    bad = copy.deepcopy(payload)
    bad["source_reviews"][0]["candidates"][0]["current_answer"] = "Bad"
    rejected = session.stage(bad)
    with pytest.raises(ValueError, match="rejected State proposal is pending"):
        session.finalize({"result": {"reviewed_draft": good["draft_digest"]}})
    with pytest.raises(ValueError, match="rejected State proposal is pending"):
        session.amend({"digest": good["draft_digest"], "replacements": []})
    settled = session.amend(
        {
            "repair_digest": rejected["repair_digest"],
            "replacements": [
                {
                    "path": ["source_reviews", 0, "candidates", 0, "current_answer"],
                    "value": "Good",
                }
            ],
        }
    )
    assert settled["settled"]
    assert session.finalize({"result": {"reviewed_draft": settled["draft_digest"]}}) == payload
