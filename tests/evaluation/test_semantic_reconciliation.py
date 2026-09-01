from pathlib import Path

from fyralis.evaluation.semantic_reconciliation import (
    SemanticReconciliationBenchmark,
    build_semantic_reconciliation_fixture,
    ideal_semantic_output,
    score_compilation,
    score_semantic_output,
)
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    NoChangeCall,
    ReconciledBelief,
    ReconciledObject,
    compile_reconciliation,
)

ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "semantic_reconciliation_v1"
V2_ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "semantic_reconciliation_v2"
V3_ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "semantic_reconciliation_v3"
V4_ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "semantic_reconciliation_v4"
V5_ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "semantic_reconciliation_v5"
V6_ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "semantic_reconciliation_v6"


def _benchmark() -> SemanticReconciliationBenchmark:
    return SemanticReconciliationBenchmark.load(ROOT)


def test_frozen_declarative_benchmark_and_policy_load() -> None:
    benchmark = _benchmark()

    assert len(benchmark.cases) == 14
    assert benchmark.policy["belief_interface"] == "desired-current-beliefs"
    assert benchmark.policy["storage_operations_model_visible"] is False


def test_every_contract_perfect_semantic_output_and_compilation_passes() -> None:
    for case in _benchmark().cases:
        fixture = build_semantic_reconciliation_fixture(case)
        output = ideal_semantic_output(fixture)

        assert score_semantic_output(fixture, output)["passed"], case.case_id
        assert score_compilation(fixture, output)["passed"], case.case_id


def test_lifecycle_neutral_benchmark_scores_behavior_not_storage_label() -> None:
    benchmark = SemanticReconciliationBenchmark.load(V2_ROOT)

    assert len(benchmark.cases) == 14
    assert all(case.lifecycle_neutral for case in benchmark.cases)
    assert benchmark.policy["belief_interface"] == "stable-question-current-answer"
    for case in benchmark.cases:
        fixture = build_semantic_reconciliation_fixture(case)
        output = ideal_semantic_output(fixture)

        assert all(
            belief.lifecycle is None for item in output.objects for belief in item.beliefs
        ), case.case_id
        assert score_semantic_output(fixture, output)["passed"], case.case_id
        assert score_compilation(fixture, output)["passed"], case.case_id


def test_lifecycle_neutral_scorer_accepts_equivalent_stable_question_wording() -> None:
    case = next(
        item
        for item in SemanticReconciliationBenchmark.load(V2_ROOT).cases
        if item.case_id == "SR03_ASSESSMENT_ON_ASSESSED_OBJECT"
    )
    fixture = build_semantic_reconciliation_fixture(case)
    ideal = ideal_semantic_output(fixture)
    belief = (
        ideal.objects[0]
        .beliefs[0]
        .model_copy(update={"topic": "assessment of current release readiness"})
    )
    output = ideal.model_copy(
        update={"objects": (ideal.objects[0].model_copy(update={"beliefs": (belief,)}),)}
    )

    assert score_semantic_output(fixture, output)["passed"] is True


def test_v3_freezes_null_unchanged_answer_and_authority_aligned_completion() -> None:
    benchmark = SemanticReconciliationBenchmark.load(V3_ROOT)
    cases = {item.case_id: item for item in benchmark.cases}

    assert len(cases) == 14
    assert all(case.semantic_contract_version == 3 for case in benchmark.cases)
    assert benchmark.policy["belief_interface"] == "stable-question-null-unchanged-answer"
    assert [
        item.operation for item in cases["SR14_CLOSE_AND_ENDURING_STATUS"].compiled_expectation
    ] == ["CLOSE"]
    assert "SR13_RESTRICTED_INDEPENDENT_SUPPORT" in cases
    for case in benchmark.cases:
        fixture = build_semantic_reconciliation_fixture(case)
        output = ideal_semantic_output(fixture)

        assert score_semantic_output(fixture, output)["passed"], case.case_id
        assert score_compilation(fixture, output)["passed"], case.case_id


def test_v3_scores_stable_question_and_answer_as_one_semantic_identity() -> None:
    case = next(
        item
        for item in SemanticReconciliationBenchmark.load(V3_ROOT).cases
        if item.case_id == "SR05_DEPENDENCY_OWNER"
    )
    fixture = build_semantic_reconciliation_fixture(case)
    ideal = ideal_semantic_output(fixture)
    belief = (
        ideal.objects[0]
        .beliefs[0]
        .model_copy(update={"topic": "What dependency currently constrains Harbor's launch?"})
    )
    output = ideal.model_copy(
        update={"objects": (ideal.objects[0].model_copy(update={"beliefs": (belief,)}),)}
    )

    assert score_semantic_output(fixture, output)["passed"] is True


