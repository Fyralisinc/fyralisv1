import hashlib
import json
from typing import Any

from pydantic import BaseModel

from fyralis.entity_resolution.types import (
    AliasAssertionDecisionId,
    AliasAssertionId,
    AmbiguityAttemptId,
    AmbiguityCaseId,
    CandidateSetId,
    CanonicalNameSelectionId,
    CompleteProvisionalResolutionRequest,
    ContextualActivationSet,
    ContextualShadowReceiptId,
    DecideReviewCaseRequest,
    ExtractionId,
    IdentityConstraintId,
    IdentityReconsiderationId,
    MentionObservationId,
    MentionObservationInput,
    OpenReviewCaseRequest,
    ProvisionalDecisionId,
    ProvisionalFormationPolicy,
    ProvisionalIdentityId,
    ProvisionalObservationId,
    ProvisionalPromotionPolicy,
    RecordAmbiguityCaseRequest,
    RecordCandidateSetRequest,
    RecordContextualShadowRequest,
    RecordExtractionRequest,
    RecordProvisionalIdentityRequest,
    RecordProvisionalObservationRequest,
    RecordProvisionalResolutionEffectRequest,
    RecordProvisionalResolutionRequest,
    RecordProvisionalTransitionRequest,
    RecordReviewCaseRequest,
    RecordReviewEffectRequest,
    ReviewCaseId,
    ReviewDecisionId,
    ReviewEffectId,
    SourceIdentifierObservationId,
    SourceIdentityProfile,
)


def ambiguity_case_id_for(
    tenant_id: str,
    observation_id: str,
    candidate_set_id: str,
    shadow_receipt_id: str,
) -> AmbiguityCaseId:
    return AmbiguityCaseId(
        "erac_"
        + _digest(
            {
                "candidate_set": candidate_set_id,
                "observation": observation_id,
                "shadow_receipt": shadow_receipt_id,
                "tenant": tenant_id,
            }
        )[:32]
    )


def ambiguity_attempt_id_for(
    tenant_id: str,
    ambiguity_case_id: AmbiguityCaseId,
    context_digest: str,
    model_digest: str,
) -> AmbiguityAttemptId:
    return AmbiguityAttemptId(
        "eraa_"
        + _digest(
            {
                "ambiguity_case": str(ambiguity_case_id),
                "context_digest": context_digest,
                "model_digest": model_digest,
                "tenant": tenant_id,
            }
        )[:32]
    )


def ambiguity_effect_id_for(
    tenant_id: str,
    ambiguity_attempt_id: AmbiguityAttemptId,
) -> str:
    return "erae_" + _digest(
        {
            "ambiguity_attempt": str(ambiguity_attempt_id),
            "tenant": tenant_id,
        }
    )[:32]


def ambiguity_case_request_digest(request: RecordAmbiguityCaseRequest) -> str:
    return _digest(request.model_dump(mode="json"))


def ambiguity_context_digest(request: RecordAmbiguityCaseRequest) -> str:
    return _digest(
        {
            "candidate_references": tuple(
                item.model_dump(mode="json") for item in request.candidate_references
            ),
            "candidate_search_complete": request.candidate_search_complete,
            "candidate_set_digest": request.candidate_set_digest,
            "expected_current_binding_id": request.expected_current_binding_id,
            "has_hard_conflict": request.has_hard_conflict,
            "model_request": request.model_request.model_dump(mode="json"),
            "reasons": tuple(item.value for item in request.reasons),
        }
    )


def contextual_shadow_receipt_id_for(
    tenant_id: str,
    command_id: str,
) -> ContextualShadowReceiptId:
    return ContextualShadowReceiptId(
        f"ers_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"
    )


def contextual_shadow_request_digest(request: RecordContextualShadowRequest) -> str:
    return _digest(request.model_dump(mode="json"))


def contextual_activation_digest(activation: ContextualActivationSet) -> str:
    return _digest(activation.model_dump(mode="json"))


def provisional_formation_policy_digest(policy: ProvisionalFormationPolicy) -> str:
    return _digest(policy.model_dump(mode="json"))


def provisional_promotion_policy_digest(policy: ProvisionalPromotionPolicy) -> str:
    return _digest(policy.model_dump(mode="json"))


def provisional_resolution_operation_id_for(
    tenant_id: str,
    source_provisional_identity_id: str,
    expected_source_decision_id: str,
) -> str:
    return "erpr_" + _digest(
        {
            "tenant": tenant_id,
            "source_provisional_identity": source_provisional_identity_id,
            "expected_source_decision": expected_source_decision_id,
        }
    )[:32]


def provisional_resolution_effect_id_for(
    tenant_id: str,
    resolution_operation_id: str,
    effect_key: str,
) -> str:
    return "erpe_" + _digest(
        {
            "tenant": tenant_id,
            "resolution_operation": resolution_operation_id,
            "effect_key": effect_key,
        }
    )[:32]


def provisional_resolution_request_digest(
    request: RecordProvisionalResolutionRequest,
) -> str:
    return _digest(request.model_dump(mode="json"))


def provisional_resolution_effect_request_digest(
    request: RecordProvisionalResolutionEffectRequest,
) -> str:
    return _digest(request.model_dump(mode="json"))


def provisional_resolution_completion_digest(
    request: CompleteProvisionalResolutionRequest,
) -> str:
    return _digest(request.model_dump(mode="json"))


