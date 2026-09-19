from typing import Protocol

from fyralis.entity_resolution.promotion_assessment import (
    PromotionAssessmentRecord,
    RecordPromotionAssessmentRequest,
)
from fyralis.entity_resolution.types import (
    AmbiguityAttempt,
    AmbiguityCase,
    AmbiguityEffect,
    AmbiguityEffectResult,
    BindMentionObservationRequest,
    CandidateSet,
    CandidateSetId,
    CommitContextualLinkRequest,
    CompleteProvisionalResolutionRequest,
    ConsolidateProvisionalIdentitiesRequest,
    ContextualShadowReceipt,
    ContextualShadowReceiptId,
    DecideReviewCaseRequest,
    EvaluateProvisionalPromotionRequest,
    ExtractEvidenceRequest,
    ExtractionId,
    ExtractionReceipt,
    FormProvisionalIdentityRequest,
    GenerateCandidatesRequest,
    GenericMentionProposal,
    IdentityConstraint,
    LLMEntityResolutionOutput,
    LLMEntityResolutionRequest,
    MentionObservation,
    ObserveProvisionalIdentityRequest,
    OpenReviewCaseRequest,
    PromoteProvisionalIdentityRequest,
    PromotionEvidenceSummary,
    ProvisionalCandidateSearchResult,
    ProvisionalIdentity,
    ProvisionalIdentityId,
    ProvisionalMutationResult,
    ProvisionalObservation,
    ProvisionalObservationResult,
    ProvisionalResolutionEffect,
    ProvisionalResolutionOperation,
    ProvisionalResolutionResult,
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
    ReviewCase,
    ReviewCaseId,
    ReviewDecision,
    ReviewDecisionId,
    ReviewDecisionOutcome,
    ReviewEffect,
    ReviewObjectSearchResult,
    ScoreCandidateSetRequest,
    SearchProvisionalIdentitiesRequest,
    SearchReviewObjectsRequest,
    TransitionProvisionalIdentityRequest,
    ValidatedLLMResolution,
)
from fyralis.foundation import EvidenceId, PrincipalContext, TenantId
from fyralis.objects import (
    BindEvidenceRequest,
    BindingMutationResult,
    EvidenceObjectBinding,
    Mention,
)


class ExtractionWriter(Protocol):
    def record(self, request: RecordExtractionRequest, command_id: str) -> ExtractionReceipt: ...


class EvidenceMentionExtractor(Protocol):
    def extract(
        self,
        request: ExtractEvidenceRequest,
        command_id: str,
    ) -> ExtractionReceipt: ...


class ExplainableExactBinder(Protocol):
    def bind(
        self,
        request: BindMentionObservationRequest,
        command_id: str,
    ) -> BindingMutationResult: ...


class CandidateGenerator(Protocol):
    def generate(
        self,
        request: GenerateCandidatesRequest,
        command_id: str,
    ) -> CandidateSet: ...


class EntityEmbeddingTransport(Protocol):
    """Pinned provider-neutral embeddings used only for ER candidate evidence."""

    @property
    def model_id(self) -> str: ...

    @property
    def model_digest(self) -> str: ...

    @property
    def dimensions(self) -> int: ...

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]: ...


class EntityResolutionAdjudicator(Protocol):
    """One isolated ambiguity request per call; implementations perform no writes."""

    @property
    def model_id(self) -> str: ...

    @property
    def model_version(self) -> str: ...

    @property
    def model_digest(self) -> str: ...

    def adjudicate(
        self,
        request: LLMEntityResolutionRequest,
    ) -> LLMEntityResolutionOutput: ...


class AmbiguityStore(Protocol):
    def record_ambiguity_case(
        self,
        request: RecordAmbiguityCaseRequest,
        command_id: str,
    ) -> AmbiguityCase: ...

    def ambiguity_case_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> AmbiguityCase | None: ...

    def pending_ambiguity_cases(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        model_digest: str,
        limit: int,
    ) -> tuple[AmbiguityCase, ...]: ...

    def begin_ambiguity_attempt(
        self,
        ambiguity_case: AmbiguityCase,
        model_id: str,
        model_version: str,
        model_digest: str,
    ) -> tuple[AmbiguityAttempt, bool]: ...

    def complete_ambiguity_attempt(
        self,
        tenant_id: TenantId,
        ambiguity_attempt_id: str,
        output: LLMEntityResolutionOutput | None,
        validated_resolution: ValidatedLLMResolution,
        error_message: str | None,
    ) -> AmbiguityAttempt: ...

    def pending_ambiguity_effects(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        limit: int,
    ) -> tuple[tuple[AmbiguityCase, AmbiguityAttempt], ...]: ...

    def record_ambiguity_effect(
        self,
        tenant_id: TenantId,
        ambiguity_attempt_id: str,
        result: AmbiguityEffectResult,
    ) -> AmbiguityEffect: ...

    def ambiguity_effect_for_case(
        self,
        tenant_id: TenantId,
        ambiguity_case_id: str,
        principal: PrincipalContext,
    ) -> AmbiguityEffect | None: ...