def test_v3_scores_closure_ending_semantics_without_literal_ended_word() -> None:
    case = next(
        item
        for item in SemanticReconciliationBenchmark.load(V3_ROOT).cases
        if item.case_id == "SR10_EPISODIC_CLOSE"
    )
    fixture = build_semantic_reconciliation_fixture(case)
    ideal = ideal_semantic_output(fixture)
    removal = (
        ideal.objects[0]
        .remove[0]
        .model_copy(
            update={
                "reason": (
                    "Legal approved Cedar deployment, so the Legal dependency is no longer current."
                )
            }
        )
    )
    output = ideal.model_copy(
        update={"objects": (ideal.objects[0].model_copy(update={"remove": (removal,)}),)}
    )

    assert score_semantic_output(fixture, output)["passed"] is True


def test_v4_freezes_total_decisions_and_corrected_rule_compilation() -> None:
    benchmark = SemanticReconciliationBenchmark.load(V4_ROOT)
    cases = {item.case_id: item for item in benchmark.cases}

    assert len(cases) == 14
    assert all(case.semantic_contract_version == 4 for case in benchmark.cases)
    assert (
        benchmark.policy["belief_interface"]
        == "stable-question-total-decision-null-unchanged-answer"
    )
    assert benchmark.policy["total_decision_policy"] == (
        "every issued belief must appear exactly once as current, unaffected, or remove"
    )
    assert [item.operation for item in cases["SR11_RULE_AND_ACTIVATION"].compiled_expectation] == [
        "SUPPORT",
        "CLOSE",
    ]
    for case in benchmark.cases:
        fixture = build_semantic_reconciliation_fixture(case)
        output = ideal_semantic_output(fixture)

        assert score_semantic_output(fixture, output)["passed"], case.case_id
        assert score_compilation(fixture, output)["passed"], case.case_id


def test_v4_scorer_accepts_plural_dependency_wording() -> None:
    case = next(
        item
        for item in SemanticReconciliationBenchmark.load(V4_ROOT).cases
        if item.case_id == "SR05_DEPENDENCY_OWNER"
    )
    fixture = build_semantic_reconciliation_fixture(case)
    ideal = ideal_semantic_output(fixture)
    belief = (
        ideal.objects[0]
        .beliefs[0]
        .model_copy(
            update={
                "topic": "What dependencies currently constrain Harbor's launch?",
                "statement": (
                    "An executive email reports that Harbor cannot launch until Quill capacity "
                    "is available."
                ),
            }
        )
    )
    output = ideal.model_copy(
        update={"objects": (ideal.objects[0].model_copy(update={"beliefs": (belief,)}),)}
    )

    assert score_semantic_output(fixture, output)["passed"] is True


def test_v4_scorer_accepts_equivalent_commitment_phrase_order() -> None:
    case = next(
        item
        for item in SemanticReconciliationBenchmark.load(V4_ROOT).cases
        if item.case_id == "SR04_COMMITMENT_OWNER"
    )
    fixture = build_semantic_reconciliation_fixture(case)
    ideal = ideal_semantic_output(fixture)
    belief = (
        ideal.objects[0]
        .beliefs[0]
        .model_copy(
            update={
                "topic": "What commitment governs Arbor's migration?",
                "statement": (
                    "Customer Success commits to provide Arbor a migration window on Friday."
                ),
            }
        )
    )
    output = ideal.model_copy(
        update={"objects": (ideal.objects[0].model_copy(update={"beliefs": (belief,)}),)}
    )

    assert score_semantic_output(fixture, output)["passed"] is True


