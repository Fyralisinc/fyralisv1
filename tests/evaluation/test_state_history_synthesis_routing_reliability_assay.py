import json
from pathlib import Path

import pytest

from scripts.run_state_history_synthesis_routing_assay import (
    ARMS,
    ResolutionStatus,
    SemanticDestination,
)
from scripts.run_state_history_synthesis_routing_reliability_assay import (
    PHYSICAL_CALL_LIMIT,
    RELIABILITY_CASES,
    _expected_diagnostic,
    _scripted_outcomes,
    build_provider_free_receipt,
    main,
    summarize,
)


def test_provider_free_reliability_preflight_is_deterministic_and_complete() -> None:
    first = build_provider_free_receipt()
    replay = build_provider_free_receipt()

    assert first == replay
    assert first["passed"] is True
    assert first["provider_free"] is True
    assert first["semantic_attempts"] == 0
    assert first["executed_provider_calls"] == 0
    assert first["case_count"] == 12
    assert first["arm_count"] == 2
    assert first["physical_call_cap_if_live"] == 24
    assert first["automatic_history_selection_implemented"] is False
    summary = first["scripted_summary"]
    assert summary["passed"] is True
    assert summary["first_system_blocker"] == "RELIABILITY_GATE_PASSED"
    for dimension in (
        "synthesis",
        "matters_now",
        "durable_reusable",
        "resolution_status",
        "semantic_destination",
        "requires_source_inspection",
        "next_action",
    ):
        assert summary[dimension]["correct"] == 24
        assert summary[dimension]["evaluable"] == 24


def test_reliability_matrix_covers_the_frozen_semantic_boundaries() -> None:
    cases = {case.diagnostic.case_id: case for case in RELIABILITY_CASES}

    assert PHYSICAL_CALL_LIMIT == len(cases) * len(ARMS) == 24
    assert set(cases) == {
        "compressed_local_detail",
        "correction_stale_history",
        "multi_step_dependency",
        "counterexample",
        "already_represented",
        "continuing_release_rule",
        "completed_one_off_relationship",
        "conflicting_explanations",
        "durable_governance_threshold",
        "ownership_correction",
        "partial_vendor_trajectory",
        "reactivated_local_constraint",
    }
    assert cases["continuing_release_rule"].diagnostic.expected_durable_reusable is True
    assert cases["completed_one_off_relationship"].diagnostic.expected_durable_reusable is False
    assert (
        cases["conflicting_explanations"].diagnostic.expected_resolution_status
        == ResolutionStatus.UNRESOLVED
    )
    assert (
        cases["partial_vendor_trajectory"].diagnostic.expected_resolution_status
        == ResolutionStatus.UNRESOLVED
    )
    assert (
        cases["reactivated_local_constraint"].diagnostic.expected_semantic_destination
        == SemanticDestination.CURRENT_STATE
    )
    assert (
        cases["durable_governance_threshold"].diagnostic.expected_semantic_destination
        == SemanticDestination.PROPOSITION
    )


def test_every_projection_is_answer_only_bounded_and_hides_exact_evidence() -> None:
    receipt = build_provider_free_receipt()
    projections = receipt["projections"]

    assert len(projections) == 24
    assert all(item["passed"] for item in projections)
    assert all(item["exact_evidence_hidden"] for item in projections)
    assert all(item["diagnostic_policy_complete"] for item in projections)
    assert all(item["diagnostic_vocabulary_complete"] for item in projections)
    assert max(item["prompt_characters"] for item in projections) < 12_000
    for case in RELIABILITY_CASES:
        rows = {row["arm"]: row for row in projections if row["case_id"] == case.diagnostic.case_id}
        assert rows["current"]["history_count"] == 0
        assert rows["exact_trajectory"]["history_count"] == len(case.spec.exact_history)


def test_current_arms_force_complete_no_meaning_and_exact_arms_match_expectations() -> None:
    for case in RELIABILITY_CASES:
        current = _expected_diagnostic(case, "current")
        exact = _expected_diagnostic(case, "exact_trajectory")

        assert current.synthesis is None
        assert current.resolution_status == ResolutionStatus.NONE
        assert current.semantic_destination == SemanticDestination.NONE
        if case.diagnostic.expected_new_meaning:
            assert exact.synthesis is not None
        else:
            assert exact.synthesis is None


def test_summary_does_not_treat_one_unparsed_reliability_outcome_as_correct() -> None:
    outcomes = _scripted_outcomes()
    outcomes[0]["score"] = None
    outcomes[0]["diagnostic_error"] = "ValidationError"

    summary = summarize(outcomes)

    assert summary["passed"] is False
    assert summary["all_provider_calls_succeeded"] is True
    assert summary["all_diagnostics_parsed"] is False
    assert summary["diagnostic_protocol_failures"] == ["compressed_local_detail:current"]
    assert summary["synthesis"]["correct"] == 23
    assert summary["synthesis"]["evaluable"] == 23
    assert summary["first_system_blocker"] == "DIAGNOSTIC_PROTOCOL"


def test_provider_free_runner_writes_one_immutable_reliability_receipt(tmp_path: Path) -> None:
    output = tmp_path / "provider-free.json"

    assert main(("--output", str(output), "--provider-free")) == 0
    assert json.loads(output.read_text(encoding="utf-8")) == build_provider_free_receipt()

    with pytest.raises(SystemExit):
        main(("--output", str(output), "--provider-free"))
