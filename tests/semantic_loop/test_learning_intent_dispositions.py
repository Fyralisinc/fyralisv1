"""Authoring and canonical admission agree before acknowledgement of maintenance."""

import pytest
from jsonschema import Draft202012Validator

from fyralis.providers.learning_wire import (
    decode_learning_effect,
    learning_effect_schema,
    learning_hypothesis_schema,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisBatchOutput,
    LearningHypothesisBatchResult,
    LearningHypothesisOutput,
    LearningInvestigationContext,
    batch_learning_hypothesis_requests,
    validate_learning_assessment_references,
    validate_learning_hypothesis_batch_output,
)
from tests.support.semantic_loop_learning_maintenance_review import fixture
from tests.support.semantic_loop_native_learning_effect import native_effect


def test_targeted_decline_is_issued_as_correctable_disposition_not_acknowledged():
    request, corrected = fixture()
    request = request.model_copy(update={"working_explanation": corrected.reason})
    decline = {"decision": "no_candidate", "reason": "No new claim."}
    assert list(Draft202012Validator(learning_effect_schema(context=request)).iter_errors(decline))
    assert (
        "no_candidate"
        not in learning_hypothesis_schema(has_maintenance_target=True)["properties"]["decision"][
            "enum"
        ]
    )
    output, issues = decode_learning_effect({"result": decline}, request)
    assert output is None and issues[0]["path"] == "/result/decision"
    assert "explicit disposition" in issues[0]["message"]
    with pytest.raises(ValueError, match="targeted maintenance requires an explicit disposition"):
        validate_learning_assessment_references(request, LearningHypothesisOutput(**decline))

    effect = native_effect(corrected, request)
    Draft202012Validator(learning_effect_schema(context=request)).validate(effect)
    accepted, issues = decode_learning_effect({"result": effect}, request)
    assert not issues and accepted is not None
    validate_learning_assessment_references(request, accepted)
    assert accepted.decision == "reviewed_without_change"
    assert accepted.assessment.owner_object_id == corrected.assessment.owner_object_id


def test_untargeted_decline_remains_valid_and_batch_cannot_acknowledge_targeted_decline():
    request, _ = fixture()
    decline = LearningHypothesisOutput(decision="no_candidate", reason="No useful new conclusion.")
    untargeted = request.model_copy(update={"target_entry_version_id": None})
    assert (
        "no_candidate"
        in learning_hypothesis_schema(has_maintenance_target=False)["properties"]["decision"][
            "enum"
        ]
    )
    validate_learning_assessment_references(untargeted, decline)
    output, issues = decode_learning_effect(
        {"result": {"decision": decline.decision, "reason": decline.reason}}, untargeted
    )
    assert not issues and output == decline
    with pytest.raises(ValueError, match="targeted maintenance"):
        validate_learning_hypothesis_batch_output(
            batch_learning_hypothesis_requests((request,)),
            LearningHypothesisBatchOutput(
                results=(LearningHypothesisBatchResult(seed_id=request.seed_id, output=decline),)
            ),
        )


@pytest.mark.parametrize("targeted", [False, True])
@pytest.mark.parametrize("status", ["open", "resolved"])
def test_native_schema_offers_settlement_only_for_issued_open_untargeted_inquiry(targeted, status):
    request, _ = fixture()
    request = request.model_copy(
        update={
            "target_entry_version_id": request.target_entry_version_id if targeted else None,
            "investigation": LearningInvestigationContext(
                investigation_id="inquiry",
                question="Did the input change?",
                resolution_need="The attributed new input report.",
                status=status,
                focus_object_ids=(request.owner_candidates[0].object_id,),
            ),
        }
    )
    choices = {
        decision
        for branch in learning_effect_schema(context=request)["anyOf"]
        for decision in branch["properties"]["decision"]["enum"]
    }
    assert ({"resolve_investigation", "reject_investigation"} <= choices) == (
        status == "open" and not targeted
    )
    if status != "open" or targeted:
        output, issues = decode_learning_effect(
            {
                "result": {
                    "decision": "resolve_investigation",
                    "reason": "The question is settled.",
                    "observations": [{"entry_version_id": "observed-v2", "quote": "Input pinned."}],
                }
            },
            request,
        )
        assert output is None and issues[0]["path"] == "/result/decision"
        assert "issued open inquiry" in issues[0]["message"]
