from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from itertools import pairwise
from typing import Protocol

from fyralis.entity_resolution.api import (
    CandidateSetReader,
    ContextualShadowStore,
    ExtractionReader,
)
from fyralis.entity_resolution.errors import (
    EvidenceNotAccessible,
    ShadowScoreCommandConflict,
)
from fyralis.entity_resolution.types import (
    CalibrationBucketObservation,
    CandidateEvidence,
    CandidateGeneratorKind,
    CandidateHardConflict,
    CandidateHardConflictCode,
    ContextualCalibrationBand,
    ContextualCalibrationModel,
    ContextualFeatureContribution,
    ContextualFeatureKind,
    ContextualPairScore,
    ContextualPolicy,
    ContextualPolicyRule,
    ContextualShadowReceipt,
    ContextualSupportEvidence,
    ExtractionMethod,
    MentionObservation,
    RecordContextualShadowRequest,
    ScoreCandidateSetRequest,
    ShadowDecisionReason,
    ShadowResolutionDecision,
    ShadowResolutionDisposition,
)
from fyralis.evidence import EvidenceReader
from fyralis.foundation import EvidenceId, ObjectId
from fyralis.objects import (
    Mention,
    ObjectBindingContextSnapshotReader,
    ObjectKind,
    normalize_alias,
)

_SCORER_ID = "fyralis-interpretable-pair"
_SCORER_VERSION = "1"
_TOKEN = re.compile(r"[\w]+", re.UNICODE)
_CONTEXT_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "for",
        "in",
        "is",
        "of",
        "on",
        "the",
        "to",
        "was",
        "were",
    }
)
_CONTEXT_SUPPORT_THRESHOLD_PPM = 500_000
_EXACT_GENERATORS = frozenset(
    {
        CandidateGeneratorKind.EXACT_SOURCE_REFERENCE,
        CandidateGeneratorKind.EXACT_CANONICAL_NAME,
        CandidateGeneratorKind.EXACT_APPROVED_ALIAS,
    }
)


class _ContextualBackend(
    CandidateSetReader,
    ExtractionReader,
    ContextualShadowStore,
    Protocol,
):
    pass


@dataclass
class _CalibrationBlock:
    lower: int
    upper: int
    sample_count: int
    positive_count: int


def contextual_scorer_configuration_digest(
    scorer_version: str = _SCORER_VERSION,
    context_per_object_limit: int = 8,
) -> str:
    configuration: dict[str, object] = {
        "canonical_token_coverage_divisor": 10,
        "generator_agreement_bonus_ppm": 20_000,
        "hard_conflict": "zero-score",
        "native_extraction_bonus_ppm": 10_000,
        "scorer_id": _SCORER_ID,
        "scorer_version": scorer_version,
        "type_specificity_divisor": 100,
    }
    if scorer_version == "2":
        configuration.update(
            {
                "context_overlap_weight_ppm": 150_000,
                "context_per_object_limit": context_per_object_limit,
                "context_stopwords": tuple(sorted(_CONTEXT_STOPWORDS)),
                "independent_context_support_bonus_ppm": 25_000,
                "max_independent_context_support": 4,
                "minimum_support_overlap_ppm": _CONTEXT_SUPPORT_THRESHOLD_PPM,
            }
        )
    return _digest(configuration)


