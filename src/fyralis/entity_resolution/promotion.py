from __future__ import annotations

import hashlib
import json
from typing import Protocol

from fyralis.entity_resolution.api import (
    ExtractionReader,
    PromotionAssessmentStore,
    ProvisionalIdentityStore,
    ReviewStore,
)
from fyralis.entity_resolution.errors import (
    EvidenceNotAccessible,
    ProvisionalCommandConflict,
    ProvisionalPromotionRejected,
    ProvisionalResolutionConflict,
)
from fyralis.entity_resolution.payload import (
    provisional_promotion_policy_digest,
    provisional_resolution_operation_id_for,
    source_identity_profile_digest,
)
from fyralis.entity_resolution.profiles import (
    DEFAULT_SOURCE_IDENTITY_PROFILES,
    SourceIdentityProfileCatalog,
)
from fyralis.entity_resolution.promotion_assessment import promotion_evidence_set_digest
from fyralis.entity_resolution.promotion_math import PromotionDecision
from fyralis.entity_resolution.types import (
    CompleteProvisionalResolutionRequest,
    ConsolidateProvisionalIdentitiesRequest,
    EvaluateProvisionalPromotionRequest,
    ExtractionMethod,
    MentionObservationId,
    PromoteProvisionalIdentityRequest,
    PromotionAssessmentMode,
    PromotionAuthorizationBasis,
    PromotionEvidenceSummary,
    ProvisionalBindingPlanItem,
    ProvisionalDecisionId,
    ProvisionalIdentity,
    ProvisionalIdentityId,
    ProvisionalIdentityStatus,
    ProvisionalObservation,
    ProvisionalPromotionPolicy,
    ProvisionalPromotionRule,
    ProvisionalResolutionEffectKind,
    ProvisionalResolutionKind,
    ProvisionalResolutionOperation,
    ProvisionalResolutionResult,
    RecordProvisionalResolutionEffectRequest,
    RecordProvisionalResolutionRequest,
    ReviewCase,
    ReviewDecision,
    ReviewDecisionId,
    ReviewDisposition,
)
from fyralis.evidence import EvidenceReader
from fyralis.foundation import ObjectId, PrincipalContext, TenantId
from fyralis.objects import (
    AddAliasRequest,
    BindEvidenceRequest,
    BindingExplanationInput,
    EvidenceObjectBinder,
    EvidenceObjectBinding,
    ObjectKind,
    ObjectMutationDisposition,
    ObjectMutationResult,
    ObjectReader,
    ObjectWriter,
    RegisterObjectRequest,
    SourceReferenceInput,
    normalize_alias,
)

_PROMOTION_QUALIFICATION_DIGEST = "c7661fbc3dac2e152fef9e4788ce3458fdc4b46bd0f34dbebbf48466f47c21ef"

QUALIFIED_PROVISIONAL_PROMOTION_POLICY = ProvisionalPromotionPolicy(
    policy_id="zero-seed-provisional-promotion",
    policy_version="3",
    qualification_digest=_PROMOTION_QUALIFICATION_DIGEST,
    rules=tuple(
        sorted(
            (
                ProvisionalPromotionRule(
                    source_profile_id="generic-document",
                    object_kind=ObjectKind.PERSON,
                    reviewed_promotion_allowed=True,
                    single_verified_identifier_allowed=False,
                ),
                ProvisionalPromotionRule(
                    source_profile_id="generic-document",
                    object_kind=ObjectKind.PROJECT,
                    reviewed_promotion_allowed=True,
                    single_verified_identifier_allowed=False,
                ),
                ProvisionalPromotionRule(
                    source_profile_id="github-identity",
                    object_kind=ObjectKind.PERSON,
                    reviewed_promotion_allowed=True,
                    single_verified_identifier_allowed=True,
                ),
                ProvisionalPromotionRule(
                    source_profile_id="github-identity",
                    object_kind=ObjectKind.PROJECT,
                    reviewed_promotion_allowed=True,
                    single_verified_identifier_allowed=True,
                ),
                ProvisionalPromotionRule(
                    source_profile_id="jira-project",
                    object_kind=ObjectKind.PROJECT,
                    reviewed_promotion_allowed=True,
                    single_verified_identifier_allowed=True,
                ),
                ProvisionalPromotionRule(
                    source_profile_id="slack-user",
                    object_kind=ObjectKind.PERSON,
                    reviewed_promotion_allowed=True,
                    single_verified_identifier_allowed=True,
                ),
                ProvisionalPromotionRule(
                    source_profile_id="slack-user",
                    object_kind=ObjectKind.PROJECT,
                    reviewed_promotion_allowed=True,
                    single_verified_identifier_allowed=False,
                ),
            ),
            key=lambda item: (item.source_profile_id, item.object_kind.value),
        )
    ),
)


