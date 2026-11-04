"""Shared scenario builders; contains no test cases."""

from fyralis.foundation import ObjectId
from fyralis.semantic_loop.learning_assessment import (
    LearningAssessedCase,
    LearningMeaningAssessment,
    LearningObservation,
    assess_learning_meaning,
)


def case(entry="entry-1", quote="First release waited two days.", **roles):
    return LearningAssessedCase(
        scope=quote,
        observations=(LearningObservation(entry_version_id=entry, quote=quote),),
        grounding=roles.get("grounding", True),
        falsification_test=roles.get("falsification_test", True),
        counterexample=roles.get("counterexample", False),
    )


def assessment(cases, **updates):
    return LearningMeaningAssessment(
        claim_change=updates.get("claim_change", "new"),
        comparison_unit="One release's review outcome",
        cases=tuple(cases),
        case_separation="The records describe distinct first and second releases.",
        contribution=updates.get("contribution", "additional_understanding"),
        contribution_explanation="A bounded comparison across outcomes.",
        related_entry_version_ids=(),
        owner_object_id=updates.get("owner_object_id", ObjectId("customer")),
        owner_reason="The claim concerns the customer's review outcomes.",
    )


def check(value, **kwargs):
    return assess_learning_meaning(
        value,
        observed_statements={
            "entry-1": "First release waited two days. Second release was approved immediately.",
            "entry-2": "Second release was approved immediately.",
        },
        related_entry_ids=frozenset({"entry-1", "entry-2"}),
        owner_ids=frozenset({ObjectId("customer"), ObjectId("vendor")}),
        **({"operation": "add"} | kwargs),
    )
