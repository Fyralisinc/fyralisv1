from pathlib import Path

from fyralis.evaluation.lifecycle_policy import (
    LIFECYCLE_POLICIES,
    LifecycleArchetype,
    lifecycle_policy,
)
from fyralis.evaluation.obligations import (
    MeaningRequirement,
    SemanticObligations,
    evaluate_semantic_obligations,
)
from fyralis.evaluation.scenarios import ExpectedEffect
from fyralis.evaluation.signal_policy import (
    MeaningPattern,
    SignalLocalityPolicy,
    evaluate_signal_policy,
)
from fyralis.evaluation.topology import (
    FactHomePolicy,
    ReadabilityPattern,
    SemanticTopicPolicy,
    SemanticTopologyFixtureSuite,
    TopologyPolicy,
    evaluate_topology,
)
from scripts.run_25_signal_assay import LOCALITY_POLICIES
from scripts.run_complex_10_assay import CURRENT_SLOTS as COMPLEX_10_CURRENT_SLOTS
from scripts.run_complex_10_assay import SEMANTIC_OBLIGATIONS as COMPLEX_10_OBLIGATIONS
from scripts.run_complex_10_assay import SIGNALS as COMPLEX_10_SIGNALS
from scripts.run_complex_10_assay import TOPOLOGY_POLICY as COMPLEX_10_TOPOLOGY_POLICY
from scripts.run_complex_20_assay import SEMANTIC_OBLIGATIONS as COMPLEX_20_OBLIGATIONS
from scripts.run_complex_20_assay import SIGNALS as COMPLEX_20_SIGNALS
from scripts.run_complex_20_assay import TOPOLOGY_POLICY as COMPLEX_20_TOPOLOGY_POLICY

CASES = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "fyralis"
    / "evaluation"
    / "semantic_topology_cases.json"
)


def test_alternative_fragments_accept_equivalent_current_wording() -> None:
    obligations = SemanticObligations(
        requirements=(
            MeaningRequirement(
                label="clearance",
                all_fragments=("Security Operations", "Nova"),
                any_fragment_groups=(("cleared", "restored", "clearance"),),
            ),
        ),
    )

    result = evaluate_semantic_obligations(
        obligations,
        ("Security Operations restored Nova launch clearance.",),
    )

    assert result.passed
    assert result.matches[0].proposition_indexes == (0,)


def test_topology_reports_topic_fragmentation_duplicate_homes_and_readability() -> None:
    obligations = SemanticObligations(
        requirements=(
            MeaningRequirement(label="base", all_fragments=("$24 million", "base")),
            MeaningRequirement(label="downside", all_fragments=("$19 million", "downside")),
        ),
    )
    meanings = (
        "Maya Chen has a $24 million base forecast and a $19 million downside forecast.",
        "The portfolio's base forecast is $24 million.",
        "Northstar Systems renewed Northstar Systems' SOC 2 certification.",
    )
    obligation_result = evaluate_semantic_obligations(obligations, meanings)
    policy = TopologyPolicy(
        topics=(
            SemanticTopicPolicy(
                label="forecast_portfolio",
                requirement_labels=("base", "downside"),
                max_current_propositions=1,
            ),
        ),
        fact_homes=(FactHomePolicy(label="base_value", all_fragments=("$24 million", "base")),),
        readability_patterns=(
            ReadabilityPattern(
                label="repeated_company_name",
                all_fragments=("northstar systems renewed northstar systems'",),
            ),
        ),
    )

    result = evaluate_topology(policy, obligation_result, meanings)

    assert result.topics[0].current_proposition_count == 2
    assert result.topics[0].reconstruction_word_count > 0
    assert result.overlapping_fact_count == 1
    assert {warning.code for warning in result.warnings} == {
        "topic_proposition_limit_exceeded",
        "semantic_fact_multiple_current_homes",
        "canonical_readability_pattern",
    }


def test_signal_policy_separates_dependent_rewrite_from_unsupported_sameness() -> None:
    policy = SignalLocalityPolicy(
        signal_id="security-restored",
        forbidden_touched_targets=(
            MeaningPattern(label="schedule", all_fragments=("Nova", "May 15")),
        ),
        forbidden_same_as_targets=(
            MeaningPattern(label="no_exposure", all_fragments=("no", "data exposure")),
        ),
    )

    result = evaluate_signal_policy(
        policy,
        touched_target_meanings=("Nova activation is scheduled for May 15.",),
        same_as_target_meanings=("Security found no data exposure.",),
    )

    assert not result.passed
    assert [failure.code for failure in result.failures] == [
        "dependent_state_rewrite",
        "unsupported_same_as",
    ]