class PromotionFaultInjector(Protocol):
    def hit(self, point: str) -> None: ...


class _PromotionObjectRegistry(ObjectReader, ObjectWriter, EvidenceObjectBinder, Protocol):
    pass


class ProvisionalPromotionService:
    """Promotes reviewed or source-qualified provisional identities through ObjectRegistry."""

    def __init__(
        self,
        provisional_store: ProvisionalIdentityStore,
        extraction_reader: ExtractionReader,
        review_store: ReviewStore | None,
        object_registry: _PromotionObjectRegistry,
        *,
        evidence_reader: EvidenceReader | None = None,
        profiles: SourceIdentityProfileCatalog = DEFAULT_SOURCE_IDENTITY_PROFILES,
        policy: ProvisionalPromotionPolicy = QUALIFIED_PROVISIONAL_PROMOTION_POLICY,
        resolver_version: str = "provisional-promotion-v1",
        fault_injector: PromotionFaultInjector | None = None,
        assessment_store: PromotionAssessmentStore | None = None,
        assessment_mode: PromotionAssessmentMode = PromotionAssessmentMode.LEGACY_V3,
    ) -> None:
        if not resolver_version.strip():
            raise ValueError("resolver_version cannot be blank")
        self._provisionals = provisional_store
        self._extractions = extraction_reader
        self._reviews = review_store
        self._objects = object_registry
        self._evidence = evidence_reader
        self._profiles = profiles
        self._policy = policy
        self._policy_digest = provisional_promotion_policy_digest(policy)
        self._resolver_version = resolver_version
        self._resolver_configuration_digest = _digest(
            {
                "resolver_version": resolver_version,
                "selection": "provisional-resolution-saga-v1",
            }
        )
        self._fault_injector = fault_injector
        self._assessment_store = assessment_store
        self._assessment_mode = assessment_mode
        if assessment_mode != PromotionAssessmentMode.LEGACY_V3 and assessment_store is None:
            raise ValueError("CSEP shadow/active mode requires an assessment store")

    def evaluate(
        self,
        request: EvaluateProvisionalPromotionRequest,
    ) -> PromotionEvidenceSummary:
        provisional = self._visible_provisional(
            request.tenant_id,
            request.provisional_identity_id,
            request.principal,
        )
        family = self._family(provisional, request.principal)
        observations = self._family_observations(family, request.principal)
        references = tuple(
            sorted(
                {
                    reference
                    for member, observation in observations
                    if (
                        reference := self._verified_reference(
                            member,
                            observation,
                            request.principal,
                        )
                    )
                    is not None
                },
                key=_source_reference_key,
            )
        )
        evidence_ids = tuple(sorted({item.evidence_id for _, item in observations}, key=str))
        independence_keys = {item.independence_key for _, item in observations}
        source_instances = self._source_instances(observations, request.principal)
        rule = self._rule(provisional.source_profile_id, provisional.candidate_kind)
        every_observation_verified = len(references) == 1 and all(
            self._verified_reference(member, observation, request.principal) == references[0]
            for member, observation in observations
        )
        native_qualified = rule.single_verified_identifier_allowed and every_observation_verified
        independent_qualified = (
            rule.independent_evidence_allowed
            and len(independence_keys) >= rule.minimum_independent_source_items
            and len(source_instances) >= rule.minimum_source_instances
            and len(references) <= 1
        )
        if native_qualified:
            basis = PromotionAuthorizationBasis.QUALIFIED_NATIVE_IDENTIFIER
            reason = "one verified native identifier qualifies automatic promotion"
        elif independent_qualified:
            basis = PromotionAuthorizationBasis.QUALIFIED_INDEPENDENT_EVIDENCE
            reason = "qualified independent Evidence across source instances"
        elif len(references) > 1:
            basis = None
            reason = "conflicting verified source-native identifiers remain ambiguous"
        elif not rule.independent_evidence_allowed:
            basis = None
            reason = "source and Object kind do not allow independent-Evidence promotion"
        elif len(independence_keys) < rule.minimum_independent_source_items:
            basis = None
            reason = "insufficient independent source items for automatic promotion"
        elif len(source_instances) < rule.minimum_source_instances:
            basis = None
            reason = "insufficient source-instance diversity for automatic promotion"
        else:
            basis = None
            reason = "provisional identity remains ambiguous"
        return PromotionEvidenceSummary(
            provisional_identity_id=provisional.provisional_identity_id,
            evidence_ids=evidence_ids,
            independent_source_item_count=len(independence_keys),
            source_instance_count=len(source_instances),
            verified_source_references=references,
            qualified_for_automatic_promotion=basis is not None,
            authorization_basis=basis,
            qualification_reason=reason,
        )

    def promote(
        self,
        request: PromoteProvisionalIdentityRequest,
        command_id: str,
    ) -> ProvisionalResolutionResult:
        _validate_command_id(command_id)
        replay = self._provisionals.provisional_resolution_for_command(
            request.tenant_id,
            command_id,
            request.principal,
        )
        if replay is not None:
            self._validate_promotion_replay(replay, request)
            return self._complete_operation(replay, request.principal)
        provisional = self._visible_provisional(
            request.tenant_id,
            request.provisional_identity_id,
            request.principal,
        )
        self._require_exact_open_decision(
            provisional,
            request.expected_current_decision_id,
        )
        review: tuple[ReviewDecision, ReviewCase] | None = None
        if request.review_decision_id is not None:
            review = self._review_authorization(provisional, request)
            basis = PromotionAuthorizationBasis.REVIEWED
            registration_reference = self._single_verified_reference_if_present(
                request,
            )
        else:
            summary = self.evaluate(
                EvaluateProvisionalPromotionRequest(
                    tenant_id=request.tenant_id,
                    provisional_identity_id=request.provisional_identity_id,
                    principal=request.principal,
                )
            )
            if (
                summary.authorization_basis
                == PromotionAuthorizationBasis.QUALIFIED_NATIVE_IDENTIFIER
            ):
                basis = summary.authorization_basis
                registration_reference = summary.verified_source_references[0]
            elif (
                self._assessment_mode == PromotionAssessmentMode.CSEP_ACTIVE
                and provisional.candidate_kind == ObjectKind.PROJECT
            ):
                self._validate_active_assessment(request, provisional)
                basis = PromotionAuthorizationBasis.QUALIFIED_SEQUENTIAL_EVIDENCE
                registration_reference = None
            elif not summary.qualified_for_automatic_promotion:
                raise ProvisionalPromotionRejected(summary.qualification_reason)
            elif summary.authorization_basis is None:
                raise ProvisionalPromotionRejected("qualified promotion lost its basis")
            else:
                basis = summary.authorization_basis
                registration_reference = None
        resolution_kind = (
            ProvisionalResolutionKind.PROMOTE_NEW_OBJECT
            if request.target_object_id is None
            else ProvisionalResolutionKind.CONSOLIDATE_CANONICAL_OBJECT
        )
        if request.target_object_id is not None:
            target = self._objects.get(
                request.tenant_id,
                request.target_object_id,
                request.principal,
            )
            if target is None:
                raise ProvisionalPromotionRejected("selected canonical Object is not visible")
            if target.kind != provisional.candidate_kind:
                raise ProvisionalPromotionRejected(
                    "selected canonical Object kind differs from the provisional identity"
                )
            registration_reference = None
        operation_id = provisional_resolution_operation_id_for(
            str(request.tenant_id),
            str(provisional.provisional_identity_id),
            str(provisional.current_decision_id),
        )
        family = self._family(provisional, request.principal)
        plan = self._binding_plan(family, operation_id, request.principal)
        operation = self._provisionals.record_provisional_resolution(
            RecordProvisionalResolutionRequest(
                tenant_id=request.tenant_id,
                source_provisional_identity_id=provisional.provisional_identity_id,
                expected_source_decision_id=provisional.current_decision_id,
                resolution_kind=resolution_kind,
                authorization_basis=basis,
                promotion_policy_id=self._policy.policy_id,
                promotion_policy_version=self._policy.policy_version,
                promotion_policy_digest=self._policy_digest,
                qualification_digest=self._policy.qualification_digest,
                binding_plan=plan,
                review_decision_id=(None if review is None else review[0].review_decision_id),
                target_object_id=request.target_object_id,
                registration_source_reference=registration_reference,
                promotion_assessment_id=(
                    request.promotion_assessment_id
                    if basis == PromotionAuthorizationBasis.QUALIFIED_SEQUENTIAL_EVIDENCE
                    else None
                ),
                promotion_assessment_digest=(
                    request.promotion_assessment_digest
                    if basis == PromotionAuthorizationBasis.QUALIFIED_SEQUENTIAL_EVIDENCE
                    else None
                ),
                principal=request.principal,
            ),
            command_id,
        )
        return self._complete_operation(operation, request.principal)

    def _validate_active_assessment(
        self,
        request: PromoteProvisionalIdentityRequest,
        provisional: ProvisionalIdentity,
    ) -> None:
        if (
            self._assessment_store is None
            or request.promotion_assessment_id is None
            or request.promotion_assessment_digest is None
        ):
            raise ProvisionalPromotionRejected("active CSEP promotion requires its assessment")
        assessment = self._assessment_store.get(
            request.tenant_id,
            request.promotion_assessment_id,
            request.principal,
        )
        if assessment is None:
            raise ProvisionalPromotionRejected("CSEP assessment is absent or inaccessible")
        family = self._family(provisional, request.principal)
        observations = self._family_observations(family, request.principal)
        evidence_ids = tuple(sorted({item.evidence_id for _, item in observations}, key=str))
        if (
            assessment.mode != PromotionAssessmentMode.CSEP_ACTIVE
            or assessment.decision != PromotionDecision.PROMOTE_NEW_OBJECT
            or assessment.provisional_identity_id != provisional.provisional_identity_id
            or assessment.expected_current_decision_id != provisional.current_decision_id
            or assessment.evidence_ids != evidence_ids
            or assessment.evidence_set_digest != promotion_evidence_set_digest(evidence_ids)
            or assessment.object_registry_version
            != self._objects.object_registry_version(request.tenant_id)
            or assessment.binding_cutoff != self._objects.binding_watermark(request.tenant_id)
            or assessment.assessment_digest != request.promotion_assessment_digest
            or assessment.candidate_search_truncated
        ):
            raise ProvisionalPromotionRejected("CSEP assessment is stale or not promotable")

    def consolidate(
        self,
        request: ConsolidateProvisionalIdentitiesRequest,
        command_id: str,
    ) -> ProvisionalResolutionResult:
        _validate_command_id(command_id)
        target_id, source_id = request.provisional_identity_ids
        target_decision_id, source_decision_id = request.expected_current_decision_ids
        replay = self._provisionals.provisional_resolution_for_command(
            request.tenant_id,
            command_id,
            request.principal,
        )
        if replay is not None:
            self._validate_consolidation_replay(replay, request)
            return self._complete_operation(replay, request.principal)
        target = self._visible_provisional(
            request.tenant_id,
            target_id,
            request.principal,
        )
        source = self._visible_provisional(
            request.tenant_id,
            source_id,
            request.principal,
        )
        self._require_exact_open_decision(target, target_decision_id)
        self._require_exact_open_decision(source, source_decision_id)
        if target.candidate_kind != source.candidate_kind:
            raise ProvisionalPromotionRejected(
                "review cannot consolidate provisional identities of different kinds"
            )
        if not self._rule(
            source.source_profile_id,
            source.candidate_kind,
        ).reviewed_promotion_allowed:
            raise ProvisionalPromotionRejected(
                "promotion policy does not enable reviewed consolidation for this identity"
            )
        decision, _case = self._review_for_source(
            source,
            request.review_decision_id,
            request.principal,
        )
        if (
            decision.disposition != ReviewDisposition.APPROVE_PROVISIONAL_CONSOLIDATION
            or decision.selected_provisional_identity_id != target.provisional_identity_id
            or decision.selected_object_id is not None
        ):
            raise ProvisionalPromotionRejected(
                "review decision does not approve this provisional consolidation"
            )
        operation = self._provisionals.record_provisional_resolution(
            RecordProvisionalResolutionRequest(
                tenant_id=request.tenant_id,
                source_provisional_identity_id=source.provisional_identity_id,
                expected_source_decision_id=source.current_decision_id,
                resolution_kind=ProvisionalResolutionKind.CONSOLIDATE_PROVISIONAL_IDENTITY,
                authorization_basis=PromotionAuthorizationBasis.REVIEWED,
                promotion_policy_id=self._policy.policy_id,
                promotion_policy_version=self._policy.policy_version,
                promotion_policy_digest=self._policy_digest,
                qualification_digest=self._policy.qualification_digest,
                binding_plan=(),
                review_decision_id=decision.review_decision_id,
                target_provisional_identity_id=target.provisional_identity_id,
                expected_target_decision_id=target.current_decision_id,
                principal=request.principal,
            ),
            command_id,
        )
        return self._complete_operation(operation, request.principal)

    def _complete_operation(
        self,
        operation: ProvisionalResolutionOperation,
        principal: PrincipalContext,
    ) -> ProvisionalResolutionResult:
        if operation.resolution_kind == ProvisionalResolutionKind.CONSOLIDATE_PROVISIONAL_IDENTITY:
            identity = self._provisionals.complete_provisional_resolution(
                CompleteProvisionalResolutionRequest(
                    tenant_id=operation.tenant_id,
                    resolution_operation_id=operation.resolution_operation_id,
                    target_provisional_identity_id=operation.target_provisional_identity_id,
                    status=ProvisionalIdentityStatus.CONSOLIDATED,
                    reason="reviewed provisional identity consolidation",
                    principal=principal,
                )
            )
            return self._resolution_result(operation, identity, principal)

        effects = {
            item.effect_key: item
            for item in self._provisionals.provisional_resolution_effects(
                operation.tenant_id,
                operation.resolution_operation_id,
                principal,
            )
        }
        source = self._visible_provisional(
            operation.tenant_id,
            operation.source_provisional_identity_id,
            principal,
        )
        object_effect = effects.get("object")
        object_result: ObjectMutationResult | None = None
        if operation.resolution_kind == ProvisionalResolutionKind.PROMOTE_NEW_OBJECT:
            if object_effect is not None:
                if not isinstance(object_effect.object_result, ObjectMutationResult):
                    raise ProvisionalResolutionConflict(
                        "stored Object registration effect has the wrong result type"
                    )
                object_result = object_effect.object_result
            else:
                object_command_id = f"provisional-object:{operation.resolution_operation_id}"
                object_result = self._objects.register(
                    RegisterObjectRequest(
                        tenant_id=operation.tenant_id,
                        kind=source.candidate_kind,
                        canonical_name=source.proposed_name,
                        source_reference=operation.registration_source_reference,
                    ),
                    object_command_id,
                )
                self._hit("after_provisional_object_command")
                object_effect = self._provisionals.record_provisional_resolution_effect(
                    RecordProvisionalResolutionEffectRequest(
                        tenant_id=operation.tenant_id,
                        resolution_operation_id=operation.resolution_operation_id,
                        effect_kind=ProvisionalResolutionEffectKind.OBJECT_REGISTRATION,
                        effect_key="object",
                        object_command_id=object_command_id,
                        object_result=object_result,
                        principal=principal,
                    )
                )
                effects["object"] = object_effect
            object_id = object_result.object.object_id
            status = (
                ProvisionalIdentityStatus.PROMOTED
                if object_result.disposition == ObjectMutationDisposition.CREATED
                else ProvisionalIdentityStatus.CONSOLIDATED
            )
        else:
            if operation.target_object_id is None:
                raise ProvisionalResolutionConflict("canonical consolidation lost its target")
            object_id = operation.target_object_id
            status = ProvisionalIdentityStatus.CONSOLIDATED

        review = self._operation_review(operation, principal)
        aliases = self._alias_surfaces(source, principal)
        for ordinal, alias in enumerate(aliases):
            effect_key = f"alias:{ordinal:02d}"
            if effect_key in effects:
                continue
            object_command_id = (
                f"provisional-alias:{operation.resolution_operation_id}:{ordinal:02d}"
            )
            alias_result = self._objects.add_alias(
                AddAliasRequest(
                    tenant_id=operation.tenant_id,
                    object_id=object_id,
                    alias=alias,
                ),
                object_command_id,
            )
            effect = self._provisionals.record_provisional_resolution_effect(
                RecordProvisionalResolutionEffectRequest(
                    tenant_id=operation.tenant_id,
                    resolution_operation_id=operation.resolution_operation_id,
                    effect_kind=ProvisionalResolutionEffectKind.ALIAS,
                    effect_key=effect_key,
                    object_command_id=object_command_id,
                    object_result=alias_result,
                    principal=principal,
                )
            )
            effects[effect_key] = effect
        for plan_item in operation.binding_plan:
            effect_key = f"binding:{plan_item.ordinal:02d}"
            if effect_key in effects:
                continue
            observation = self._extractions.get_observation(
                operation.tenant_id,
                str(plan_item.observation_id),
                principal,
            )
            extraction = self._extractions.get_extraction(
                operation.tenant_id,
                plan_item.extraction_id,
                principal,
            )
            if (
                observation is None
                or extraction is None
                or observation not in extraction.observations
                or observation.evidence_id != plan_item.evidence_id
            ):
                raise EvidenceNotAccessible("planned promotion observation lineage is not visible")
            if operation.authorization_basis == PromotionAuthorizationBasis.REVIEWED:
                if review is None:
                    raise ProvisionalResolutionConflict("reviewed operation lost its review")
                decision, case = review
                reviewed_object_id: ObjectId | None = object_id
                source_reference: SourceReferenceInput | None = None
                candidate_set_digest: str | None = decision.candidate_set_digest
                review_case_id: str | None = str(case.review_case_id)
                review_decision_id: str | None = str(decision.review_decision_id)
            else:
                reviewed_object_id = None
                source_reference = operation.registration_source_reference
                candidate_set_digest = None
                review_case_id = None
                review_decision_id = None
            binding_result = self._objects.bind(
                BindEvidenceRequest(
                    tenant_id=operation.tenant_id,
                    evidence_id=observation.evidence_id,
                    mention=observation.mention,
                    resolver_version=self._resolver_version,
                    principal=principal,
                    source_reference=source_reference,
                    reviewed_object_id=reviewed_object_id,
                    expected_current_binding_id=plan_item.expected_current_binding_id,
                    explanation=BindingExplanationInput(
                        mention_observation_id=str(observation.observation_id),
                        extraction_id=str(observation.extraction_id),
                        extractor_id=observation.extractor_id,
                        extractor_version=observation.extractor_version,
                        normalizer_version=extraction.source_profile.normalizer_version,
                        source_profile_digest=observation.source_profile_digest,
                        resolver_configuration_digest=self._resolver_configuration_digest,
                        candidate_set_digest=candidate_set_digest,
                        review_case_id=review_case_id,
                        review_decision_id=review_decision_id,
                    ),
                ),
                plan_item.object_command_id,
            )
            self._hit("after_provisional_binding_command")
            effect = self._provisionals.record_provisional_resolution_effect(
                RecordProvisionalResolutionEffectRequest(
                    tenant_id=operation.tenant_id,
                    resolution_operation_id=operation.resolution_operation_id,
                    effect_kind=ProvisionalResolutionEffectKind.BINDING,
                    effect_key=effect_key,
                    object_command_id=plan_item.object_command_id,
                    object_result=binding_result,
                    principal=principal,
                )
            )
            effects[effect_key] = effect
        identity = self._provisionals.complete_provisional_resolution(
            CompleteProvisionalResolutionRequest(
                tenant_id=operation.tenant_id,
                resolution_operation_id=operation.resolution_operation_id,
                canonical_object_id=object_id,
                status=status,
                reason=(
                    "provisional identity promoted to a new canonical Object"
                    if status == ProvisionalIdentityStatus.PROMOTED
                    else "provisional identity consolidated into a canonical Object"
                ),
                principal=principal,
            )
        )
        return self._resolution_result(operation, identity, principal)

    def _alias_surfaces(
        self,
        source: ProvisionalIdentity,
        principal: PrincipalContext,
    ) -> tuple[str, ...]:
        values: set[str] = set()
        for _member, recorded in self._family_observations(
            self._family(source, principal), principal
        ):
            observation = self._extractions.get_observation(
                source.tenant_id,
                str(recorded.observation_id),
                principal,
            )
            if observation is None:
                raise EvidenceNotAccessible("promotion alias observation is no longer visible")
            if normalize_alias(observation.mention.text) != normalize_alias(source.proposed_name):
                values.add(observation.mention.text)
        return tuple(sorted(values, key=lambda value: (normalize_alias(value), value)))

    def _binding_plan(
        self,
        family: tuple[ProvisionalIdentity, ...],
        operation_id: str,
        principal: PrincipalContext,
    ) -> tuple[ProvisionalBindingPlanItem, ...]:
        observations = self._family_observations(family, principal)
        return tuple(
            ProvisionalBindingPlanItem(
                ordinal=ordinal,
                provisional_identity_id=member.provisional_identity_id,
                observation_id=observation.observation_id,
                evidence_id=observation.evidence_id,
                extraction_id=observation.extraction_id,
                expected_current_binding_id=(
                    None
                    if (
                        current := self._current_binding(
                            member,
                            observation.observation_id,
                            principal,
                        )
                    )
                    is None
                    else current.binding_id
                ),
                object_command_id=f"provisional-binding:{operation_id}:{ordinal:02d}",
            )
            for ordinal, (member, observation) in enumerate(observations)
        )

    def _current_binding(
        self,
        member: ProvisionalIdentity,
        observation_id: MentionObservationId,
        principal: PrincipalContext,
    ) -> EvidenceObjectBinding | None:
        observation = self._extractions.get_observation(
            member.tenant_id,
            str(observation_id),
            principal,
        )
        if observation is None:
            raise EvidenceNotAccessible("provisional observation is not visible")
        return self._objects.current_binding_for_mention(
            member.tenant_id,
            observation.evidence_id,
            observation.mention,
            principal,
        )

    def _family(
        self,
        provisional: ProvisionalIdentity,
        principal: PrincipalContext,
    ) -> tuple[ProvisionalIdentity, ...]:
        family = self._provisionals.provisional_resolution_members(
            provisional.tenant_id,
            provisional.provisional_identity_id,
            principal,
        )
        if not family or provisional not in family:
            raise EvidenceNotAccessible("provisional resolution family is not fully visible")
        return family

    def _family_observations(
        self,
        family: tuple[ProvisionalIdentity, ...],
        principal: PrincipalContext,
    ) -> tuple[tuple[ProvisionalIdentity, ProvisionalObservation], ...]:
        observations = tuple(
            sorted(
                (
                    (member, observation)
                    for member in family
                    for observation in self._provisionals.provisional_observations(
                        member.tenant_id,
                        member.provisional_identity_id,
                        principal,
                    )
                ),
                key=lambda item: str(item[1].observation_id),
            )
        )
        if not observations:
            raise ProvisionalPromotionRejected("provisional identity has no visible Evidence")
        if len(observations) > 64:
            raise ProvisionalPromotionRejected(
                "provisional resolution family exceeds the 64-observation bound"
            )
        return observations

    def _source_instances(
        self,
        observations: tuple[tuple[ProvisionalIdentity, ProvisionalObservation], ...],
        principal: PrincipalContext,
    ) -> set[str]:
        if self._evidence is None:
            return {
                observation.independence_key.split(":", 1)[0] for _, observation in observations
            }
        source_instances: set[str] = set()
        for member, observation in observations:
            evidence = self._evidence.get(
                member.tenant_id,
                observation.evidence_id,
                principal,
            )
            if evidence is None:
                raise EvidenceNotAccessible("promotion Evidence is not visible")
            source_instances.add(str(evidence.candidate.source_instance_id))
        return source_instances

    def _verified_reference(
        self,
        member: ProvisionalIdentity,
        observation: ProvisionalObservation,
        principal: PrincipalContext,
    ) -> SourceReferenceInput | None:
        extracted = self._extractions.get_observation(
            member.tenant_id,
            str(observation.observation_id),
            principal,
        )
        if extracted is None:
            return None
        if (
            extracted.extraction_method != ExtractionMethod.SOURCE_NATIVE
            or extracted.native_reference is None
            or extracted.source_rule_id is None
        ):
            return None
        profile = self._profiles.get(
            extracted.source_profile_id,
            extracted.source_profile_version,
        )
        if source_identity_profile_digest(profile) != extracted.source_profile_digest:
            return None
        rule = next(
            (item for item in profile.native_rules if item.rule_id == extracted.source_rule_id),
            None,
        )
        if (
            rule is None
            or not rule.identity_bearing
            or not rule.single_identifier_promotion_eligible
            or rule.namespace != extracted.native_reference.namespace
            or member.candidate_kind not in rule.allowed_kinds
            or extracted.candidate_kinds != (member.candidate_kind,)
        ):
            return None
        return extracted.native_reference

    def _single_verified_reference_if_present(
        self,
        request: PromoteProvisionalIdentityRequest,
    ) -> SourceReferenceInput | None:
        summary = self.evaluate(
            EvaluateProvisionalPromotionRequest(
                tenant_id=request.tenant_id,
                provisional_identity_id=request.provisional_identity_id,
                principal=request.principal,
            )
        )
        return (
            summary.verified_source_references[0]
            if len(summary.verified_source_references) == 1
            else None
        )

    def _review_authorization(
        self,
        provisional: ProvisionalIdentity,
        request: PromoteProvisionalIdentityRequest,
    ) -> tuple[ReviewDecision, ReviewCase]:
        if request.review_decision_id is None:
            raise ProvisionalPromotionRejected("reviewed promotion lacks its decision")
        decision, case = self._review_for_source(
            provisional,
            request.review_decision_id,
            request.principal,
        )
        rule = self._rule(provisional.source_profile_id, provisional.candidate_kind)
        if not rule.reviewed_promotion_allowed:
            raise ProvisionalPromotionRejected(
                "promotion policy does not enable reviewed promotion for this identity"
            )
        if request.target_object_id is None:
            valid = (
                decision.disposition == ReviewDisposition.APPROVE_PROVISIONAL_PROMOTION
                and decision.selected_object_id is None
                and decision.selected_provisional_identity_id is None
            )
        else:
            valid = (
                decision.disposition == ReviewDisposition.APPROVE_PROVISIONAL_CONSOLIDATION
                and decision.selected_object_id == request.target_object_id
                and decision.selected_provisional_identity_id is None
            )
        if not valid:
            raise ProvisionalPromotionRejected(
                "review decision does not authorize the requested canonical resolution"
            )
        return decision, case

    def _review_for_source(
        self,
        provisional: ProvisionalIdentity,
        review_decision_id: ReviewDecisionId,
        principal: PrincipalContext,
    ) -> tuple[ReviewDecision, ReviewCase]:
        if self._reviews is None:
            raise ProvisionalPromotionRejected(
                "review authorization is unavailable in active automatic composition"
            )
        decision = self._reviews.get_review_decision(
            provisional.tenant_id,
            review_decision_id,
            principal,
        )
        if decision is None:
            raise EvidenceNotAccessible("promotion review decision is not visible")
        case = self._reviews.get_review_case(
            provisional.tenant_id,
            decision.review_case_id,
            principal,
        )
        if (
            case is None
            or decision.candidate_set_id != provisional.candidate_set_id
            or decision.candidate_set_digest != provisional.candidate_set_digest
            or case.candidate_set_id != provisional.candidate_set_id
            or case.candidate_set_digest != provisional.candidate_set_digest
        ):
            raise ProvisionalPromotionRejected(
                "review decision does not belong to the provisional identity's frozen candidate set"
            )
        return decision, case

    def _operation_review(
        self,
        operation: ProvisionalResolutionOperation,
        principal: PrincipalContext,
    ) -> tuple[ReviewDecision, ReviewCase] | None:
        if operation.review_decision_id is None:
            return None
        source = self._visible_provisional(
            operation.tenant_id,
            operation.source_provisional_identity_id,
            principal,
        )
        return self._review_for_source(source, operation.review_decision_id, principal)

    def _rule(
        self,
        source_profile_id: str,
        object_kind: ObjectKind,
    ) -> ProvisionalPromotionRule:
        rules = tuple(
            item
            for item in self._policy.rules
            if item.source_profile_id == source_profile_id and item.object_kind == object_kind
        )
        if len(rules) != 1:
            raise ProvisionalPromotionRejected(
                "provisional promotion is not qualified for this source profile and Object kind"
            )
        return rules[0]

    def _visible_provisional(
        self,
        tenant_id: TenantId,
        provisional_identity_id: ProvisionalIdentityId,
        principal: PrincipalContext,
    ) -> ProvisionalIdentity:
        provisional = self._provisionals.get_provisional_identity(
            tenant_id,
            provisional_identity_id,
            principal,
        )
        if provisional is None:
            raise EvidenceNotAccessible("provisional identity is absent or not visible")
        return provisional

    @staticmethod
    def _require_exact_open_decision(
        provisional: ProvisionalIdentity,
        expected_decision_id: ProvisionalDecisionId,
    ) -> None:
        if (
            provisional.status != ProvisionalIdentityStatus.OPEN
            or provisional.current_decision_id != expected_decision_id
        ):
            raise ProvisionalPromotionRejected(
                "provisional resolution must name the exact open decision"
            )

    @staticmethod
    def _validate_promotion_replay(
        operation: ProvisionalResolutionOperation,
        request: PromoteProvisionalIdentityRequest,
    ) -> None:
        expected_kind = (
            ProvisionalResolutionKind.PROMOTE_NEW_OBJECT
            if request.target_object_id is None
            else ProvisionalResolutionKind.CONSOLIDATE_CANONICAL_OBJECT
        )
        if (
            operation.source_provisional_identity_id != request.provisional_identity_id
            or operation.expected_source_decision_id != request.expected_current_decision_id
            or operation.resolution_kind != expected_kind
            or operation.review_decision_id != request.review_decision_id
            or operation.target_object_id != request.target_object_id
            or operation.promotion_assessment_id != request.promotion_assessment_id
            or operation.promotion_assessment_digest != request.promotion_assessment_digest
            or not _principal_matches(operation, request.principal)
        ):
            raise ProvisionalCommandConflict("promotion command replay changed its request")

    @staticmethod
    def _validate_consolidation_replay(
        operation: ProvisionalResolutionOperation,
        request: ConsolidateProvisionalIdentitiesRequest,
    ) -> None:
        target_id, source_id = request.provisional_identity_ids
        target_decision_id, source_decision_id = request.expected_current_decision_ids
        if (
            operation.source_provisional_identity_id != source_id
            or operation.expected_source_decision_id != source_decision_id
            or operation.target_provisional_identity_id != target_id
            or operation.expected_target_decision_id != target_decision_id
            or operation.review_decision_id != request.review_decision_id
            or operation.resolution_kind
            != ProvisionalResolutionKind.CONSOLIDATE_PROVISIONAL_IDENTITY
            or not _principal_matches(operation, request.principal)
        ):
            raise ProvisionalCommandConflict("consolidation command replay changed its request")

    def _resolution_result(
        self,
        operation: ProvisionalResolutionOperation,
        identity: ProvisionalIdentity,
        principal: PrincipalContext,
    ) -> ProvisionalResolutionResult:
        return ProvisionalResolutionResult(
            operation=operation,
            provisional_identity=identity,
            effects=self._provisionals.provisional_resolution_effects(
                operation.tenant_id,
                operation.resolution_operation_id,
                principal,
            ),
        )

    def _hit(self, point: str) -> None:
        if self._fault_injector is not None:
            self._fault_injector.hit(point)


def _source_reference_key(reference: SourceReferenceInput) -> tuple[str, str, str]:
    return (
        str(reference.source_instance_id),
        reference.namespace,
        reference.value,
    )


def _principal_matches(
    operation: ProvisionalResolutionOperation,
    principal: PrincipalContext,
) -> bool:
    return (
        operation.tenant_id == principal.tenant_id
        and operation.principal_id == principal.principal_id
        and operation.principal_compartments == principal.compartments
        and operation.access_policy_version == principal.policy_version
    )


def _validate_command_id(command_id: str) -> None:
    if not command_id.strip():
        raise ValueError("command_id cannot be blank")


def _digest(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
