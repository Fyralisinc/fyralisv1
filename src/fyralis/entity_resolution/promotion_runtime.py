from __future__ import annotations

from itertools import combinations
from typing import Protocol

from fyralis.entity_resolution.api import (
    ExtractionReader,
    PromotionAssessmentStore,
    ProvisionalIdentityStore,
)
from fyralis.entity_resolution.profiles import SourceIdentityProfileCatalog
from fyralis.entity_resolution.promotion_assessment import (
    PromotionAssessmentRecord,
    RecordPromotionAssessmentRequest,
    promotion_evidence_set_digest,
)
from fyralis.entity_resolution.promotion_calibration import PromotionCalibrationArtifact
from fyralis.entity_resolution.promotion_lineage import SourceEvidenceProfileCatalog
from fyralis.entity_resolution.promotion_math import (
    PromotionCandidateScore,
    PromotionMathInput,
    PromotionMathPolicy,
    PromotionPairScore,
    PromotionRootScore,
    floor_scale_ppm,
    score_promotion,
)
from fyralis.entity_resolution.promotion_signals import PromotionSignalExtractor
from fyralis.entity_resolution.types import (
    CandidateSet,
    PromotionAssessmentMode,
    ProvisionalIdentity,
)
from fyralis.evidence import EvidenceReader
from fyralis.foundation import PrincipalContext, TenantId
from fyralis.objects import ObjectKind, ObjectReader


class _AssessmentObjectReader(ObjectReader, Protocol):
    def binding_watermark(self, tenant_id: TenantId) -> int: ...


