from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from enum import StrEnum
from itertools import combinations
from typing import Any

PPM_SCALE = 1_000_000
MAX_ABSOLUTE_MICRO_NATS = 1_000_000_000_000
MAX_ROOTS = 64


class PromotionDecision(StrEnum):
    PROMOTE_NEW_OBJECT = "promote_new_object"
    REMAIN_AMBIGUOUS = "remain_ambiguous"


class PromotionReason(StrEnum):
    CONFLICTING_VERIFIED_IDENTIFIERS = "conflicting_verified_identifiers"
    INCOMPATIBLE_KIND = "incompatible_kind"
    INCOMPLETE_EVIDENCE = "incomplete_evidence"
    INCOMPLETE_CANDIDATE_SEARCH = "incomplete_candidate_search"
    BELOW_COHESION_THRESHOLD = "below_cohesion_threshold"
    EXISTING_OBJECT_NOT_EXCLUDED = "existing_object_not_excluded"
    INSUFFICIENT_EFFECTIVE_EVIDENCE = "insufficient_effective_evidence"
    INSUFFICIENT_SOURCE_DIVERSITY = "insufficient_source_diversity"
    WEAK_GRAPH_EDGE = "weak_graph_edge"
    SEMANTIC_ONLY_SUPPORT = "semantic_only_support"
    QUALIFIED_SEQUENTIAL_EVIDENCE = "qualified_sequential_evidence"


@dataclass(frozen=True, slots=True)
class PromotionRootScore:
    root_id: str
    source_family_id: str
    lower_micro_nats: int
    upper_micro_nats: int
    semantic_only: bool = False

    def __post_init__(self) -> None:
        _require_nonempty(self.root_id, "root_id")
        _require_nonempty(self.source_family_id, "source_family_id")
        _require_micro_nats(self.lower_micro_nats, "lower_micro_nats")
        _require_micro_nats(self.upper_micro_nats, "upper_micro_nats")
        if self.lower_micro_nats > self.upper_micro_nats:
            raise ValueError("root lower bound cannot exceed its upper bound")


@dataclass(frozen=True, slots=True)
class PromotionPairScore:
    left_root_id: str
    right_root_id: str
    lower_micro_nats: int
    upper_micro_nats: int
    hard_conflict: bool = False

    def __post_init__(self) -> None:
        _require_nonempty(self.left_root_id, "left_root_id")
        _require_nonempty(self.right_root_id, "right_root_id")
        if self.left_root_id >= self.right_root_id:
            raise ValueError("pair root IDs must be distinct and lexically ordered")
        _require_micro_nats(self.lower_micro_nats, "lower_micro_nats")
        _require_micro_nats(self.upper_micro_nats, "upper_micro_nats")
        if self.lower_micro_nats > self.upper_micro_nats:
            raise ValueError("pair lower bound cannot exceed its upper bound")


@dataclass(frozen=True, slots=True)
class PromotionCandidateScore:
    object_id: str
    lower_micro_nats: int
    upper_micro_nats: int

    def __post_init__(self) -> None:
        _require_nonempty(self.object_id, "object_id")
        _require_micro_nats(self.lower_micro_nats, "lower_micro_nats")
        _require_micro_nats(self.upper_micro_nats, "upper_micro_nats")
        if self.lower_micro_nats > self.upper_micro_nats:
            raise ValueError("candidate lower bound cannot exceed its upper bound")