def provisional_identity_id_for(
    tenant_id: str,
    shadow_receipt_id: str,
    policy_digest: str,
) -> ProvisionalIdentityId:
    return ProvisionalIdentityId(
        "erp_"
        + _digest(
            {
                "tenant": tenant_id,
                "shadow_receipt": shadow_receipt_id,
                "formation_policy": policy_digest,
            }
        )[:32]
    )


def provisional_decision_id_for(tenant_id: str, command_id: str) -> ProvisionalDecisionId:
    return ProvisionalDecisionId(
        f"erpd_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"
    )


def provisional_observation_id_for(
    tenant_id: str,
    provisional_identity_id: ProvisionalIdentityId,
    observation_id: str,
) -> ProvisionalObservationId:
    return ProvisionalObservationId(
        "erpo_"
        + _digest(
            {
                "tenant": tenant_id,
                "provisional_identity": str(provisional_identity_id),
                "observation": observation_id,
            }
        )[:32]
    )


def provisional_identity_request_digest(request: RecordProvisionalIdentityRequest) -> str:
    return _digest(request.model_dump(mode="json"))


def provisional_observation_request_digest(
    request: RecordProvisionalObservationRequest,
) -> str:
    return _digest(request.model_dump(mode="json"))


def provisional_transition_request_digest(
    request: RecordProvisionalTransitionRequest,
) -> str:
    return _digest(request.model_dump(mode="json"))


def candidate_set_id_for(tenant_id: str, command_id: str) -> CandidateSetId:
    return CandidateSetId(f"erc_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}")


def candidate_set_request_digest(request: RecordCandidateSetRequest) -> str:
    return _digest(request.model_dump(mode="json"))


def candidate_set_content_digest(request: RecordCandidateSetRequest) -> str:
    return _digest(
        {
            "binding_cutoff": request.binding_cutoff,
            "candidates": tuple(item.model_dump(mode="json") for item in request.candidates),
            "configuration_digest": request.configuration_digest,
            "hard_conflicts": tuple(
                item.model_dump(mode="json") for item in request.hard_conflicts
            ),
            "identity_snapshot_digest": request.identity_snapshot_digest,
            "normalizer_version": request.normalizer_version,
            "object_registry_version": request.object_registry_version,
            "observation_id": request.observation_id,
            "object_scan_limit": request.object_scan_limit,
            "object_scan_truncated": request.object_scan_truncated,
            "top_k": request.top_k,
        }
    )


def review_case_id_for(tenant_id: str, command_id: str) -> ReviewCaseId:
    return ReviewCaseId(f"errc_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}")


def open_review_case_request_digest(request: OpenReviewCaseRequest) -> str:
    return _digest(request.model_dump(mode="json"))


def review_case_request_digest(request: RecordReviewCaseRequest) -> str:
    return _digest(request.model_dump(mode="json"))


def review_decision_id_for(tenant_id: str, command_id: str) -> ReviewDecisionId:
    return ReviewDecisionId(f"errd_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}")


def review_decision_request_digest(request: DecideReviewCaseRequest) -> str:
    return _digest(request.model_dump(mode="json"))


def review_effect_id_for(
    tenant_id: str,
    review_decision_id: ReviewDecisionId,
) -> ReviewEffectId:
    return ReviewEffectId(
        f"erre_{_digest({'tenant': tenant_id, 'decision': str(review_decision_id)})[:32]}"
    )


def review_effect_request_digest(request: RecordReviewEffectRequest) -> str:
    return _digest(request.model_dump(mode="json"))


def identity_lifecycle_request_digest(request: BaseModel) -> str:
    return _digest(request.model_dump(mode="json"))


def alias_assertion_id_for(tenant_id: str, command_id: str) -> AliasAssertionId:
    return AliasAssertionId(
        f"eraa_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"
    )


def alias_assertion_decision_id_for(
    tenant_id: str, command_id: str
) -> AliasAssertionDecisionId:
    return AliasAssertionDecisionId(
        f"erad_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"
    )


def source_identifier_observation_id_for(
    tenant_id: str, command_id: str
) -> SourceIdentifierObservationId:
    return SourceIdentifierObservationId(
        f"ersi_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"
    )


def identity_constraint_id_for(tenant_id: str, command_id: str) -> IdentityConstraintId:
    return IdentityConstraintId(
        f"eric_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"
    )


def canonical_name_selection_id_for(
    tenant_id: str, command_id: str
) -> CanonicalNameSelectionId:
    return CanonicalNameSelectionId(
        f"ercn_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"
    )


def identity_reconsideration_id_for(
    tenant_id: str, command_id: str
) -> IdentityReconsiderationId:
    return IdentityReconsiderationId(
        f"erir_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"
    )


def source_identity_profile_digest(profile: SourceIdentityProfile) -> str:
    return _digest(profile.model_dump(mode="json"))


def extraction_request_digest(
    request: RecordExtractionRequest,
    profile_digest: str,
) -> str:
    return _digest(
        {
            "request": request.model_dump(mode="json"),
            "source_profile_digest": profile_digest,
        }
    )


def extraction_id_for(tenant_id: str, command_id: str) -> ExtractionId:
    return ExtractionId(f"erx_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}")


def mention_observation_id_for(
    extraction_id: ExtractionId,
    ordinal: int,
    observation: MentionObservationInput,
) -> MentionObservationId:
    return MentionObservationId(
        "erm_"
        + _digest(
            {
                "extraction_id": str(extraction_id),
                "ordinal": ordinal,
                "observation": observation.model_dump(mode="json"),
            }
        )[:32]
    )


def _digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
