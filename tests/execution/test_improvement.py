import pytest

from fyralis.execution.improvement import (
    CaseMeasurement,
    ImprovementComparison,
    compare_improvement,
)
from tests.tools.test_dispatch import REF, P, request, setup


def test_proposal_adoption_and_matched_heldout_measurements_remain_distinct():
    before = tuple(
        CaseMeasurement(
            case_id=key,
            correct=True,
            manual_actions=4,
            elapsed_seconds=120.0,
            source_receipt="before:" + key,
        )
        for key in ("F3", "F4")
    )
    after = tuple(
        case.model_copy(
            update={
                "manual_actions": 1,
                "elapsed_seconds": 30.0,
                "source_receipt": "after:" + case.case_id,
            }
        )
        for case in before
    )
    comparison = ImprovementComparison(
        proposal_reference="PR:fixture",
        adoption_tool=REF,
        adoption_receipt=None,
        excluded_case_ids=frozenset({"demo-F1", "qualification-F2"}),
        before=before,
        after=after,
    )
    assert compare_improvement(comparison)["status"] == "proposal"
    dispatcher, _, _ = setup()
    # A native confirmed fixture read models the adoption-reader boundary, not actual CI adoption.
    adoption = dispatcher.invoke(P, request(command="adoption-read"))
    result = compare_improvement(comparison.model_copy(update={"adoption_receipt": adoption}))
    assert result["status"] == "observed_on_cases" and result["manual_actions_after"] == 2
    with pytest.raises(ValueError, match="held-out"):
        ImprovementComparison(**{**comparison.model_dump(), "excluded_case_ids": frozenset({"F3"})})
    regressed = comparison.model_copy(
        update={
            "adoption_receipt": adoption,
            "after": tuple(case.model_copy(update={"correct": False}) for case in after),
        }
    )
    assert compare_improvement(regressed)["status"] == "no_observed_improvement"
