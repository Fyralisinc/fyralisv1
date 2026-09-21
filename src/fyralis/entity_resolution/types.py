from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from itertools import pairwise
from typing import Annotated, NewType

from pydantic import Field, field_serializer, model_validator

from fyralis.foundation import (
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    TenantId,
)
from fyralis.objects import (
    BindingMutationResult,
    Mention,
    ObjectCommandResult,
    ObjectKind,
    ObjectMutationResult,
    SourceReferenceInput,
)

NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Ppm = Annotated[int, Field(ge=0, le=1_000_000)]
ExtractionId = NewType("ExtractionId", str)
MentionObservationId = NewType("MentionObservationId", str)
CandidateSetId = NewType("CandidateSetId", str)
ContextualShadowReceiptId = NewType("ContextualShadowReceiptId", str)
ReviewCaseId = NewType("ReviewCaseId", str)
ReviewDecisionId = NewType("ReviewDecisionId", str)
ReviewEffectId = NewType("ReviewEffectId", str)
ProvisionalIdentityId = NewType("ProvisionalIdentityId", str)
ProvisionalDecisionId = NewType("ProvisionalDecisionId", str)
ProvisionalObservationId = NewType("ProvisionalObservationId", str)
AliasAssertionId = NewType("AliasAssertionId", str)
AliasAssertionDecisionId = NewType("AliasAssertionDecisionId", str)
SourceIdentifierObservationId = NewType("SourceIdentifierObservationId", str)
IdentityConstraintId = NewType("IdentityConstraintId", str)
CanonicalNameSelectionId = NewType("CanonicalNameSelectionId", str)
IdentityReconsiderationId = NewType("IdentityReconsiderationId", str)
EntityResolutionRuntimeJobId = NewType("EntityResolutionRuntimeJobId", str)
AmbiguityCaseId = NewType("AmbiguityCaseId", str)
AmbiguityAttemptId = NewType("AmbiguityAttemptId", str)


class NativeIdentitySyntax(StrEnum):
    TOKEN_PATTERN = "token_pattern"
    ATTRIBUTE_ANNOTATIONS = "attribute_annotations"


class NativeIdentityRule(Contract):
    rule_id: NonEmpty
    syntax: NativeIdentitySyntax
    selector: NonEmpty
    namespace: NonEmpty
    allowed_kinds: Annotated[tuple[ObjectKind, ...], Field(min_length=1)]
    identity_bearing: bool
    single_identifier_promotion_eligible: bool = False

    @model_validator(mode="after")
    def valid_rule(self) -> NativeIdentityRule:
        if len(set(self.allowed_kinds)) != len(self.allowed_kinds):
            raise ValueError("native identity rule Object kinds must be unique")
        if tuple(sorted(self.allowed_kinds, key=lambda item: item.value)) != self.allowed_kinds:
            raise ValueError("native identity rule Object kinds must be stably ordered")
        if self.single_identifier_promotion_eligible and not self.identity_bearing:
            raise ValueError("promotion eligibility requires an identity-bearing namespace")
        if self.syntax == NativeIdentitySyntax.TOKEN_PATTERN:
            try:
                pattern = re.compile(self.selector)
            except re.error as error:
                raise ValueError(
                    "native token selector must be a valid regular expression"
                ) from error
            if "value" not in pattern.groupindex:
                raise ValueError("native token selector requires a named 'value' group")
        elif not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", self.selector):
            raise ValueError("native annotation selector must be a stable attribute key")
        return self


class SourceIdentityProfile(Contract):
    profile_id: NonEmpty
    profile_version: Annotated[int, Field(ge=1)]
    source_type: NonEmpty
    parser_id: NonEmpty
    parser_version: NonEmpty
    normalizer_version: NonEmpty
    native_rules: tuple[NativeIdentityRule, ...] = ()

    @model_validator(mode="after")
    def unique_rules(self) -> SourceIdentityProfile:
        rule_ids = [rule.rule_id for rule in self.native_rules]
        if len(rule_ids) != len(set(rule_ids)):
            raise ValueError("source identity profile rule IDs must be unique")
        if tuple(sorted(rule_ids)) != tuple(rule_ids):
            raise ValueError("source identity profile rules must be stably ordered")
        return self


class ExtractionMethod(StrEnum):
    SOURCE_NATIVE = "source_native"
    GENERIC = "generic"


class SourceIdentityAnnotation(Contract):
    namespace: NonEmpty
    value: NonEmpty
    surface: NonEmpty
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]

    @model_validator(mode="after")
    def valid_span(self) -> SourceIdentityAnnotation:
        if self.end <= self.start:
            raise ValueError("source identity annotation end must be after start")
        return self