@dataclass(frozen=True, slots=True)
class PromotionMathPolicy:
    policy_id: str
    policy_version: str
    kind_prior_lower_micro_nats: int
    promotion_threshold_micro_nats: int
    novelty_veto_threshold_micro_nats: int
    positive_family_cap_micro_nats: int
    minimum_effective_roots: int
    minimum_effective_source_families: int
    minimum_medoid_edge_micro_nats: int

    def __post_init__(self) -> None:
        _require_nonempty(self.policy_id, "policy_id")
        _require_nonempty(self.policy_version, "policy_version")
        for field_name in (
            "kind_prior_lower_micro_nats",
            "promotion_threshold_micro_nats",
            "novelty_veto_threshold_micro_nats",
            "minimum_medoid_edge_micro_nats",
        ):
            _require_micro_nats(getattr(self, field_name), field_name)
        if not 1 <= self.positive_family_cap_micro_nats <= MAX_ABSOLUTE_MICRO_NATS:
            raise ValueError("positive_family_cap_micro_nats is outside the admitted bounds")
        if not 1 <= self.minimum_effective_roots <= MAX_ROOTS:
            raise ValueError("minimum_effective_roots is outside the admitted bounds")
        if not 1 <= self.minimum_effective_source_families <= MAX_ROOTS:
            raise ValueError("minimum_effective_source_families is outside the admitted bounds")


@dataclass(frozen=True, slots=True)
class PromotionMathInput:
    roots: tuple[PromotionRootScore, ...]
    pair_scores: tuple[PromotionPairScore, ...]
    candidates: tuple[PromotionCandidateScore, ...] = ()
    stable_kind: bool = True
    evidence_complete: bool = True
    candidate_search_complete: bool = True
    conflicting_verified_identifiers: bool = False


@dataclass(frozen=True, slots=True)
class PromotionMathAssessment:
    decision: PromotionDecision
    reasons: tuple[PromotionReason, ...]
    cohesion_lower_micro_nats: int
    effective_root_numerator: int
    effective_root_denominator: int
    source_diversity_numerator: int
    source_diversity_denominator: int
    medoid_root_id: str | None
    minimum_medoid_edge_micro_nats: int
    best_existing_candidate: PromotionCandidateScore | None
    policy_digest: str
    assessment_digest: str


def floor_scale_ppm(value: int, reliability_ppm: int) -> int:
    _require_micro_nats(value, "value")
    _require_ppm(reliability_ppm)
    return value * reliability_ppm // PPM_SCALE


