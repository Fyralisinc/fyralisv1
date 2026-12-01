"""Source assessment gates current drafts; semantics remain an authored model judgment."""

import ast
import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from fyralis.providers.codex_cli import _belief_reconciliation_output_schema
from fyralis.providers.identity_batch import joint_identity_schema
from fyralis.providers.state_review_session import (
    StateReviewSession,
    compatible_submission_schema,
    draft_edit_schema,
)
from fyralis.semantic_loop import SemanticToolName, question_review
from tests.support.draft_edit_choices import draft_choice
from tests.support.providers_question_review import fixture

ORIGINAL = (
    "CementCo: I am Maya and prepare the shift handover for Packing Line 2. I read the output "
    "sheet and maintenance board, then speak with the outgoing operator. A packing run marked "
    "complete on the output sheet sometimes is not ready for the next shift. The sheet does not "
    "record what is still needed or who makes that decision."
)
# Exact question and answer from inquiry-precision-live-20261110/live-study.json.
BAD = {
    "dimension": (
        "What does output-sheet completion establish about next-shift readiness for Packing Line 2?"
    ),
    "statement": (
        "Maya reports that a packing run marked complete on the output sheet sometimes is not "
        "ready for the next shift. She says the sheet does not record what is still needed or who"
        " makes the readiness decision. She does not identify a particular run or decision maker "
        "in this report."
    ),
}
GOOD = (
    "Maya reports a packing completion/readiness gap. Her work context is Packing Line 2, "
    "but the report does not identify the line or run of an occurrence. What remains and who "
    "decides readiness are unknown."
)


def case():
    request, historical = fixture()
    trigger = request.trigger_evidence_handles[0]
    request = request.model_copy(
        update={
            "evidence": tuple(
                e.model_copy(update={"content": ORIGINAL}) if e.handle == trigger else e
                for e in request.evidence
            ),
        }
    )
    payload = question_review.normalize(historical, request)
    row = payload["response"]["objects"][0]["beliefs"][0]
    row.update(stable_question=BAD["dimension"], current_answer=BAD["statement"])
    base = joint_identity_schema(_belief_reconciliation_output_schema(request))
    schema = compatible_submission_schema(question_review.direct_schema(base, request), base)
    return request, payload, schema


def assessment(packet, *, status="supported", evidence=None):
    return {
        "support_checks": [
            {
                "target": item["target"],
                "assessment": status,
                "evidence": item["basis_evidence_handles"] if evidence is None else evidence,
                "reason": "The original preserves the reported gap but does not identify its line."
                if status == "unsupported"
                else "The qualified resulting account is supported by the original.",
            }
            for item in packet["source_support_checks"]
        ]
    }


def test_saved_bad_scope_requires_assessment_then_qualified_amendment_completes():
    request, payload, schema = case()
    saved = []
    session = StateReviewSession(
        lambda: request, schema=schema, require_source_support=True, checkpoint=saved.append
    )
    pending = session.stage_issued(payload)
    assert not pending["settled"], "The actual saved unsupported scope must not settle unchecked"
    assert BAD["statement"] in str(pending["source_support_checks"])
    assert (
        pending["source_support_originals"][0]["evidence"]
        == request.trigger_evidence_handles[0].token
    )
    assert request.evidence[0].content == ORIGINAL
    with pytest.raises(ValueError, match="pending"):
        session.finalize({"result": {"done": True}})
    checks = assessment(pending, status="unsupported")
    Draft202012Validator(draft_edit_schema()).validate(checks)
    rejected = session.amend_issued(checks)
    assert not rejected["settled"]
    assert "qualify" in rejected["instructions"].lower()
    assert not session.amend_issued(assessment(rejected))["settled"]
    target = draft_choice(rejected, label=BAD["dimension"])
    corrected = session.amend_issued(
        {
            "updates": [
                {
                    "target": target,
                    "fields": {
                        "stable_question": (
                            "What gap did Maya report, and which occurrence was involved?"
                        ),
                        "current_answer": GOOD,
                    },
                }
            ]
        }
    )
    assert not corrected["settled"]
    assert not session.amend_issued(checks)["settled"]  # Old-row assessment is stale.
    accepted = session.amend_issued(assessment(corrected))
    assert accepted["settled"]
    final = session.finalize({"result": {"done": True}})
    assert final["response"]["objects"][0]["beliefs"][0]["current_answer"] == GOOD
    assert "support_checks" not in final
    assert payload["response"]["objects"][0]["beliefs"][0]["current_answer"] == BAD["statement"]
    assert saved[-1]["source_support_assessments"]