def test_attributed_report_correction_is_not_mistaken_for_official_legal_target() -> None:
    result = evaluate_signal_policy(
        LOCALITY_POLICIES["maya-corrects-atlas-report"],
        touched_target_meanings=(
            "Maya Chen reports that Legal approved Atlas for production launch on September 15.",
        ),
        same_as_target_meanings=(),
    )

    assert result.passed


def test_lifecycle_matrix_covers_every_frozen_archetype() -> None:
    assert {item.archetype for item in LIFECYCLE_POLICIES} == set(LifecycleArchetype)
    assert (
        lifecycle_policy(LifecycleArchetype.AUTHORIZATION_CANCELLATION).preferred_effect
        == ExpectedEffect.REPLACE
    )
    assert (
        lifecycle_policy(LifecycleArchetype.FORECAST_RETRACTION).preferred_effect
        == ExpectedEffect.RETIRE
    )
    assert (
        lifecycle_policy(LifecycleArchetype.RESTORATION_AFTER_NEGATIVE_STATE).preferred_effect
        == ExpectedEffect.REPLACE
    )
    assert (
        lifecycle_policy(LifecycleArchetype.NEW_TRUTH_AFTER_RETIREMENT).preferred_effect
        == ExpectedEffect.REMEMBER
    )


def test_complex_gate_manifests_follow_operational_negative_lifecycle_policy() -> None:
    complex_10 = {item.signal_id: item.expected_effects for item in COMPLEX_10_SIGNALS}
    complex_20 = {item.signal_id: item.expected_effects for item in COMPLEX_20_SIGNALS}

    assert complex_10["orion-privacy-withdrawn"] == ("replace",)
    assert complex_10["orion-privacy-restored-and-control-added"] == (
        "replace",
        "remember",
    )
    assert complex_20["nova-security-withdrawn"] == ("replace", "remember")
    assert complex_20["nova-security-restored-and-monitored"] == (
        "replace",
        "retire",
        "remember",
    )
    assert complex_20["sales-forecast-withdrawn"] == ("retire",)


def test_complex_gate_topology_allows_the_three_required_current_homes() -> None:
    complex_10 = {item.label: item for item in COMPLEX_10_TOPOLOGY_POLICY.topics}
    complex_20 = {item.label: item for item in COMPLEX_20_TOPOLOGY_POLICY.topics}

    assert complex_10["privacy"].max_current_propositions == 3
    assert complex_20["security"].max_current_propositions == 3


def test_complex_final_state_checks_cover_live_model_paraphrases() -> None:
    complex_10_slots = {item.name: item for item in COMPLEX_10_CURRENT_SLOTS}
    complex_10_forbidden = {item.label for item in COMPLEX_10_OBLIGATIONS.forbidden_current}
    complex_20_forbidden = {item.label for item in COMPLEX_20_OBLIGATIONS.forbidden_current}

    assert "booked revenue" in complex_10_slots["sales_forecast"].required_fragments
    assert "not booked revenue" not in complex_10_slots["sales_forecast"].required_fragments
    assert {
        "withdrawn_clearance_as_current",
        "withdrawn_clearance_as_current_past_tense",
        "revoked_clearance_as_current",
    } <= complex_10_forbidden
    assert {
        "withdrawn_security_state",
        "withdrawn_security_state_past_tense",
        "revoked_security_state",
        "omitted_no_exposure_finding",
    } <= complex_20_forbidden


def test_semantic_topology_fixture_suite_seals_reviewer_cases() -> None:
    suite = SemanticTopologyFixtureSuite.load(CASES)
    case_ids = {case.case_id for case in suite.cases}

    assert len(case_ids) == len(suite.cases)
    assert {
        "good-independent-contract-split",
        "non-overlapping-commercial-cover",
        "sales-qualification-stays-attached",
        "coherent-scenario-portfolio",
        "minimal-causal-decomposition",
        "redundant-standalone-duration",
        "gate-change-does-not-rewrite-schedule",
        "same-as-explicit-complete-restatement",
        "same-as-independent-complete-restatement",
        "same-as-partial-restatement-rejected",
        "patch-omission-requires-no-same-as",
        "non-contradiction-is-not-sameness",
        "operational-negative-replaces",
        "temporary-gate-withdrawal-replaces",
        "epistemic-forecast-retraction-retires",
        "claim-retraction-retires",
        "explicit-negative-finding-remembered",
        "restoration-replaces-negative-state",
        "new-truth-after-retirement-remembered",
        "reference-closed-readable-form",
        "search-primary-plus-corroboration-joint-basis",
        "new-qualifier-is-not-corroboration",
        "independent-disagreement-remains-attributed",
        "attribution-difference-with-same-truth-supports",
        "attribution-difference-with-new-truth-is-distinct",
    } <= case_ids
    for case in suite.cases:
        assert case.required_effects
        assert not case.required_effects & case.forbidden_effects
        assert case.preferred_propositions
        assert case.policy_focus
