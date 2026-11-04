"""Adversarial admission checks; these do not certify model semantic judgments."""

import pytest

from fyralis.foundation import ObjectId
from fyralis.semantic_loop.learning import assess_shadow_learning_candidate
from fyralis.semantic_loop.object_states import CapabilityAssessment
from tests.semantic_loop.test_learning_meaning_admission import admission


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("repeat", "duplicate_grounding_observation"),
        ("single", "insufficient_assessed_grounding_cases"),
        ("no_falsification", "learning_assessment_requires_falsification_test"),
        ("invented_quote", "observation_quote_not_supported"),
        ("wrong_owner", "learning_assessed_owner_changed"),
    ],
)
def test_low_confidence_cannot_bypass_admission(fault, reason):
    context, proposal, _ = admission()
    proposal = proposal.model_copy(
        update={"capability": CapabilityAssessment(strength="strong", confidence="low")}
    )
    meaning = context.assessment
    assert meaning is not None
    first, second = meaning.cases
    if fault == "repeat":
        meaning = meaning.model_copy(update={"cases": (first, first)})
    elif fault == "single":
        meaning = meaning.model_copy(update={"cases": (first,)})
    elif fault == "no_falsification":
        meaning = meaning.model_copy(
            update={
                "cases": tuple(
                    case.model_copy(update={"falsification_test": False}) for case in meaning.cases
                )
            }
        )
    elif fault == "invented_quote":
        first = first.model_copy(
            update={
                "observations": (
                    first.observations[0].model_copy(
                        update={"quote": "Alice delivered perfectly."}
                    ),
                )
            }
        )
        meaning = meaning.model_copy(update={"cases": (first, second)})
    else:
        proposal = proposal.model_copy(update={"owner_object_id": ObjectId("vendor")})
    receipt = assess_shadow_learning_candidate(
        context.model_copy(update={"assessment": meaning}), proposal
    )
    assert receipt.disposition == "rejected"
    assert reason in receipt.rejection_reasons