def ceil_scale_ppm(value: int, reliability_ppm: int) -> int:
    _require_micro_nats(value, "value")
    _require_ppm(reliability_ppm)
    numerator = value * reliability_ppm
    return -(-numerator // PPM_SCALE)


def concave_cap(value: int, cap: int) -> int:
    if value < 0:
        raise ValueError("concave cap accepts only non-negative support")
    if value > MAX_ABSOLUTE_MICRO_NATS * MAX_ROOTS:
        raise ValueError("support is outside the admitted aggregate bounds")
    if not 1 <= cap <= MAX_ABSOLUTE_MICRO_NATS:
        raise ValueError("cap is outside the admitted bounds")
    return cap * value // (cap + value)


def effective_count_terms(weights: tuple[int, ...]) -> tuple[int, int]:
    if len(weights) > MAX_ROOTS:
        raise ValueError("too many effective-count weights")
    if any(weight < 0 or weight > MAX_ABSOLUTE_MICRO_NATS for weight in weights):
        raise ValueError("effective-count weight is outside the admitted bounds")
    return sum(weights) ** 2, sum(weight**2 for weight in weights)


def effective_count_at_least(numerator: int, denominator: int, minimum: int) -> bool:
    if numerator < 0 or denominator < 0:
        raise ValueError("effective-count terms cannot be negative")
    if not 1 <= minimum <= MAX_ROOTS:
        raise ValueError("minimum effective count is outside the admitted bounds")
    return denominator > 0 and numerator >= minimum * denominator


def score_promotion(
    assessment_input: PromotionMathInput,
    policy: PromotionMathPolicy,
) -> PromotionMathAssessment:
    roots = _deduplicated_roots(assessment_input.roots)
    pairs = _validated_pairs(roots, assessment_input.pair_scores)
    candidates = _deduplicated_candidates(assessment_input.candidates)

    positive_by_family: dict[str, int] = {}
    negative_lower = 0
    for root in roots:
        if root.lower_micro_nats > 0:
            positive_by_family[root.source_family_id] = (
                positive_by_family.get(root.source_family_id, 0) + root.lower_micro_nats
            )
        else:
            negative_lower += root.lower_micro_nats
    capped_positive = sum(
        concave_cap(value, policy.positive_family_cap_micro_nats)
        for _, value in sorted(positive_by_family.items())
    )
    cohesion_lower = policy.kind_prior_lower_micro_nats + capped_positive + negative_lower

    root_weights = tuple(max(0, root.lower_micro_nats) for root in roots)
    root_numerator, root_denominator = effective_count_terms(root_weights)
    family_weights = tuple(value for _, value in sorted(positive_by_family.items()))
    diversity_numerator, diversity_denominator = effective_count_terms(family_weights)
    medoid, weakest_edge = _medoid_and_weakest_edge(roots, pairs)
    best_candidate = max(
        candidates,
        key=lambda item: (item.upper_micro_nats, item.object_id),
        default=None,
    )

    failures: set[PromotionReason] = set()
    if assessment_input.conflicting_verified_identifiers or any(
        pair.hard_conflict for pair in pairs
    ):
        failures.add(PromotionReason.CONFLICTING_VERIFIED_IDENTIFIERS)
    if not assessment_input.stable_kind:
        failures.add(PromotionReason.INCOMPATIBLE_KIND)
    if not assessment_input.evidence_complete:
        failures.add(PromotionReason.INCOMPLETE_EVIDENCE)
    if not assessment_input.candidate_search_complete:
        failures.add(PromotionReason.INCOMPLETE_CANDIDATE_SEARCH)
    if cohesion_lower < policy.promotion_threshold_micro_nats:
        failures.add(PromotionReason.BELOW_COHESION_THRESHOLD)
    if (
        best_candidate is not None
        and best_candidate.upper_micro_nats > policy.novelty_veto_threshold_micro_nats
    ):
        failures.add(PromotionReason.EXISTING_OBJECT_NOT_EXCLUDED)
    if not effective_count_at_least(
        root_numerator,
        root_denominator,
        policy.minimum_effective_roots,
    ):
        failures.add(PromotionReason.INSUFFICIENT_EFFECTIVE_EVIDENCE)
    if not effective_count_at_least(
        diversity_numerator,
        diversity_denominator,
        policy.minimum_effective_source_families,
    ):
        failures.add(PromotionReason.INSUFFICIENT_SOURCE_DIVERSITY)
    if weakest_edge < policy.minimum_medoid_edge_micro_nats:
        failures.add(PromotionReason.WEAK_GRAPH_EDGE)
    if not any(root.lower_micro_nats > 0 and not root.semantic_only for root in roots):
        failures.add(PromotionReason.SEMANTIC_ONLY_SUPPORT)

    if failures:
        decision = PromotionDecision.REMAIN_AMBIGUOUS
        reasons = tuple(reason for reason in PromotionReason if reason in failures)
    else:
        decision = PromotionDecision.PROMOTE_NEW_OBJECT
        reasons = (PromotionReason.QUALIFIED_SEQUENTIAL_EVIDENCE,)
    policy_digest = stable_digest(policy)
    canonical_input = PromotionMathInput(
        roots=roots,
        pair_scores=pairs,
        candidates=candidates,
        stable_kind=assessment_input.stable_kind,
        evidence_complete=assessment_input.evidence_complete,
        candidate_search_complete=assessment_input.candidate_search_complete,
        conflicting_verified_identifiers=assessment_input.conflicting_verified_identifiers,
    )
    digest_payload = {
        "input": _json_value(canonical_input),
        "policy_digest": policy_digest,
        "result": {
            "cohesion_lower_micro_nats": cohesion_lower,
            "decision": decision.value,
            "reasons": [reason.value for reason in reasons],
        },
    }
    return PromotionMathAssessment(
        decision=decision,
        reasons=reasons,
        cohesion_lower_micro_nats=cohesion_lower,
        effective_root_numerator=root_numerator,
        effective_root_denominator=root_denominator,
        source_diversity_numerator=diversity_numerator,
        source_diversity_denominator=diversity_denominator,
        medoid_root_id=medoid,
        minimum_medoid_edge_micro_nats=weakest_edge,
        best_existing_candidate=best_candidate,
        policy_digest=policy_digest,
        assessment_digest=stable_digest(digest_payload),
    )


def stable_digest(value: object) -> str:
    payload = json.dumps(
        _json_value(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _deduplicated_roots(roots: tuple[PromotionRootScore, ...]) -> tuple[PromotionRootScore, ...]:
    if not roots:
        raise ValueError("at least one promotion root is required")
    if len(roots) > MAX_ROOTS:
        raise ValueError("too many promotion roots")
    by_id: dict[str, PromotionRootScore] = {}
    for root in roots:
        previous = by_id.setdefault(root.root_id, root)
        if previous != root:
            raise ValueError("one root ID cannot carry conflicting scores")
    return tuple(sorted(by_id.values(), key=lambda item: item.root_id))


def _validated_pairs(
    roots: tuple[PromotionRootScore, ...],
    pairs: tuple[PromotionPairScore, ...],
) -> tuple[PromotionPairScore, ...]:
    root_ids = {root.root_id for root in roots}
    by_key: dict[tuple[str, str], PromotionPairScore] = {}
    for pair in pairs:
        key = (pair.left_root_id, pair.right_root_id)
        if not set(key) <= root_ids:
            raise ValueError("pair references a root outside the assessment")
        previous = by_key.setdefault(key, pair)
        if previous != pair:
            raise ValueError("one pair cannot carry conflicting scores")
    expected = set(combinations(sorted(root_ids), 2))
    if set(by_key) != expected:
        raise ValueError("pair scores must form a complete observation graph")
    return tuple(by_key[key] for key in sorted(by_key))


def _deduplicated_candidates(
    candidates: tuple[PromotionCandidateScore, ...],
) -> tuple[PromotionCandidateScore, ...]:
    by_id: dict[str, PromotionCandidateScore] = {}
    for candidate in candidates:
        previous = by_id.setdefault(candidate.object_id, candidate)
        if previous != candidate:
            raise ValueError("one candidate Object cannot carry conflicting scores")
    return tuple(sorted(by_id.values(), key=lambda item: item.object_id))


def _medoid_and_weakest_edge(
    roots: tuple[PromotionRootScore, ...],
    pairs: tuple[PromotionPairScore, ...],
) -> tuple[str, int]:
    if len(roots) == 1:
        return roots[0].root_id, MAX_ABSOLUTE_MICRO_NATS
    scores = {root.root_id: 0 for root in roots}
    pair_lookup: dict[tuple[str, str], PromotionPairScore] = {}
    for pair in pairs:
        scores[pair.left_root_id] += pair.lower_micro_nats
        scores[pair.right_root_id] += pair.lower_micro_nats
        pair_lookup[(pair.left_root_id, pair.right_root_id)] = pair
    medoid = min(scores, key=lambda root_id: (-scores[root_id], root_id))
    # A medoid-only minimum cannot reject A-B/B-C chains when B is the medoid.
    # The bounded graph is small, so retain the medoid for explanation and use the
    # global weakest edge as the conservative cohesion veto.
    return medoid, min(pair.lower_micro_nats for pair in pair_lookup.values())


def _require_nonempty(value: str, name: str) -> None:
    if not value.strip():
        raise ValueError(f"{name} cannot be blank")


def _require_micro_nats(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")
    if abs(value) > MAX_ABSOLUTE_MICRO_NATS:
        raise ValueError(f"{name} is outside the admitted bounds")


def _require_ppm(value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("reliability_ppm must be an integer")
    if not 0 <= value <= PPM_SCALE:
        raise ValueError("reliability_ppm is outside [0, 1_000_000]")


def _json_value(value: Any) -> Any:
    if hasattr(value, "__dataclass_fields__"):
        return _json_value(asdict(value))
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    return value