def test_support_assessment_requires_current_originals_and_survives_exact_recovery():
    request, payload, schema = case()
    payload["response"]["objects"][0]["beliefs"][0]["current_answer"] = GOOD
    current = [request]
    saved = []
    session = StateReviewSession(
        lambda: current[0], schema=schema, require_source_support=True, checkpoint=saved.append
    )
    pending = session.stage_issued(payload)
    assert not session.amend_issued(assessment(pending, evidence=["h_not_issued"]))["settled"]
    assert session.amend_issued(assessment(pending))["settled"]
    restored = StateReviewSession(
        lambda: current[0],
        schema=schema,
        require_source_support=True,
        restored=copy.deepcopy(saved[-1]),
    )
    assert restored.amend_issued({"updates": []})["settled"]
    assert restored.finalize({"result": {"done": True}}) == payload
    changed = request.evidence[0].model_copy(
        update={"content": "Correction: the earlier report is withdrawn."}
    )
    current[0] = request.model_copy(update={"evidence": (changed, *request.evidence[1:])})
    assert not restored.amend_issued({"updates": []})["settled"]
    with pytest.raises(ValueError, match="pending"):
        restored.finalize({"result": {"done": True}})


def test_support_metadata_cannot_be_smuggled_into_canonical_payload_or_mixed_with_edits():
    request, payload, schema = case()
    session = StateReviewSession(lambda: request, schema=schema, require_source_support=True)
    pending = session.stage_issued(payload)
    assert not session.amend_issued(
        {
            **assessment(pending),
            "updates": [
                {
                    "target": draft_choice(pending, label=BAD["dimension"]),
                    "fields": {"current_answer": GOOD},
                }
            ],
        }
    )["settled"]
    forged = copy.deepcopy(payload)
    forged["support_checks"] = assessment(pending)["support_checks"]
    assert not StateReviewSession(
        lambda: request, schema=schema, require_source_support=True
    ).stage_issued(forged)["settled"]


def test_direct_terminal_is_retained_for_native_assessment_and_explicit_confirmation():
    request, payload, schema = case()
    current = [request]
    session = StateReviewSession(lambda: current[0], schema=schema, require_source_support=True)
    with pytest.raises(ValueError, match="correction is pending"):
        session.finalize({"result": payload})
    pending = session.read_issued({})
    assert not session.amend_issued(assessment(pending, status="unsupported"))["settled"]
    # A later explicit original establishes the formerly missing link. Same claim is allowed
    # only after source binding changes; uncertainty must not become permanent.
    source = request.evidence[0].model_copy(
        update={
            "content": ORIGINAL
            + " Correction: the reported readiness gap occurred on Packing Line 2.",
        }
    )
    current[0] = request.model_copy(update={"evidence": (source, *request.evidence[1:])})
    refreshed = session.amend_issued({"updates": []})
    assert session.amend_issued(assessment(refreshed))["settled"]
    assert session.finalize({"result": {"done": True}}) == payload


def test_assessment_reuses_only_exact_current_validation_and_preserves_sibling():
    request, payload, schema = case()
    rows = payload["response"]["objects"][0]["beliefs"]
    rows.append(
        {
            **rows[0],
            "stable_question": "What is still unknown?",
            "current_answer": "The report leaves occurrence and decision maker unidentified.",
        }
    )
    original_sibling = copy.deepcopy(rows[1])
    current = [request]
    validations = []
    session = StateReviewSession(
        lambda: current[0],
        schema=schema,
        require_source_support=True,
        validator=lambda p, r: validations.append(r) or (),
    )
    pending = session.stage_issued(payload)
    assert len(validations) == 1
    assert session.amend_issued(assessment(pending))["settled"]
    assert len(validations) == 1  # No duplicated canonical work for support-only acknowledgment.
    amended = session.amend_issued(
        {
            "updates": [
                {
                    "target": draft_choice(session.read_issued({}), label=BAD["dimension"]),
                    "fields": {"current_answer": GOOD},
                }
            ]
        }
    )
    assert len(amended["source_support_checks"]) == 1
    assert len(validations) == 2
    assert session.amend_issued(assessment(amended))["settled"]
    assert len(validations) == 2
    # Adding an unused original does not invalidate exact support from the original used.
    extra = request.evidence[0].model_copy(
        update={
            "handle": request.evidence[0].handle.model_copy(update={"token": "h_extra_original"})
        }
    )
    current[0] = request.model_copy(update={"evidence": (*request.evidence, extra)})
    result = session.finalize({"result": {"done": True}})
    assert len(validations) == 2
    assert result["response"]["objects"][0]["beliefs"][1] == original_sibling
    # Current authority/admission changes are still checked through normal amendment.
    session._validator = lambda p, r: ("authority_withdrawn",)
    denied = session.amend_issued({"updates": []})
    assert denied["admission_errors"] == ("authority_withdrawn",)
    assert not session.amend_issued(assessment(amended))["settled"]
    with pytest.raises(ValueError, match="pending"):
        session.finalize({"result": {"done": True}})