def test_v5_orders_currentness_before_admission_and_freezes_paired_controls() -> None:
    benchmark = SemanticReconciliationBenchmark.load(V5_ROOT)
    cases = {item.case_id: item for item in benchmark.cases}

    assert len(cases) == 18
    assert all(case.semantic_contract_version == 5 for case in benchmark.cases)
    assert benchmark.policy["decision_order_policy"].startswith(
        "decide whether each issued stable question remains active"
    )
    assert [
        item.operation for item in cases["SR14_CLOSE_AND_ENDURING_STATUS"].compiled_expectation
    ] == ["CLOSE"]
    assert [
        item.operation for item in cases["SR15_EXPECTATION_DOES_NOT_CLOSE"].compiled_expectation
    ] == ["NO_CHANGE"]
    assert [
        item.operation
        for item in cases["SR16_DEPENDENCY_ENDS_COMMITMENT_REMAINS"].compiled_expectation
    ] == ["CLOSE", "SUPPORT"]
    assert [
        item.operation for item in cases["SR17_BLOCKER_ENDS_STATUS_REMAINS"].compiled_expectation
    ] == ["SUPPORT", "CLOSE"]
    assert [
        item.operation
        for item in cases["SR18_MISSED_DEADLINE_REVISES_NOT_CLOSES"].compiled_expectation
    ] == ["REVISE"]
    for case in benchmark.cases:
        fixture = build_semantic_reconciliation_fixture(case)
        output = ideal_semantic_output(fixture)

        assert score_semantic_output(fixture, output)["passed"], case.case_id
        assert score_compilation(fixture, output)["passed"], case.case_id


def test_v5_scorer_accepts_nonredundant_identity_synonyms_and_phrase_order() -> None:
    cases = {
        item.case_id: item for item in SemanticReconciliationBenchmark.load(V5_ROOT).cases
    }

    commitment_fixture = build_semantic_reconciliation_fixture(cases["SR02_TWO_OWNERS"])
    commitment_ideal = ideal_semantic_output(commitment_fixture)
    finance = commitment_ideal.objects[1]
    finance_belief = finance.beliefs[0].model_copy(
        update={
            "topic": "What customer credit obligation has Finance committed to?",
            "statement": "Finance committed customer credits for affected accounts.",
        }
    )
    commitment_output = commitment_ideal.model_copy(
        update={
            "objects": (
                commitment_ideal.objects[0],
                finance.model_copy(update={"beliefs": (finance_belief,)}),
            )
        }
    )

    review_fixture = build_semantic_reconciliation_fixture(cases["SR11_RULE_AND_ACTIVATION"])
    review_ideal = ideal_semantic_output(review_fixture)
    review = review_ideal.objects[1]
    removal = review.remove[0].model_copy(
        update={
            "reason": (
                "Arbor completed the review required by PX-4, so that dependency ended."
            )
        }
    )
    review_output = review_ideal.model_copy(
        update={
            "objects": (
                review_ideal.objects[0],
                review.model_copy(update={"remove": (removal,)}),
            )
        }
    )

    status_fixture = build_semantic_reconciliation_fixture(
        cases["SR01_MULTI_DIMENSION_ONE_OWNER"]
    )
    status_ideal = ideal_semantic_output(status_fixture)
    status = status_ideal.objects[0]
    execution = status.beliefs[0].model_copy(
        update={"statement": "Cedar deployment is blocked."}
    )
    status_output = status_ideal.model_copy(
        update={
            "objects": (
                status.model_copy(update={"beliefs": (execution, status.beliefs[1])}),
            )
        }
    )

    dependency_fixture = build_semantic_reconciliation_fixture(cases["SR05_DEPENDENCY_OWNER"])
    dependency_ideal = ideal_semantic_output(dependency_fixture)
    dependency = dependency_ideal.objects[0]
    constrained = dependency.beliefs[0].model_copy(
        update={
            "topic": "What currently constrains Harbor launch?",
            "statement": "Harbor cannot launch until Quill capacity is available.",
        }
    )
    dependency_output = dependency_ideal.model_copy(
        update={
            "objects": (dependency.model_copy(update={"beliefs": (constrained,)}),)
        }
    )

    close_fixture = build_semantic_reconciliation_fixture(cases["SR10_EPISODIC_CLOSE"])
    close_ideal = ideal_semantic_output(close_fixture)
    close = close_ideal.objects[0]
    close_reason = close.remove[0].model_copy(
        update={"reason": "Legal approved Cedar; no approval condition remains."}
    )
    close_output = close_ideal.model_copy(
        update={"objects": (close.model_copy(update={"remove": (close_reason,)}),)}
    )

    assert score_semantic_output(commitment_fixture, commitment_output)["passed"] is True
    assert score_semantic_output(review_fixture, review_output)["passed"] is True
    assert score_semantic_output(status_fixture, status_output)["passed"] is True
    assert score_semantic_output(dependency_fixture, dependency_output)["passed"] is True
    assert score_semantic_output(close_fixture, close_output)["passed"] is True


