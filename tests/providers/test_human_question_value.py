"""Question admission must justify another interruption, not merely an open condition."""

import json
from copy import deepcopy

import pytest
from jsonschema import Draft202012Validator

from fyralis.foundation import ObjectId
from fyralis.providers.learning_wire import decode_learning_effect, learning_effect_schema
from fyralis.semantic_loop.capability_inquiries import CapabilityQuestionRecipient, HumanInquiryNeed
from tests.support.providers_learning_material import request_with_entries


def context_and_effect():
    context = request_with_entries()
    statement = (
        "Maya checks incoming deliveries. She reports that receiving note R-41 in the "
        "receiving binder records 15.5 metric tonnes for B-017. She cannot supply the "
        "original. The difference is unsettled and B-017 remains on hold."
    )
    entry = context.trajectories[0].entries[0].model_copy(update={"statement": statement})
    context = context.model_copy(
        update={
            "target_entry_version_id": None,
            "active_synthesized_entries": (),
            "trajectories": (context.trajectories[0].model_copy(update={"entries": (entry,)}),),
            "working_explanation": statement,
            "question_recipients": (
                CapabilityQuestionRecipient(
                    object_id=ObjectId("maya"),
                    object_name="Maya",
                    state_entry_version_ids=(entry.entry_version_id,),
                ),
            ),
            "human_need": HumanInquiryNeed(
                requested_outcome="Understand the quantity difference.",
                materiality="Distinguish the billed and received quantities.",
                focus_object_ids=(ObjectId("project"),),
                source_entry_version_ids=(entry.entry_version_id,),
                answered_question="Can you share the receiving note or point me to it?",
                answer_evidence_id="maya-reply",
            ),
        }
    )
    effect = {
        "decision": "investigation",
        "observations": [{"entry_version_id": entry.entry_version_id, "quote": statement}],
        "next_needed": "Inspect the original receiving note when accessible.",
        "reason": statement,
        "human_question": {
            "question": "You said R-41 is in the receiving binder. Where exactly is that note?",
            "condition": "Inspect the original receiving note when accessible.",
            "recipient_object_id": "maya",
            "routing_reason": "Maya checked the note and can point to it.",
            "routing_observations": [
                {
                    "entry_version_id": entry.entry_version_id,
                    "quote": statement,
                }
            ],
        },
    }
    return context, effect


def test_grounded_locator_without_incremental_value_requires_correction():
    context, effect = context_and_effect()
    original = deepcopy(effect)
    assert not Draft202012Validator(learning_effect_schema(context=context)).is_valid(effect)
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is None
    assert any(i["path"] == "/result/human_question/value" for i in issues)
    assert "omit human_question" in str(issues).lower()
    assert effect == original

    # Explicit correction retains the worthwhile inquiry and attributed answer, with no contact.
    effect.pop("human_question")
    effect["reason"] += " No further contact: the usable locator is already supplied."
    Draft202012Validator(learning_effect_schema(context=context)).validate(effect)
    corrected, issues = decode_learning_effect({"result": effect}, context)
    assert corrected is not None and not issues
    assert corrected.decision == "investigation" and corrected.human_question is None
    assert corrected.proposal.resolution_test == effect["next_needed"]
    assert "15.5 metric tonnes" in corrected.reason


VALUE = {
    "expected_understanding": "The unrecorded steps used to compare the delivery with the bill.",
    "why_it_matters": "Explain where the billed and reported received quantities diverge.",
    "why_ask_now": "The receiving participant can describe her check; "
    "the available bill and quantity reply do not explain it.",
}


def test_valuable_discovery_question_roundtrips_through_the_declared_consumer():
    from fyralis.semantic_loop.scientific_learning import LearningHypothesisOutput

    context, effect = context_and_effect()
    effect["human_question"].update(
        question="You reported the quantity difference. How did you check it against the bill?",
        value=VALUE,
    )
    Draft202012Validator(learning_effect_schema(context=context)).validate(effect)
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is not None and not issues
    restored = LearningHypothesisOutput.model_validate_json(output.model_dump_json())
    assert restored.human_question.value.model_dump() == VALUE
    # Useful explanatory discovery needs neither an invented financial return nor a Goal.
    assert context.goal_context is None and context.capability_need is None


@pytest.mark.parametrize("field", list(VALUE))
@pytest.mark.parametrize("bad", [None, "", "   "])
def test_incomplete_or_blank_value_cannot_pass_authoring_schema_or_decoder(field, bad):
    context, effect = context_and_effect()
    effect["human_question"]["value"] = {**VALUE, field: bad}
    assert not Draft202012Validator(learning_effect_schema(context=context)).is_valid(effect)
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is None and issues


def test_historical_question_read_is_exact_but_cannot_be_authored_again_without_value():
    from fyralis.semantic_loop.capability_inquiries import CapabilityHumanQuestion

    context, effect = context_and_effect()
    old = effect["human_question"]
    restored = CapabilityHumanQuestion.model_validate_json(json.dumps(old))
    assert restored.model_dump(mode="json") == old
    assert restored.value is None
    assert decode_learning_effect({"result": effect}, context)[0] is None


def test_native_and_standalone_directions_share_the_selective_contact_policy():
    from fyralis.providers.learning_wire import learning_effect_instructions
    from fyralis.semantic_loop.capability_inquiries import HUMAN_INQUIRY_GUIDANCE
    from fyralis.semantic_loop.scientific_learning import learning_hypothesis_instructions

    context, _ = context_and_effect()
    for prompt in (
        learning_effect_instructions(context=context),
        learning_hypothesis_instructions(),
    ):
        assert HUMAN_INQUIRY_GUIDANCE in prompt
        assert "Before EVERY human question" in prompt
        assert "Omit human_question when the case is weak" in prompt
        assert "the original inquiry's importance does not establish" in prompt
        assert "Keep low-value residuals internal" in prompt