def test_all_current_codex_composition_roots_require_source_assessment():
    source = Path(__file__).resolve().parents[2] / "src/fyralis/providers/codex_cli.py"
    calls = [
        n
        for n in ast.walk(ast.parse(source.read_text()))
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == "StateReviewSession"
    ]
    assert len(calls) == 5
    assert all(
        any(
            k.arg == "require_source_support"
            and isinstance(k.value, ast.Constant)
            and k.value.value is True
            for k in n.keywords
        )
        for n in calls
    )


def test_opened_inquiry_premise_is_qualified_before_typed_finalization():
    request, payload, _ = case()
    request = request.model_copy(
        update={
            "allowed_tools": (*request.allowed_tools, SemanticToolName.OPEN_INVESTIGATION),
        }
    )
    payload["response"]["objects"] = []
    payload["response"]["investigation_assessment"] = {
        "disposition": "open",
        "reason": "A material handover question remains.",
        "covered_investigation": None,
    }
    payload["response"]["open_investigations"] = [
        {
            "focus_objects": [request.objects[0].object.token],
            "question": BAD["dimension"],
            "materiality": "Clarify the handover gap.",
            "resolution_need": "Establish the readiness decision.",
            "novelty_reason": None,
            "reuse_investigation_id": None,
            "seed_evidence_handles": [request.trigger_evidence_handles[0].token],
        }
    ]
    base = joint_identity_schema(_belief_reconciliation_output_schema(request))
    schema = compatible_submission_schema(question_review.direct_schema(base, request), base)
    session = StateReviewSession(lambda: request, schema=schema, require_source_support=True)
    pending = session.stage_issued(payload)
    assert pending["source_support_required"], pending
    assert pending["source_support_checks"][0]["question_and_claim"]["question"] == BAD["dimension"]
    assert not session.amend_issued(assessment(pending, status="unsupported"))["settled"]
    neutral = "Which line and run did the reported readiness gap concern?"
    changed = session.amend_issued(
        {
            "updates": [
                {
                    "target": draft_choice(pending, label=BAD["dimension"]),
                    "fields": {"question": neutral},
                }
            ]
        }
    )
    assert session.amend_issued(assessment(changed))["settled"]
    final = session.finalize({"result": {"done": True}})
    assert final["response"]["open_investigations"][0]["question"] == neutral


