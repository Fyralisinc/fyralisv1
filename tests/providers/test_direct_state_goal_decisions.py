"""Direct native State/Goal decisions retain mechanical admission and batch accounting."""

import copy
import json

import jsonschema
import pytest

from fyralis.providers.codex_cli import (
    _belief_reconciliation_output_schema,
    _belief_reconciliation_prompt,
    _parse_belief_reconciliation_response,
)
from fyralis.providers.identity_batch import joint_identity_schema
from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import question_review
from fyralis.semantic_loop.belief_reconciliation import compile_reconciliation
from fyralis.semantic_loop.tools import StateEntryEpistemicForm, UpdateObjectStateCall
from tests.support.providers_question_review import fixture
from tests.support.providers_state_change_review import case


def direct_case():
    request, archived = fixture()
    direct = question_review.normalize(archived, request)
    direct["response"].pop("no_change_evidence_handles", None)
    direct["response"].pop("investigation_assessment", None)
    return request, direct


def test_fresh_prompt_is_not_presented_as_a_repair_task():
    request, _ = direct_case()
    assert "Repair only the cited mechanical admission error" not in (
        _belief_reconciliation_prompt(request)
    )
    correction = request.model_copy(update={"protocol_issue_codes": ("bad_handle",)})
    assert "Repair only the cited mechanical admission error" in (
        _belief_reconciliation_prompt(correction)
    )


