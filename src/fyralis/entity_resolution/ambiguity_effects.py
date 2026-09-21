from __future__ import annotations

from fyralis.entity_resolution.api import AmbiguityStore, ExtractionReader
from fyralis.entity_resolution.promotion import ProvisionalPromotionService
from fyralis.entity_resolution.provisional import ProvisionalIdentityService
from fyralis.entity_resolution.types import (
    AmbiguityAttempt,
    AmbiguityCase,
    AmbiguityEffect,
    AmbiguityEffectKind,
    AmbiguityEffectResult,
    EvaluateProvisionalPromotionRequest,
    FormProvisionalIdentityRequest,
    LLMEntityResolutionCategory,
    ObserveProvisionalIdentityRequest,
    PromoteProvisionalIdentityRequest,
    ProvisionalIdentity,
    ResolutionState,
)
from fyralis.foundation import FyralisError, PrincipalContext, TenantId
from fyralis.objects import (
    BindEvidenceRequest,
    BindingExplanationInput,
    EvidenceObjectBinder,
)


class AmbiguityEffectRouter:
    """Applies validated model decisions through existing canonical/provisional writers."""

    def __init__(
        self,
        store: AmbiguityStore,
        extractions: ExtractionReader,
        objects: EvidenceObjectBinder,
        provisionals: ProvisionalIdentityService,
        promotions: ProvisionalPromotionService,
        *,
        resolver_version: str = "llm-adjudicated-v1",
    ) -> None:
        self._store = store
        self._extractions = extractions
        self._objects = objects
        self._provisionals = provisionals
        self._promotions = promotions
        self._resolver_version = resolver_version

    def route_pending(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        *,
        limit: int = 100,
    ) -> tuple[AmbiguityEffect, ...]:
        effects: list[AmbiguityEffect] = []
        for case, attempt in self._store.pending_ambiguity_effects(
            tenant_id,
            principal,
            limit,
        ):
            try:
                result = self._apply(case, attempt, principal)
            except (FyralisError, ValueError) as error:
                result = AmbiguityEffectResult(
                    state=ResolutionState.AMBIGUOUS,
                    effect_kind=AmbiguityEffectKind.AMBIGUOUS,
                    reason=(
                        "deterministic effect gate rejected the decision: "
                        f"{type(error).__name__}"
                    ),
                )
            effects.append(
                self._store.record_ambiguity_effect(
                    tenant_id,
                    str(attempt.ambiguity_attempt_id),
                    result,
                )
            )
        return tuple(effects)

    def _apply(
        self,
        case: AmbiguityCase,
        attempt: AmbiguityAttempt,
        principal: PrincipalContext,
    ) -> AmbiguityEffectResult:
        resolution = attempt.validated_resolution
        if resolution is None or resolution.state != ResolutionState.RESOLVED:
            raise ValueError("attempt is not a validated resolved decision")
        if resolution.category == LLMEntityResolutionCategory.EXISTING_OBJECT:
            if resolution.selected_object_id is None or resolution.resolved_kind is None:
                raise ValueError("canonical decision lost its selected Object")
            observation = self._extractions.get_observation(
                case.tenant_id,
                str(case.observation_id),
                principal,
            )
            if observation is None or observation.evidence_id != case.evidence_id:
                raise ValueError("ambiguity observation lineage is no longer visible")
            extraction = self._extractions.get_extraction(
                case.tenant_id,
                observation.extraction_id,
                principal,
            )
            if extraction is None or observation not in extraction.observations:
                raise ValueError("ambiguity extraction lineage is no longer visible")
            binding = self._objects.bind(
                BindEvidenceRequest(
                    tenant_id=case.tenant_id,
                    evidence_id=case.evidence_id,
                    mention=observation.mention,
                    resolver_version=self._resolver_version,
                    principal=principal,
                    adjudicated_object_id=resolution.selected_object_id,
                    expected_current_binding_id=case.expected_current_binding_id,
                    allowed_object_kinds=(resolution.resolved_kind,),
                    explanation=BindingExplanationInput(
                        mention_observation_id=str(observation.observation_id),
                        extraction_id=str(observation.extraction_id),
                        extractor_id=observation.extractor_id,
                        extractor_version=observation.extractor_version,
                        normalizer_version=extraction.source_profile.normalizer_version,
                        source_profile_digest=observation.source_profile_digest,
                        resolver_configuration_digest=attempt.model_digest,
                        candidate_set_digest=case.candidate_set_digest,
                        ambiguity_case_id=str(case.ambiguity_case_id),
                        ambiguity_attempt_id=str(attempt.ambiguity_attempt_id),
                    ),
                ),
                f"ambiguity-binding:{attempt.ambiguity_attempt_id}",
            ).binding
            return AmbiguityEffectResult(
                state=ResolutionState.RESOLVED,
                effect_kind=AmbiguityEffectKind.CANONICAL_BINDING,
                binding_id=binding.binding_id,
                object_ids=binding.object_ids,
                reason="validated LLM selection bound through ObjectRegistry",
            )
        if resolution.category == LLMEntityResolutionCategory.SAME_PROVISIONAL:
            if resolution.selected_provisional_identity_id is None:
                raise ValueError("provisional decision lost its selected identity")
            observed = self._provisionals.observe(
                ObserveProvisionalIdentityRequest(
                    tenant_id=case.tenant_id,
                    provisional_identity_id=resolution.selected_provisional_identity_id,
                    observation_id=case.observation_id,
                    ambiguity_case_id=case.ambiguity_case_id,
                    ambiguity_attempt_id=attempt.ambiguity_attempt_id,
                    principal=principal,
                ),
                f"ambiguity-observe:{attempt.ambiguity_attempt_id}",
            )
            identity = self._provisionals.get(
                case.tenant_id,
                observed.observation.provisional_identity_id,
                principal,
            )
            if identity is None:
                raise ValueError("observed provisional identity is no longer visible")
            return self._provisional_result(case, attempt, identity, principal, observed=True)
        if resolution.category == LLMEntityResolutionCategory.NEW_IDENTITY:
            formed = self._provisionals.form(
                FormProvisionalIdentityRequest(
                    tenant_id=case.tenant_id,
                    shadow_receipt_id=case.shadow_receipt_id,
                    adjudicated_kind=resolution.resolved_kind,
                    ambiguity_case_id=case.ambiguity_case_id,
                    ambiguity_attempt_id=attempt.ambiguity_attempt_id,
                    principal=principal,
                ),
                f"ambiguity-form:{attempt.ambiguity_attempt_id}",
            )
            return self._provisional_result(
                case,
                attempt,
                formed.provisional_identity,
                principal,
                observed=False,
            )
        raise ValueError("validated decision category has no automatic effect")

    def _provisional_result(
        self,
        case: AmbiguityCase,
        attempt: AmbiguityAttempt,
        identity: ProvisionalIdentity,
        principal: PrincipalContext,
        *,
        observed: bool,
    ) -> AmbiguityEffectResult:
        summary = self._promotions.evaluate(
            EvaluateProvisionalPromotionRequest(
                tenant_id=case.tenant_id,
                provisional_identity_id=identity.provisional_identity_id,
                principal=principal,
            )
        )
        if summary.qualified_for_automatic_promotion:
            promoted = self._promotions.promote(
                PromoteProvisionalIdentityRequest(
                    tenant_id=case.tenant_id,
                    provisional_identity_id=identity.provisional_identity_id,
                    expected_current_decision_id=identity.current_decision_id,
                    principal=principal,
                ),
                f"ambiguity-promote:{attempt.ambiguity_attempt_id}",
            ).provisional_identity
            if promoted.canonical_object_id is None:
                raise ValueError("promoted provisional lost its canonical Object")
            return AmbiguityEffectResult(
                state=ResolutionState.RESOLVED,
                effect_kind=AmbiguityEffectKind.PROVISIONAL_PROMOTION,
                object_ids=(promoted.canonical_object_id,),
                provisional_identity_id=promoted.provisional_identity_id,
                reason="validated provisional identity qualified for automatic promotion",
            )
        return AmbiguityEffectResult(
            state=ResolutionState.RESOLVED,
            effect_kind=(
                AmbiguityEffectKind.PROVISIONAL_OBSERVATION
                if observed
                else AmbiguityEffectKind.PROVISIONAL_FORMATION
            ),
            provisional_identity_id=identity.provisional_identity_id,
            reason="validated LLM decision resolved to a contained provisional identity",
        )