@pytest.mark.parametrize(
    "bill_unit", ["tonnes", "metric tonnes", "metric tons", "tons", "milliseconds"]
)
def test_unit_equivalence_correction_preserves_attribution_and_ambiguous_tons(bill_unit):
    """Authored native correction/recovery, not a live semantic quality assertion."""
    from fyralis.providers.codex_cli import _parse_belief_reconciliation_response
    from fyralis.providers.native_joint_policy import SUBJECT_GUIDANCE

    policy = " ".join(SUBJECT_GUIDANCE.split())
    assert (
        "Use general knowledge to interpret language, standard terminology and arithmetic" in policy
    )
    assert "source support for company facts and local definitions" in policy
    request, payload, schema = case()
    original = (
        f"Bill B-017 records 17 {bill_unit}. Maya reports that receiving note R-41 records "
        "15.5 metric tonnes. Fyralis has not inspected the original note. "
        "The quantity difference is unsettled and B-017 remains on hold; "
        "approval and payment are unknown."
    )
    if bill_unit == "milliseconds":
        original = (
            "Alpen's timing log reports 17 milliseconds for request R-17. Maya reports "
            "15.5 ms from a separate trace. Fyralis has not inspected that original trace. "
            "The incident cause and whether this represents a speed improvement are unknown."
        )
    current = [
        request.model_copy(
            update={
                "evidence": (
                    request.evidence[0].model_copy(update={"content": original}),
                    *request.evidence[1:],
                ),
            }
        )
    ]
    title = (
        "What duration comparison is supported for request R-17?"
        if bill_unit == "milliseconds"
        else "What quantity comparison is supported for B-017?"
    )
    mistaken = (
        "The unit in '17 tonnes' is unconfirmed, so it cannot be compared with metric tonnes."
        if bill_unit != "tons"
        else "A verified 1.5 metric tonne delivery shortage occurred."
    )
    if bill_unit == "milliseconds":
        mistaken = "Milliseconds might differ from ms, so Maya must confirm the unit definition."
    row = payload["response"]["objects"][0]["beliefs"][0]
    row.update(stable_question=title, current_answer=mistaken)
    checkpoints = []
    session = StateReviewSession(
        lambda: current[0],
        schema=schema,
        require_source_support=True,
        checkpoint=checkpoints.append,
    )
    pending = session.stage_issued(payload)
    unsupported = assessment(pending, status="unsupported")
    for item in unsupported["support_checks"]:
        item["reason"] = "The draft confuses standard interpretation with unverified company facts."
    rejected = session.amend_issued(unsupported)
    assert not rejected["settled"] and "qualify" in rejected["instructions"].lower()
    comparison = (
        "The stated unit names are equivalent: on the reported figures the difference is "
        "1.5 metric tonnes."
    )
    if bill_unit == "milliseconds":
        comparison = (
            "Milliseconds and ms name the same unit: the reported difference is 1.5 ms. "
            "This does not independently verify the trace, incident cause or a speed improvement."
        )
    ambiguity = "Bare tons remains ambiguous; no difference in metric tonnes is established."
    corrected = original + " " + (ambiguity if bill_unit == "tons" else comparison)
    if bill_unit != "milliseconds":
        corrected += " This comparison does not verify delivery shortage, approval or payment."
    changed = session.amend_issued(
        {
            "updates": [
                {
                    "target": draft_choice(rejected, label=title),
                    "fields": {"current_answer": corrected},
                }
            ]
        }
    )
    assert not session.amend_issued(assessment(pending))["settled"]  # Old assessment is stale.
    assert session.amend_issued(assessment(changed))["settled"]

    # An explicit later source can settle genuinely ambiguous "tons" without rewriting history.
    if bill_unit == "tons":
        current[0] = current[0].model_copy(
            update={
                "evidence": (
                    current[0]
                    .evidence[0]
                    .model_copy(
                        update={
                            "content": original
                            + " Clarification: this bill's tons means metric tonnes.",
                        }
                    ),
                    *current[0].evidence[1:],
                )
            }
        )
        refreshed = session.amend_issued({})
        assert not refreshed["settled"]
        corrected = current[0].evidence[0].content + " " + comparison
        corrected += " The comparison still does not verify shortage, approval or payment."
        changed = session.amend_issued(
            {
                "updates": [
                    {
                        "target": draft_choice(refreshed, label=title),
                        "fields": {"current_answer": corrected},
                    }
                ]
            }
        )
        assert session.amend_issued(assessment(changed))["settled"]

    final = session.finalize({"result": {"done": True}})
    normalized = question_review.normalize(final, current[0])
    typed = _parse_belief_reconciliation_response(
        current[0],
        json.dumps({"response": normalized["response"]}).encode(),
    )
    assert corrected in typed.model_dump_json()
    assert not typed.open_investigations  # Unit-label equivalence needs no new inquiry.
    if bill_unit == "milliseconds":
        assert "original trace" in corrected and "speed improvement are unknown" in corrected
    else:
        assert "original note" in corrected and "approval and payment are unknown" in corrected
    assert payload["response"]["objects"][0]["beliefs"][0]["current_answer"] == mistaken
    restored = StateReviewSession(
        lambda: current[0],
        schema=schema,
        require_source_support=True,
        restored=copy.deepcopy(checkpoints[-1]),
    )
    assert restored.amend_issued({"updates": []})["settled"]
    assert restored.finalize({"result": {"done": True}}) == final
