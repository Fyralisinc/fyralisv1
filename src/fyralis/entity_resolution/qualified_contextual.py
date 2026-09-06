from fyralis.entity_resolution.api import (
    CandidateSetReader,
    ContextualShadowStore,
    ExtractionReader,
    QualifiedContextualRegistry,
)
from fyralis.entity_resolution.contextual import (
    QUALIFIED_CONTEXTUAL_CALIBRATION,
    QUALIFIED_CONTEXTUAL_POLICY,
    contextual_calibration_digest,
    contextual_policy_digest,
    contextual_scorer_configuration_digest,
)
from fyralis.entity_resolution.errors import ContextualCommitRejected
from fyralis.entity_resolution.types import (
    CandidateHardConflictCode,
    CandidateSet,
    CommitContextualLinkRequest,
    ContextualActivationRule,
    ContextualActivationSet,
    ContextualFeatureKind,
    ContextualShadowReceipt,
    MentionObservation,
    ShadowResolutionDisposition,
)
from fyralis.evidence import EvidenceReader
from fyralis.objects import (
    BindEvidenceRequest,
    BindingExplanationInput,
    BindingMutationResult,
    ObjectKind,
)

_ER5_QUALIFICATION_DIGEST = (
    "aea6999312585bf8fe84c1ea6046896b574dd2236612d3009be966fd66a3d2de"
)

QUALIFIED_CONTEXTUAL_ACTIVATION = ContextualActivationSet(
    activation_id="provider-free-er5-contextual-activation",
    activation_version="1",
    rules=(
        ContextualActivationRule(
            source_profile_id="generic-document",
            object_kind=ObjectKind.PERSON,
            resolver_version="qualified-contextual-v1",
            scorer_id="fyralis-interpretable-pair",
            scorer_version="2",
            scorer_configuration_digest=contextual_scorer_configuration_digest("2"),
            calibration_id=QUALIFIED_CONTEXTUAL_CALIBRATION.calibration_id,
            calibration_version=QUALIFIED_CONTEXTUAL_CALIBRATION.calibration_version,
            calibration_digest=contextual_calibration_digest(
                QUALIFIED_CONTEXTUAL_CALIBRATION
            ),
            policy_id=QUALIFIED_CONTEXTUAL_POLICY.policy_id,
            policy_version=QUALIFIED_CONTEXTUAL_POLICY.policy_version,
            policy_digest=contextual_policy_digest(QUALIFIED_CONTEXTUAL_POLICY),
            qualification_digest=_ER5_QUALIFICATION_DIGEST,
            minimum_independent_support=2,
            minimum_context_overlap_ppm=500_000,
        ),
    ),
)


