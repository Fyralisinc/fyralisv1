import json
from pathlib import Path

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticToolName, SemanticTurnResponse
from scripts.run_state_history_synthesis_routing_assay import (
    ARMS,
    DIAGNOSTIC_CASES,
    PHYSICAL_CALL_LIMIT,
    NextAction,
    ResolutionStatus,
    SemanticDestination,
    SynthesisRoutingDiagnostic,
    SynthesisStatus,
    _adversarial_controls,
    _contract_controls,
    _diagnostic_request,
    _expected_diagnostic,
    _failed_dimensions,
    _observed_live_v3_controls,
    _observed_live_v4_controls,
    _observed_live_v5_controls,
    _parse_diagnostic,
    build_provider_free_receipt,
    main,
    score_diagnostic,
    summarize,
)


def _answer(diagnostic: SynthesisRoutingDiagnostic) -> SemanticTurnResponse:
    return SemanticTurnResponse(
        calls=(
            AnswerCall(
                segments=(
                    AnswerSegment(
                        text=diagnostic.model_dump_json(),
                        factual=False,
                    ),
                ),
                coverage_statement="evaluation-only synthesis-routing diagnostic",
            ),
        )
    )


def test_provider_free_preflight_proves_projection_pairing_and_fault_localization() -> None:
    first = build_provider_free_receipt()
    replay = build_provider_free_receipt()

    assert first == replay
    assert first["passed"] is True
    assert first["provider_free"] is True
    assert first["semantic_attempts"] == 0
    assert first["executed_provider_calls"] == 0
    assert first["case_count"] == 5
    assert first["arm_count"] == 2
    assert first["physical_call_cap_if_live"] == 10
    assert first["automatic_history_selection_implemented"] is False
    summary = first["scripted_summary"]
    assert summary["passed"] is True
    assert summary["synthesis"]["correct"] == 10
    assert summary["synthesis"]["evaluable"] == 10
    for dimension in (
        "matters_now",
        "durable_reusable",
        "resolution_status",
        "semantic_destination",
        "requires_source_inspection",
        "next_action",
    ):
        assert summary[dimension]["correct"] == 10
        assert summary[dimension]["evaluable"] == 10
    assert summary["first_system_blocker"] == "AUTOMATIC_HISTORY_SEARCH"
    assert all(item["passed"] for item in first["adversarial_controls"])
    assert all(item["passed"] for item in first["contract_controls"])
    assert all(item["passed"] for item in first["observed_live_v3_controls"])
    assert all(item["passed"] for item in first["observed_live_v4_controls"])
    assert all(item["passed"] for item in first["observed_live_v5_controls"])
    assert {
        dimension
        for item in first["adversarial_controls"]
        for dimension in item["actual_failed_dimensions"]
    } == {
        "synthesis",
        "matters_now",
        "durable_reusable",
        "resolution_status",
        "semantic_destination",
        "requires_source_inspection",
        "next_action",
    }

    projections = first["projections"]
    assert len(projections) == 10
    for case in DIAGNOSTIC_CASES:
        arms = {item["arm"]: item for item in projections if item["case_id"] == case.case_id}
        assert set(arms) == set(ARMS)
        assert arms["current"]["history_count"] == 0
        assert arms["exact_trajectory"]["history_count"] > 0
        assert arms["current"]["request_digest"] != arms["exact_trajectory"]["request_digest"]
        assert all(item["exact_evidence_hidden"] is True for item in arms.values())
        assert all(item["diagnostic_vocabulary_complete"] is True for item in arms.values())
        assert all(item["diagnostic_policy_complete"] is True for item in arms.values())
        assert all(item["prompt_characters"] < 10_000 for item in arms.values())


def test_diagnostic_uses_existing_read_only_answer_seam_without_write_authority() -> None:
    case = DIAGNOSTIC_CASES[0]

    request = _diagnostic_request(case, "exact_trajectory")
    expected = _expected_diagnostic(case, "exact_trajectory")
    parsed = _parse_diagnostic(_answer(expected))

    assert PHYSICAL_CALL_LIMIT == 10
    assert request.allowed_tools == (SemanticToolName.ANSWER,)
    assert request.object_state_target_handles == ()
    assert request.mutable_proposition_handles == ()
    assert request.corroboration_proposition_handles == ()
    assert parsed == expected
    score = score_diagnostic(case, "exact_trajectory", parsed)
    assert _failed_dimensions(score) == ()


def test_diagnostic_parser_rejects_factual_or_malformed_answer_payloads() -> None:
    expected = _expected_diagnostic(DIAGNOSTIC_CASES[0], "exact_trajectory")
    factual = SemanticTurnResponse(
        calls=(
            AnswerCall(
                segments=(
                    AnswerSegment(
                        text=expected.model_dump_json(),
                        factual=True,
                        citation_handles=(
                            RunHandle(kind=HandleKind.EVIDENCE, token="diagnostic-evidence"),
                        ),
                    ),
                ),
                coverage_statement="evaluation-only synthesis-routing diagnostic",
            ),
        )
    )
    malformed = SemanticTurnResponse(
        calls=(
            AnswerCall(
                segments=(AnswerSegment(text="not-json", factual=False),),
                coverage_statement="evaluation-only synthesis-routing diagnostic",
            ),
        )
    )

    with pytest.raises(ValueError, match="nonfactual"):
        _parse_diagnostic(factual)
    with pytest.raises(ValueError):
        _parse_diagnostic(malformed)