def test_direct_schema_has_no_source_or_goal_review_and_compiles_state():
    request, direct = direct_case()
    schema = question_review.direct_schema(
        joint_identity_schema(_belief_reconciliation_output_schema(request)), request
    )
    assert "source_reviews" not in schema["properties"]
    jsonschema.validate(direct, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({**direct, "source_reviews": []}, schema)
    normalized = question_review.normalize(direct, request)
    output = _parse_belief_reconciliation_response(
        request, json.dumps({"response": normalized["response"]}).encode()
    )
    assert compile_reconciliation(request, output).calls


def test_direct_compiler_keeps_model_wording_independent_of_signal_type():
    request, direct = direct_case()
    request = request.model_copy(
        update={
            "evidence": (
                request.evidence[0].model_copy(
                    update={"signal_type": "meeting_transcript.recording.transcript.summary"}
                ),
            )
        }
    )
    answer = "David described a borrowing product with wallet infrastructure."
    direct["response"]["objects"][0]["beliefs"][0]["current_answer"] = answer
    output = _parse_belief_reconciliation_response(
        request, json.dumps({"response": direct["response"]}).encode()
    )
    call = next(
        call
        for call in compile_reconciliation(request, output).calls
        if isinstance(call, UpdateObjectStateCall)
    )
    assert call.add[0].statement == answer
    assert call.add[0].epistemic_form == StateEntryEpistemicForm.GOVERNING_FACT


def test_direct_parser_accepts_unambiguous_evidence_basis_alias():
    request, direct = direct_case()
    belief = direct["response"]["objects"][0]["beliefs"][0]
    belief["basis"] = belief.pop("basis_evidence_handles")
    output = _parse_belief_reconciliation_response(
        request, json.dumps({"response": direct["response"]}).encode()
    )
    assert compile_reconciliation(request, output).calls
    belief["basis_evidence_handles"] = belief["basis"]
    with pytest.raises(ValueError, match="Evidence basis supplied twice"):
        _parse_belief_reconciliation_response(
            request, json.dumps({"response": direct["response"]}).encode()
        )


def test_optional_contextual_handle_corrects_one_extra_trailing_character():
    request, direct = direct_case()
    handle = request.object_catalog[0].object.token
    direct["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = [handle + "5"]
    output = _parse_belief_reconciliation_response(
        request, json.dumps({"response": direct["response"]}).encode()
    )
    call = next(
        call
        for call in compile_reconciliation(request, output).calls
        if isinstance(call, UpdateObjectStateCall)
    )
    assert call.add[0].contextual_objects[0].token == handle


def test_direct_parser_reports_exact_invalid_belief_fields():
    request, direct = direct_case()
    belief = direct["response"]["objects"][0]["beliefs"][0]
    belief.pop("decision")
    belief["unknown"] = True
    with pytest.raises(
        ValueError,
        match=r"missing=\['decision'\], unexpected=\['unknown'\]",
    ):
        _parse_belief_reconciliation_response(
            request, json.dumps({"response": direct["response"]}).encode()
        )


def test_first_invalid_wire_can_be_restaged_without_locking_valid_draft():
    request, direct = direct_case()
    checked = []

    def validate(payload, _request):
        checked.append(payload)
        if payload["response"]["objects"][0]["beliefs"][0]["current_answer"] == "invalid":
            raise ValueError("reconciled belief decision has an invalid envelope")
        return ()

    session = StateReviewSession(lambda: request, validator=validate)
    bad = copy.deepcopy(direct)
    bad["response"]["objects"][0]["beliefs"][0]["current_answer"] = "invalid"
    rejected = session.stage(bad)
    assert rejected["resubmit_allowed"] is True
    assert "repair_digest" not in rejected
    assert session.stage(direct)["settled"] is True
    assert len(checked) == 2


def test_shared_stage_defaults_omitted_identity_batch_to_null():
    request, direct = direct_case()
    direct.pop("identity_batch")
    session = StateReviewSession(lambda: request)

    staged = session.stage(direct)

    assert staged["settled"]
    assert session.finalize({"result": {"reviewed_draft": staged["draft_digest"]}}) == {
        **direct,
        "identity_batch": None,
    }


def test_rejected_shared_stage_can_add_identity_batch_at_root():
    request, direct = direct_case()
    direct.pop("identity_batch")
    session = StateReviewSession(
        lambda: request,
        validator=lambda payload, _: (
            ("identity_required",) if payload["identity_batch"] is None else ()
        ),
    )
    rejected = session.stage(direct)

    amended = session.amend(
        {
            "repair_digest": rejected["repair_digest"],
            "replacements": [
                {"path": ["identity_batch"], "value": {"sources": [], "finish": True}}
            ],
        }
    )

    assert amended["settled"]
    assert session.finalize({"result": {"reviewed_draft": amended["draft_digest"]}})[
        "identity_batch"
    ] == {"sources": [], "finish": True}


def test_identity_acceptance_rebases_pending_state_under_current_context():
    request, direct = direct_case()
    ready = False

    def validate(payload, _request):
        if not ready:
            return ("identity_not_ready",)
        assert payload["identity_batch"] is None
        return ()

    session = StateReviewSession(lambda: request, validator=validate)
    joint = copy.deepcopy(direct)
    joint["identity_batch"] = {"sources": [], "finish": True}
    rejected = session.stage(joint)
    assert rejected["repair_digest"]
    ready = True
    rebased = session.rebase_after_identity_acceptance()
    assert rebased is not None and rebased["settled"]
    final = session.finalize({"result": {"reviewed_draft": rebased["draft_digest"]}})
    assert final["identity_batch"] is None
    assert final["response"] == direct["response"]


def test_direct_no_change_does_not_require_per_trigger_model_list():
    request, direct = direct_case()
    direct["response"]["objects"] = []
    output = _parse_belief_reconciliation_response(
        request, json.dumps({"response": direct["response"]}).encode()
    )
    assert "no_change_evidence_handles" not in direct["response"]
    assert [call.tool for call in compile_reconciliation(request, output).calls] == ["no_change"]


def test_direct_draft_can_amend_one_belief_without_source_review():
    request, direct = direct_case()
    session = StateReviewSession(lambda: request)
    staged = session.stage(direct)
    assert staged["settled"]
    replacement = copy.deepcopy(direct["response"]["objects"][0]["beliefs"][0])
    replacement["current_answer"] = "The revised answer."
    amended = session.amend(
        {
            "digest": staged["draft_digest"],
            "replacements": [
                {
                    "object": direct["response"]["objects"][0]["object"],
                    "belief_index": 0,
                    "belief": replacement,
                }
            ],
        }
    )
    assert amended["settled"]
    final = session.finalize({"result": {"reviewed_draft": amended["draft_digest"]}})
    assert final["response"]["objects"][0]["beliefs"][0] == replacement
    assert "source_reviews" not in final


def test_direct_amend_does_not_treat_missing_belief_as_a_deletion():
    request, direct = direct_case()
    session = StateReviewSession(lambda: request)
    staged = session.stage(direct)
    with pytest.raises(ValueError, match="requires an issued Object"):
        session.amend(
            {
                "digest": staged["draft_digest"],
                "replacements": [
                    {"object": direct["response"]["objects"][0]["object"], "belief_index": 0}
                ],
            }
        )
    assert session.finalize({"result": {"reviewed_draft": staged["draft_digest"]}}) == direct


def test_direct_rejection_reports_mechanical_error_without_guessing_text_spans():
    request, direct = direct_case()
    direct["response"]["objects"][0]["beliefs"][0]["current_answer"] = "Bridge is ready."
    session = StateReviewSession(
        lambda: request, validator=lambda _payload, _request: ("object_registry_changed",)
    )
    rejected = session.stage(direct)
    assert rejected["settled"] is False
    assert rejected["admission_errors"] == ("object_registry_changed",)
    assert "candidate_mention_matches" not in rejected


def test_ordinary_staging_does_not_synthesize_source_reviews():
    request, direct = direct_case()
    session = StateReviewSession(lambda: request, ordinary=True)
    staged = session.stage({"response": direct["response"]})
    assert staged["settled"]
    final = session.finalize({"result": {"reviewed_draft": staged["draft_digest"]}})
    assert final == {"response": direct["response"]}


def test_existing_question_repeated_from_issued_context_is_host_derived():
    request, archived = case("Before.", "After.", existing=True)
    direct = question_review.normalize(archived, request)
    belief = direct["response"]["objects"][0]["beliefs"][0]
    belief["stable_question"] = request.objects[1].beliefs[0].topic
    output = _parse_belief_reconciliation_response(
        request, json.dumps({"response": direct["response"]}).encode()
    )
    assert output.objects[0].beliefs[0].topic is None
    belief["stable_question"] = "A different question"
    with pytest.raises(ValueError, match="differs from its issued question"):
        _parse_belief_reconciliation_response(
            request, json.dumps({"response": direct["response"]}).encode()
        )
