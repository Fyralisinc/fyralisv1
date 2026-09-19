from __future__ import annotations

from itertools import combinations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fyralis.entity_resolution.promotion_math import (
    MAX_ABSOLUTE_MICRO_NATS,
    PromotionCandidateScore,
    PromotionDecision,
    PromotionMathInput,
    PromotionMathPolicy,
    PromotionPairScore,
    PromotionReason,
    PromotionRootScore,
    ceil_scale_ppm,
    concave_cap,
    floor_scale_ppm,
    score_promotion,
)

POLICY = PromotionMathPolicy(
    policy_id="csep-test",
    policy_version="1",
    kind_prior_lower_micro_nats=0,
    promotion_threshold_micro_nats=1_000,
    novelty_veto_threshold_micro_nats=500,
    positive_family_cap_micro_nats=10_000,
    minimum_effective_roots=2,
    minimum_effective_source_families=2,
    minimum_medoid_edge_micro_nats=100,
)


def _root(root_id: str, family: str, score: int = 1_000) -> PromotionRootScore:
    return PromotionRootScore(root_id, family, score, score)


def _pairs(
    roots: tuple[PromotionRootScore, ...], score: int = 500
) -> tuple[PromotionPairScore, ...]:
    return tuple(
        PromotionPairScore(left, right, score, score)
        for left, right in combinations(sorted(root.root_id for root in roots), 2)
    )


def _input(roots: tuple[PromotionRootScore, ...]) -> PromotionMathInput:
    return PromotionMathInput(roots=roots, pair_scores=_pairs(roots))


def test_complete_independent_support_promotes_with_stable_explanation() -> None:
    roots = (_root("jira:1", "work"), _root("slack:2", "chat"))
    result = score_promotion(_input(roots), POLICY)

    assert result.decision == PromotionDecision.PROMOTE_NEW_OBJECT
    assert result.reasons == (PromotionReason.QUALIFIED_SEQUENTIAL_EVIDENCE,)
    assert result.medoid_root_id == "jira:1"
    assert result.minimum_medoid_edge_micro_nats == 500
    assert len(result.policy_digest) == len(result.assessment_digest) == 64


@given(st.permutations((_root("a", "x"), _root("b", "y"), _root("c", "z"))))
def test_assessment_is_permutation_invariant(
    roots: tuple[PromotionRootScore, ...],
) -> None:
    pairs = _pairs(roots)
    forward = score_promotion(PromotionMathInput(roots, pairs), POLICY)
    reverse = score_promotion(
        PromotionMathInput(tuple(reversed(roots)), tuple(reversed(pairs))), POLICY
    )

    assert forward == reverse


def test_exact_duplicate_root_never_increases_effective_evidence() -> None:
    roots = (_root("a", "x"), _root("b", "y"))
    baseline = score_promotion(_input(roots), POLICY)
    duplicated = score_promotion(
        PromotionMathInput((*roots, roots[0]), _pairs(roots)),
        POLICY,
    )

    assert duplicated.effective_root_numerator == baseline.effective_root_numerator
    assert duplicated.effective_root_denominator == baseline.effective_root_denominator
    assert duplicated.decision == baseline.decision


@given(
    st.lists(st.integers(min_value=1, max_value=100_000), min_size=1, max_size=12),
    st.integers(min_value=1, max_value=100_000),
)
def test_positive_independent_root_never_lowers_raw_cohesion(
    scores: list[int],
    added_score: int,
) -> None:
    roots = tuple(_root(f"r{index}", f"f{index}", score) for index, score in enumerate(scores))
    added = (*roots, _root("z-added", "z-family", added_score))

    assert (
        score_promotion(_input(added), POLICY).cohesion_lower_micro_nats
        >= score_promotion(_input(roots), POLICY).cohesion_lower_micro_nats
    )


def test_hard_conflict_can_never_promote() -> None:
    roots = (_root("a", "x"), _root("b", "y"))
    result = score_promotion(
        PromotionMathInput(
            roots,
            (PromotionPairScore("a", "b", 500, 500, hard_conflict=True),),
        ),
        POLICY,
    )

    assert result.decision == PromotionDecision.REMAIN_AMBIGUOUS
    assert PromotionReason.CONFLICTING_VERIFIED_IDENTIFIERS in result.reasons