class GenericMentionProposal(Contract):
    mention: Mention
    candidate_kinds: Annotated[tuple[ObjectKind, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def stable_kinds(self) -> GenericMentionProposal:
        if len(set(self.candidate_kinds)) != len(self.candidate_kinds):
            raise ValueError("generic mention candidate kinds must be unique")
        if tuple(sorted(self.candidate_kinds, key=lambda item: item.value)) != self.candidate_kinds:
            raise ValueError("generic mention candidate kinds must be stably ordered")
        return self


class ExtractionDiagnosticCode(StrEnum):
    MALFORMED_NATIVE_ANNOTATIONS = "malformed_native_annotations"
    NATIVE_ANNOTATION_SPAN_REJECTED = "native_annotation_span_rejected"
    DUPLICATE_OBSERVATION_DROPPED = "duplicate_observation_dropped"
    OVERLAPPING_GENERIC_DROPPED = "overlapping_generic_dropped"
    OVERLAPPING_NATIVE_PRESERVED = "overlapping_native_preserved"


class ExtractionDiagnostic(Contract):
    code: ExtractionDiagnosticCode
    source_rule_id: NonEmpty | None = None
    start: Annotated[int, Field(ge=0)] | None = None
    end: Annotated[int, Field(gt=0)] | None = None

    @model_validator(mode="after")
    def valid_optional_span(self) -> ExtractionDiagnostic:
        if (self.start is None) != (self.end is None):
            raise ValueError("extraction diagnostic span must be complete")
        if self.start is not None and self.end is not None and self.end <= self.start:
            raise ValueError("extraction diagnostic end must be after start")
        return self


class MentionObservationInput(Contract):
    mention: Mention
    extraction_method: ExtractionMethod
    extractor_id: NonEmpty
    extractor_version: NonEmpty
    candidate_kinds: Annotated[tuple[ObjectKind, ...], Field(min_length=1)]
    native_reference: SourceReferenceInput | None = None
    source_rule_id: NonEmpty | None = None
    source_annotation_digest: Digest | None = None

    @model_validator(mode="after")
    def valid_observation_input(self) -> MentionObservationInput:
        if len(set(self.candidate_kinds)) != len(self.candidate_kinds):
            raise ValueError("mention candidate kinds must be unique")
        if tuple(sorted(self.candidate_kinds, key=lambda item: item.value)) != self.candidate_kinds:
            raise ValueError("mention candidate kinds must be stably ordered")
        native_values = (
            self.native_reference,
            self.source_rule_id,
            self.source_annotation_digest,
        )
        if self.extraction_method == ExtractionMethod.SOURCE_NATIVE:
            if any(value is None for value in native_values):
                raise ValueError("source-native observations require reference, rule and digest")
            if not re.fullmatch(r"[a-f0-9]{64}", self.source_annotation_digest or ""):
                raise ValueError("source annotation digest must be lowercase SHA-256")
        elif any(value is not None for value in native_values):
            raise ValueError("generic observations cannot claim source-native authority")
        return self


class RecordExtractionRequest(Contract):
    tenant_id: TenantId
    evidence_id: EvidenceId
    source_profile_id: NonEmpty
    source_profile_version: Annotated[int, Field(ge=1)]
    pipeline_version: NonEmpty
    configuration_digest: Digest
    principal: PrincipalContext
    observations: Annotated[tuple[MentionObservationInput, ...], Field(max_length=256)] = ()
    diagnostics: Annotated[tuple[ExtractionDiagnostic, ...], Field(max_length=64)] = ()

    @model_validator(mode="after")
    def valid_request(self) -> RecordExtractionRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("extraction Principal and request tenant must match")
        if len(set(self.observations)) != len(self.observations):
            raise ValueError("an extraction request cannot repeat an observation")
        return self


class ExtractEvidenceRequest(Contract):
    tenant_id: TenantId
    evidence_id: EvidenceId
    source_profile_id: NonEmpty
    source_profile_version: Annotated[int, Field(ge=1)]
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> ExtractEvidenceRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("extraction Principal and request tenant must match")
        return self


class BindMentionObservationRequest(Contract):
    tenant_id: TenantId
    observation_id: NonEmpty
    resolver_version: NonEmpty
    resolver_configuration_digest: Digest
    principal: PrincipalContext
    expected_current_binding_id: str | None = None

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> BindMentionObservationRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("binding Principal and request tenant must match")
        return self


class GenerateCandidatesRequest(Contract):
    tenant_id: TenantId
    observation_id: NonEmpty
    principal: PrincipalContext
    top_k: Annotated[int, Field(ge=1, le=100)] = 5
    object_scan_limit: Annotated[int, Field(ge=1, le=10_000)] = 256

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> GenerateCandidatesRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("candidate Principal and request tenant must match")
        return self


class CandidateGeneratorKind(StrEnum):
    EXACT_SOURCE_REFERENCE = "exact_source_reference"
    EXACT_CANONICAL_NAME = "exact_canonical_name"
    EXACT_APPROVED_ALIAS = "exact_approved_alias"
    TOKEN_LEXICAL = "token_lexical"
    FUZZY_STRING = "fuzzy_string"
    EMBEDDING_SIMILARITY = "embedding_similarity"
    INITIAL_SURNAME = "initial_surname"
    INITIALS_ABBREVIATION = "initials_abbreviation"
    REVIEWER_MUST_LINK = "reviewer_must_link"


class CandidateHardConflictCode(StrEnum):
    AUTHORITATIVE_IDENTIFIER_KIND_CONFLICT = "authoritative_identifier_kind_conflict"
    AUTHORITATIVE_IDENTIFIER_SURFACE_DISAGREEMENT = "authoritative_identifier_surface_disagreement"
    EXACT_CANDIDATE_OUTPUT_TRUNCATED = "exact_candidate_output_truncated"
    REVIEWER_CANNOT_LINK = "reviewer_cannot_link"
    REVIEWER_CONSTRAINT_CONFLICT = "reviewer_constraint_conflict"


class CandidateFilterKind(StrEnum):
    AUTHORITATIVE_CONFLICT_CHECK = "authoritative_conflict_check"
    OBJECT_KIND_COMPATIBILITY = "object_kind_compatibility"
    TENANT_SCOPE = "tenant_scope"
    REVIEWER_CONSTRAINT = "reviewer_constraint"


class CandidateHardConflict(Contract):
    code: CandidateHardConflictCode
    object_id: ObjectId | None = None
    detail: NonEmpty


class CandidateGeneratorEvidence(Contract):
    generator_kind: CandidateGeneratorKind
    generator_version: NonEmpty
    raw_score_ppm: Ppm
    matched_identity_ids: tuple[NonEmpty, ...] = ()
    matched_values: tuple[NonEmpty, ...] = ()
    supporting_evidence_ids: tuple[EvidenceId, ...] = ()

    @model_validator(mode="after")
    def stable_provenance(self) -> CandidateGeneratorEvidence:
        for values, label in (
            (self.matched_identity_ids, "identity IDs"),
            (self.matched_values, "matched values"),
            (self.supporting_evidence_ids, "supporting Evidence IDs"),
        ):
            if len(set(values)) != len(values):
                raise ValueError(f"candidate generator {label} must be unique")
            if tuple(sorted(values, key=str)) != values:
                raise ValueError(f"candidate generator {label} must be stably ordered")
        return self


class CandidateEvidence(Contract):
    object_id: ObjectId
    object_kind: ObjectKind
    canonical_name: NonEmpty
    object_created_registry_version: Annotated[int, Field(ge=1)]
    rank: Annotated[int, Field(ge=1)]
    generator_evidence: Annotated[tuple[CandidateGeneratorEvidence, ...], Field(min_length=1)]
    passed_filters: Annotated[tuple[CandidateFilterKind, ...], Field(min_length=1)]
    hard_conflicts: tuple[CandidateHardConflict, ...] = ()

    @model_validator(mode="after")
    def stable_candidate_evidence(self) -> CandidateEvidence:
        kinds = tuple(item.generator_kind for item in self.generator_evidence)
        if len(set(kinds)) != len(kinds):
            raise ValueError("candidate generator kinds must be unique")
        if tuple(sorted(kinds, key=lambda item: item.value)) != kinds:
            raise ValueError("candidate generator evidence must be stably ordered")
        if len(set(self.passed_filters)) != len(self.passed_filters):
            raise ValueError("candidate passed filters must be unique")
        if tuple(sorted(self.passed_filters, key=lambda item: item.value)) != (self.passed_filters):
            raise ValueError("candidate passed filters must be stably ordered")
        conflict_keys = tuple(
            (item.code.value, "" if item.object_id is None else str(item.object_id), item.detail)
            for item in self.hard_conflicts
        )
        if len(set(conflict_keys)) != len(conflict_keys):
            raise ValueError("candidate hard conflicts must be unique")
        if tuple(sorted(conflict_keys)) != conflict_keys:
            raise ValueError("candidate hard conflicts must be stably ordered")
        return self


class RecordCandidateSetRequest(Contract):
    tenant_id: TenantId
    observation_id: NonEmpty
    generator_version: NonEmpty
    normalizer_version: NonEmpty
    configuration_digest: Digest
    identity_snapshot_digest: Digest
    object_registry_version: Annotated[int, Field(ge=0)]
    binding_cutoff: Annotated[int, Field(ge=0)]
    object_scan_limit: Annotated[int, Field(ge=1, le=10_000)]
    object_scan_truncated: bool
    top_k: Annotated[int, Field(ge=1, le=100)]
    candidates: Annotated[tuple[CandidateEvidence, ...], Field(max_length=100)] = ()
    hard_conflicts: tuple[CandidateHardConflict, ...] = ()
    principal: PrincipalContext

    @model_validator(mode="after")
    def valid_candidate_set_request(self) -> RecordCandidateSetRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("candidate Principal and request tenant must match")
        if len(self.candidates) > self.top_k:
            raise ValueError("candidate set exceeds its top-K output bound")
        if tuple(item.rank for item in self.candidates) != tuple(
            range(1, len(self.candidates) + 1)
        ):
            raise ValueError("candidate ranks must be contiguous")
        object_ids = tuple(item.object_id for item in self.candidates)
        if len(set(object_ids)) != len(object_ids):
            raise ValueError("candidate Object IDs must be unique")
        if any(
            item.object_created_registry_version > self.object_registry_version
            for item in self.candidates
        ):
            raise ValueError("candidate Object was created after the frozen registry cutoff")
        if any(
            feature.generator_version != self.generator_version
            for item in self.candidates
            for feature in item.generator_evidence
        ):
            raise ValueError("candidate feature uses a different generator version")
        conflict_keys = tuple(
            (item.code.value, "" if item.object_id is None else str(item.object_id), item.detail)
            for item in self.hard_conflicts
        )
        if len(set(conflict_keys)) != len(conflict_keys):
            raise ValueError("candidate-set hard conflicts must be unique")
        if tuple(sorted(conflict_keys)) != conflict_keys:
            raise ValueError("candidate-set hard conflicts must be stably ordered")
        return self


class CandidateSet(Contract):
    candidate_set_id: CandidateSetId
    tenant_id: TenantId
    evidence_id: EvidenceId
    extraction_id: ExtractionId
    observation_id: MentionObservationId
    command_id: NonEmpty
    request_digest: Digest
    generator_version: NonEmpty
    normalizer_version: NonEmpty
    configuration_digest: Digest
    identity_snapshot_digest: Digest
    candidate_set_digest: Digest
    object_registry_version: Annotated[int, Field(ge=0)]
    binding_cutoff: Annotated[int, Field(ge=0)]
    object_scan_limit: Annotated[int, Field(ge=1, le=10_000)]
    object_scan_truncated: bool
    top_k: Annotated[int, Field(ge=1, le=100)]
    candidates: Annotated[tuple[CandidateEvidence, ...], Field(max_length=100)] = ()
    hard_conflicts: tuple[CandidateHardConflict, ...] = ()
    principal_id: PrincipalId
    principal_compartments: frozenset[str]
    access_policy_version: Annotated[int, Field(ge=1)]
    recorded_at: datetime

    @field_serializer("principal_compartments", when_used="json")
    def serialize_candidate_principal_compartments(
        self, principal_compartments: frozenset[str]
    ) -> tuple[str, ...]:
        return tuple(sorted(principal_compartments))

    @model_validator(mode="after")
    def valid_candidate_set(self) -> CandidateSet:
        RecordCandidateSetRequest(
            tenant_id=self.tenant_id,
            observation_id=str(self.observation_id),
            generator_version=self.generator_version,
            normalizer_version=self.normalizer_version,
            configuration_digest=self.configuration_digest,
            identity_snapshot_digest=self.identity_snapshot_digest,
            object_registry_version=self.object_registry_version,
            binding_cutoff=self.binding_cutoff,
            object_scan_limit=self.object_scan_limit,
            object_scan_truncated=self.object_scan_truncated,
            top_k=self.top_k,
            candidates=self.candidates,
            hard_conflicts=self.hard_conflicts,
            principal=PrincipalContext(
                tenant_id=self.tenant_id,
                principal_id=self.principal_id,
                compartments=self.principal_compartments,
                policy_version=self.access_policy_version,
            ),
        )
        return self


class ContextualFeatureKind(StrEnum):
    CANONICAL_TOKEN_COVERAGE = "canonical_token_coverage"
    GENERATOR_AGREEMENT = "generator_agreement"
    GENERATOR_STRENGTH = "generator_strength"
    HARD_CONFLICT = "hard_conflict"
    INDEPENDENT_CONTEXT_SUPPORT = "independent_context_support"
    NATIVE_EXTRACTION = "native_extraction"
    PRIOR_CONTEXT_OVERLAP = "prior_context_overlap"
    TYPE_SPECIFICITY = "type_specificity"


class ContextualFeatureContribution(Contract):
    feature_kind: ContextualFeatureKind
    feature_value_ppm: Ppm
    contribution_ppm: Annotated[int, Field(ge=-1_000_000, le=1_000_000)]
    explanation: NonEmpty
    supporting_evidence_ids: tuple[EvidenceId, ...] = ()

    @model_validator(mode="after")
    def stable_support(self) -> ContextualFeatureContribution:
        if len(set(self.supporting_evidence_ids)) != len(self.supporting_evidence_ids):
            raise ValueError("contextual feature supporting Evidence IDs must be unique")
        if tuple(sorted(self.supporting_evidence_ids, key=str)) != self.supporting_evidence_ids:
            raise ValueError("contextual feature supporting Evidence IDs must be stable")
        return self


class ContextualSupportEvidence(Contract):
    evidence_id: EvidenceId
    content: NonEmpty
    mention: Mention
    independence_key: NonEmpty

    @model_validator(mode="after")
    def mention_matches_content(self) -> ContextualSupportEvidence:
        if (
            self.mention.end > len(self.content)
            or self.content[self.mention.start : self.mention.end] != self.mention.text
        ):
            raise ValueError("contextual support mention must match its Evidence content")
        return self


class CalibrationBucketObservation(Contract):
    lower_raw_score_ppm: Ppm
    upper_raw_score_ppm: Ppm
    sample_count: Annotated[int, Field(ge=1)]
    positive_count: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def valid_bucket(self) -> CalibrationBucketObservation:
        if self.upper_raw_score_ppm < self.lower_raw_score_ppm:
            raise ValueError("calibration bucket upper score must not precede lower score")
        if self.positive_count > self.sample_count:
            raise ValueError("calibration positives cannot exceed samples")
        return self


class ContextualCalibrationBand(Contract):
    band_id: NonEmpty
    lower_raw_score_ppm: Ppm
    upper_raw_score_ppm: Ppm
    match_probability_ppm: Ppm
    sample_count: Annotated[int, Field(ge=1)]
    positive_count: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def valid_band(self) -> ContextualCalibrationBand:
        if self.upper_raw_score_ppm < self.lower_raw_score_ppm:
            raise ValueError("calibration band upper score must not precede lower score")
        if self.positive_count > self.sample_count:
            raise ValueError("calibration positives cannot exceed samples")
        expected = self.positive_count * 1_000_000 // self.sample_count
        if self.match_probability_ppm != expected:
            raise ValueError("calibration probability must equal its empirical rate")
        return self


class ContextualCalibrationModel(Contract):
    calibration_id: NonEmpty
    calibration_version: NonEmpty
    scorer_version: NonEmpty
    scorer_configuration_digest: Digest
    training_digest: Digest
    training_sample_count: Annotated[int, Field(ge=1)]
    bands: Annotated[tuple[ContextualCalibrationBand, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def valid_calibration(self) -> ContextualCalibrationModel:
        if self.bands[0].lower_raw_score_ppm != 0:
            raise ValueError("calibration bands must start at zero")
        if self.bands[-1].upper_raw_score_ppm != 1_000_000:
            raise ValueError("calibration bands must end at one million")
        for previous, current in pairwise(self.bands):
            if current.lower_raw_score_ppm != previous.upper_raw_score_ppm + 1:
                raise ValueError("calibration bands must be contiguous")
            if current.match_probability_ppm < previous.match_probability_ppm:
                raise ValueError("calibration probabilities must be monotonic")
        if sum(item.sample_count for item in self.bands) != self.training_sample_count:
            raise ValueError("calibration sample count must equal its bands")
        if len({item.band_id for item in self.bands}) != len(self.bands):
            raise ValueError("calibration band IDs must be unique")
        return self


class ContextualPolicyRule(Contract):
    source_profile_id: NonEmpty
    object_kind: ObjectKind
    link_threshold_ppm: Ppm
    minimum_margin_ppm: Ppm
    review_threshold_ppm: Ppm

    @model_validator(mode="after")
    def valid_thresholds(self) -> ContextualPolicyRule:
        if self.review_threshold_ppm > self.link_threshold_ppm:
            raise ValueError("review threshold cannot exceed link threshold")
        return self


class ContextualPolicy(Contract):
    policy_id: NonEmpty
    policy_version: NonEmpty
    rules: Annotated[tuple[ContextualPolicyRule, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def stable_rules(self) -> ContextualPolicy:
        keys = tuple((item.source_profile_id, item.object_kind.value) for item in self.rules)
        if len(set(keys)) != len(keys):
            raise ValueError("contextual policy source/kind rules must be unique")
        if tuple(sorted(keys)) != keys:
            raise ValueError("contextual policy rules must be stably ordered")
        return self


class ContextualActivationRule(Contract):
    source_profile_id: NonEmpty
    object_kind: ObjectKind
    resolver_version: NonEmpty
    scorer_id: NonEmpty
    scorer_version: NonEmpty
    scorer_configuration_digest: Digest
    calibration_id: NonEmpty
    calibration_version: NonEmpty
    calibration_digest: Digest
    policy_id: NonEmpty
    policy_version: NonEmpty
    policy_digest: Digest
    qualification_digest: Digest
    minimum_independent_support: Annotated[int, Field(ge=2, le=16)]
    minimum_context_overlap_ppm: Ppm


class ContextualActivationSet(Contract):
    activation_id: NonEmpty
    activation_version: NonEmpty
    rules: tuple[ContextualActivationRule, ...] = ()

    @model_validator(mode="after")
    def stable_rules(self) -> ContextualActivationSet:
        keys = tuple((item.source_profile_id, item.object_kind.value) for item in self.rules)
        if len(set(keys)) != len(keys):
            raise ValueError("contextual activation source/kind rules must be unique")
        if tuple(sorted(keys)) != keys:
            raise ValueError("contextual activation rules must be stably ordered")
        return self


class ContextualPairScore(Contract):
    object_id: ObjectId
    object_kind: ObjectKind
    candidate_rank: Annotated[int, Field(ge=1)]
    raw_score_ppm: Ppm
    match_probability_ppm: Ppm
    calibration_band_id: NonEmpty
    contributions: Annotated[tuple[ContextualFeatureContribution, ...], Field(min_length=1)]
    hard_conflicts: tuple[CandidateHardConflict, ...] = ()
    supporting_evidence_ids: tuple[EvidenceId, ...] = ()

    @model_validator(mode="after")
    def valid_pair_score(self) -> ContextualPairScore:
        kinds = tuple(item.feature_kind for item in self.contributions)
        if len(set(kinds)) != len(kinds):
            raise ValueError("contextual feature kinds must be unique")
        if tuple(sorted(kinds, key=lambda item: item.value)) != kinds:
            raise ValueError("contextual features must be stably ordered")
        total = sum(item.contribution_ppm for item in self.contributions)
        expected = max(0, min(1_000_000, total))
        if self.raw_score_ppm != expected:
            raise ValueError("raw contextual score must equal its clipped contributions")
        if self.hard_conflicts and self.raw_score_ppm != 0:
            raise ValueError("a hard-conflicted pair must score zero")
        support = tuple(
            sorted(
                {
                    evidence_id
                    for contribution in self.contributions
                    for evidence_id in contribution.supporting_evidence_ids
                },
                key=str,
            )
        )
        if self.supporting_evidence_ids != support:
            raise ValueError("pair supporting Evidence must equal feature provenance")
        return self


class ShadowResolutionDisposition(StrEnum):
    EXACT_LINKED = "exact_linked"
    CONTEXTUAL_LINK_RECOMMENDED = "contextual_link_recommended"
    REVIEW = "review"
    UNRESOLVED = "unresolved"
    REJECTED = "rejected"


class ShadowDecisionReason(StrEnum):
    AUTHORITATIVE_CONFLICT = "authoritative_conflict"
    BELOW_REVIEW_THRESHOLD = "below_review_threshold"
    CANDIDATES_REQUIRE_REVIEW = "candidates_require_review"
    EXACT_AMBIGUITY = "exact_ambiguity"
    EXACT_CANDIDATE_OUTPUT_TRUNCATED = "exact_candidate_output_truncated"
    MISSING_SOURCE_KIND_POLICY = "missing_source_kind_policy"
    NO_CANDIDATE = "no_candidate"
    QUALIFIED_SCORE_AND_MARGIN = "qualified_score_and_margin"
    SCORE_OR_MARGIN_REQUIRES_REVIEW = "score_or_margin_requires_review"
    SNAPSHOT_TRUNCATED = "snapshot_truncated"
    UNIQUE_EXACT_MATCH = "unique_exact_match"


class ShadowResolutionDecision(Contract):
    disposition: ShadowResolutionDisposition
    selected_object_id: ObjectId | None = None
    top_probability_ppm: Ppm | None = None
    runner_up_probability_ppm: Ppm | None = None
    margin_ppm: Ppm | None = None
    reason_codes: Annotated[tuple[ShadowDecisionReason, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def valid_decision(self) -> ShadowResolutionDecision:
        selecting = self.disposition in {
            ShadowResolutionDisposition.EXACT_LINKED,
            ShadowResolutionDisposition.CONTEXTUAL_LINK_RECOMMENDED,
        }
        if selecting != (self.selected_object_id is not None):
            raise ValueError("shadow disposition and selected Object disagree")
        score_values = (
            self.top_probability_ppm,
            self.runner_up_probability_ppm,
            self.margin_ppm,
        )
        if any(item is not None for item in score_values) and self.top_probability_ppm is None:
            raise ValueError("shadow score summary requires a top probability")
        if self.top_probability_ppm is not None:
            runner_up = self.runner_up_probability_ppm or 0
            if runner_up > self.top_probability_ppm:
                raise ValueError("runner-up probability cannot exceed the top probability")
            if self.margin_ppm != self.top_probability_ppm - runner_up:
                raise ValueError("shadow margin must equal top minus runner-up probability")
        if len(set(self.reason_codes)) != len(self.reason_codes):
            raise ValueError("shadow decision reasons must be unique")
        if tuple(sorted(self.reason_codes, key=lambda item: item.value)) != self.reason_codes:
            raise ValueError("shadow decision reasons must be stably ordered")
        return self


class ScoreCandidateSetRequest(Contract):
    tenant_id: TenantId
    candidate_set_id: CandidateSetId
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> ScoreCandidateSetRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("shadow-scoring Principal and request tenant must match")
        return self


class CommitContextualLinkRequest(Contract):
    tenant_id: TenantId
    shadow_receipt_id: ContextualShadowReceiptId
    expected_current_binding_id: NonEmpty | None = None
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> CommitContextualLinkRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("contextual commit Principal and request tenant must match")
        return self


class RecordContextualShadowRequest(Contract):
    tenant_id: TenantId
    candidate_set_id: CandidateSetId
    scorer_id: NonEmpty
    scorer_version: NonEmpty
    scorer_configuration_digest: Digest
    calibration_id: NonEmpty
    calibration_version: NonEmpty
    calibration_digest: Digest
    policy_id: NonEmpty
    policy_version: NonEmpty
    policy_digest: Digest
    pair_scores: Annotated[tuple[ContextualPairScore, ...], Field(max_length=100)] = ()
    exact_decision: ShadowResolutionDecision
    candidate_decision: ShadowResolutionDecision
    contextual_decision: ShadowResolutionDecision
    principal: PrincipalContext

    @model_validator(mode="after")
    def valid_shadow_request(self) -> RecordContextualShadowRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("shadow receipt Principal and request tenant must match")
        ranks = tuple(item.candidate_rank for item in self.pair_scores)
        if ranks != tuple(range(1, len(self.pair_scores) + 1)):
            raise ValueError("contextual pair-score ranks must be contiguous")
        object_ids = tuple(item.object_id for item in self.pair_scores)
        if len(set(object_ids)) != len(object_ids):
            raise ValueError("contextual pair-score Object IDs must be unique")
        return self


class ContextualShadowReceipt(Contract):
    shadow_receipt_id: ContextualShadowReceiptId
    tenant_id: TenantId
    evidence_id: EvidenceId
    extraction_id: ExtractionId
    observation_id: MentionObservationId
    candidate_set_id: CandidateSetId
    candidate_set_digest: Digest
    command_id: NonEmpty
    request_digest: Digest
    scorer_id: NonEmpty
    scorer_version: NonEmpty
    scorer_configuration_digest: Digest
    calibration_id: NonEmpty
    calibration_version: NonEmpty
    calibration_digest: Digest
    policy_id: NonEmpty
    policy_version: NonEmpty
    policy_digest: Digest
    pair_scores: Annotated[tuple[ContextualPairScore, ...], Field(max_length=100)] = ()
    exact_decision: ShadowResolutionDecision
    candidate_decision: ShadowResolutionDecision
    contextual_decision: ShadowResolutionDecision
    principal_id: PrincipalId
    principal_compartments: frozenset[str]
    access_policy_version: Annotated[int, Field(ge=1)]
    recorded_at: datetime

    @field_serializer("principal_compartments", when_used="json")
    def serialize_shadow_principal_compartments(
        self, principal_compartments: frozenset[str]
    ) -> tuple[str, ...]:
        return tuple(sorted(principal_compartments))


class OpenReviewCaseRequest(Contract):
    tenant_id: TenantId
    candidate_set_id: CandidateSetId
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> OpenReviewCaseRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("review Principal and request tenant must match")
        return self


class RecordReviewCaseRequest(Contract):
    tenant_id: TenantId
    candidate_set_id: CandidateSetId
    open_request_digest: Digest
    expected_current_binding_id: str | None = None
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> RecordReviewCaseRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("review Principal and request tenant must match")
        return self


class ReviewCase(Contract):
    review_case_id: ReviewCaseId
    tenant_id: TenantId
    candidate_set_id: CandidateSetId
    candidate_set_digest: Digest
    evidence_id: EvidenceId
    extraction_id: ExtractionId
    observation_id: MentionObservationId
    object_registry_version: Annotated[int, Field(ge=0)]
    binding_cutoff: Annotated[int, Field(ge=0)]
    expected_current_binding_id: str | None = None
    command_id: NonEmpty
    open_request_digest: Digest
    request_digest: Digest
    opened_by: PrincipalId
    opened_at: datetime


class ReviewDisposition(StrEnum):
    SELECT_CANDIDATE = "select_candidate"
    SELECT_EXISTING_OBJECT = "select_existing_object"
    LEAVE_UNRESOLVED = "leave_unresolved"
    REJECT_EXTRACTION = "reject_extraction"
    APPROVE_ALIAS = "approve_alias"
    REJECT_ALIAS = "reject_alias"
    RECOMMEND_PROVISIONAL = "recommend_provisional"
    APPROVE_PROVISIONAL_PROMOTION = "approve_provisional_promotion"
    APPROVE_PROVISIONAL_CONSOLIDATION = "approve_provisional_consolidation"


class DecideReviewCaseRequest(Contract):
    tenant_id: TenantId
    review_case_id: ReviewCaseId
    disposition: ReviewDisposition
    principal: PrincipalContext
    selected_object_id: ObjectId | None = None
    selected_provisional_identity_id: ProvisionalIdentityId | None = None
    alias_value: NonEmpty | None = None
    reviewer_note: NonEmpty | None = None

    @model_validator(mode="after")
    def valid_review_decision(self) -> DecideReviewCaseRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("review Principal and request tenant must match")
        selected_object = self.disposition in {
            ReviewDisposition.SELECT_CANDIDATE,
            ReviewDisposition.SELECT_EXISTING_OBJECT,
        }
        alias = self.disposition in {
            ReviewDisposition.APPROVE_ALIAS,
            ReviewDisposition.REJECT_ALIAS,
        }
        consolidation = self.disposition == ReviewDisposition.APPROVE_PROVISIONAL_CONSOLIDATION
        if (selected_object or alias) and self.selected_object_id is None:
            raise ValueError("review disposition and selected Object disagree")
        if not (selected_object or alias or consolidation) and self.selected_object_id is not None:
            raise ValueError("review disposition does not accept a selected Object")
        if consolidation:
            if (self.selected_object_id is None) == (self.selected_provisional_identity_id is None):
                raise ValueError(
                    "provisional consolidation requires exactly one canonical or provisional target"
                )
        elif self.selected_provisional_identity_id is not None:
            raise ValueError("only provisional consolidation accepts a provisional target")
        if alias != (self.alias_value is not None):
            raise ValueError("alias review disposition and alias value disagree")
        return self


class ReviewDecision(Contract):
    review_decision_id: ReviewDecisionId
    tenant_id: TenantId
    review_case_id: ReviewCaseId
    candidate_set_id: CandidateSetId
    candidate_set_digest: Digest
    disposition: ReviewDisposition
    selected_object_id: ObjectId | None = None
    selected_provisional_identity_id: ProvisionalIdentityId | None = None
    alias_value: str | None = None
    reviewer_note: str | None = None
    command_id: NonEmpty
    request_digest: Digest
    reviewed_by: PrincipalId
    reviewed_at: datetime


class ReviewEffectKind(StrEnum):
    NO_CANONICAL_EFFECT = "no_canonical_effect"
    STALE_PREDECESSOR = "stale_predecessor"
    BINDING = "binding"
    ALIAS = "alias"


class RecordReviewEffectRequest(Contract):
    tenant_id: TenantId
    review_decision_id: ReviewDecisionId
    effect_kind: ReviewEffectKind
    object_command_id: str | None = None
    object_result: ObjectCommandResult | None = None
    principal: PrincipalContext

    @model_validator(mode="after")
    def valid_effect(self) -> RecordReviewEffectRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("review effect Principal and request tenant must match")
        if self.effect_kind in {
            ReviewEffectKind.NO_CANONICAL_EFFECT,
            ReviewEffectKind.STALE_PREDECESSOR,
        }:
            if self.object_command_id is not None or self.object_result is not None:
                raise ValueError("noncanonical review effect cannot contain an Object command")
        elif self.object_command_id is None or self.object_result is None:
            raise ValueError("canonical review effect requires its Object command result")
        elif self.effect_kind == ReviewEffectKind.BINDING and not isinstance(
            self.object_result, BindingMutationResult
        ):
            raise ValueError("binding review effect requires a binding result")
        elif self.effect_kind == ReviewEffectKind.ALIAS and not isinstance(
            self.object_result, ObjectMutationResult
        ):
            raise ValueError("alias review effect requires an Object mutation result")
        return self


class ReviewEffect(Contract):
    review_effect_id: ReviewEffectId
    tenant_id: TenantId
    review_decision_id: ReviewDecisionId
    effect_kind: ReviewEffectKind
    object_command_id: str | None = None
    object_result: ObjectCommandResult | None = None
    request_digest: Digest
    recorded_at: datetime

    @model_validator(mode="after")
    def valid_effect(self) -> ReviewEffect:
        RecordReviewEffectRequest(
            tenant_id=self.tenant_id,
            review_decision_id=self.review_decision_id,
            effect_kind=self.effect_kind,
            object_command_id=self.object_command_id,
            object_result=self.object_result,
            principal=PrincipalContext(
                tenant_id=self.tenant_id,
                principal_id=PrincipalId("stored-review-effect"),
                compartments=frozenset(),
                policy_version=1,
            ),
        )
        return self


class ReviewDecisionOutcome(Contract):
    decision: ReviewDecision
    effect: ReviewEffect


class ReviewEffectRecoveryReport(Contract):
    tenant_id: TenantId
    completed_decision_ids: tuple[ReviewDecisionId, ...] = ()
    stale_decision_ids: tuple[ReviewDecisionId, ...] = ()

    @model_validator(mode="after")
    def stable_decisions(self) -> ReviewEffectRecoveryReport:
        combined = (*self.completed_decision_ids, *self.stale_decision_ids)
        if len(set(combined)) != len(combined):
            raise ValueError("review recovery decisions must be unique")
        return self


class SearchReviewObjectsRequest(Contract):
    tenant_id: TenantId
    review_case_id: ReviewCaseId
    query: NonEmpty
    principal: PrincipalContext
    limit: Annotated[int, Field(ge=1, le=50)] = 20

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> SearchReviewObjectsRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("review search Principal and request tenant must match")
        return self


class ReviewObjectSearchHit(Contract):
    object_id: ObjectId
    object_kind: ObjectKind
    canonical_name: NonEmpty
    aliases: tuple[NonEmpty, ...] = ()
    exact_match: bool


class ReviewObjectSearchResult(Contract):
    review_case_id: ReviewCaseId
    query: NonEmpty
    object_registry_version: Annotated[int, Field(ge=0)]
    truncated: bool
    hits: Annotated[tuple[ReviewObjectSearchHit, ...], Field(max_length=50)] = ()


class MentionExtractionResult(Contract):
    observations: Annotated[tuple[MentionObservationInput, ...], Field(max_length=256)] = ()
    diagnostics: Annotated[tuple[ExtractionDiagnostic, ...], Field(max_length=64)] = ()


class ExtractionDisposition(StrEnum):
    MENTIONS_OBSERVED = "mentions_observed"
    NO_MENTIONS = "no_mentions"


class MentionObservation(Contract):
    observation_id: MentionObservationId
    extraction_id: ExtractionId
    tenant_id: TenantId
    evidence_id: EvidenceId
    ordinal: Annotated[int, Field(ge=0)]
    mention: Mention
    extraction_method: ExtractionMethod
    extractor_id: NonEmpty
    extractor_version: NonEmpty
    candidate_kinds: Annotated[tuple[ObjectKind, ...], Field(min_length=1)]
    native_reference: SourceReferenceInput | None = None
    source_rule_id: NonEmpty | None = None
    source_annotation_digest: Digest | None = None
    source_profile_id: NonEmpty
    source_profile_version: Annotated[int, Field(ge=1)]
    source_profile_digest: Digest
    created_at: datetime

    @model_validator(mode="after")
    def valid_observation(self) -> MentionObservation:
        MentionObservationInput(
            mention=self.mention,
            extraction_method=self.extraction_method,
            extractor_id=self.extractor_id,
            extractor_version=self.extractor_version,
            candidate_kinds=self.candidate_kinds,
            native_reference=self.native_reference,
            source_rule_id=self.source_rule_id,
            source_annotation_digest=self.source_annotation_digest,
        )
        return self


class ExtractionReceipt(Contract):
    extraction_id: ExtractionId
    tenant_id: TenantId
    evidence_id: EvidenceId
    command_id: NonEmpty
    request_digest: Digest
    source_profile: SourceIdentityProfile
    source_profile_digest: Digest
    pipeline_version: NonEmpty
    configuration_digest: Digest
    principal_id: PrincipalId
    principal_compartments: frozenset[str]
    access_policy_version: Annotated[int, Field(ge=1)]
    disposition: ExtractionDisposition
    observations: tuple[MentionObservation, ...]
    diagnostics: Annotated[tuple[ExtractionDiagnostic, ...], Field(max_length=64)] = ()
    recorded_at: datetime

    @field_serializer("principal_compartments", when_used="json")
    def serialize_principal_compartments(
        self, principal_compartments: frozenset[str]
    ) -> tuple[str, ...]:
        return tuple(sorted(principal_compartments))

    @model_validator(mode="after")
    def disposition_matches_observations(self) -> ExtractionReceipt:
        expected = (
            ExtractionDisposition.MENTIONS_OBSERVED
            if self.observations
            else ExtractionDisposition.NO_MENTIONS
        )
        if self.disposition != expected:
            raise ValueError("extraction disposition disagrees with its observations")
        if any(item.extraction_id != self.extraction_id for item in self.observations):
            raise ValueError("extraction receipt contains an observation from another execution")
        if tuple(item.ordinal for item in self.observations) != tuple(
            range(len(self.observations))
        ):
            raise ValueError("extraction receipt observations must be in contiguous ordinal order")
        return self


class ProvisionalIdentityStatus(StrEnum):
    OPEN = "open"
    PROMOTED = "promoted"
    CONSOLIDATED = "consolidated"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ProvisionalMutationDisposition(StrEnum):
    FORMED = "formed"
    EXISTING = "existing"
    TRANSITIONED = "transitioned"


class ProvisionalObservationDisposition(StrEnum):
    RECORDED = "recorded"
    EXISTING = "existing"


class ProvisionalObservationRole(StrEnum):
    ORIGIN = "origin"
    SUPPORTING = "supporting"


class ProvisionalCandidateBasis(StrEnum):
    EXACT_PROPOSED_NAME = "exact_proposed_name"
    INITIALS_OR_HANDLE = "initials_or_handle"
    TOKEN_OVERLAP = "token_overlap"
    FUZZY_STRING = "fuzzy_string"


class ProvisionalResolutionKind(StrEnum):
    PROMOTE_NEW_OBJECT = "promote_new_object"
    CONSOLIDATE_CANONICAL_OBJECT = "consolidate_canonical_object"
    CONSOLIDATE_PROVISIONAL_IDENTITY = "consolidate_provisional_identity"


class PromotionAuthorizationBasis(StrEnum):
    QUALIFIED_NATIVE_IDENTIFIER = "qualified_native_identifier"
    QUALIFIED_INDEPENDENT_EVIDENCE = "qualified_independent_evidence"
    QUALIFIED_SEQUENTIAL_EVIDENCE = "qualified_sequential_evidence"
    REVIEWED = "reviewed"


class ProvisionalResolutionEffectKind(StrEnum):
    OBJECT_REGISTRATION = "object_registration"
    ALIAS = "alias"
    BINDING = "binding"


class ProvisionalPromotionRule(Contract):
    source_profile_id: NonEmpty
    object_kind: ObjectKind
    reviewed_promotion_allowed: bool
    single_verified_identifier_allowed: bool
    independent_evidence_allowed: bool = True
    minimum_independent_source_items: Annotated[int, Field(ge=2, le=64)] = 3
    minimum_source_instances: Annotated[int, Field(ge=2, le=64)] = 2


class ProvisionalPromotionPolicy(Contract):
    policy_id: NonEmpty
    policy_version: NonEmpty
    qualification_digest: Digest
    rules: Annotated[tuple[ProvisionalPromotionRule, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def stable_rules(self) -> ProvisionalPromotionPolicy:
        keys = tuple((item.source_profile_id, item.object_kind.value) for item in self.rules)
        if len(set(keys)) != len(keys):
            raise ValueError("provisional promotion policy rules must be unique")
        if tuple(sorted(keys)) != keys:
            raise ValueError("provisional promotion policy rules must be stably ordered")
        return self


class ProvisionalFormationRule(Contract):
    source_profile_id: NonEmpty
    object_kind: ObjectKind
    allowed_extraction_methods: Annotated[tuple[ExtractionMethod, ...], Field(min_length=1)]
    name_validator_id: NonEmpty
    minimum_name_characters: Annotated[int, Field(ge=1, le=120)]
    maximum_name_characters: Annotated[int, Field(ge=1, le=120)]
    maximum_candidate_probability_ppm: Ppm

    @model_validator(mode="after")
    def valid_rule(self) -> ProvisionalFormationRule:
        if self.minimum_name_characters > self.maximum_name_characters:
            raise ValueError("provisional name minimum cannot exceed maximum")
        if len(set(self.allowed_extraction_methods)) != len(self.allowed_extraction_methods):
            raise ValueError("provisional extraction methods must be unique")
        if tuple(sorted(self.allowed_extraction_methods, key=lambda item: item.value)) != (
            self.allowed_extraction_methods
        ):
            raise ValueError("provisional extraction methods must be stably ordered")
        return self


class ProvisionalFormationPolicy(Contract):
    policy_id: NonEmpty
    policy_version: NonEmpty
    qualification_digest: Digest
    scorer_id: NonEmpty
    scorer_version: NonEmpty
    scorer_configuration_digest: Digest
    calibration_id: NonEmpty
    calibration_version: NonEmpty
    calibration_digest: Digest
    contextual_policy_id: NonEmpty
    contextual_policy_version: NonEmpty
    contextual_policy_digest: Digest
    rules: Annotated[tuple[ProvisionalFormationRule, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def stable_rules(self) -> ProvisionalFormationPolicy:
        keys = tuple((item.source_profile_id, item.object_kind.value) for item in self.rules)
        if len(set(keys)) != len(keys):
            raise ValueError("provisional policy source/kind rules must be unique")
        if tuple(sorted(keys)) != keys:
            raise ValueError("provisional policy rules must be stably ordered")
        return self


class FormProvisionalIdentityRequest(Contract):
    tenant_id: TenantId
    shadow_receipt_id: ContextualShadowReceiptId
    adjudicated_kind: ObjectKind | None = None
    ambiguity_case_id: AmbiguityCaseId | None = None
    ambiguity_attempt_id: AmbiguityAttemptId | None = None
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> FormProvisionalIdentityRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("provisional formation Principal and request tenant must match")
        values = (self.adjudicated_kind, self.ambiguity_case_id, self.ambiguity_attempt_id)
        if any(value is not None for value in values) and not all(
            value is not None for value in values
        ):
            raise ValueError("adjudicated formation requires kind, case, and attempt provenance")
        return self


class RecordProvisionalIdentityRequest(Contract):
    tenant_id: TenantId
    shadow_receipt_id: ContextualShadowReceiptId
    candidate_set_id: CandidateSetId
    candidate_set_digest: Digest
    evidence_id: EvidenceId
    extraction_id: ExtractionId
    observation_id: MentionObservationId
    candidate_kind: ObjectKind
    proposed_name: NonEmpty
    normalized_name: NonEmpty
    source_profile_id: NonEmpty
    source_profile_version: Annotated[int, Field(ge=1)]
    source_profile_digest: Digest
    formation_policy_id: NonEmpty
    formation_policy_version: NonEmpty
    formation_policy_digest: Digest
    qualification_digest: Digest
    origin_independence_key: NonEmpty
    ambiguity_case_id: AmbiguityCaseId | None = None
    ambiguity_attempt_id: AmbiguityAttemptId | None = None
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> RecordProvisionalIdentityRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("provisional record Principal and request tenant must match")
        if (self.ambiguity_case_id is None) != (self.ambiguity_attempt_id is None):
            raise ValueError("formation ambiguity provenance must be supplied together")
        return self


class ProvisionalIdentity(Contract):
    provisional_identity_id: ProvisionalIdentityId
    tenant_id: TenantId
    shadow_receipt_id: ContextualShadowReceiptId
    candidate_set_id: CandidateSetId
    candidate_set_digest: Digest
    evidence_id: EvidenceId
    extraction_id: ExtractionId
    observation_id: MentionObservationId
    candidate_kind: ObjectKind
    proposed_name: NonEmpty
    normalized_name: NonEmpty
    source_profile_id: NonEmpty
    source_profile_version: Annotated[int, Field(ge=1)]
    source_profile_digest: Digest
    formation_policy_id: NonEmpty
    formation_policy_version: NonEmpty
    formation_policy_digest: Digest
    qualification_digest: Digest
    ambiguity_case_id: AmbiguityCaseId | None = None
    ambiguity_attempt_id: AmbiguityAttemptId | None = None
    current_decision_id: ProvisionalDecisionId
    decision_version: Annotated[int, Field(ge=1)]
    status: ProvisionalIdentityStatus
    status_reason: NonEmpty
    canonical_object_id: ObjectId | None = None
    target_provisional_identity_id: ProvisionalIdentityId | None = None
    resolution_operation_id: NonEmpty | None = None
    command_id: NonEmpty
    request_digest: Digest
    principal_id: PrincipalId
    principal_compartments: frozenset[str]
    access_policy_version: Annotated[int, Field(ge=1)]
    created_at: datetime
    status_changed_at: datetime

    @field_serializer("principal_compartments", when_used="json")
    def serialize_provisional_principal_compartments(
        self, principal_compartments: frozenset[str]
    ) -> tuple[str, ...]:
        return tuple(sorted(principal_compartments))

    @model_validator(mode="after")
    def terminal_target_matches_status(self) -> ProvisionalIdentity:
        if self.status == ProvisionalIdentityStatus.PROMOTED:
            if self.canonical_object_id is None or self.target_provisional_identity_id is not None:
                raise ValueError("promoted provisional requires one canonical Object")
            if self.resolution_operation_id is None:
                raise ValueError("promoted provisional requires its resolution operation")
        elif self.status == ProvisionalIdentityStatus.CONSOLIDATED:
            if (self.canonical_object_id is None) == (self.target_provisional_identity_id is None):
                raise ValueError("consolidated provisional requires exactly one target")
            if self.resolution_operation_id is None:
                raise ValueError("consolidated provisional requires its resolution operation")
        elif any(
            value is not None
            for value in (
                self.canonical_object_id,
                self.target_provisional_identity_id,
                self.resolution_operation_id,
            )
        ):
            raise ValueError("non-resolution provisional status cannot carry a target")
        return self


class ProvisionalMutationResult(Contract):
    provisional_identity: ProvisionalIdentity
    disposition: ProvisionalMutationDisposition


class ObserveProvisionalIdentityRequest(Contract):
    tenant_id: TenantId
    provisional_identity_id: ProvisionalIdentityId
    observation_id: MentionObservationId
    ambiguity_case_id: AmbiguityCaseId | None = None
    ambiguity_attempt_id: AmbiguityAttemptId | None = None
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> ObserveProvisionalIdentityRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("provisional observation Principal and request tenant must match")
        if (self.ambiguity_case_id is None) != (self.ambiguity_attempt_id is None):
            raise ValueError("ambiguity case and attempt provenance must be supplied together")
        return self


class RecordProvisionalObservationRequest(Contract):
    tenant_id: TenantId
    provisional_identity_id: ProvisionalIdentityId
    observation_id: MentionObservationId
    evidence_id: EvidenceId
    extraction_id: ExtractionId
    independence_key: NonEmpty
    ambiguity_case_id: AmbiguityCaseId | None = None
    ambiguity_attempt_id: AmbiguityAttemptId | None = None
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> RecordProvisionalObservationRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("provisional observation record and Principal tenant must match")
        if (self.ambiguity_case_id is None) != (self.ambiguity_attempt_id is None):
            raise ValueError("ambiguity case and attempt provenance must be supplied together")
        return self


class ProvisionalObservation(Contract):
    provisional_observation_id: ProvisionalObservationId
    tenant_id: TenantId
    provisional_identity_id: ProvisionalIdentityId
    observation_id: MentionObservationId
    evidence_id: EvidenceId
    extraction_id: ExtractionId
    role: ProvisionalObservationRole
    independence_key: NonEmpty
    ambiguity_case_id: AmbiguityCaseId | None = None
    ambiguity_attempt_id: AmbiguityAttemptId | None = None
    command_id: NonEmpty
    request_digest: Digest
    recorded_at: datetime


class ProvisionalObservationResult(Contract):
    observation: ProvisionalObservation
    disposition: ProvisionalObservationDisposition


class ProvisionalTerminalStatus(StrEnum):
    REJECTED = "rejected"
    EXPIRED = "expired"


class PromotionEvidenceSummary(Contract):
    provisional_identity_id: ProvisionalIdentityId
    evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=64)]
    independent_source_item_count: Annotated[int, Field(ge=1, le=64)]
    source_instance_count: Annotated[int, Field(ge=1, le=64)]
    verified_source_references: Annotated[
        tuple[SourceReferenceInput, ...], Field(max_length=64)
    ] = ()
    qualified_for_automatic_promotion: bool
    authorization_basis: PromotionAuthorizationBasis | None = None
    qualification_reason: NonEmpty

    @model_validator(mode="after")
    def stable_bounded_evidence(self) -> PromotionEvidenceSummary:
        if tuple(sorted(set(self.evidence_ids), key=str)) != self.evidence_ids:
            raise ValueError("promotion Evidence IDs must be unique and stably ordered")
        if self.independent_source_item_count > len(self.evidence_ids):
            raise ValueError("independent source-item count cannot exceed Evidence count")
        reference_keys = tuple(
            (
                str(item.source_instance_id),
                item.namespace,
                item.value,
            )
            for item in self.verified_source_references
        )
        if tuple(sorted(set(reference_keys))) != reference_keys:
            raise ValueError("promotion source references must be unique and stably ordered")
        if self.qualified_for_automatic_promotion != (self.authorization_basis is not None):
            raise ValueError("automatic promotion qualification requires its authorization basis")
        if (
            self.authorization_basis == PromotionAuthorizationBasis.QUALIFIED_NATIVE_IDENTIFIER
            and len(reference_keys) != 1
        ):
            raise ValueError("native promotion requires exactly one verified source reference")
        if self.source_instance_count > self.independent_source_item_count:
            raise ValueError("source-instance count cannot exceed independent source-item count")
        return self


class EvaluateProvisionalPromotionRequest(Contract):
    tenant_id: TenantId
    provisional_identity_id: ProvisionalIdentityId
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> EvaluateProvisionalPromotionRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("promotion evaluation Principal and request tenant must match")
        return self


class PromoteProvisionalIdentityRequest(Contract):
    tenant_id: TenantId
    provisional_identity_id: ProvisionalIdentityId
    expected_current_decision_id: ProvisionalDecisionId
    principal: PrincipalContext
    review_decision_id: ReviewDecisionId | None = None
    target_object_id: ObjectId | None = None
    promotion_assessment_id: NonEmpty | None = None
    promotion_assessment_digest: Digest | None = None

    @model_validator(mode="after")
    def valid_promotion(self) -> PromoteProvisionalIdentityRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("promotion Principal and request tenant must match")
        if self.target_object_id is not None and self.review_decision_id is None:
            raise ValueError("canonical consolidation requires reviewed authorization")
        if (self.promotion_assessment_id is None) != (self.promotion_assessment_digest is None):
            raise ValueError("promotion assessment ID and digest must be supplied together")
        if self.review_decision_id is not None and self.promotion_assessment_id is not None:
            raise ValueError("reviewed promotion cannot claim CSEP authority")
        return self


class ConsolidateProvisionalIdentitiesRequest(Contract):
    tenant_id: TenantId
    provisional_identity_ids: Annotated[
        tuple[ProvisionalIdentityId, ...], Field(min_length=2, max_length=2)
    ]
    expected_current_decision_ids: Annotated[
        tuple[ProvisionalDecisionId, ...], Field(min_length=2, max_length=2)
    ]
    review_decision_id: ReviewDecisionId
    principal: PrincipalContext

    @model_validator(mode="after")
    def valid_consolidation(self) -> ConsolidateProvisionalIdentitiesRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("consolidation Principal and request tenant must match")
        if len(set(self.provisional_identity_ids)) != 2:
            raise ValueError("provisional consolidation requires two distinct identities")
        if tuple(sorted(self.provisional_identity_ids, key=str)) != (self.provisional_identity_ids):
            raise ValueError("provisional consolidation identities must be stably ordered")
        return self


class ResolutionState(StrEnum):
    RESOLVED = "resolved"
    AMBIGUOUS = "ambiguous"


class AmbiguityReason(StrEnum):
    NO_QUALIFIED_CANDIDATE = "no_qualified_candidate"
    CANDIDATE_TIE = "candidate_tie"
    HARD_CONFLICT = "hard_conflict"
    INCOMPLETE_CANDIDATE_SEARCH = "incomplete_candidate_search"
    BELOW_RESOLUTION_THRESHOLD = "below_resolution_threshold"
    INVALID_LLM_OUTPUT = "invalid_llm_output"
    LLM_AMBIGUOUS = "llm_ambiguous"
    LLM_CONFLICT = "llm_conflict"


class LLMEntityCandidateAuthority(StrEnum):
    CANONICAL_OBJECT = "canonical_object"
    PROVISIONAL_IDENTITY = "provisional_identity"


class LLMEntityCandidate(Contract):
    local_candidate_id: NonEmpty
    authority: LLMEntityCandidateAuthority
    object_kind: ObjectKind
    display_name: NonEmpty
    evidence_reasons: Annotated[tuple[NonEmpty, ...], Field(max_length=16)] = ()

    @model_validator(mode="after")
    def stable_reasons(self) -> LLMEntityCandidate:
        if tuple(sorted(set(self.evidence_reasons))) != self.evidence_reasons:
            raise ValueError("LLM candidate reasons must be unique and stably ordered")
        return self


class AmbiguityCandidateReference(Contract):
    local_candidate_id: NonEmpty
    authority: LLMEntityCandidateAuthority
    object_kind: ObjectKind
    object_id: ObjectId | None = None
    provisional_identity_id: ProvisionalIdentityId | None = None

    @model_validator(mode="after")
    def exactly_one_target(self) -> AmbiguityCandidateReference:
        canonical = self.object_id is not None
        provisional = self.provisional_identity_id is not None
        if canonical == provisional:
            raise ValueError("ambiguity candidate reference requires exactly one target")
        if canonical != (self.authority == LLMEntityCandidateAuthority.CANONICAL_OBJECT):
            raise ValueError("ambiguity candidate authority and target disagree")
        return self


class LLMEntityResolutionRequest(Contract):
    ambiguity_case_id: AmbiguityCaseId
    mention_text: NonEmpty
    local_context: NonEmpty
    candidate_kinds: Annotated[tuple[ObjectKind, ...], Field(min_length=1)]
    candidates: Annotated[tuple[LLMEntityCandidate, ...], Field(max_length=100)] = ()

    @model_validator(mode="after")
    def stable_local_candidates(self) -> LLMEntityResolutionRequest:
        if tuple(sorted(set(self.candidate_kinds), key=lambda item: item.value)) != (
            self.candidate_kinds
        ):
            raise ValueError("LLM request kinds must be unique and stably ordered")
        local_ids = tuple(item.local_candidate_id for item in self.candidates)
        if len(set(local_ids)) != len(local_ids):
            raise ValueError("LLM request local candidate IDs must be unique")
        if tuple(sorted(local_ids)) != local_ids:
            raise ValueError("LLM request candidates must be stably ordered")
        if any(item.object_kind not in self.candidate_kinds for item in self.candidates):
            raise ValueError("LLM candidate kind is outside the mention kinds")
        return self


class LLMEntityResolutionCategory(StrEnum):
    EXISTING_OBJECT = "existing_object"
    SAME_PROVISIONAL = "same_provisional"
    NEW_IDENTITY = "new_identity"
    AMBIGUOUS = "ambiguous"
    CONFLICT = "conflict"


class LLMEntityResolutionOutput(Contract):
    category: LLMEntityResolutionCategory
    selected_local_candidate_id: NonEmpty | None = None
    possible_kinds: Annotated[tuple[ObjectKind, ...], Field(min_length=1)]
    rationale: NonEmpty

    @model_validator(mode="after")
    def valid_selection(self) -> LLMEntityResolutionOutput:
        selects = self.category in {
            LLMEntityResolutionCategory.EXISTING_OBJECT,
            LLMEntityResolutionCategory.SAME_PROVISIONAL,
        }
        if selects != (self.selected_local_candidate_id is not None):
            raise ValueError("LLM selection category and local candidate ID disagree")
        if tuple(sorted(set(self.possible_kinds), key=lambda item: item.value)) != (
            self.possible_kinds
        ):
            raise ValueError("LLM possible kinds must be unique and stably ordered")
        return self


class ValidatedLLMResolution(Contract):
    state: ResolutionState
    category: LLMEntityResolutionCategory
    selected_object_id: ObjectId | None = None
    selected_provisional_identity_id: ProvisionalIdentityId | None = None
    resolved_kind: ObjectKind | None = None
    reason: NonEmpty

    @model_validator(mode="after")
    def valid_effect(self) -> ValidatedLLMResolution:
        target_count = sum(
            value is not None
            for value in (
                self.selected_object_id,
                self.selected_provisional_identity_id,
            )
        )
        if self.state == ResolutionState.AMBIGUOUS:
            if target_count or self.resolved_kind is not None:
                raise ValueError("ambiguous LLM resolution cannot select an identity")
        elif self.category == LLMEntityResolutionCategory.NEW_IDENTITY:
            if target_count or self.resolved_kind is None:
                raise ValueError("new identity resolution requires only its resolved kind")
        elif target_count != 1 or self.resolved_kind is None:
            raise ValueError("resolved existing identity requires one target and kind")
        return self


class RecordAmbiguityCaseRequest(Contract):
    tenant_id: TenantId
    evidence_id: EvidenceId
    observation_id: MentionObservationId
    candidate_set_id: CandidateSetId
    candidate_set_digest: Digest
    shadow_receipt_id: ContextualShadowReceiptId
    reasons: Annotated[tuple[AmbiguityReason, ...], Field(min_length=1)]
    candidate_search_complete: bool
    has_hard_conflict: bool
    candidate_references: Annotated[
        tuple[AmbiguityCandidateReference, ...], Field(max_length=100)
    ] = ()
    model_request: LLMEntityResolutionRequest
    principal: PrincipalContext
    expected_current_binding_id: NonEmpty | None = None

    @model_validator(mode="after")
    def valid_case(self) -> RecordAmbiguityCaseRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("ambiguity case Principal and tenant must match")
        if tuple(sorted(set(self.reasons), key=lambda item: item.value)) != self.reasons:
            raise ValueError("ambiguity reasons must be unique and stably ordered")
        reference_ids = tuple(item.local_candidate_id for item in self.candidate_references)
        request_ids = tuple(item.local_candidate_id for item in self.model_request.candidates)
        if reference_ids != request_ids:
            raise ValueError("ambiguity references and model candidates must align")
        return self


class AmbiguityCase(Contract):
    ambiguity_case_id: AmbiguityCaseId
    tenant_id: TenantId
    evidence_id: EvidenceId
    observation_id: MentionObservationId
    candidate_set_id: CandidateSetId
    candidate_set_digest: Digest
    shadow_receipt_id: ContextualShadowReceiptId
    context_digest: Digest
    reasons: tuple[AmbiguityReason, ...]
    candidate_search_complete: bool
    has_hard_conflict: bool
    candidate_references: tuple[AmbiguityCandidateReference, ...]
    model_request: LLMEntityResolutionRequest
    command_id: NonEmpty
    request_digest: Digest
    principal_id: PrincipalId
    principal_compartments: frozenset[str]
    access_policy_version: Annotated[int, Field(ge=1)]
    created_at: datetime
    expected_current_binding_id: NonEmpty | None = None

    @field_serializer("principal_compartments", when_used="json")
    def serialize_case_compartments(
        self, principal_compartments: frozenset[str]
    ) -> tuple[str, ...]:
        return tuple(sorted(principal_compartments))


class AmbiguityDispatchPolicy(Contract):
    policy_id: NonEmpty
    policy_version: NonEmpty
    minimum_pending_count: Annotated[int, Field(ge=1, le=100)]
    maximum_oldest_age_seconds: Annotated[int, Field(ge=1, le=86_400)]
    maximum_batch_size: Annotated[int, Field(ge=1, le=100)]


class AmbiguityAttemptStatus(StrEnum):
    RUNNING = "running"
    COMPLETE = "complete"


class AmbiguityAttempt(Contract):
    ambiguity_attempt_id: AmbiguityAttemptId
    tenant_id: TenantId
    ambiguity_case_id: AmbiguityCaseId
    context_digest: Digest
    model_id: NonEmpty
    model_version: NonEmpty
    model_digest: Digest
    status: AmbiguityAttemptStatus
    output: LLMEntityResolutionOutput | None = None
    validated_resolution: ValidatedLLMResolution | None = None
    error_message: str | None = None
    started_at: datetime
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def valid_status(self) -> AmbiguityAttempt:
        if self.status == AmbiguityAttemptStatus.RUNNING:
            if any(
                value is not None
                for value in (
                    self.output,
                    self.validated_resolution,
                    self.error_message,
                    self.completed_at,
                )
            ):
                raise ValueError("running ambiguity attempt cannot have a result")
        elif self.validated_resolution is None or self.completed_at is None:
            raise ValueError("complete ambiguity attempt requires a validated result and time")
        return self


class AmbiguityDispatchReport(Contract):
    considered: Annotated[int, Field(ge=0)]
    attempted: Annotated[int, Field(ge=0)]
    resolved: Annotated[int, Field(ge=0)]
    ambiguous: Annotated[int, Field(ge=0)]
    threshold_reached: bool
    attempts: tuple[AmbiguityAttempt, ...] = ()


class AmbiguityEffectKind(StrEnum):
    CANONICAL_BINDING = "canonical_binding"
    PROVISIONAL_OBSERVATION = "provisional_observation"
    PROVISIONAL_FORMATION = "provisional_formation"
    PROVISIONAL_PROMOTION = "provisional_promotion"
    AMBIGUOUS = "ambiguous"


class AmbiguityEffectResult(Contract):
    state: ResolutionState
    effect_kind: AmbiguityEffectKind
    binding_id: NonEmpty | None = None
    object_ids: tuple[ObjectId, ...] = ()
    provisional_identity_id: ProvisionalIdentityId | None = None
    reason: NonEmpty

    @model_validator(mode="after")
    def valid_effect(self) -> AmbiguityEffectResult:
        if self.state == ResolutionState.AMBIGUOUS:
            if self.effect_kind != AmbiguityEffectKind.AMBIGUOUS:
                raise ValueError("ambiguous effect must use the ambiguous effect kind")
            if self.binding_id is not None or self.object_ids or self.provisional_identity_id:
                raise ValueError("ambiguous effect cannot expose an identity mutation")
        elif not self.object_ids and self.provisional_identity_id is None:
            raise ValueError("resolved ambiguity effect requires an Object or provisional identity")
        return self


class AmbiguityEffect(Contract):
    ambiguity_effect_id: NonEmpty
    tenant_id: TenantId
    ambiguity_attempt_id: AmbiguityAttemptId
    ambiguity_case_id: AmbiguityCaseId
    request_digest: Digest
    result: AmbiguityEffectResult
    recorded_at: datetime


class EntityResolutionRuntimeActivation(StrEnum):
    EXACT_ONLY = "exact_only"
    QUALIFIED_CONTEXTUAL = "qualified_contextual"
    QUALIFIED_ZERO_SEED = "qualified_zero_seed"


class EntityResolutionRuntimeDisposition(StrEnum):
    EXACT_LINKED = "exact_linked"
    CONTEXTUAL_LINKED = "contextual_linked"
    REVIEW_PENDING = "review_pending"
    UNRESOLVED = "unresolved"
    REJECTED = "rejected"
    PROVISIONAL_OPEN = "provisional_open"
    PROMOTED = "promoted"
    LLM_RESOLVED = "llm_resolved"


class PromotionAssessmentMode(StrEnum):
    LEGACY_V3 = "legacy_v3"
    CSEP_SHADOW = "csep_shadow"
    CSEP_ACTIVE = "csep_active"

    @property
    def persistence_value(self) -> str:
        if self == PromotionAssessmentMode.LEGACY_V3:
            raise ValueError("legacy mode has no persisted CSEP assessment")
        return "shadow" if self == PromotionAssessmentMode.CSEP_SHADOW else "active"


class EntityResolutionRuntimeConfig(Contract):
    """Explicit, versioned activation for the Evidence-to-ER runtime seam."""

    activation_id: NonEmpty
    activation_version: NonEmpty
    activation: EntityResolutionRuntimeActivation
    candidate_top_k: Annotated[int, Field(ge=1, le=100)] = 5
    object_scan_limit: Annotated[int, Field(ge=1, le=10_000)] = 512
    candidate_generator_version: NonEmpty = "hybrid-candidates-v3"
    exact_resolver_version: NonEmpty = "explainable-exact-v1"
    profile_selection_version: NonEmpty = "latest-explicit-or-generic-v1"
    promotion_assessment_mode: PromotionAssessmentMode = PromotionAssessmentMode.LEGACY_V3


class ProcessEvidenceResolutionRequest(Contract):
    tenant_id: TenantId
    evidence_id: EvidenceId
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> ProcessEvidenceResolutionRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("ER runtime Principal and request tenant must match")
        return self


class EntityResolutionObservationOutcome(Contract):
    observation_id: MentionObservationId
    resolution_state: ResolutionState
    disposition: EntityResolutionRuntimeDisposition
    binding_id: NonEmpty | None = None
    object_ids: tuple[ObjectId, ...] = ()
    candidate_set_id: CandidateSetId | None = None
    shadow_receipt_id: ContextualShadowReceiptId | None = None
    review_case_id: ReviewCaseId | None = None
    ambiguity_case_id: AmbiguityCaseId | None = None
    provisional_identity_id: ProvisionalIdentityId | None = None

    @model_validator(mode="before")
    @classmethod
    def derive_legacy_resolution_state(cls, data: object) -> object:
        if isinstance(data, dict):
            data = {
                **data,
                "object_ids": tuple(data.get("object_ids", ())),
            }
        if isinstance(data, dict) and "resolution_state" not in data:
            disposition = data.get("disposition")
            resolved = {
                EntityResolutionRuntimeDisposition.EXACT_LINKED,
                EntityResolutionRuntimeDisposition.CONTEXTUAL_LINKED,
                EntityResolutionRuntimeDisposition.PROMOTED,
                "exact_linked",
                "contextual_linked",
                "promoted",
                EntityResolutionRuntimeDisposition.LLM_RESOLVED,
                "llm_resolved",
            }
            data = {
                **data,
                "resolution_state": (
                    ResolutionState.RESOLVED
                    if disposition in resolved
                    else ResolutionState.AMBIGUOUS
                ),
            }
        return data

    @model_validator(mode="after")
    def outcome_shape(self) -> EntityResolutionObservationOutcome:
        selecting = self.disposition in {
            EntityResolutionRuntimeDisposition.EXACT_LINKED,
            EntityResolutionRuntimeDisposition.CONTEXTUAL_LINKED,
            EntityResolutionRuntimeDisposition.PROMOTED,
            EntityResolutionRuntimeDisposition.LLM_RESOLVED,
        }
        if selecting and len(self.object_ids) != 1:
            raise ValueError("a linked ER runtime outcome requires one canonical Object")
        if self.disposition == EntityResolutionRuntimeDisposition.REVIEW_PENDING:
            if self.review_case_id is None:
                raise ValueError("a pending review outcome requires its review case")
        elif self.review_case_id is not None:
            raise ValueError("only pending review outcomes carry a review case")
        if (
            self.ambiguity_case_id is not None
            and self.resolution_state != ResolutionState.AMBIGUOUS
        ):
            raise ValueError("only ambiguous runtime outcomes carry an ambiguity case")
        requires_provisional = self.disposition in {
            EntityResolutionRuntimeDisposition.PROVISIONAL_OPEN,
            EntityResolutionRuntimeDisposition.PROMOTED,
        }
        permits_provisional = requires_provisional or (
            self.disposition == EntityResolutionRuntimeDisposition.LLM_RESOLVED
        )
        if requires_provisional and self.provisional_identity_id is None:
            raise ValueError("provisional ER outcome and identity ID disagree")
        if not permits_provisional and self.provisional_identity_id is not None:
            raise ValueError("non-provisional ER outcome cannot carry an identity ID")
        return self


class EntityResolutionRuntimeReceipt(Contract):
    runtime_job_id: EntityResolutionRuntimeJobId
    tenant_id: TenantId
    evidence_id: EvidenceId
    activation_id: NonEmpty
    activation_version: NonEmpty
    activation: EntityResolutionRuntimeActivation
    configuration_digest: Digest
    source_profile_id: NonEmpty
    source_profile_version: Annotated[int, Field(ge=1)]
    extraction_id: ExtractionId
    outcomes: tuple[EntityResolutionObservationOutcome, ...]
    principal_id: PrincipalId
    principal_compartments: frozenset[str]
    access_policy_version: Annotated[int, Field(ge=1)]
    started_at: datetime
    completed_at: datetime

    @field_serializer("principal_compartments", when_used="json")
    def serialize_runtime_principal_compartments(
        self, principal_compartments: frozenset[str]
    ) -> tuple[str, ...]:
        return tuple(sorted(principal_compartments))

    @model_validator(mode="after")
    def stable_outcomes(self) -> EntityResolutionRuntimeReceipt:
        observation_ids = tuple(str(item.observation_id) for item in self.outcomes)
        if len(set(observation_ids)) != len(observation_ids):
            raise ValueError("an ER runtime receipt cannot repeat an observation")
        if self.completed_at < self.started_at:
            raise ValueError("ER runtime completion cannot precede its start")
        return self


class EntityResolutionRuntimeResult(Contract):
    receipt: EntityResolutionRuntimeReceipt
    replayed: bool


class EntityResolutionRuntimeTelemetry(Contract):
    tenant_id: TenantId
    total_jobs: Annotated[int, Field(ge=0)]
    running_jobs: Annotated[int, Field(ge=0)]
    completed_jobs: Annotated[int, Field(ge=0)]
    total_observations: Annotated[int, Field(ge=0)]
    exact_links: Annotated[int, Field(ge=0)]
    contextual_links: Annotated[int, Field(ge=0)]
    llm_resolutions: Annotated[int, Field(ge=0)]
    pending_reviews: Annotated[int, Field(ge=0)]
    unresolved: Annotated[int, Field(ge=0)]
    rejected: Annotated[int, Field(ge=0)]
    open_provisionals: Annotated[int, Field(ge=0)]
    promotions: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def balanced_counts(self) -> EntityResolutionRuntimeTelemetry:
        if self.total_jobs != self.running_jobs + self.completed_jobs:
            raise ValueError("ER runtime job counts must balance")
        outcomes = (
            self.exact_links
            + self.contextual_links
            + self.llm_resolutions
            + self.pending_reviews
            + self.unresolved
            + self.rejected
            + self.open_provisionals
            + self.promotions
        )
        if outcomes != self.total_observations:
            raise ValueError("ER runtime observation counts must balance")
        return self


class ProvisionalBindingPlanItem(Contract):
    ordinal: Annotated[int, Field(ge=0, le=63)]
    provisional_identity_id: ProvisionalIdentityId
    observation_id: MentionObservationId
    evidence_id: EvidenceId
    extraction_id: ExtractionId
    expected_current_binding_id: NonEmpty | None = None
    object_command_id: NonEmpty


class RecordProvisionalResolutionRequest(Contract):
    tenant_id: TenantId
    source_provisional_identity_id: ProvisionalIdentityId
    expected_source_decision_id: ProvisionalDecisionId
    resolution_kind: ProvisionalResolutionKind
    authorization_basis: PromotionAuthorizationBasis
    promotion_policy_id: NonEmpty
    promotion_policy_version: NonEmpty
    promotion_policy_digest: Digest
    qualification_digest: Digest
    binding_plan: Annotated[tuple[ProvisionalBindingPlanItem, ...], Field(max_length=64)]
    principal: PrincipalContext
    review_decision_id: ReviewDecisionId | None = None
    target_object_id: ObjectId | None = None
    target_provisional_identity_id: ProvisionalIdentityId | None = None
    expected_target_decision_id: ProvisionalDecisionId | None = None
    registration_source_reference: SourceReferenceInput | None = None
    promotion_assessment_id: NonEmpty | None = None
    promotion_assessment_digest: Digest | None = None

    @model_validator(mode="after")
    def valid_resolution(self) -> RecordProvisionalResolutionRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("provisional resolution Principal and request tenant must match")
        if tuple(item.ordinal for item in self.binding_plan) != tuple(
            range(len(self.binding_plan))
        ):
            raise ValueError("provisional binding plan ordinals must be contiguous")
        if len({item.observation_id for item in self.binding_plan}) != len(self.binding_plan):
            raise ValueError("provisional binding plan observations must be unique")
        if len({item.object_command_id for item in self.binding_plan}) != len(self.binding_plan):
            raise ValueError("provisional binding plan Object commands must be unique")
        if self.authorization_basis == PromotionAuthorizationBasis.REVIEWED:
            if self.review_decision_id is None:
                raise ValueError("reviewed provisional resolution requires its decision")
        elif self.review_decision_id is not None:
            raise ValueError("qualified provisional resolution cannot claim review authority")
        sequential = (
            self.authorization_basis == PromotionAuthorizationBasis.QUALIFIED_SEQUENTIAL_EVIDENCE
        )
        if sequential != (self.promotion_assessment_id is not None):
            raise ValueError("sequential authorization requires exactly one assessment")
        if (self.promotion_assessment_id is None) != (self.promotion_assessment_digest is None):
            raise ValueError("promotion assessment ID and digest must be supplied together")
        if self.authorization_basis == PromotionAuthorizationBasis.QUALIFIED_NATIVE_IDENTIFIER:
            if (
                self.resolution_kind != ProvisionalResolutionKind.PROMOTE_NEW_OBJECT
                or self.registration_source_reference is None
            ):
                raise ValueError(
                    "qualified promotion requires a source-native new-Object registration"
                )
        elif (
            self.resolution_kind != ProvisionalResolutionKind.PROMOTE_NEW_OBJECT
            and self.registration_source_reference is not None
        ):
            raise ValueError("consolidation cannot carry a registration source reference")
        if self.resolution_kind == ProvisionalResolutionKind.PROMOTE_NEW_OBJECT:
            if self.target_object_id is not None or self.target_provisional_identity_id is not None:
                raise ValueError("new-Object promotion cannot carry an existing target")
            if self.expected_target_decision_id is not None:
                raise ValueError("new-Object promotion cannot carry a target decision")
            if not self.binding_plan:
                raise ValueError("canonical promotion requires at least one binding")
        elif self.resolution_kind == ProvisionalResolutionKind.CONSOLIDATE_CANONICAL_OBJECT:
            if self.target_object_id is None or self.target_provisional_identity_id is not None:
                raise ValueError("canonical consolidation requires one Object target")
            if self.expected_target_decision_id is not None or not self.binding_plan:
                raise ValueError("canonical consolidation has no provisional target decision")
        elif (
            self.target_provisional_identity_id is None
            or self.target_object_id is not None
            or self.expected_target_decision_id is None
            or self.binding_plan
        ):
            raise ValueError("provisional consolidation requires only its open target")
        if self.target_provisional_identity_id == self.source_provisional_identity_id:
            raise ValueError("a provisional identity cannot consolidate into itself")
        return self


class ProvisionalResolutionOperation(Contract):
    resolution_operation_id: NonEmpty
    tenant_id: TenantId
    source_provisional_identity_id: ProvisionalIdentityId
    expected_source_decision_id: ProvisionalDecisionId
    resolution_kind: ProvisionalResolutionKind
    authorization_basis: PromotionAuthorizationBasis
    promotion_policy_id: NonEmpty
    promotion_policy_version: NonEmpty
    promotion_policy_digest: Digest
    qualification_digest: Digest
    binding_plan: Annotated[tuple[ProvisionalBindingPlanItem, ...], Field(max_length=64)]
    review_decision_id: ReviewDecisionId | None = None
    target_object_id: ObjectId | None = None
    target_provisional_identity_id: ProvisionalIdentityId | None = None
    expected_target_decision_id: ProvisionalDecisionId | None = None
    registration_source_reference: SourceReferenceInput | None = None
    promotion_assessment_id: NonEmpty | None = None
    promotion_assessment_digest: Digest | None = None
    command_id: NonEmpty
    request_digest: Digest
    principal_id: PrincipalId
    principal_compartments: frozenset[str]
    access_policy_version: Annotated[int, Field(ge=1)]
    created_at: datetime

    @field_serializer("principal_compartments", when_used="json")
    def serialize_resolution_principal_compartments(
        self, principal_compartments: frozenset[str]
    ) -> tuple[str, ...]:
        return tuple(sorted(principal_compartments))

    @model_validator(mode="after")
    def valid_resolution_operation(self) -> ProvisionalResolutionOperation:
        RecordProvisionalResolutionRequest(
            tenant_id=self.tenant_id,
            source_provisional_identity_id=self.source_provisional_identity_id,
            expected_source_decision_id=self.expected_source_decision_id,
            resolution_kind=self.resolution_kind,
            authorization_basis=self.authorization_basis,
            promotion_policy_id=self.promotion_policy_id,
            promotion_policy_version=self.promotion_policy_version,
            promotion_policy_digest=self.promotion_policy_digest,
            qualification_digest=self.qualification_digest,
            binding_plan=self.binding_plan,
            review_decision_id=self.review_decision_id,
            target_object_id=self.target_object_id,
            target_provisional_identity_id=self.target_provisional_identity_id,
            expected_target_decision_id=self.expected_target_decision_id,
            registration_source_reference=self.registration_source_reference,
            promotion_assessment_id=self.promotion_assessment_id,
            promotion_assessment_digest=self.promotion_assessment_digest,
            principal=PrincipalContext(
                tenant_id=self.tenant_id,
                principal_id=self.principal_id,
                compartments=self.principal_compartments,
                policy_version=self.access_policy_version,
            ),
        )
        return self


class RecordProvisionalResolutionEffectRequest(Contract):
    tenant_id: TenantId
    resolution_operation_id: NonEmpty
    effect_kind: ProvisionalResolutionEffectKind
    effect_key: NonEmpty
    object_command_id: NonEmpty
    object_result: ObjectMutationResult | BindingMutationResult
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> RecordProvisionalResolutionEffectRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("resolution effect Principal and request tenant must match")
        if self.effect_kind in {
            ProvisionalResolutionEffectKind.OBJECT_REGISTRATION,
            ProvisionalResolutionEffectKind.ALIAS,
        }:
            if not isinstance(self.object_result, ObjectMutationResult):
                raise ValueError("Object mutation effect requires an Object result")
        elif not isinstance(self.object_result, BindingMutationResult):
            raise ValueError("binding effect requires a binding result")
        return self


class ProvisionalResolutionEffect(Contract):
    resolution_effect_id: NonEmpty
    tenant_id: TenantId
    resolution_operation_id: NonEmpty
    effect_kind: ProvisionalResolutionEffectKind
    effect_key: NonEmpty
    object_command_id: NonEmpty
    object_result: ObjectMutationResult | BindingMutationResult
    request_digest: Digest
    recorded_at: datetime


class CompleteProvisionalResolutionRequest(Contract):
    tenant_id: TenantId
    resolution_operation_id: NonEmpty
    canonical_object_id: ObjectId | None = None
    target_provisional_identity_id: ProvisionalIdentityId | None = None
    status: ProvisionalIdentityStatus
    reason: NonEmpty
    principal: PrincipalContext

    @model_validator(mode="after")
    def valid_completion(self) -> CompleteProvisionalResolutionRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("resolution completion Principal and request tenant must match")
        if self.status == ProvisionalIdentityStatus.PROMOTED:
            if self.canonical_object_id is None or self.target_provisional_identity_id is not None:
                raise ValueError("promotion completion requires one canonical Object")
        elif self.status == ProvisionalIdentityStatus.CONSOLIDATED:
            if (self.canonical_object_id is None) == (self.target_provisional_identity_id is None):
                raise ValueError("consolidation completion requires exactly one target")
        else:
            raise ValueError("resolution completion must promote or consolidate")
        return self


class ProvisionalResolutionResult(Contract):
    operation: ProvisionalResolutionOperation
    provisional_identity: ProvisionalIdentity
    effects: Annotated[tuple[ProvisionalResolutionEffect, ...], Field(max_length=129)] = ()


class TransitionProvisionalIdentityRequest(Contract):
    tenant_id: TenantId
    provisional_identity_id: ProvisionalIdentityId
    target_status: ProvisionalTerminalStatus
    expected_current_decision_id: ProvisionalDecisionId
    reason: NonEmpty
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> TransitionProvisionalIdentityRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("provisional transition Principal and request tenant must match")
        return self


class RecordProvisionalTransitionRequest(Contract):
    tenant_id: TenantId
    provisional_identity_id: ProvisionalIdentityId
    target_status: ProvisionalTerminalStatus
    expected_current_decision_id: ProvisionalDecisionId
    reason: NonEmpty
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> RecordProvisionalTransitionRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("provisional transition record and Principal tenant must match")
        return self


class SearchProvisionalIdentitiesRequest(Contract):
    tenant_id: TenantId
    query: NonEmpty
    candidate_kinds: Annotated[tuple[ObjectKind, ...], Field(min_length=1)]
    principal: PrincipalContext
    limit: Annotated[int, Field(ge=1, le=50)] = 20
    scan_limit: Annotated[int, Field(ge=1, le=4096)] = 512

    @model_validator(mode="after")
    def valid_search(self) -> SearchProvisionalIdentitiesRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("provisional search Principal and request tenant must match")
        if len(set(self.candidate_kinds)) != len(self.candidate_kinds):
            raise ValueError("provisional search kinds must be unique")
        if tuple(sorted(self.candidate_kinds, key=lambda item: item.value)) != (
            self.candidate_kinds
        ):
            raise ValueError("provisional search kinds must be stably ordered")
        return self


class ProvisionalCandidate(Contract):
    provisional_identity_id: ProvisionalIdentityId
    candidate_kind: ObjectKind
    proposed_name: NonEmpty
    basis: ProvisionalCandidateBasis
    raw_score_ppm: Ppm = 1_000_000
    supporting_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=64)]

    @model_validator(mode="after")
    def stable_evidence(self) -> ProvisionalCandidate:
        if len(set(self.supporting_evidence_ids)) != len(self.supporting_evidence_ids):
            raise ValueError("provisional candidate Evidence IDs must be unique")
        if tuple(sorted(self.supporting_evidence_ids, key=str)) != self.supporting_evidence_ids:
            raise ValueError("provisional candidate Evidence IDs must be stably ordered")
        return self


class ProvisionalCandidateSearchResult(Contract):
    query: NonEmpty
    normalized_query: NonEmpty
    truncated: bool
    candidates: Annotated[tuple[ProvisionalCandidate, ...], Field(max_length=50)] = ()


class AliasAssertionStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class ProposeAliasAssertionRequest(Contract):
    tenant_id: TenantId
    evidence_id: EvidenceId
    observation_id: MentionObservationId
    object_id: ObjectId
    alias: NonEmpty
    principal: PrincipalContext

    @model_validator(mode="after")
    def valid_proposal(self) -> ProposeAliasAssertionRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("alias assertion Principal and request tenant must match")
        if not self.alias.strip():
            raise ValueError("alias assertion cannot be blank")
        return self


class DecideAliasAssertionRequest(Contract):
    tenant_id: TenantId
    alias_assertion_id: AliasAssertionId
    status: AliasAssertionStatus
    expected_current_status: AliasAssertionStatus
    principal: PrincipalContext
    reviewer_note: NonEmpty | None = None

    @model_validator(mode="after")
    def valid_decision(self) -> DecideAliasAssertionRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("alias decision Principal and request tenant must match")
        if self.status == AliasAssertionStatus.PROPOSED:
            raise ValueError("alias decisions cannot return to proposed")
        return self


class AliasAssertion(Contract):
    alias_assertion_id: AliasAssertionId
    tenant_id: TenantId
    evidence_id: EvidenceId
    observation_id: MentionObservationId
    object_id: ObjectId
    alias: NonEmpty
    normalized_alias: NonEmpty
    status: AliasAssertionStatus
    command_id: NonEmpty
    request_digest: Digest
    proposed_by: PrincipalId
    proposed_at: datetime
    current_decision_id: AliasAssertionDecisionId | None = None
    reviewer_note: str | None = None
    decided_by: PrincipalId | None = None
    decided_at: datetime | None = None


class AliasAssertionDecision(Contract):
    alias_assertion_decision_id: AliasAssertionDecisionId
    tenant_id: TenantId
    alias_assertion_id: AliasAssertionId
    status: AliasAssertionStatus
    supersedes_decision_id: AliasAssertionDecisionId | None = None
    reviewer_note: str | None = None
    command_id: NonEmpty
    request_digest: Digest
    decided_by: PrincipalId
    decided_at: datetime


class AliasAssertionOutcome(Contract):
    assertion: AliasAssertion
    decision: AliasAssertionDecision
    object_command_id: NonEmpty
    object_result: ObjectMutationResult


class SourceIdentifierVerification(StrEnum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    CONFLICTING = "conflicting"


class ObserveSourceIdentifierRequest(Contract):
    tenant_id: TenantId
    evidence_id: EvidenceId
    observation_id: MentionObservationId
    object_id: ObjectId
    verification: SourceIdentifierVerification
    principal: PrincipalContext
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    reviewer_note: NonEmpty | None = None

    @model_validator(mode="after")
    def valid_observation(self) -> ObserveSourceIdentifierRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("source identifier Principal and request tenant must match")
        timestamps = (self.valid_from, self.valid_to)
        if any(value is not None and value.tzinfo is None for value in timestamps):
            raise ValueError("source identifier validity timestamps must be timezone-aware")
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to <= self.valid_from
        ):
            raise ValueError("source identifier valid_to must be after valid_from")
        return self


class SourceIdentifierObservation(Contract):
    source_identifier_observation_id: SourceIdentifierObservationId
    tenant_id: TenantId
    evidence_id: EvidenceId
    observation_id: MentionObservationId
    object_id: ObjectId
    source_reference: SourceReferenceInput
    verification: SourceIdentifierVerification
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    reviewer_note: str | None = None
    command_id: NonEmpty
    request_digest: Digest
    observed_by: PrincipalId
    observed_at: datetime


class ReassignSourceIdentifierRequest(Contract):
    tenant_id: TenantId
    source_identifier_observation_id: SourceIdentifierObservationId
    expected_current_source_reference_id: NonEmpty
    principal: PrincipalContext

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> ReassignSourceIdentifierRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("source reassignment Principal and request tenant must match")
        return self


class SourceIdentifierReassignment(Contract):
    source_identifier_observation: SourceIdentifierObservation
    object_command_id: NonEmpty
    object_result: ObjectMutationResult


class IdentityConstraintKind(StrEnum):
    MUST_LINK = "must_link"
    CANNOT_LINK = "cannot_link"


class RecordIdentityConstraintRequest(Contract):
    tenant_id: TenantId
    evidence_id: EvidenceId
    observation_id: MentionObservationId
    object_id: ObjectId
    constraint_kind: IdentityConstraintKind
    principal: PrincipalContext
    supersedes_constraint_id: IdentityConstraintId | None = None
    reviewer_note: NonEmpty | None = None

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> RecordIdentityConstraintRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("identity constraint Principal and request tenant must match")
        return self


class IdentityConstraint(Contract):
    identity_constraint_id: IdentityConstraintId
    tenant_id: TenantId
    evidence_id: EvidenceId
    observation_id: MentionObservationId
    object_id: ObjectId
    constraint_kind: IdentityConstraintKind
    supersedes_constraint_id: IdentityConstraintId | None = None
    reviewer_note: str | None = None
    command_id: NonEmpty
    request_digest: Digest
    recorded_by: PrincipalId
    recorded_at: datetime


class SelectCanonicalNameRequest(Contract):
    tenant_id: TenantId
    evidence_id: EvidenceId
    observation_id: MentionObservationId
    object_id: ObjectId
    canonical_name: NonEmpty
    principal: PrincipalContext

    @model_validator(mode="after")
    def valid_selection(self) -> SelectCanonicalNameRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("canonical-name Principal and request tenant must match")
        if not self.canonical_name.strip():
            raise ValueError("canonical name cannot be blank")
        return self


class CanonicalNameSelection(Contract):
    canonical_name_selection_id: CanonicalNameSelectionId
    tenant_id: TenantId
    evidence_id: EvidenceId
    observation_id: MentionObservationId
    object_id: ObjectId
    canonical_name: NonEmpty
    normalized_name: NonEmpty
    command_id: NonEmpty
    request_digest: Digest
    selected_by: PrincipalId
    selected_at: datetime
    object_command_id: NonEmpty
    object_result: ObjectMutationResult


class IdentityDependencyKind(StrEnum):
    ALIAS = "alias"
    SOURCE_REFERENCE = "source_reference"
    CANONICAL_NAME = "canonical_name"
    REVIEW_CONSTRAINT = "review_constraint"
    PROMOTION = "promotion"


class IdentityDependentKind(StrEnum):
    CANDIDATE_SET = "candidate_set"
    BINDING = "binding"


class RecordIdentityDependencyRequest(Contract):
    tenant_id: TenantId
    dependency_kind: IdentityDependencyKind
    dependency_id: NonEmpty
    dependent_kind: IdentityDependentKind
    dependent_id: NonEmpty
    observation_id: MentionObservationId
    evidence_id: EvidenceId


class DirectIdentityImpact(Contract):
    tenant_id: TenantId
    dependency_kind: IdentityDependencyKind
    dependency_id: NonEmpty
    candidate_set_ids: tuple[CandidateSetId, ...] = ()
    observation_ids: tuple[MentionObservationId, ...] = ()
    review_case_ids: tuple[ReviewCaseId, ...] = ()
    binding_ids: tuple[NonEmpty, ...] = ()
    provisional_identity_ids: tuple[ProvisionalIdentityId, ...] = ()
    resolution_operation_ids: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def stable_impact(self) -> DirectIdentityImpact:
        for values in (
            self.candidate_set_ids,
            self.observation_ids,
            self.review_case_ids,
            self.binding_ids,
            self.provisional_identity_ids,
            self.resolution_operation_ids,
        ):
            if len(set(values)) != len(values) or tuple(sorted(values, key=str)) != values:
                raise ValueError("direct identity impacts must be unique and stably ordered")
        return self


class ReconsiderIdentityDependencyRequest(Contract):
    tenant_id: TenantId
    dependency_kind: IdentityDependencyKind
    dependency_id: NonEmpty
    principal: PrincipalContext
    top_k: Annotated[int, Field(ge=1, le=100)] = 5
    object_scan_limit: Annotated[int, Field(ge=1, le=10_000)] = 256

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> ReconsiderIdentityDependencyRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("reconsideration Principal and request tenant must match")
        return self


class IdentityReconsideration(Contract):
    identity_reconsideration_id: IdentityReconsiderationId
    tenant_id: TenantId
    dependency_kind: IdentityDependencyKind
    dependency_id: NonEmpty
    impact: DirectIdentityImpact
    replacement_candidate_set_ids: tuple[CandidateSetId, ...] = ()
    replacement_binding_ids: tuple[NonEmpty, ...] = ()
    command_id: NonEmpty
    request_digest: Digest
    reconsidered_by: PrincipalId
    reconsidered_at: datetime
