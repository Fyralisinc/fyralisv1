from pathlib import Path

from fyralis_evaluation.scenarios import (
    DurableFactObservation,
    ExpectedEffect,
    OpenScenarioSuite,
    evaluate_durable_fact_observations,
)

CASES = Path(__file__).resolve().parents[2] / "src" / "fyralis" / "evaluation" / "open_cases.json"


def test_open_scenario_suite_is_complete_and_noncontradictory() -> None:
    suite = OpenScenarioSuite.load(CASES)
    assert len(suite.cases) >= 6
    assert len({case.case_id for case in suite.cases}) == len(suite.cases)
    for case in suite.cases:
        assert case.required_effects
        assert not case.required_effects & case.forbidden_effects
        assert case.acceptable_granularities


def test_declared_oracle_effects_pass_open_contract_cases() -> None:
    suite = OpenScenarioSuite.load(CASES)
    effects = {
        "new-coherent-update": frozenset({ExpectedEffect.REMEMBER}),
        "same-meaning-new-support": frozenset({ExpectedEffect.SAME_AS}),
        "same-identity-state-update": frozenset({ExpectedEffect.REPLACE}),
        "identity-uncertain": frozenset({ExpectedEffect.ABSTAIN}),
        "explicit-retraction": frozenset({ExpectedEffect.RETIRE}),
        "irrelevant-observation": frozenset({ExpectedEffect.NO_CHANGE}),
        "routine-operational-noise": frozenset({ExpectedEffect.NO_CHANGE}),
        "valuable-decision-inside-operational-update": frozenset({ExpectedEffect.REMEMBER}),
        "plural-batch-partial-contribution": frozenset({ExpectedEffect.REMEMBER}),
    }
    effects.update(
        {case.case_id: case.required_effects for case in suite.cases if case.case_id not in effects}
    )
    suite.assert_oracle_effects(effects)


def test_durable_fact_matrix_scores_immediate_and_eventual_recall_separately() -> None:
    suite = OpenScenarioSuite.load(CASES)
    observations = tuple(
        DurableFactObservation(
            case_id=case.case_id,
            immediate_effects=case.required_effects,
            eventual_effects=(
                frozenset()
                if ExpectedEffect.NO_CHANGE in case.required_effects
                else case.permitted_delayed_effects
            ),
            proposition_meanings=tuple(case.required_qualifiers),
            grounded_objects=case.required_objects,
            basis_evidence_count=case.minimum_basis_evidence,
        )
        for case in suite.cases
    )

    report = evaluate_durable_fact_observations(suite, observations)

    assert report.passed
    assert report.immediate_recall_ppm == 1_000_000
    assert report.eventual_recall_ppm == 1_000_000
    assert report.false_positive_retention_ppm == 0
    categories = {case.category for case in suite.cases}
    assert {
        "ownership",
        "blocker",
        "customer_commitment",
        "deadline",
        "authorization",
        "dependency",
        "metric",
        "routine_noise",
    } <= categories