class QualifiedContextualLinkService:
    """Admits only qualified shadow recommendations to the canonical Object Registry."""

    def __init__(
        self,
        shadow_store: ContextualShadowStore,
        candidate_reader: CandidateSetReader,
        extraction_reader: ExtractionReader,
        evidence_reader: EvidenceReader,
        object_registry: QualifiedContextualRegistry,
        activation: ContextualActivationSet,
    ) -> None:
        self._shadow_store = shadow_store
        self._candidate_reader = candidate_reader
        self._extraction_reader = extraction_reader
        self._evidence_reader = evidence_reader
        self._object_registry = object_registry
        self._activation = activation

    def commit(
        self,
        request: CommitContextualLinkRequest,
        command_id: str,
    ) -> BindingMutationResult:
        shadow = self._shadow_store.get_contextual_shadow(
            request.tenant_id,
            request.shadow_receipt_id,
            request.principal,
        )
        if shadow is None:
            raise ContextualCommitRejected(
                "contextual shadow receipt is absent or its Evidence is not visible"
            )
        candidate_set = self._candidate_reader.get_candidate_set(
            request.tenant_id,
            shadow.candidate_set_id,
            request.principal,
        )
        if candidate_set is None:
            raise ContextualCommitRejected(
                "contextual candidate set is absent or its Evidence is not visible"
            )
        observation = self._extraction_reader.get_observation(
            request.tenant_id,
            str(shadow.observation_id),
            request.principal,
        )
        extraction = self._extraction_reader.get_extraction(
            request.tenant_id,
            shadow.extraction_id,
            request.principal,
        )
        if observation is None or extraction is None:
            raise ContextualCommitRejected("contextual extraction provenance is not visible")
        if observation not in extraction.observations:
            raise ContextualCommitRejected(
                "contextual observation is not in its extraction receipt"
            )
        evidence = self._evidence_reader.get(
            request.tenant_id,
            shadow.evidence_id,
            request.principal,
        )
        if evidence is None:
            raise ContextualCommitRejected("contextual Evidence is not visible")
        if (
            observation.mention.end > len(evidence.candidate.content)
            or evidence.candidate.content[
                observation.mention.start : observation.mention.end
            ]
            != observation.mention.text
        ):
            raise ContextualCommitRejected(
                "contextual mention no longer matches canonical Evidence"
            )
        self._validate_frozen_chain(shadow, candidate_set, observation)
        decision = shadow.contextual_decision
        if (
            decision.disposition
            != ShadowResolutionDisposition.CONTEXTUAL_LINK_RECOMMENDED
            or decision.selected_object_id is None
        ):
            raise ContextualCommitRejected("shadow outcome is not an eligible contextual link")
        if shadow.exact_decision.disposition != ShadowResolutionDisposition.UNRESOLVED:
            raise ContextualCommitRejected("contextual commit cannot replace an exact decision")
        candidates = tuple(
            item
            for item in candidate_set.candidates
            if item.object_id == decision.selected_object_id
        )
        scores = tuple(
            item for item in shadow.pair_scores if item.object_id == decision.selected_object_id
        )
        if len(candidates) != 1 or len(scores) != 1:
            raise ContextualCommitRejected("selected Object is not a unique frozen candidate")
        candidate = candidates[0]
        score = scores[0]
        if score.candidate_rank != candidate.rank or score.object_kind != candidate.object_kind:
            raise ContextualCommitRejected("selected score does not match frozen candidate facts")
        if candidate_set.object_scan_truncated:
            raise ContextualCommitRejected("truncated Object snapshot cannot authorize a link")
        if any(
            item.code == CandidateHardConflictCode.EXACT_CANDIDATE_OUTPUT_TRUNCATED
            for item in candidate_set.hard_conflicts
        ):
            raise ContextualCommitRejected("truncated exact candidates cannot authorize a link")
        if candidate.hard_conflicts or score.hard_conflicts or candidate_set.hard_conflicts:
            raise ContextualCommitRejected("hard-conflicted candidates cannot authorize a link")
        rule = self._activation_rule(observation.source_profile_id, candidate.object_kind)
        self._validate_activation(rule, shadow)
        overlap = next(
            (
                item.feature_value_ppm
                for item in score.contributions
                if item.feature_kind == ContextualFeatureKind.PRIOR_CONTEXT_OVERLAP
            ),
            None,
        )
        if overlap is None or overlap < rule.minimum_context_overlap_ppm:
            raise ContextualCommitRejected("selected candidate lacks qualified context overlap")
        if len(score.supporting_evidence_ids) < rule.minimum_independent_support:
            raise ContextualCommitRejected("selected candidate lacks independent Evidence support")
        independent_roots: set[tuple[str, str]] = set()
        for evidence_id in score.supporting_evidence_ids:
            support = self._evidence_reader.get(
                request.tenant_id,
                evidence_id,
                request.principal,
            )
            if support is None:
                raise ContextualCommitRejected("supporting Evidence is no longer visible")
            if support.evidence_id == evidence.evidence_id:
                raise ContextualCommitRejected("current Evidence cannot support its own link")
            independent_roots.add(
                (
                    str(support.candidate.source_instance_id),
                    support.candidate.source_item_key,
                )
            )
        if len(independent_roots) < rule.minimum_independent_support:
            raise ContextualCommitRejected("supporting Evidence roots are not independent")
        return self._object_registry.bind(
            BindEvidenceRequest(
                tenant_id=request.tenant_id,
                evidence_id=observation.evidence_id,
                mention=observation.mention,
                resolver_version=rule.resolver_version,
                principal=request.principal,
                qualified_contextual_object_id=candidate.object_id,
                expected_current_binding_id=request.expected_current_binding_id,
                expected_object_registry_version=candidate_set.object_registry_version,
                expected_binding_watermark=candidate_set.binding_cutoff,
                explanation=BindingExplanationInput(
                    mention_observation_id=str(observation.observation_id),
                    extraction_id=str(observation.extraction_id),
                    extractor_id=observation.extractor_id,
                    extractor_version=observation.extractor_version,
                    normalizer_version=extraction.source_profile.normalizer_version,
                    source_profile_digest=observation.source_profile_digest,
                    resolver_configuration_digest=shadow.scorer_configuration_digest,
                    candidate_set_digest=candidate_set.candidate_set_digest,
                    contextual_shadow_receipt_id=str(shadow.shadow_receipt_id),
                    contextual_scorer_configuration_digest=(
                        shadow.scorer_configuration_digest
                    ),
                    contextual_calibration_digest=shadow.calibration_digest,
                    contextual_policy_digest=shadow.policy_digest,
                    contextual_qualification_digest=rule.qualification_digest,
                ),
            ),
            command_id,
        )

    def _activation_rule(
        self,
        source_profile_id: str,
        object_kind: ObjectKind,
    ) -> ContextualActivationRule:
        matches = tuple(
            item
            for item in self._activation.rules
            if item.source_profile_id == source_profile_id and item.object_kind == object_kind
        )
        if len(matches) != 1:
            raise ContextualCommitRejected(
                "contextual linking is not activated for this source profile and Object kind"
            )
        return matches[0]

    @staticmethod
    def _validate_frozen_chain(
        shadow: ContextualShadowReceipt,
        candidate_set: CandidateSet,
        observation: MentionObservation,
    ) -> None:
        if (
            shadow.candidate_set_digest != candidate_set.candidate_set_digest
            or shadow.evidence_id != candidate_set.evidence_id
            or shadow.extraction_id != candidate_set.extraction_id
            or shadow.observation_id != candidate_set.observation_id
            or observation.observation_id != candidate_set.observation_id
            or observation.evidence_id != candidate_set.evidence_id
            or observation.extraction_id != candidate_set.extraction_id
        ):
            raise ContextualCommitRejected("contextual receipts do not form one frozen chain")

    @staticmethod
    def _validate_activation(
        rule: ContextualActivationRule,
        shadow: ContextualShadowReceipt,
    ) -> None:
        expected = (
            rule.scorer_id,
            rule.scorer_version,
            rule.scorer_configuration_digest,
            rule.calibration_id,
            rule.calibration_version,
            rule.calibration_digest,
            rule.policy_id,
            rule.policy_version,
            rule.policy_digest,
        )
        actual = (
            shadow.scorer_id,
            shadow.scorer_version,
            shadow.scorer_configuration_digest,
            shadow.calibration_id,
            shadow.calibration_version,
            shadow.calibration_digest,
            shadow.policy_id,
            shadow.policy_version,
            shadow.policy_digest,
        )
        if actual != expected:
            raise ContextualCommitRejected(
                "shadow scorer, calibration or policy is not exactly activated"
            )