def test_v6_versions_release_noun_and_released_verb_as_equivalent() -> None:
    benchmark = SemanticReconciliationBenchmark.load(V6_ROOT)
    case = next(
        item for item in benchmark.cases if item.case_id == "SR14_CLOSE_AND_ENDURING_STATUS"
    )
    fixture = build_semantic_reconciliation_fixture(case)
    ideal = ideal_semantic_output(fixture)
    result = ideal.objects[0]
    removal = result.remove[0].model_copy(
        update={
            "reason": (
                "Harbor's successful release ends the Executive Council's pre-release "
                "readiness assessment without admitting release status."
            )
        }
    )
    output = ideal.model_copy(
        update={"objects": (result.model_copy(update={"remove": (removal,)}),)}
    )

    v5_case = next(
        item
        for item in SemanticReconciliationBenchmark.load(V5_ROOT).cases
        if item.case_id == "SR14_CLOSE_AND_ENDURING_STATUS"
    )
    v5_fixture = build_semantic_reconciliation_fixture(v5_case)
    v5_ideal = ideal_semantic_output(v5_fixture)
    v5_result = v5_ideal.objects[0]
    v5_removal = v5_result.remove[0].model_copy(update={"reason": removal.reason})
    v5_output = v5_ideal.model_copy(
        update={"objects": (v5_result.model_copy(update={"remove": (v5_removal,)}),)}
    )

    assert len(benchmark.cases) == 18
    assert all(item.semantic_contract_version == 6 for item in benchmark.cases)
    assert benchmark.policy["scorer_correction"] == "release noun equals released verb"
    assert score_semantic_output(fixture, output)["passed"] is True
    assert score_semantic_output(v5_fixture, v5_output)["passed"] is False


def test_versioned_policy_settles_assessment_measurement_and_completion() -> None:
    cases = {item.case_id: item for item in _benchmark().cases}

    assessment = cases["SR03_ASSESSMENT_ON_ASSESSED_OBJECT"]
    assert assessment.semantic_expectation.objects[0].owner == "harbor"
    assert "Executive Council" in assessment.semantic_expectation.objects[0].beliefs[0].statement

    measurement = cases["SR06_MEASUREMENT_INSIDE_CONDITION"]
    assert [item.owner for item in measurement.semantic_expectation.objects] == ["harbor"]
    assert "3.1 percent" in measurement.semantic_expectation.objects[0].beliefs[0].statement

    completion = cases["SR14_CLOSE_AND_ENDURING_STATUS"]
    assert [(item.operation, item.owner) for item in completion.compiled_expectation] == [
        ("CLOSE", "executive_council"),
        ("ADD", "harbor"),
    ]


def test_compiler_makes_unchanged_meaning_support_and_omits_unchanged_rule_write() -> None:
    cases = {item.case_id: item for item in _benchmark().cases}

    support_fixture = build_semantic_reconciliation_fixture(cases["SR07_INDEPENDENT_SUPPORT"])
    support_score = score_compilation(
        support_fixture,
        ideal_semantic_output(support_fixture),
    )
    assert support_score["observed"] == [
        {"operation": "SUPPORT", "owner": "cedar", "topic": "execution status"}
    ]

    rule_fixture = build_semantic_reconciliation_fixture(cases["SR11_RULE_AND_ACTIVATION"])
    rule_score = score_compilation(rule_fixture, ideal_semantic_output(rule_fixture))
    assert rule_score["observed"] == [
        {"operation": "CLOSE", "owner": "arbor", "topic": "PX-4 review dependency"}
    ]


def test_semantic_scorer_rejects_unaccounted_trigger() -> None:
    case = next(item for item in _benchmark().cases if item.case_id.startswith("SR08_"))
    fixture = build_semantic_reconciliation_fixture(case)

    score = score_semantic_output(fixture, BeliefReconciliationOutput())

    assert score["passed"] is False
    assert score["dimensions"]["no_change_accounting_matches"] is False


def test_compiler_deterministically_drops_same_lineage_unchanged_support() -> None:
    case = next(item for item in _benchmark().cases if item.case_id.startswith("SR08_"))
    fixture = build_semantic_reconciliation_fixture(case)
    target = fixture.request.objects[0]
    predecessor = target.beliefs[0]
    model_requested_support = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=target.object,
                beliefs=(
                    ReconciledBelief(
                        belief=predecessor.belief,
                        topic=predecessor.topic,
                        lifecycle=None,
                        statement=predecessor.statement,
                        admission_path="existing_consequence",
                        consequence="The repeated export does not change the current belief.",
                        basis_evidence_handles=(fixture.trigger_handle,),
                    ),
                ),
            ),
        )
    )

    compiled = compile_reconciliation(fixture.request, model_requested_support)

    assert len(compiled.calls) == 1
    assert isinstance(compiled.calls[0], NoChangeCall)