class CandidateSetWriter(Protocol):
    def record_candidate_set(
        self,
        request: RecordCandidateSetRequest,
        command_id: str,
    ) -> CandidateSet: ...

    def candidate_set_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> CandidateSet | None: ...


class CandidateSetReader(Protocol):
    def get_candidate_set(
        self,
        tenant_id: TenantId,
        candidate_set_id: CandidateSetId,
        principal: PrincipalContext,
    ) -> CandidateSet | None: ...


class IdentityConstraintReader(Protocol):
    def constraints_for_observation(
        self,
        tenant_id: TenantId,
        observation_id: str,
        principal: PrincipalContext,
    ) -> tuple[IdentityConstraint, ...]: ...


class IdentityDependencyWriter(Protocol):
    def record_candidate_dependencies(
        self,
        candidate_set: CandidateSet,
        constraints: tuple[IdentityConstraint, ...],
    ) -> None: ...


class ContextualShadowStore(Protocol):
    def record_contextual_shadow(
        self,
        request: RecordContextualShadowRequest,
        command_id: str,
    ) -> ContextualShadowReceipt: ...

    def get_contextual_shadow(
        self,
        tenant_id: TenantId,
        shadow_receipt_id: ContextualShadowReceiptId,
        principal: PrincipalContext,
    ) -> ContextualShadowReceipt | None: ...

    def contextual_shadow_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> ContextualShadowReceipt | None: ...


class ContextualScorer(Protocol):
    def score(
        self,
        request: ScoreCandidateSetRequest,
        command_id: str,
    ) -> ContextualShadowReceipt: ...


class QualifiedContextualRegistry(Protocol):
    def bind(self, request: BindEvidenceRequest, command_id: str) -> BindingMutationResult: ...

    def current_binding_for_mention(
        self,
        tenant_id: TenantId,
        evidence_id: EvidenceId,
        mention: Mention,
        principal: PrincipalContext,
    ) -> EvidenceObjectBinding | None: ...

    def object_registry_version(self, tenant_id: TenantId) -> int: ...

    def binding_watermark(self, tenant_id: TenantId) -> int: ...


class QualifiedContextualBinder(Protocol):
    def commit(
        self,
        request: CommitContextualLinkRequest,
        command_id: str,
    ) -> BindingMutationResult: ...


class ProvisionalIdentityStore(Protocol):
    def record_provisional_identity(
        self,
        request: RecordProvisionalIdentityRequest,
        command_id: str,
    ) -> ProvisionalMutationResult: ...

    def get_provisional_identity(
        self,
        tenant_id: TenantId,
        provisional_identity_id: ProvisionalIdentityId,
        principal: PrincipalContext,
    ) -> ProvisionalIdentity | None: ...

    def record_provisional_observation(
        self,
        request: RecordProvisionalObservationRequest,
        command_id: str,
    ) -> ProvisionalObservationResult: ...

    def provisional_observations(
        self,
        tenant_id: TenantId,
        provisional_identity_id: ProvisionalIdentityId,
        principal: PrincipalContext,
    ) -> tuple[ProvisionalObservation, ...]: ...

    def provisional_resolution_members(
        self,
        tenant_id: TenantId,
        provisional_identity_id: ProvisionalIdentityId,
        principal: PrincipalContext,
    ) -> tuple[ProvisionalIdentity, ...]: ...

    def provisional_observation_result_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> ProvisionalObservationResult | None: ...

    def transition_provisional_identity(
        self,
        request: RecordProvisionalTransitionRequest,
        command_id: str,
    ) -> ProvisionalMutationResult: ...

    def record_provisional_resolution(
        self,
        request: RecordProvisionalResolutionRequest,
        command_id: str,
    ) -> ProvisionalResolutionOperation: ...

    def get_provisional_resolution(
        self,
        tenant_id: TenantId,
        resolution_operation_id: str,
        principal: PrincipalContext,
    ) -> ProvisionalResolutionOperation | None: ...

    def provisional_resolution_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> ProvisionalResolutionOperation | None: ...

    def record_provisional_resolution_effect(
        self,
        request: RecordProvisionalResolutionEffectRequest,
    ) -> ProvisionalResolutionEffect: ...

    def provisional_resolution_effects(
        self,
        tenant_id: TenantId,
        resolution_operation_id: str,
        principal: PrincipalContext,
    ) -> tuple[ProvisionalResolutionEffect, ...]: ...

    def complete_provisional_resolution(
        self,
        request: CompleteProvisionalResolutionRequest,
    ) -> ProvisionalIdentity: ...

    def search_provisional_identities(
        self,
        request: SearchProvisionalIdentitiesRequest,
    ) -> ProvisionalCandidateSearchResult: ...


