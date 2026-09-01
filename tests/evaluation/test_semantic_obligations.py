from fyralis.evaluation import (
    ForbiddenCurrentMeaning,
    ForbiddenScope,
    MeaningRequirement,
    SemanticObligations,
    evaluate_semantic_obligations,
)
from fyralis.evaluation.scenarios import ExpectedEffect


def test_commercial_obligations_can_be_satisfied_across_distinct_current_propositions() -> None:
    obligations = SemanticObligations(
        requirements=(
            MeaningRequirement(
                label="signed_term",
                all_fragments=("Summit Retail", "signed", "three-year", "Nova"),
                distinct_group="commercial_terms",
            ),
            MeaningRequirement(
                label="subscription_value",
                all_fragments=("Summit Retail", "$2.7 million", "subscription value"),
                distinct_group="commercial_terms",
            ),
        ),
        allowed_effects=frozenset({ExpectedEffect.SAME_AS, ExpectedEffect.REPLACE}),
        expected_mutable_target_count=2,
    )

    result = evaluate_semantic_obligations(
        obligations,
        (
            "Summit Retail signed a three-year Nova Enterprise agreement.",
            "The Summit Retail Nova agreement has $2.7 million in annual subscription value.",
        ),
        actual_effects=frozenset({ExpectedEffect.SAME_AS, ExpectedEffect.REPLACE}),
        mutable_target_count=2,
    )

    assert result.passed
    assert tuple(item.proposition_indexes for item in result.matches) == ((0,), (1,))


def test_global_forbidden_stale_value_fails_even_when_clean_successor_matches() -> None:
    obligations = SemanticObligations(
        requirements=(
            MeaningRequirement(
                label="current_value",
                all_fragments=("Summit Retail", "$2.7 million", "subscription value"),
            ),
        ),
        forbidden_current=(
            ForbiddenCurrentMeaning(
                label="stale_value",
                all_fragments=("Summit Retail", "$3.0 million", "subscription value"),
            ),
        ),
    )

    result = evaluate_semantic_obligations(
        obligations,
        (
            "The Summit Retail agreement has $2.7 million in annual subscription value.",
            "The old Summit Retail agreement has $3.0 million in subscription value.",
        ),
    )

    assert not result.passed
    assert [item.code for item in result.failures] == ["forbidden_current_meaning"]


def test_local_forbidden_content_is_checked_only_on_matching_current_meaning() -> None:
    obligations = SemanticObligations(
        requirements=(
            MeaningRequirement(
                label="sponsor",
                all_fragments=("Maya Chen", "executive sponsor", "Nova"),
            ),
        ),
        forbidden_current=(
            ForbiddenCurrentMeaning(
                label="former_sponsor_in_successor",
                all_fragments=("Elena Torres",),
                scope=ForbiddenScope.REQUIREMENT_MATCHES,
                requirement_label="sponsor",
            ),
        ),
    )

    result = evaluate_semantic_obligations(
        obligations,
        (
            "Maya Chen is the executive sponsor of Nova.",
            "Elena Torres leads Northstar Systems Sales.",
        ),
    )

    assert result.passed


def test_forbidden_meaning_supports_wording_alternatives() -> None:
    obligations = SemanticObligations(
        forbidden_current=(
            ForbiddenCurrentMeaning(
                label="missing_capacity_proof",
                all_fragments=("VL-4",),
                any_fragment_groups=(("no record", "no satisfaction record"),),
            ),
        ),
    )

    result = evaluate_semantic_obligations(
        obligations,
        ("Silverline VL-4 has no satisfaction record for capacity certification.",),
    )

    assert not result.passed
    assert [item.label for item in result.failures] == ["missing_capacity_proof"]


def test_forbidden_occurrence_is_ignored_when_frozen_negation_is_present() -> None:
    obligations = SemanticObligations(
        forbidden_current=(
            ForbiddenCurrentMeaning(
                label="active_lt7",
                all_fragments=("LT-7",),
                unless_any_fragments=("not an active", "not active"),
            ),
        ),
    )

    result = evaluate_semantic_obligations(
        obligations,
        ("Incident LT-7 is not an active Orion blocker.",),
    )

    assert result.passed


def test_forbidden_occurrence_still_fails_without_frozen_negation() -> None:
    obligations = SemanticObligations(
        forbidden_current=(
            ForbiddenCurrentMeaning(
                label="active_lt7",
                all_fragments=("LT-7",),
                unless_any_fragments=("not an active", "not active"),
            ),
        ),
    )

    result = evaluate_semantic_obligations(
        obligations,
        ("Incident LT-7 remains an active Orion blocker.",),
    )

    assert not result.passed
