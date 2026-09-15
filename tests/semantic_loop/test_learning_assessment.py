import pytest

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


def test_two_observations_in_one_state_version_are_representable():
    value = assessment([case(), case(quote="Second release was approved immediately.")])
    result = check(value)
    assert result.rejection_reasons == ()
    assert result.basis_entry_version_ids == ("entry-1",)
    assert result.assessed_grounding_case_count == 2


def test_case_count_is_not_reference_count():
    value = assessment(
        [
            case().model_copy(
                update={
                    "observations": (
                        LearningObservation(
                            entry_version_id="entry-1", quote="First release waited two days."
                        ),
                        LearningObservation(
                            entry_version_id="entry-2",
                            quote="Second release was approved immediately.",
                        ),
                    ),
                }
            )
        ]
    )
    result = check(value)
    assert result.assessed_grounding_case_count == 1
    assert "insufficient_assessed_grounding_cases" in result.rejection_reasons


def test_duplicate_case_references_do_not_inflate_count():
    result = check(assessment([case(), case()]))
    assert result.assessed_grounding_case_count == 1
    assert "duplicate_grounding_observation" in result.rejection_reasons


def test_permitted_quote_formatting_also_passes_downstream_assessment():
    result = check(
        assessment(
            [
                case(quote="first release\nwaited two days."),
                case(quote="second release was approved immediately."),
            ]
        )
    )
    assert result.rejection_reasons == ()


def test_quote_formatting_does_not_manufacture_an_independent_case():
    result = check(assessment([case(), case(quote="first release\nwaited two days.")]))
    assert result.assessed_grounding_case_count == 1
    assert "duplicate_grounding_observation" in result.rejection_reasons


@pytest.mark.parametrize(
    "entry,quote,reason",
    [
        ("unknown", "First release waited two days.", "unissued_observation_state"),
        ("entry-1", "Approval took seven days.", "observation_quote_not_supported"),
    ],
)
def test_observations_require_exact_issued_state(entry, quote, reason):
    result = check(assessment([case(), case(entry=entry, quote=quote)]))
    assert reason in result.rejection_reasons


def test_already_represented_meaning_cannot_be_added():
    value = assessment(
        [case(), case(quote="Second release was approved immediately.")],
        contribution="already_represented",
    )
    assert "learning_contribution_already_represented" in check(value).rejection_reasons


def test_issued_customer_owner_is_not_replaced_with_vendor():
    value = assessment([case(), case(quote="Second release was approved immediately.")])
    assert check(value).rejection_reasons == ()
    assert value.owner_object_id == "customer"
    invalid = value.model_copy(update={"owner_object_id": ObjectId("unissued")})
    assert "unissued_learning_owner" in check(invalid).rejection_reasons


def test_one_contrary_case_can_retire_exact_target():
    value = assessment(
        [case(grounding=False, counterexample=True)], claim_change="retired", owner_object_id=None
    )
    result = check(
        value,
        operation="close",
        target_entry_version_id="old-belief",
        target_owner_id=ObjectId("customer"),
    )
    assert result.rejection_reasons == ()
    assert result.assessed_grounding_case_count == 0
    assert result.basis_entry_version_ids == ("entry-1",)


def test_narrowing_is_distinct_from_strengthening_with_one_case():
    value = assessment([case()], claim_change="narrowed", owner_object_id=None)
    kwargs = dict(
        operation="revise",
        target_entry_version_id="old-belief",
        target_owner_id=ObjectId("customer"),
    )
    assert check(value, **kwargs).rejection_reasons == ()
    stronger = value.model_copy(update={"claim_change": "strengthened"})
    assert "insufficient_assessed_grounding_cases" in check(stronger, **kwargs).rejection_reasons


def test_lifecycle_cannot_change_owner_or_omit_target():
    value = assessment([case()], claim_change="retired", owner_object_id=ObjectId("vendor"))
    result = check(
        value,
        operation="close",
        target_entry_version_id="old-belief",
        target_owner_id=ObjectId("customer"),
    )
    assert "learning_lifecycle_owner_changed" in result.rejection_reasons
    assert "learning_lifecycle_target_required" in check(value, operation="close").rejection_reasons


def test_no_unissued_related_state_or_missing_falsification():
    value = assessment(
        [
            case(falsification_test=False),
            case(quote="Second release was approved immediately.", falsification_test=False),
        ]
    )
    value = value.model_copy(update={"related_entry_version_ids": ("unissued",)})
    result = check(value)
    assert "unissued_related_state" in result.rejection_reasons
    assert "learning_assessment_requires_falsification_test" in result.rejection_reasons


def test_unresolved_case_is_cited_provenance_not_support_or_a_falsification_test():
    value = assessment(
        [
            case(grounding=False, falsification_test=False),
            case(
                entry="entry-2",
                quote="Second release was approved immediately.",
                falsification_test=False,
            ),
        ]
    )
    result = check(value)
    assert result.assessed_grounding_case_count == 1
    assert result.basis_entry_version_ids == ("entry-1", "entry-2")
    assert set(result.rejection_reasons) == {
        "insufficient_assessed_grounding_cases",
        "learning_assessment_requires_falsification_test",
    }
    invalid = value.model_copy(
        update={
            "cases": (
                case(entry="unissued", grounding=False, falsification_test=False),
                value.cases[1],
            )
        }
    )
    assert "unissued_observation_state" in check(invalid).rejection_reasons