def test_widening_uncertainty_cannot_turn_ambiguity_into_promotion() -> None:
    roots = (_root("a", "x"), _root("b", "y"))
    uncertain = tuple(
        PromotionRootScore(
            root.root_id,
            root.source_family_id,
            root.lower_micro_nats - 900,
            root.upper_micro_nats + 900,
        )
        for root in roots
    )

    assert score_promotion(_input(uncertain), POLICY).decision == PromotionDecision.REMAIN_AMBIGUOUS


def test_plausible_existing_candidate_vetoes_novel_object() -> None:
    roots = (_root("a", "x"), _root("b", "y"))
    result = score_promotion(
        PromotionMathInput(
            roots,
            _pairs(roots),
            candidates=(PromotionCandidateScore("object-1", 200, 501),),
        ),
        POLICY,
    )

    assert result.decision == PromotionDecision.REMAIN_AMBIGUOUS
    assert PromotionReason.EXISTING_OBJECT_NOT_EXCLUDED in result.reasons


@given(st.integers(min_value=0, max_value=1_000_000))
def test_concave_family_cap_is_monotone_with_diminishing_increments(value: int) -> None:
    step = 1_000
    first = concave_cap(value + step, 10_000) - concave_cap(value, 10_000)
    second = concave_cap(value + 2 * step, 10_000) - concave_cap(value + step, 10_000)

    # Outward integer rounding may move one micro-nat between adjacent increments.
    assert first + 1 >= second >= 0


@given(
    st.integers(min_value=-MAX_ABSOLUTE_MICRO_NATS, max_value=MAX_ABSOLUTE_MICRO_NATS),
    st.integers(min_value=0, max_value=1_000_000),
)
def test_interval_scaling_rounds_outward(value: int, reliability: int) -> None:
    assert floor_scale_ppm(value, reliability) <= ceil_scale_ppm(value, reliability)


def test_integer_bounds_are_enforced() -> None:
    with pytest.raises(ValueError, match="admitted bounds"):
        PromotionRootScore("a", "x", 0, MAX_ABSOLUTE_MICRO_NATS + 1)


def test_medoid_tie_breaking_is_lexically_stable() -> None:
    roots = (_root("c", "z"), _root("a", "x"), _root("b", "y"))

    assert score_promotion(_input(roots), POLICY).medoid_root_id == "a"


def test_semantic_only_support_cannot_promote() -> None:
    roots = (
        PromotionRootScore("a", "x", 1_000, 1_000, semantic_only=True),
        PromotionRootScore("b", "y", 1_000, 1_000, semantic_only=True),
    )

    result = score_promotion(_input(roots), POLICY)
    assert result.decision == PromotionDecision.REMAIN_AMBIGUOUS
    assert PromotionReason.SEMANTIC_ONLY_SUPPORT in result.reasons


def test_one_strong_root_plus_many_weak_roots_fails_effective_evidence() -> None:
    roots = (
        _root("strong", "family-a", 10_000),
        *tuple(_root(f"weak-{index}", f"family-{index}", 1) for index in range(8)),
    )
    policy = PromotionMathPolicy("p", "1", 0, 1, 500, 100_000, 2, 2, 0)

    result = score_promotion(_input(roots), policy)
    assert PromotionReason.INSUFFICIENT_EFFECTIVE_EVIDENCE in result.reasons


def test_three_roots_in_one_correlated_family_fail_diversity() -> None:
    roots = (_root("a", "same"), _root("b", "same"), _root("c", "same"))

    result = score_promotion(_input(roots), POLICY)
    assert PromotionReason.INSUFFICIENT_SOURCE_DIVERSITY in result.reasons


def test_transitive_similarity_chain_fails_global_weakest_edge_guard() -> None:
    roots = (_root("a", "x"), _root("b", "y"), _root("c", "z"))
    pairs = (
        PromotionPairScore("a", "b", 500, 500),
        PromotionPairScore("a", "c", -100, -100),
        PromotionPairScore("b", "c", 500, 500),
    )

    result = score_promotion(PromotionMathInput(roots, pairs), POLICY)
    assert result.medoid_root_id == "b"
    assert result.minimum_medoid_edge_micro_nats == -100
    assert PromotionReason.WEAK_GRAPH_EDGE in result.reasons