def test_synthesis_and_every_downstream_field_are_scored_independently() -> None:
    controls = {item["name"]: item for item in _adversarial_controls()}

    expected = {
        "wrong_synthesis": "synthesis",
        "wrong_matters_now": "matters_now",
        "wrong_durable_reusable": "durable_reusable",
        "wrong_resolution_status": "resolution_status",
        "wrong_semantic_destination": "semantic_destination",
        "wrong_source_inspection": "requires_source_inspection",
        "wrong_next_action": "next_action",
        "current_arm_hidden_history_hallucination": "synthesis",
        "duplicate_history_fabricates_new_meaning": "synthesis",
    }
    assert set(controls) == set(expected)
    for name, dimension in expected.items():
        assert controls[name]["actual_failed_dimensions"] == [dimension]


def test_observed_v3_failures_are_reproduced_without_rejecting_legal_synthesis() -> None:
    controls = {item["name"]: item for item in _observed_live_v3_controls()}

    assert controls["legal_uncertainty_paraphrase"]["actual_failed_dimensions"] == [
        "durable_reusable",
        "semantic_destination",
    ]
    expected_over_routing = [
        "matters_now",
        "durable_reusable",
        "semantic_destination",
        "requires_source_inspection",
        "next_action",
    ]
    assert controls["resolved_correction_over_routing"]["actual_failed_dimensions"] == (
        expected_over_routing
    )
    assert controls["completed_dependency_over_routing"]["actual_failed_dimensions"] == (
        expected_over_routing
    )


def test_observed_v4_responses_pass_after_matcher_and_resolution_repairs() -> None:
    controls = {item["name"]: item for item in _observed_live_v4_controls()}

    assert controls["legal_does_not_establish_that_paraphrase"]["actual_failed_dimensions"] == []
    assert controls["resolved_counterexample_requires_grounding"]["actual_failed_dimensions"] == []


def test_observed_v5_legal_correlation_remains_a_three_field_failure() -> None:
    control = _observed_live_v5_controls()[0]

    assert control["actual_failed_dimensions"] == [
        "synthesis",
        "resolution_status",
        "semantic_destination",
    ]


def test_summary_does_not_count_unparsed_diagnostics_as_correct() -> None:
    outcomes = []
    for case in DIAGNOSTIC_CASES:
        for arm in ARMS:
            diagnostic = _expected_diagnostic(case, arm)
            outcomes.append(
                {
                    "case_id": case.case_id,
                    "arm": arm,
                    "score": score_diagnostic(case, arm, diagnostic),
                    "failure_category": None,
                    "diagnostic_error": None,
                }
            )
    outcomes[0]["score"] = None
    outcomes[0]["diagnostic_error"] = "ValidationError"

    summary = summarize(outcomes)

    assert summary["passed"] is False
    assert summary["all_provider_calls_succeeded"] is True
    assert summary["all_diagnostics_parsed"] is False
    assert summary["diagnostic_protocol_failures"] == ["compressed_local_detail:current"]
    assert summary["synthesis"] == {
        "passed": False,
        "correct": 9,
        "evaluable": 9,
        "total": 10,
        "failures": [],
    }
    for dimension in (
        "matters_now",
        "durable_reusable",
        "resolution_status",
        "semantic_destination",
        "requires_source_inspection",
        "next_action",
    ):
        assert summary[dimension]["correct"] == 9
        assert summary[dimension]["evaluable"] == 9
    assert summary["first_system_blocker"] == "DIAGNOSTIC_PROTOCOL"
    assert summary["automatic_history_search_is_next"] is False


def test_diagnostic_contract_allows_required_overlap_and_forces_empty_no_meaning() -> None:
    controls = {item["name"]: item for item in _contract_controls()}

    assert all(item["passed"] for item in controls.values())
    result = SynthesisRoutingDiagnostic(
        synthesis_status=SynthesisStatus.NEW_MEANING,
        synthesis="Evaluation-only meaning.",
        matters_now=True,
        durable_reusable=True,
        resolution_status=ResolutionStatus.UNRESOLVED,
        semantic_destination=SemanticDestination.PROPOSITION,
        requires_source_inspection=True,
        next_action=NextAction.INSPECT_SOURCES,
        reason="Independent fields may overlap.",
    )
    assert result.matters_now is True
    assert result.durable_reusable is True
    assert controls["resolved_correction_may_add_meaning_without_action"]["passed"] is True
    assert controls["completed_prerequisite_may_add_meaning_without_action"]["passed"] is True
    assert controls["unresolved_and_source_inspection_may_coexist"]["passed"] is True
    assert controls["resolved_and_source_inspection_may_coexist"]["passed"] is True

    with pytest.raises(ValueError, match="NO_NEW_MEANING"):
        SynthesisRoutingDiagnostic(
            synthesis_status=SynthesisStatus.NO_NEW_MEANING,
            synthesis="Contradictory meaning.",
            matters_now=False,
            durable_reusable=False,
            resolution_status=ResolutionStatus.NONE,
            semantic_destination=SemanticDestination.NONE,
            requires_source_inspection=False,
            next_action=NextAction.NO_ACTION,
            reason="Invalid control.",
        )

    with pytest.raises(ValueError, match="complete empty/no-action tuple"):
        SynthesisRoutingDiagnostic(
            synthesis_status=SynthesisStatus.NO_NEW_MEANING,
            synthesis=None,
            matters_now=True,
            durable_reusable=False,
            resolution_status=ResolutionStatus.NONE,
            semantic_destination=SemanticDestination.NONE,
            requires_source_inspection=False,
            next_action=NextAction.NO_ACTION,
            reason="Invalid control.",
        )


def test_provider_free_runner_writes_one_immutable_receipt(tmp_path: Path) -> None:
    output = tmp_path / "provider-free.json"

    assert main(("--output", str(output), "--provider-free")) == 0
    assert json.loads(output.read_text(encoding="utf-8")) == build_provider_free_receipt()

    with pytest.raises(SystemExit):
        main(("--output", str(output), "--provider-free"))