class ProvisionalIdentityResolver(Protocol):
    def form(
        self,
        request: FormProvisionalIdentityRequest,
        command_id: str,
    ) -> ProvisionalMutationResult: ...

    def observe(
        self,
        request: ObserveProvisionalIdentityRequest,
        command_id: str,
    ) -> ProvisionalObservationResult: ...

    def transition(
        self,
        request: TransitionProvisionalIdentityRequest,
        command_id: str,
    ) -> ProvisionalMutationResult: ...


class ProvisionalPromoter(Protocol):
    def evaluate(
        self,
        request: EvaluateProvisionalPromotionRequest,
    ) -> PromotionEvidenceSummary: ...

    def promote(
        self,
        request: PromoteProvisionalIdentityRequest,
        command_id: str,
    ) -> ProvisionalResolutionResult: ...

    def consolidate(
        self,
        request: ConsolidateProvisionalIdentitiesRequest,
        command_id: str,
    ) -> ProvisionalResolutionResult: ...


class PromotionAssessmentStore(Protocol):
    def record(
        self,
        request: RecordPromotionAssessmentRequest,
        command_id: str,
    ) -> PromotionAssessmentRecord: ...

    def get(
        self,
        tenant_id: TenantId,
        assessment_id: str,
        principal: PrincipalContext,
    ) -> PromotionAssessmentRecord | None: ...


class ReviewStore(Protocol):
    def record_review_case(
        self,
        request: RecordReviewCaseRequest,
        command_id: str,
    ) -> ReviewCase: ...

    def get_review_case(
        self,
        tenant_id: TenantId,
        review_case_id: ReviewCaseId,
        principal: PrincipalContext,
    ) -> ReviewCase | None: ...

    def review_case_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> ReviewCase | None: ...

    def record_review_decision(
        self,
        request: DecideReviewCaseRequest,
        command_id: str,
    ) -> ReviewDecision: ...

    def get_review_decision(
        self,
        tenant_id: TenantId,
        review_decision_id: ReviewDecisionId,
        principal: PrincipalContext,
    ) -> ReviewDecision | None: ...

    def review_decision_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> ReviewDecision | None: ...

    def record_review_effect(self, request: RecordReviewEffectRequest) -> ReviewEffect: ...

    def get_review_effect(
        self,
        tenant_id: TenantId,
        review_decision_id: ReviewDecisionId,
        principal: PrincipalContext,
    ) -> ReviewEffect | None: ...

    def pending_review_decisions(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        limit: int,
    ) -> tuple[ReviewDecision, ...]: ...


class EntityReviewer(Protocol):
    def open_case(self, request: OpenReviewCaseRequest, command_id: str) -> ReviewCase: ...

    def decide(
        self,
        request: DecideReviewCaseRequest,
        command_id: str,
    ) -> ReviewDecisionOutcome: ...

    def search(self, request: SearchReviewObjectsRequest) -> ReviewObjectSearchResult: ...


class GenericMentionExtractor(Protocol):
    @property
    def extractor_id(self) -> str: ...

    @property
    def extractor_version(self) -> str: ...

    def extract(self, content: str) -> tuple[GenericMentionProposal, ...]: ...


class ExtractionReader(Protocol):
    def get_observation(
        self,
        tenant_id: TenantId,
        observation_id: str,
        principal: PrincipalContext,
    ) -> MentionObservation | None: ...

    def get_extraction(
        self,
        tenant_id: TenantId,
        extraction_id: ExtractionId,
        principal: PrincipalContext,
    ) -> ExtractionReceipt | None: ...

    def observations_for_evidence(
        self,
        tenant_id: TenantId,
        evidence_id: EvidenceId,
        principal: PrincipalContext,
    ) -> tuple[MentionObservation, ...]: ...