class CsepPromotionAssessor:
    """Build a persisted, fixed-point CSEP assessment from current production lineage."""

    def __init__(
        self,
        provisionals: ProvisionalIdentityStore,
        extractions: ExtractionReader,
        evidence: EvidenceReader,
        objects: _AssessmentObjectReader,
        assessments: PromotionAssessmentStore,
        identity_profiles: SourceIdentityProfileCatalog,
        evidence_profiles: SourceEvidenceProfileCatalog,
        calibration: PromotionCalibrationArtifact,
        *,
        mode: PromotionAssessmentMode,
    ) -> None:
        if mode == PromotionAssessmentMode.LEGACY_V3:
            raise ValueError("CSEP assessor requires shadow or active mode")
        self._provisionals = provisionals
        self._extractions = extractions
        self._evidence = evidence
        self._objects = objects
        self._assessments = assessments
        self._identity_profiles = identity_profiles
        self._evidence_profiles = evidence_profiles
        self._calibration = calibration
        self._mode = mode
        self._signals = PromotionSignalExtractor()

    def assess(
        self,
        provisional: ProvisionalIdentity,
        candidate_set: CandidateSet,
        principal: PrincipalContext,
    ) -> PromotionAssessmentRecord | None:
        kind_policy = next(
            (
                item
                for item in self._calibration.kind_policies
                if item.object_kind == provisional.candidate_kind.value
            ),
            None,
        )
        if kind_policy is None:
            return None
        observations = self._provisionals.provisional_observations(
            provisional.tenant_id,
            provisional.provisional_identity_id,
            principal,
        )
        facts: list[tuple[str, str, str, str]] = []
        roots: dict[str, tuple[str, int]] = {}
        for recorded in observations:
            observation = self._extractions.get_observation(
                provisional.tenant_id,
                str(recorded.observation_id),
                principal,
            )
            evidence = self._evidence.get(
                provisional.tenant_id,
                recorded.evidence_id,
                principal,
            )
            if observation is None or evidence is None:
                continue
            source_type = self._identity_profiles.get(
                observation.source_profile_id,
                observation.source_profile_version,
            ).source_type
            profile = self._evidence_profiles.select_for_source_type(source_type)
            reliability = next(
                (
                    item.lower_ppm
                    for item in self._calibration.source_reliabilities
                    if item.reliability_class_id == profile.reliability_class_id
                ),
                0,
            )
            root_id = recorded.independence_key
            support = floor_scale_ppm(profile.maximum_positive_micro_nats, reliability)
            roots[root_id] = (profile.source_family_id, support)
            facts.append(
                (
                    root_id,
                    observation.mention.text,
                    evidence.candidate.content,
                    str(recorded.observation_id),
                )
            )
        root_scores = tuple(
            PromotionRootScore(root_id, family, support, support)
            for root_id, (family, support) in sorted(roots.items())
        )
        pair_scores: list[PromotionPairScore] = []
        representative = {
            root_id: (name, context, obs_id)
            for root_id, name, context, obs_id in facts
        }
        for left, right in combinations(sorted(roots), 2):
            left_name, left_context, left_observation = representative[left]
            right_name, right_context, right_observation = representative[right]
            signals = self._signals.extract_pair(
                left_name,
                right_name,
                provenance_ids=tuple(sorted((left_observation, right_observation))),
                left_context=left_context,
                right_context=right_context,
            )
            intervals = tuple(
                self._calibration.interval(item.feature_family_id, item.bucket_id)
                for item in signals
            )
            pair_scores.append(
                PromotionPairScore(
                    left,
                    right,
                    sum(item.lower_micro_nats for item in intervals),
                    sum(item.upper_micro_nats for item in intervals),
                )
            )
        candidates = tuple(
            PromotionCandidateScore(
                str(item.object_id),
                max(value.raw_score_ppm for value in item.generator_evidence),
                max(value.raw_score_ppm for value in item.generator_evidence),
            )
            for item in candidate_set.candidates
        )
        policy = PromotionMathPolicy(
            policy_id=f"csep-{provisional.candidate_kind.value}",
            policy_version=self._calibration.calibration_version,
            kind_prior_lower_micro_nats=kind_policy.prior_lower_micro_nats,
            promotion_threshold_micro_nats=kind_policy.promotion_threshold_micro_nats,
            novelty_veto_threshold_micro_nats=kind_policy.novelty_veto_threshold_micro_nats,
            positive_family_cap_micro_nats=kind_policy.positive_family_cap_micro_nats,
            minimum_effective_roots=kind_policy.minimum_effective_roots,
            minimum_effective_source_families=kind_policy.minimum_effective_source_families,
            minimum_medoid_edge_micro_nats=kind_policy.minimum_medoid_edge_micro_nats,
        )
        assessment = score_promotion(
            PromotionMathInput(
                roots=root_scores,
                pair_scores=tuple(pair_scores),
                candidates=candidates,
                stable_kind=provisional.candidate_kind == ObjectKind.PROJECT,
                evidence_complete=len(facts) == len(observations),
                candidate_search_complete=not candidate_set.object_scan_truncated,
                conflicting_verified_identifiers=bool(candidate_set.hard_conflicts),
            ),
            policy,
        )
        evidence_ids = tuple(sorted({item.evidence_id for item in observations}, key=str))
        evidence_digest = promotion_evidence_set_digest(evidence_ids)
        return self._assessments.record(
            RecordPromotionAssessmentRequest(
                tenant_id=provisional.tenant_id,
                provisional_identity_id=provisional.provisional_identity_id,
                expected_current_decision_id=provisional.current_decision_id,
                evidence_ids=evidence_ids,
                evidence_set_digest=evidence_digest,
                object_registry_version=self._objects.object_registry_version(
                    provisional.tenant_id
                ),
                binding_cutoff=self._objects.binding_watermark(provisional.tenant_id),
                policy_id=policy.policy_id,
                policy_version=policy.policy_version,
                policy_digest=assessment.policy_digest,
                calibration_id=self._calibration.calibration_id,
                calibration_version=self._calibration.calibration_version,
                calibration_digest=self._calibration.artifact_digest,
                mode=self._mode,
                roots=tuple(
                    {
                        "root_id": item.root_id,
                        "source_family_id": item.source_family_id,
                        "lower_micro_nats": item.lower_micro_nats,
                    }
                    for item in root_scores
                ),
                candidate_assessments=tuple(
                    {
                        "object_id": item.object_id,
                        "upper_micro_nats": item.upper_micro_nats,
                    }
                    for item in candidates
                ),
                candidate_search_truncated=candidate_set.object_scan_truncated,
                math_assessment=assessment,
                principal=principal,
            ),
            (
                f"csep:{provisional.provisional_identity_id}:"
                f"{provisional.current_decision_id}:{evidence_digest}"
            ),
        )