def fit_isotonic_calibration(
    observations: tuple[CalibrationBucketObservation, ...],
    *,
    calibration_id: str,
    calibration_version: str,
    scorer_version: str = _SCORER_VERSION,
    context_per_object_limit: int = 8,
) -> ContextualCalibrationModel:
    """Fit deterministic monotonic empirical bands over pre-binned offline observations."""

    if not observations:
        raise ValueError("calibration requires at least one observation bucket")
    if observations[0].lower_raw_score_ppm != 0:
        raise ValueError("calibration observations must start at zero")
    if observations[-1].upper_raw_score_ppm != 1_000_000:
        raise ValueError("calibration observations must end at one million")
    for previous, current in pairwise(observations):
        if current.lower_raw_score_ppm != previous.upper_raw_score_ppm + 1:
            raise ValueError("calibration observations must be contiguous")

    blocks: list[_CalibrationBlock] = []
    for observation in observations:
        blocks.append(
            _CalibrationBlock(
                lower=observation.lower_raw_score_ppm,
                upper=observation.upper_raw_score_ppm,
                sample_count=observation.sample_count,
                positive_count=observation.positive_count,
            )
        )
        while len(blocks) >= 2 and _rate_greater(blocks[-2], blocks[-1]):
            latter = blocks.pop()
            former = blocks.pop()
            blocks.append(
                _CalibrationBlock(
                    lower=former.lower,
                    upper=latter.upper,
                    sample_count=former.sample_count + latter.sample_count,
                    positive_count=former.positive_count + latter.positive_count,
                )
            )

    scorer_digest = contextual_scorer_configuration_digest(
        scorer_version,
        context_per_object_limit,
    )
    training_digest = _digest(tuple(item.model_dump(mode="json") for item in observations))
    bands = tuple(
        ContextualCalibrationBand(
            band_id=f"{calibration_id}:{calibration_version}:{ordinal}",
            lower_raw_score_ppm=block.lower,
            upper_raw_score_ppm=block.upper,
            match_probability_ppm=(block.positive_count * 1_000_000 // block.sample_count),
            sample_count=block.sample_count,
            positive_count=block.positive_count,
        )
        for ordinal, block in enumerate(blocks, 1)
    )
    return ContextualCalibrationModel(
        calibration_id=calibration_id,
        calibration_version=calibration_version,
        scorer_version=scorer_version,
        scorer_configuration_digest=scorer_digest,
        training_digest=training_digest,
        training_sample_count=sum(item.sample_count for item in observations),
        bands=bands,
    )


def contextual_calibration_digest(model: ContextualCalibrationModel) -> str:
    return _digest(model.model_dump(mode="json"))


def contextual_policy_digest(policy: ContextualPolicy) -> str:
    return _digest(policy.model_dump(mode="json"))


def score_candidate_pair(
    observation: MentionObservation,
    candidate: CandidateEvidence,
    calibration: ContextualCalibrationModel,
    *,
    set_hard_conflicts: tuple[CandidateHardConflict, ...] = (),
    evidence_content: str | None = None,
    supporting_evidence: tuple[ContextualSupportEvidence, ...] = (),
    scorer_version: str = _SCORER_VERSION,
    context_per_object_limit: int = 8,
) -> ContextualPairScore:
    """Score one frozen mention/Object pair with auditable integer contributions."""

    scorer_digest = contextual_scorer_configuration_digest(
        scorer_version,
        context_per_object_limit,
    )
    if calibration.scorer_version != scorer_version:
        raise ValueError("calibration targets a different scorer version")
    if calibration.scorer_configuration_digest != scorer_digest:
        raise ValueError("calibration targets a different scorer configuration")
    if scorer_version == "2" and evidence_content is None:
        raise ValueError("contextual scorer v2 requires canonical Evidence content")
    relevant_conflicts = _stable_conflicts(
        (
            *candidate.hard_conflicts,
            *(
                item
                for item in set_hard_conflicts
                if item.code != CandidateHardConflictCode.EXACT_CANDIDATE_OUTPUT_TRUNCATED
                and (item.object_id is None or item.object_id == candidate.object_id)
            ),
        )
    )
    conflict = bool(relevant_conflicts)
    generator_strength = max(item.raw_score_ppm for item in candidate.generator_evidence)
    coverage = _token_coverage_ppm(
        observation.mention.text,
        candidate.canonical_name,
    )
    agreement = 1_000_000 if len(candidate.generator_evidence) > 1 else 0
    native = 1_000_000 if observation.extraction_method == ExtractionMethod.SOURCE_NATIVE else 0
    specificity = 1_000_000 // len(observation.candidate_kinds)
    feature_contributions = [
        ContextualFeatureContribution(
            feature_kind=ContextualFeatureKind.CANONICAL_TOKEN_COVERAGE,
            feature_value_ppm=coverage,
            contribution_ppm=0 if conflict else coverage // 10,
            explanation="normalized mention tokens covered by canonical-name tokens",
        ),
        ContextualFeatureContribution(
            feature_kind=ContextualFeatureKind.GENERATOR_AGREEMENT,
            feature_value_ppm=agreement,
            contribution_ppm=0 if conflict or not agreement else 20_000,
            explanation="more than one independent candidate generator agreed",
        ),
        ContextualFeatureContribution(
            feature_kind=ContextualFeatureKind.GENERATOR_STRENGTH,
            feature_value_ppm=generator_strength,
            contribution_ppm=0 if conflict else generator_strength,
            explanation="strongest frozen candidate-generator score",
        ),
        ContextualFeatureContribution(
            feature_kind=ContextualFeatureKind.HARD_CONFLICT,
            feature_value_ppm=1_000_000 if conflict else 0,
            contribution_ppm=-1_000_000 if conflict else 0,
            explanation="authoritative candidate conflict forces a zero score",
        ),
        ContextualFeatureContribution(
            feature_kind=ContextualFeatureKind.NATIVE_EXTRACTION,
            feature_value_ppm=native,
            contribution_ppm=0 if conflict or not native else 10_000,
            explanation="mention came from a verified source-native annotation",
        ),
        ContextualFeatureContribution(
            feature_kind=ContextualFeatureKind.TYPE_SPECIFICITY,
            feature_value_ppm=specificity,
            contribution_ppm=0 if conflict else specificity // 100,
            explanation="fewer declared Object kinds provide stronger type specificity",
        ),
    ]
    if scorer_version == "2":
        context_overlap, support_ids = _context_support(
            evidence_content or "",
            observation.mention,
            supporting_evidence,
        )
        support_count = len(support_ids)
        feature_contributions.extend(
            (
                ContextualFeatureContribution(
                    feature_kind=ContextualFeatureKind.INDEPENDENT_CONTEXT_SUPPORT,
                    feature_value_ppm=min(1_000_000, support_count * 250_000),
                    contribution_ppm=(0 if conflict else min(4, support_count) * 25_000),
                    explanation=(
                        "independent prior binding contexts overlap the current mention context"
                    ),
                    supporting_evidence_ids=() if conflict else support_ids,
                ),
                ContextualFeatureContribution(
                    feature_kind=ContextualFeatureKind.PRIOR_CONTEXT_OVERLAP,
                    feature_value_ppm=context_overlap,
                    contribution_ppm=(0 if conflict else context_overlap * 150_000 // 1_000_000),
                    explanation=("maximum non-mention token overlap with prior bound Evidence"),
                    supporting_evidence_ids=() if conflict else support_ids,
                ),
            )
        )
    contributions = tuple(sorted(feature_contributions, key=lambda item: item.feature_kind.value))
    raw_score = max(0, min(1_000_000, sum(item.contribution_ppm for item in contributions)))
    band = next(
        item
        for item in calibration.bands
        if item.lower_raw_score_ppm <= raw_score <= item.upper_raw_score_ppm
    )
    return ContextualPairScore(
        object_id=candidate.object_id,
        object_kind=candidate.object_kind,
        candidate_rank=candidate.rank,
        raw_score_ppm=raw_score,
        match_probability_ppm=band.match_probability_ppm,
        calibration_band_id=band.band_id,
        contributions=contributions,
        hard_conflicts=relevant_conflicts,
        supporting_evidence_ids=tuple(
            sorted(
                {
                    evidence_id
                    for contribution in contributions
                    for evidence_id in contribution.supporting_evidence_ids
                },
                key=str,
            )
        ),
    )


def shadow_decisions(
    observation: MentionObservation,
    candidates: tuple[CandidateEvidence, ...],
    pair_scores: tuple[ContextualPairScore, ...],
    set_hard_conflicts: tuple[CandidateHardConflict, ...],
    policy: ContextualPolicy,
    *,
    snapshot_truncated: bool,
) -> tuple[
    ShadowResolutionDecision,
    ShadowResolutionDecision,
    ShadowResolutionDecision,
]:
    """Compare exact-only, candidate-only and contextual-policy outcomes."""

    score_summary = _score_summary(pair_scores)
    exact_output_truncated = any(
        item.code == CandidateHardConflictCode.EXACT_CANDIDATE_OUTPUT_TRUNCATED
        for item in set_hard_conflicts
    )
    authoritative_conflicts = tuple(
        item
        for item in set_hard_conflicts
        if item.code != CandidateHardConflictCode.EXACT_CANDIDATE_OUTPUT_TRUNCATED
    )
    if exact_output_truncated:
        review = _decision(
            ShadowResolutionDisposition.REVIEW,
            ShadowDecisionReason.EXACT_CANDIDATE_OUTPUT_TRUNCATED,
            score_summary=score_summary,
        )
        return review, review, review

    source_exact_candidates = tuple(
        candidate
        for candidate in candidates
        if any(
            feature.generator_kind == CandidateGeneratorKind.EXACT_SOURCE_REFERENCE
            for feature in candidate.generator_evidence
        )
    )
    exact_candidates = source_exact_candidates or tuple(
        candidate
        for candidate in candidates
        if any(
            feature.generator_kind in _EXACT_GENERATORS for feature in candidate.generator_evidence
        )
    )
    exact_snapshot_incomplete = False
    if len(exact_candidates) == 1:
        if snapshot_truncated and not source_exact_candidates:
            exact = _decision(
                ShadowResolutionDisposition.REVIEW,
                ShadowDecisionReason.SNAPSHOT_TRUNCATED,
                score_summary=score_summary,
            )
            exact_snapshot_incomplete = True
        else:
            exact_score = next(
                item for item in pair_scores if item.object_id == exact_candidates[0].object_id
            )
            exact = _decision(
                ShadowResolutionDisposition.EXACT_LINKED,
                ShadowDecisionReason.UNIQUE_EXACT_MATCH,
                selected_object_id=exact_candidates[0].object_id,
                score_summary=_score_summary((exact_score,)),
            )
    elif exact_candidates:
        exact = _decision(
            ShadowResolutionDisposition.REVIEW,
            ShadowDecisionReason.EXACT_AMBIGUITY,
            score_summary=score_summary,
        )
    elif candidates:
        exact = _decision(
            ShadowResolutionDisposition.UNRESOLVED,
            ShadowDecisionReason.NO_CANDIDATE,
        )
    else:
        exact = _decision(
            ShadowResolutionDisposition.UNRESOLVED,
            ShadowDecisionReason.NO_CANDIDATE,
        )

    if authoritative_conflicts or any(item.hard_conflicts for item in pair_scores):
        rejected = _decision(
            ShadowResolutionDisposition.REJECTED,
            ShadowDecisionReason.AUTHORITATIVE_CONFLICT,
            score_summary=score_summary,
        )
        return exact, rejected, rejected
    if not candidates:
        return exact, exact, exact
    if exact.disposition == ShadowResolutionDisposition.EXACT_LINKED:
        return exact, exact, exact
    if exact_snapshot_incomplete:
        return exact, exact, exact

    candidate_only = _decision(
        ShadowResolutionDisposition.REVIEW,
        (
            ShadowDecisionReason.EXACT_AMBIGUITY
            if exact_candidates
            else ShadowDecisionReason.CANDIDATES_REQUIRE_REVIEW
        ),
        score_summary=score_summary,
    )
    if exact_candidates:
        return exact, candidate_only, candidate_only
    if snapshot_truncated:
        contextual = _decision(
            ShadowResolutionDisposition.REVIEW,
            ShadowDecisionReason.SNAPSHOT_TRUNCATED,
            score_summary=score_summary,
        )
        return exact, candidate_only, contextual

    ordered_scores = sorted(
        pair_scores,
        key=lambda item: (
            -item.match_probability_ppm,
            item.object_kind.value,
            str(item.object_id),
        ),
    )
    top = ordered_scores[0]
    rule = next(
        (
            item
            for item in policy.rules
            if item.source_profile_id == observation.source_profile_id
            and item.object_kind == top.object_kind
        ),
        None,
    )
    if rule is None:
        contextual = _decision(
            ShadowResolutionDisposition.REVIEW,
            ShadowDecisionReason.MISSING_SOURCE_KIND_POLICY,
            score_summary=score_summary,
        )
    elif (
        top.match_probability_ppm >= rule.link_threshold_ppm
        and score_summary[2] >= rule.minimum_margin_ppm
    ):
        contextual = _decision(
            ShadowResolutionDisposition.CONTEXTUAL_LINK_RECOMMENDED,
            ShadowDecisionReason.QUALIFIED_SCORE_AND_MARGIN,
            selected_object_id=top.object_id,
            score_summary=score_summary,
        )
    elif top.match_probability_ppm >= rule.review_threshold_ppm:
        contextual = _decision(
            ShadowResolutionDisposition.REVIEW,
            ShadowDecisionReason.SCORE_OR_MARGIN_REQUIRES_REVIEW,
            score_summary=score_summary,
        )
    else:
        contextual = _decision(
            ShadowResolutionDisposition.UNRESOLVED,
            ShadowDecisionReason.BELOW_REVIEW_THRESHOLD,
            score_summary=score_summary,
        )
    return exact, candidate_only, contextual


class ContextualShadowService:
    """Scores and persists shadow comparisons without invoking canonical commands."""

    def __init__(
        self,
        store: _ContextualBackend,
        *,
        calibration: ContextualCalibrationModel,
        policy: ContextualPolicy,
        context_reader: ObjectBindingContextSnapshotReader | None = None,
        evidence_reader: EvidenceReader | None = None,
        context_per_object_limit: int = 8,
        scorer_id: str = _SCORER_ID,
        scorer_version: str = _SCORER_VERSION,
    ) -> None:
        if not scorer_id.strip() or not scorer_version.strip():
            raise ValueError("scorer identity and version cannot be blank")
        self._store = store
        self._calibration = calibration
        self._policy = policy
        self._scorer_id = scorer_id
        self._scorer_version = scorer_version
        self._context_reader = context_reader
        self._evidence_reader = evidence_reader
        self._context_per_object_limit = context_per_object_limit
        if not 1 <= context_per_object_limit <= 16:
            raise ValueError("context_per_object_limit must be between 1 and 16")
        if (context_reader is None) != (evidence_reader is None):
            raise ValueError("context and Evidence readers must be supplied together")
        if scorer_version == "2" and context_reader is None:
            raise ValueError("contextual scorer v2 requires context and Evidence readers")
        self._scorer_digest = contextual_scorer_configuration_digest(
            scorer_version,
            context_per_object_limit,
        )
        if calibration.scorer_version != scorer_version:
            raise ValueError("calibration targets a different scorer version")
        if calibration.scorer_configuration_digest != self._scorer_digest:
            raise ValueError("calibration targets a different scorer configuration")
        self._calibration_digest = contextual_calibration_digest(calibration)
        self._policy_digest = contextual_policy_digest(policy)

    def score(
        self,
        request: ScoreCandidateSetRequest,
        command_id: str,
    ) -> ContextualShadowReceipt:
        replay = self._store.contextual_shadow_for_command(
            request.tenant_id,
            command_id,
            request.principal,
        )
        if replay is not None:
            if (
                replay.candidate_set_id != request.candidate_set_id
                or replay.scorer_id != self._scorer_id
                or replay.scorer_version != self._scorer_version
                or replay.scorer_configuration_digest != self._scorer_digest
                or replay.calibration_digest != self._calibration_digest
                or replay.policy_digest != self._policy_digest
                or replay.principal_id != request.principal.principal_id
                or replay.principal_compartments != request.principal.compartments
                or replay.access_policy_version != request.principal.policy_version
            ):
                raise ShadowScoreCommandConflict(
                    "shadow command replay changed candidate, scorer, policy or Principal"
                )
            return replay
        candidate_set = self._store.get_candidate_set(
            request.tenant_id,
            request.candidate_set_id,
            request.principal,
        )
        if candidate_set is None:
            raise EvidenceNotAccessible("candidate set is absent or its Evidence is not visible")
        observation = self._store.get_observation(
            request.tenant_id,
            str(candidate_set.observation_id),
            request.principal,
        )
        if observation is None:
            raise EvidenceNotAccessible("candidate mention observation is not visible")
        evidence_content: str | None = None
        context_by_object: dict[ObjectId, tuple[ContextualSupportEvidence, ...]] = {}
        if self._scorer_version == "2":
            if self._context_reader is None or self._evidence_reader is None:
                raise RuntimeError("contextual scorer v2 readers are unavailable")
            current_evidence = self._evidence_reader.get(
                request.tenant_id,
                candidate_set.evidence_id,
                request.principal,
            )
            if current_evidence is None:
                raise EvidenceNotAccessible("shadow Evidence is not visible")
            evidence_content = current_evidence.candidate.content
            context_snapshot = self._context_reader.binding_context_snapshot(
                request.tenant_id,
                tuple(item.object_id for item in candidate_set.candidates),
                candidate_set.binding_cutoff,
                self._context_per_object_limit,
                request.principal,
            )
            if context_snapshot.binding_cutoff != candidate_set.binding_cutoff:
                raise ShadowScoreCommandConflict(
                    "binding context does not match the candidate cutoff"
                )
            grouped_context: dict[ObjectId, list[ContextualSupportEvidence]] = {}
            for item in context_snapshot.items:
                if item.evidence_id == candidate_set.evidence_id:
                    continue
                support = self._evidence_reader.get(
                    request.tenant_id,
                    item.evidence_id,
                    request.principal,
                )
                if support is None:
                    continue
                grouped_context.setdefault(item.object_id, []).append(
                    ContextualSupportEvidence(
                        evidence_id=item.evidence_id,
                        content=support.candidate.content,
                        mention=item.mention,
                        independence_key=(
                            f"{support.candidate.source_instance_id}:"
                            f"{support.candidate.source_item_key}"
                        ),
                    )
                )
            context_by_object = {
                object_id: tuple(items) for object_id, items in grouped_context.items()
            }
        pair_scores = tuple(
            score_candidate_pair(
                observation,
                candidate,
                self._calibration,
                set_hard_conflicts=candidate_set.hard_conflicts,
                evidence_content=evidence_content,
                supporting_evidence=context_by_object.get(candidate.object_id, ()),
                scorer_version=self._scorer_version,
                context_per_object_limit=self._context_per_object_limit,
            )
            for candidate in candidate_set.candidates
        )
        exact, candidate_only, contextual = shadow_decisions(
            observation,
            candidate_set.candidates,
            pair_scores,
            candidate_set.hard_conflicts,
            self._policy,
            snapshot_truncated=candidate_set.object_scan_truncated,
        )
        return self._store.record_contextual_shadow(
            RecordContextualShadowRequest(
                tenant_id=request.tenant_id,
                candidate_set_id=request.candidate_set_id,
                scorer_id=self._scorer_id,
                scorer_version=self._scorer_version,
                scorer_configuration_digest=self._scorer_digest,
                calibration_id=self._calibration.calibration_id,
                calibration_version=self._calibration.calibration_version,
                calibration_digest=self._calibration_digest,
                policy_id=self._policy.policy_id,
                policy_version=self._policy.policy_version,
                policy_digest=self._policy_digest,
                pair_scores=pair_scores,
                exact_decision=exact,
                candidate_decision=candidate_only,
                contextual_decision=contextual,
                principal=request.principal,
            ),
            command_id,
        )


def _decision(
    disposition: ShadowResolutionDisposition,
    reason: ShadowDecisionReason,
    *,
    selected_object_id: ObjectId | None = None,
    score_summary: tuple[int, int, int] | None = None,
) -> ShadowResolutionDecision:
    return ShadowResolutionDecision(
        disposition=disposition,
        selected_object_id=selected_object_id,
        top_probability_ppm=None if score_summary is None else score_summary[0],
        runner_up_probability_ppm=None if score_summary is None else score_summary[1],
        margin_ppm=None if score_summary is None else score_summary[2],
        reason_codes=(reason,),
    )


def _score_summary(scores: tuple[ContextualPairScore, ...]) -> tuple[int, int, int]:
    ordered = sorted(
        (item.match_probability_ppm for item in scores),
        reverse=True,
    )
    top = ordered[0] if ordered else 0
    runner_up = ordered[1] if len(ordered) > 1 else 0
    return top, runner_up, top - runner_up


def _token_coverage_ppm(mention: str, canonical_name: str) -> int:
    mention_tokens = set(_tokens(normalize_alias(mention)))
    if not mention_tokens:
        return 0
    canonical_tokens = set(_tokens(normalize_alias(canonical_name)))
    return len(mention_tokens & canonical_tokens) * 1_000_000 // len(mention_tokens)


def _context_support(
    evidence_content: str,
    mention: Mention,
    supporting_evidence: tuple[ContextualSupportEvidence, ...],
) -> tuple[int, tuple[EvidenceId, ...]]:
    current_tokens = _context_tokens(evidence_content, mention)
    by_independence_key: dict[str, tuple[int, EvidenceId]] = {}
    for support in supporting_evidence:
        prior_tokens = _context_tokens(support.content, support.mention)
        union = current_tokens | prior_tokens
        overlap = 0 if not union else len(current_tokens & prior_tokens) * 1_000_000 // len(union)
        candidate = (overlap, support.evidence_id)
        previous = by_independence_key.get(support.independence_key)
        if previous is None or (-candidate[0], str(candidate[1])) < (
            -previous[0],
            str(previous[1]),
        ):
            by_independence_key[support.independence_key] = candidate
    maximum = max((item[0] for item in by_independence_key.values()), default=0)
    support_ids = tuple(
        sorted(
            (
                evidence_id
                for overlap, evidence_id in by_independence_key.values()
                if overlap >= _CONTEXT_SUPPORT_THRESHOLD_PPM
            ),
            key=str,
        )
    )
    return maximum, support_ids


def _context_tokens(content: str, mention: Mention) -> set[str]:
    outside_mention = f"{content[: mention.start]} {content[mention.end :]}"
    return {
        token
        for token in _tokens(normalize_alias(outside_mention))
        if token not in _CONTEXT_STOPWORDS
    }


def _tokens(value: str) -> tuple[str, ...]:
    return tuple(item.casefold() for item in _TOKEN.findall(value))


def _stable_conflicts(
    conflicts: tuple[CandidateHardConflict, ...],
) -> tuple[CandidateHardConflict, ...]:
    unique = {
        (item.code.value, "" if item.object_id is None else str(item.object_id), item.detail): item
        for item in conflicts
    }
    return tuple(unique[key] for key in sorted(unique))


def _rate_greater(first: _CalibrationBlock, second: _CalibrationBlock) -> bool:
    return first.positive_count * second.sample_count > second.positive_count * first.sample_count


def _digest(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


DEFAULT_CALIBRATION_OBSERVATIONS = (
    CalibrationBucketObservation(
        lower_raw_score_ppm=0,
        upper_raw_score_ppm=599_999,
        sample_count=20,
        positive_count=0,
    ),
    CalibrationBucketObservation(
        lower_raw_score_ppm=600_000,
        upper_raw_score_ppm=699_999,
        sample_count=20,
        positive_count=12,
    ),
    CalibrationBucketObservation(
        lower_raw_score_ppm=700_000,
        upper_raw_score_ppm=849_999,
        sample_count=20,
        positive_count=18,
    ),
    CalibrationBucketObservation(
        lower_raw_score_ppm=850_000,
        upper_raw_score_ppm=949_999,
        sample_count=20,
        positive_count=19,
    ),
    CalibrationBucketObservation(
        lower_raw_score_ppm=950_000,
        upper_raw_score_ppm=989_999,
        sample_count=100,
        positive_count=99,
    ),
    CalibrationBucketObservation(
        lower_raw_score_ppm=990_000,
        upper_raw_score_ppm=1_000_000,
        sample_count=100,
        positive_count=100,
    ),
)

DEFAULT_CONTEXTUAL_CALIBRATION = fit_isotonic_calibration(
    DEFAULT_CALIBRATION_OBSERVATIONS,
    calibration_id="provider-free-pair-calibration",
    calibration_version="1",
)

DEFAULT_CONTEXTUAL_POLICY = ContextualPolicy(
    policy_id="provider-free-shadow-policy",
    policy_version="1",
    rules=tuple(
        sorted(
            (
                ContextualPolicyRule(
                    source_profile_id="generic-document",
                    object_kind=ObjectKind.PERSON,
                    link_threshold_ppm=850_000,
                    minimum_margin_ppm=200_000,
                    review_threshold_ppm=500_000,
                ),
                ContextualPolicyRule(
                    source_profile_id="generic-document",
                    object_kind=ObjectKind.PROJECT,
                    link_threshold_ppm=900_000,
                    minimum_margin_ppm=250_000,
                    review_threshold_ppm=600_000,
                ),
                ContextualPolicyRule(
                    source_profile_id="generic-document",
                    object_kind=ObjectKind.SYSTEM,
                    link_threshold_ppm=900_000,
                    minimum_margin_ppm=250_000,
                    review_threshold_ppm=600_000,
                ),
                ContextualPolicyRule(
                    source_profile_id="github-identity",
                    object_kind=ObjectKind.PERSON,
                    link_threshold_ppm=900_000,
                    minimum_margin_ppm=200_000,
                    review_threshold_ppm=600_000,
                ),
                ContextualPolicyRule(
                    source_profile_id="github-identity",
                    object_kind=ObjectKind.PROJECT,
                    link_threshold_ppm=900_000,
                    minimum_margin_ppm=200_000,
                    review_threshold_ppm=600_000,
                ),
                ContextualPolicyRule(
                    source_profile_id="jira-project",
                    object_kind=ObjectKind.PROJECT,
                    link_threshold_ppm=900_000,
                    minimum_margin_ppm=200_000,
                    review_threshold_ppm=600_000,
                ),
                ContextualPolicyRule(
                    source_profile_id="slack-user",
                    object_kind=ObjectKind.PERSON,
                    link_threshold_ppm=900_000,
                    minimum_margin_ppm=200_000,
                    review_threshold_ppm=600_000,
                ),
            ),
            key=lambda item: (item.source_profile_id, item.object_kind.value),
        )
    ),
)

QUALIFIED_CONTEXT_CALIBRATION_OBSERVATIONS = (
    CalibrationBucketObservation(
        lower_raw_score_ppm=0,
        upper_raw_score_ppm=699_999,
        sample_count=50,
        positive_count=0,
    ),
    CalibrationBucketObservation(
        lower_raw_score_ppm=700_000,
        upper_raw_score_ppm=899_999,
        sample_count=100,
        positive_count=20,
    ),
    CalibrationBucketObservation(
        lower_raw_score_ppm=900_000,
        upper_raw_score_ppm=949_999,
        sample_count=50,
        positive_count=35,
    ),
    CalibrationBucketObservation(
        lower_raw_score_ppm=950_000,
        upper_raw_score_ppm=989_999,
        sample_count=100,
        positive_count=99,
    ),
    CalibrationBucketObservation(
        lower_raw_score_ppm=990_000,
        upper_raw_score_ppm=1_000_000,
        sample_count=100,
        positive_count=100,
    ),
)

QUALIFIED_CONTEXTUAL_CALIBRATION = fit_isotonic_calibration(
    QUALIFIED_CONTEXT_CALIBRATION_OBSERVATIONS,
    calibration_id="qualified-context-pair-calibration",
    calibration_version="1",
    scorer_version="2",
)

QUALIFIED_CONTEXTUAL_POLICY = ContextualPolicy(
    policy_id="qualified-context-shadow-policy",
    policy_version="1",
    rules=(
        ContextualPolicyRule(
            source_profile_id="generic-document",
            object_kind=ObjectKind.PERSON,
            link_threshold_ppm=990_000,
            minimum_margin_ppm=200_000,
            review_threshold_ppm=200_000,
        ),
    ),
)
