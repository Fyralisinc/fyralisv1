import re
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import (
    Contract,
    EvidenceId,
    HandleKind,
    ObjectId,
    PrincipalContext,
    RunHandle,
    SourceInstanceId,
    TenantId,
)

NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def _validate_optional_interval(
    valid_from: datetime | None,
    valid_to: datetime | None,
) -> None:
    if any(value is not None and value.tzinfo is None for value in (valid_from, valid_to)):
        raise ValueError("identity validity timestamps must be timezone-aware")
    if valid_from is not None and valid_to is not None and valid_to <= valid_from:
        raise ValueError("identity valid_to must be after valid_from")


class ObjectKind(StrEnum):
    PERSON = "person"
    ORGANIZATION = "organization"
    PROJECT = "project"
    SYSTEM = "system"
    DOCUMENT = "document"
    OTHER = "other"


class Object(Contract):
    object_id: ObjectId
    tenant_id: TenantId
    kind: ObjectKind
    canonical_name: NonEmpty
    aliases: tuple[NonEmpty, ...] = ()
    object_version: Annotated[int, Field(ge=1)]
    created_at: datetime


class ObjectAlias(Contract):
    alias_id: NonEmpty
    tenant_id: TenantId
    object_id: ObjectId
    alias: NonEmpty
    normalized_alias: NonEmpty
    created_at: datetime


class ObjectAliasStatus(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class ObjectAliasDecision(Contract):
    alias_decision_id: NonEmpty
    tenant_id: TenantId
    alias_id: NonEmpty
    object_id: ObjectId
    alias: NonEmpty
    normalized_alias: NonEmpty
    status: ObjectAliasStatus
    object_registry_version: Annotated[int, Field(ge=1)]
    evidence_id: EvidenceId | None = None
    provenance_id: str | None = None
    command_id: NonEmpty
    decided_at: datetime


class SourceReferenceInput(Contract):
    source_instance_id: SourceInstanceId
    namespace: NonEmpty
    value: NonEmpty


class ObjectSourceReference(Contract):
    source_reference_id: NonEmpty
    tenant_id: TenantId
    object_id: ObjectId
    source_instance_id: SourceInstanceId
    namespace: NonEmpty
    value: NonEmpty
    created_registry_version: Annotated[int, Field(ge=1)]
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    retired_registry_version: Annotated[int, Field(ge=1)] | None = None
    evidence_id: EvidenceId | None = None
    provenance_id: str | None = None
    created_at: datetime

    @model_validator(mode="after")
    def valid_interval(self) -> "ObjectSourceReference":
        _validate_optional_interval(self.valid_from, self.valid_to)
        return self


class ObjectCanonicalNameDecision(Contract):
    canonical_name_decision_id: NonEmpty
    tenant_id: TenantId
    object_id: ObjectId
    canonical_name: NonEmpty
    normalized_name: NonEmpty
    object_registry_version: Annotated[int, Field(ge=1)]
    evidence_id: EvidenceId | None = None
    provenance_id: str | None = None
    command_id: NonEmpty
    decided_at: datetime


class ObjectIdentityHistory(Contract):
    tenant_id: TenantId
    object_id: ObjectId
    aliases: tuple[ObjectAliasDecision, ...] = ()
    source_references: tuple[ObjectSourceReference, ...] = ()
    canonical_names: tuple[ObjectCanonicalNameDecision, ...] = ()


class ObjectIdentityAliasSnapshot(Contract):
    alias_id: NonEmpty
    value: NonEmpty
    created_registry_version: Annotated[int, Field(ge=1)]


class ObjectIdentitySourceReferenceSnapshot(Contract):
    source_reference_id: NonEmpty
    source_instance_id: SourceInstanceId
    namespace: NonEmpty
    value: NonEmpty
    created_registry_version: Annotated[int, Field(ge=1)]
    valid_from: datetime | None = None
    valid_to: datetime | None = None

    @model_validator(mode="after")
    def valid_interval(self) -> "ObjectIdentitySourceReferenceSnapshot":
        _validate_optional_interval(self.valid_from, self.valid_to)
        return self


class ObjectIdentitySnapshotItem(Contract):
    object_id: ObjectId
    representative_object_id: ObjectId
    kind: ObjectKind
    canonical_name: NonEmpty
    created_registry_version: Annotated[int, Field(ge=1)]
    aliases: tuple[ObjectIdentityAliasSnapshot, ...] = ()
    source_references: tuple[ObjectIdentitySourceReferenceSnapshot, ...] = ()


class ObjectIdentitySnapshot(Contract):
    tenant_id: TenantId
    object_registry_version: Annotated[int, Field(ge=0)]
    binding_cutoff: Annotated[int, Field(ge=0)]
    object_scan_limit: Annotated[int, Field(ge=1, le=10_000)]
    object_scan_truncated: bool
    objects: tuple[ObjectIdentitySnapshotItem, ...]


class Mention(Contract):
    text: NonEmpty
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]

    @model_validator(mode="after")
    def valid_span(self) -> "Mention":
        if self.end <= self.start:
            raise ValueError("mention end must be after start")
        if not self.text.strip():
            raise ValueError("mention text cannot be blank")
        return self


class ObjectBindingContextItem(Contract):
    object_id: ObjectId
    evidence_id: EvidenceId
    binding_id: NonEmpty
    binding_sequence: Annotated[int, Field(ge=1)]
    mention: Mention


class ObjectBindingContextSnapshot(Contract):
    tenant_id: TenantId
    binding_cutoff: Annotated[int, Field(ge=0)]
    per_object_limit: Annotated[int, Field(ge=1, le=16)]
    items: tuple[ObjectBindingContextItem, ...]


class ResolutionKind(StrEnum):
    RESOLVED = "resolved"
    AMBIGUOUS = "ambiguous"
    UNRESOLVED = "unresolved"


class Resolution(Contract):
    mention: Mention
    kind: ResolutionKind
    object_handles: tuple[RunHandle, ...] = ()
    explanation: NonEmpty

    @model_validator(mode="after")
    def shape_matches_kind(self) -> "Resolution":
        if any(handle.kind != HandleKind.OBJECT for handle in self.object_handles):
            raise ValueError("Object resolutions may contain only Object handles")
        count = len(self.object_handles)
        if self.kind == ResolutionKind.RESOLVED and count != 1:
            raise ValueError("resolved mentions require exactly one Object")
        if self.kind == ResolutionKind.AMBIGUOUS and count < 2:
            raise ValueError("ambiguous mentions require at least two candidates")
        if self.kind == ResolutionKind.UNRESOLVED and count:
            raise ValueError("unresolved mentions cannot contain candidates")
        return self


class BindingResolutionBasis(StrEnum):
    LEGACY_EXACT_UNKNOWN_BASIS = "legacy_exact_unknown_basis"
    SOURCE_REFERENCE = "source_reference"
    CANONICAL_NAME = "canonical_name"
    APPROVED_ALIAS = "approved_alias"
    MIXED_NAME_ALIAS = "mixed_name_alias"
    NO_EXACT_MATCH = "no_exact_match"
    QUALIFIED_CONTEXTUAL = "qualified_contextual"
    REVIEWED_CONTEXTUAL = "reviewed_contextual"
    LLM_ADJUDICATED = "llm_adjudicated"


class BindingDecisionReason(StrEnum):
    AMBIGUOUS_EXACT_MATCH = "ambiguous_exact_match"
    EXACT_APPROVED_ALIAS_MATCHED = "exact_approved_alias_matched"
    EXACT_CANONICAL_NAME_MATCHED = "exact_canonical_name_matched"
    MERGE_REPRESENTATIVE_APPLIED = "merge_representative_applied"
    LLM_SELECTED_OBJECT = "llm_selected_object"
    NO_EXACT_MATCH = "no_exact_match"
    OBJECT_KIND_CONFLICT = "object_kind_conflict"
    QUALIFIED_CONTEXTUAL_POLICY = "qualified_contextual_policy"
    REVIEWER_SELECTED_OBJECT = "reviewer_selected_object"
    SOURCE_REFERENCE_MATCHED = "source_reference_matched"
    SOURCE_REFERENCE_NOT_REGISTERED = "source_reference_not_registered"
    UNIQUE_CONTEXTUAL_CANDIDATE = "unique_contextual_candidate"
    UNIQUE_EXACT_MATCH = "unique_exact_match"


class BindingExplanationInput(Contract):
    mention_observation_id: NonEmpty
    extraction_id: NonEmpty
    extractor_id: NonEmpty
    extractor_version: NonEmpty
    normalizer_version: NonEmpty
    source_profile_digest: Digest
    resolver_configuration_digest: Digest
    candidate_set_digest: Digest | None = None
    review_case_id: NonEmpty | None = None
    review_decision_id: NonEmpty | None = None
    contextual_shadow_receipt_id: NonEmpty | None = None
    contextual_scorer_configuration_digest: Digest | None = None
    contextual_calibration_digest: Digest | None = None
    contextual_policy_digest: Digest | None = None
    contextual_qualification_digest: Digest | None = None
    ambiguity_case_id: NonEmpty | None = None
    ambiguity_attempt_id: NonEmpty | None = None

    @model_validator(mode="after")
    def complete_review_provenance(self) -> "BindingExplanationInput":
        review_values = (self.review_case_id, self.review_decision_id)
        if any(value is not None for value in review_values) and any(
            value is None for value in review_values
        ):
            raise ValueError("reviewed binding explanation requires complete review provenance")
        if any(value is not None for value in review_values) and self.candidate_set_digest is None:
            raise ValueError("reviewed binding explanation requires a candidate-set digest")
        contextual_values = (
            self.contextual_shadow_receipt_id,
            self.contextual_scorer_configuration_digest,
            self.contextual_calibration_digest,
            self.contextual_policy_digest,
            self.contextual_qualification_digest,
        )
        if any(value is not None for value in contextual_values) and any(
            value is None for value in contextual_values
        ):
            raise ValueError(
                "qualified contextual explanation requires complete qualification provenance"
            )
        if (
            any(value is not None for value in contextual_values)
            and self.candidate_set_digest is None
        ):
            raise ValueError("qualified contextual explanation requires a candidate-set digest")
        ambiguity_values = (self.ambiguity_case_id, self.ambiguity_attempt_id)
        if any(value is not None for value in ambiguity_values) and any(
            value is None for value in ambiguity_values
        ):
            raise ValueError("LLM-adjudicated explanation requires case and attempt provenance")
        if (
            any(value is not None for value in ambiguity_values)
            and self.candidate_set_digest is None
        ):
            raise ValueError("LLM-adjudicated explanation requires a candidate-set digest")
        provenance_groups = sum(
            any(value is not None for value in group)
            for group in (review_values, contextual_values, ambiguity_values)
        )
        if provenance_groups > 1:
            raise ValueError("review, contextual and LLM provenance are mutually exclusive")
        if (
            self.candidate_set_digest is not None
            and not any(
                value is not None
                for value in (*review_values, *contextual_values, *ambiguity_values)
            )
        ):
            raise ValueError(
                "candidate-set provenance requires review, contextual or LLM selection"
            )
        return self


class EvidenceObjectBinding(Contract):
    binding_id: NonEmpty
    tenant_id: TenantId
    evidence_id: EvidenceId
    mention: Mention
    resolution_kind: ResolutionKind
    object_ids: tuple[ObjectId, ...] = ()
    resolver_version: NonEmpty
    binding_sequence: Annotated[int, Field(ge=1)]
    object_registry_version: Annotated[int, Field(ge=0)]
    supersedes_binding_id: str | None = None
    superseded_by_binding_id: str | None = None
    created_at: datetime
    resolution_basis: BindingResolutionBasis = BindingResolutionBasis.LEGACY_EXACT_UNKNOWN_BASIS
    matched_source_reference_id: str | None = None
    matched_alias_ids: tuple[str, ...] = ()
    mention_observation_id: str | None = None
    extraction_id: str | None = None
    extractor_id: str | None = None
    extractor_version: str | None = None
    normalizer_version: str | None = None
    source_profile_digest: str | None = None
    resolver_configuration_digest: str | None = None
    candidate_set_digest: str | None = None
    review_case_id: str | None = None
    review_decision_id: str | None = None
    contextual_shadow_receipt_id: str | None = None
    contextual_scorer_configuration_digest: str | None = None
    contextual_calibration_digest: str | None = None
    contextual_policy_digest: str | None = None
    contextual_qualification_digest: str | None = None
    ambiguity_case_id: str | None = None
    ambiguity_attempt_id: str | None = None
    decision_reason_codes: tuple[BindingDecisionReason, ...] = ()

    @model_validator(mode="after")
    def objects_match_resolution(self) -> "EvidenceObjectBinding":
        count = len(self.object_ids)
        if self.resolution_kind == ResolutionKind.RESOLVED and count != 1:
            raise ValueError("resolved bindings require exactly one Object")
        if self.resolution_kind == ResolutionKind.AMBIGUOUS and count < 2:
            raise ValueError("ambiguous decisions require at least two Object candidates")
        if self.resolution_kind == ResolutionKind.UNRESOLVED and count:
            raise ValueError("unresolved decisions cannot contain Objects")
        if len(set(self.object_ids)) != count:
            raise ValueError("binding Object candidates must be unique")
        if len(set(self.matched_alias_ids)) != len(self.matched_alias_ids):
            raise ValueError("matched binding alias IDs must be unique")
        if tuple(sorted(self.matched_alias_ids)) != self.matched_alias_ids:
            raise ValueError("matched binding alias IDs must be stably ordered")
        if len(set(self.decision_reason_codes)) != len(self.decision_reason_codes):
            raise ValueError("binding reason codes must be unique")
        if tuple(sorted(self.decision_reason_codes, key=lambda item: item.value)) != (
            self.decision_reason_codes
        ):
            raise ValueError("binding reason codes must be stably ordered")
        base_provenance = (
            self.mention_observation_id,
            self.extraction_id,
            self.extractor_id,
            self.extractor_version,
            self.normalizer_version,
            self.source_profile_digest,
            self.resolver_configuration_digest,
            self.candidate_set_digest,
        )
        review_values = (self.review_case_id, self.review_decision_id)
        contextual_values = (
            self.contextual_shadow_receipt_id,
            self.contextual_scorer_configuration_digest,
            self.contextual_calibration_digest,
            self.contextual_policy_digest,
            self.contextual_qualification_digest,
        )
        ambiguity_values = (self.ambiguity_case_id, self.ambiguity_attempt_id)
        if self.resolution_basis == BindingResolutionBasis.LEGACY_EXACT_UNKNOWN_BASIS:
            if any(
                value is not None
                for value in (
                    *base_provenance,
                    *review_values,
                    *contextual_values,
                    *ambiguity_values,
                )
            ):
                raise ValueError("legacy binding cannot carry partial explanation provenance")
            if self.matched_source_reference_id is not None or self.matched_alias_ids:
                raise ValueError("legacy binding cannot carry exact match identifiers")
            if self.decision_reason_codes:
                raise ValueError("legacy binding cannot carry decision reason codes")
            return self
        if any(value is None for value in base_provenance) or not self.decision_reason_codes:
            raise ValueError("explainable binding requires complete provenance and reason codes")
        digests = (
            self.source_profile_digest,
            self.resolver_configuration_digest,
            self.candidate_set_digest,
        )
        if any(not re.fullmatch(r"[a-f0-9]{64}", value or "") for value in digests):
            raise ValueError("binding explanation digests must be lowercase SHA-256")
        if (
            self.matched_source_reference_id is not None
            and self.resolution_basis != BindingResolutionBasis.SOURCE_REFERENCE
        ):
            raise ValueError("matched source reference requires source-reference basis")
        if self.matched_alias_ids and self.resolution_basis not in {
            BindingResolutionBasis.APPROVED_ALIAS,
            BindingResolutionBasis.MIXED_NAME_ALIAS,
        }:
            raise ValueError("matched aliases require alias resolution basis")
        if self.resolution_basis == BindingResolutionBasis.REVIEWED_CONTEXTUAL:
            if any(value is None for value in review_values):
                raise ValueError("reviewed binding requires case and decision provenance")
            if BindingDecisionReason.REVIEWER_SELECTED_OBJECT not in self.decision_reason_codes:
                raise ValueError("reviewed binding requires its reviewer-selection reason")
        elif any(value is not None for value in review_values):
            raise ValueError("only reviewed bindings may carry review provenance")
        if self.resolution_basis == BindingResolutionBasis.QUALIFIED_CONTEXTUAL:
            if any(value is None for value in contextual_values):
                raise ValueError("qualified contextual binding requires complete provenance")
            if (
                BindingDecisionReason.QUALIFIED_CONTEXTUAL_POLICY
                not in self.decision_reason_codes
            ):
                raise ValueError("qualified contextual binding requires its policy reason")
            if any(
                not re.fullmatch(r"[a-f0-9]{64}", value or "")
                for value in contextual_values[1:]
            ):
                raise ValueError("contextual binding digests must be lowercase SHA-256")
        elif any(value is not None for value in contextual_values):
            raise ValueError(
                "only qualified contextual bindings may carry qualification provenance"
            )
        if self.resolution_basis == BindingResolutionBasis.LLM_ADJUDICATED:
            if any(value is None for value in ambiguity_values):
                raise ValueError("LLM-adjudicated binding requires case and attempt provenance")
            if BindingDecisionReason.LLM_SELECTED_OBJECT not in self.decision_reason_codes:
                raise ValueError("LLM-adjudicated binding requires its selection reason")
        elif any(value is not None for value in ambiguity_values):
            raise ValueError("only LLM-adjudicated bindings may carry ambiguity provenance")
        return self

    @property
    def is_current(self) -> bool:
        return self.superseded_by_binding_id is None


class GroundingResult(Contract):
    meaning: NonEmpty
    resolutions: tuple[Resolution, ...]
    object_registry_version: Annotated[int, Field(ge=0)]

    @property
    def is_complete(self) -> bool:
        return all(item.kind == ResolutionKind.RESOLVED for item in self.resolutions)


class RegisterObjectRequest(Contract):
    tenant_id: TenantId
    kind: ObjectKind
    canonical_name: NonEmpty
    source_reference: SourceReferenceInput | None = None

    @model_validator(mode="after")
    def canonical_name_is_not_blank(self) -> "RegisterObjectRequest":
        if not self.canonical_name.strip():
            raise ValueError("canonical_name cannot be blank")
        return self


class AddAliasRequest(Contract):
    tenant_id: TenantId
    object_id: ObjectId
    alias: NonEmpty

    @model_validator(mode="after")
    def alias_is_not_blank(self) -> "AddAliasRequest":
        if not self.alias.strip():
            raise ValueError("alias cannot be blank")
        return self


class AddSourceReferenceRequest(Contract):
    tenant_id: TenantId
    object_id: ObjectId
    source_reference: SourceReferenceInput


class SetAliasStatusRequest(Contract):
    tenant_id: TenantId
    object_id: ObjectId
    alias: NonEmpty
    status: ObjectAliasStatus
    evidence_id: EvidenceId
    provenance_id: NonEmpty

    @model_validator(mode="after")
    def alias_is_not_blank(self) -> "SetAliasStatusRequest":
        if not self.alias.strip():
            raise ValueError("alias cannot be blank")
        return self


class ReassignSourceReferenceRequest(Contract):
    tenant_id: TenantId
    target_object_id: ObjectId
    source_reference: SourceReferenceInput
    valid_from: datetime
    valid_to: datetime | None = None
    evidence_id: EvidenceId
    provenance_id: NonEmpty
    expected_current_source_reference_id: NonEmpty

    @model_validator(mode="after")
    def valid_effective_time(self) -> "ReassignSourceReferenceRequest":
        _validate_optional_interval(self.valid_from, self.valid_to)
        return self


class SetCanonicalNameRequest(Contract):
    tenant_id: TenantId
    object_id: ObjectId
    canonical_name: NonEmpty
    evidence_id: EvidenceId
    provenance_id: NonEmpty

    @model_validator(mode="after")
    def canonical_name_is_not_blank(self) -> "SetCanonicalNameRequest":
        if not self.canonical_name.strip():
            raise ValueError("canonical_name cannot be blank")
        return self


class BindEvidenceRequest(Contract):
    tenant_id: TenantId
    evidence_id: EvidenceId
    mention: Mention
    resolver_version: NonEmpty
    principal: PrincipalContext
    source_reference: SourceReferenceInput | None = None
    reviewed_object_id: ObjectId | None = None
    qualified_contextual_object_id: ObjectId | None = None
    adjudicated_object_id: ObjectId | None = None
    expected_current_binding_id: str | None = None
    expected_object_registry_version: Annotated[int, Field(ge=0)] | None = None
    expected_binding_watermark: Annotated[int, Field(ge=0)] | None = None
    explanation: BindingExplanationInput | None = None
    allowed_object_kinds: tuple[ObjectKind, ...] = ()

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> "BindEvidenceRequest":
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("binding Principal and request tenant must match")
        if len(set(self.allowed_object_kinds)) != len(self.allowed_object_kinds):
            raise ValueError("binding allowed Object kinds must be unique")
        if tuple(sorted(self.allowed_object_kinds, key=lambda item: item.value)) != (
            self.allowed_object_kinds
        ):
            raise ValueError("binding allowed Object kinds must be stably ordered")
        if self.allowed_object_kinds and self.explanation is None:
            raise ValueError("binding kind constraints require ER explanation provenance")
        if sum(
            value is not None
            for value in (
                self.reviewed_object_id,
                self.qualified_contextual_object_id,
                self.adjudicated_object_id,
            )
        ) > 1:
            raise ValueError("reviewed, contextual and LLM selections are mutually exclusive")
        if self.reviewed_object_id is not None:
            if self.source_reference is not None:
                raise ValueError("reviewed binding cannot also claim a source reference")
            if (
                self.explanation is None
                or self.explanation.candidate_set_digest is None
                or self.explanation.review_case_id is None
                or self.explanation.review_decision_id is None
            ):
                raise ValueError("reviewed binding requires complete reviewed explanation")
        elif self.explanation is not None and self.explanation.review_case_id is not None:
            raise ValueError("review provenance requires a reviewed Object selection")
        if self.qualified_contextual_object_id is not None:
            if self.source_reference is not None:
                raise ValueError("qualified contextual binding cannot claim a source reference")
            if (
                self.explanation is None
                or self.explanation.candidate_set_digest is None
                or self.explanation.contextual_shadow_receipt_id is None
            ):
                raise ValueError(
                    "qualified contextual binding requires complete qualification explanation"
                )
            if (
                self.expected_object_registry_version is None
                or self.expected_binding_watermark is None
            ):
                raise ValueError(
                    "qualified contextual binding requires frozen Registry and binding cutoffs"
                )
        elif (
            self.explanation is not None
            and self.explanation.contextual_shadow_receipt_id is not None
        ):
            raise ValueError(
                "qualified contextual provenance requires a qualified Object selection"
            )
        elif (
            self.expected_object_registry_version is not None
            or self.expected_binding_watermark is not None
        ):
            raise ValueError("frozen contextual cutoffs require a qualified Object selection")
        if self.adjudicated_object_id is not None:
            if self.source_reference is not None:
                raise ValueError("LLM-adjudicated binding cannot claim a source reference")
            if (
                self.explanation is None
                or self.explanation.candidate_set_digest is None
                or self.explanation.ambiguity_case_id is None
                or self.explanation.ambiguity_attempt_id is None
            ):
                raise ValueError(
                    "LLM-adjudicated binding requires complete ambiguity provenance"
                )
        elif self.explanation is not None and self.explanation.ambiguity_case_id is not None:
            raise ValueError("ambiguity provenance requires an LLM-adjudicated selection")
        return self


class MergeObjectsRequest(Contract):
    tenant_id: TenantId
    source_object_id: ObjectId
    target_object_id: ObjectId
    expected_object_registry_version: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def distinct_objects(self) -> "MergeObjectsRequest":
        if self.source_object_id == self.target_object_id:
            raise ValueError("an Object cannot be merged into itself")
        return self


class ObjectMerge(Contract):
    merge_id: NonEmpty
    tenant_id: TenantId
    source_object_id: ObjectId
    target_object_id: ObjectId
    object_registry_version: Annotated[int, Field(ge=1)]
    created_at: datetime


class ObjectMutationDisposition(StrEnum):
    CREATED = "created"
    MATCHED_EXISTING_SOURCE_REFERENCE = "matched_existing_source_reference"
    ALIAS_ADDED = "alias_added"
    ALIAS_ALREADY_PRESENT = "alias_already_present"
    SOURCE_REFERENCE_ADDED = "source_reference_added"
    SOURCE_REFERENCE_ALREADY_PRESENT = "source_reference_already_present"
    ALIAS_APPROVED = "alias_approved"
    ALIAS_REJECTED = "alias_rejected"
    ALIAS_SUPERSEDED = "alias_superseded"
    ALIAS_STATUS_UNCHANGED = "alias_status_unchanged"
    SOURCE_REFERENCE_REASSIGNED = "source_reference_reassigned"
    CANONICAL_NAME_CHANGED = "canonical_name_changed"
    CANONICAL_NAME_UNCHANGED = "canonical_name_unchanged"


class BindingDisposition(StrEnum):
    CREATED = "created"
    UNCHANGED = "unchanged"
    CORRECTED = "corrected"


class ObjectMutationResult(Contract):
    result: Literal["object_mutation"] = "object_mutation"
    object: Object
    disposition: ObjectMutationDisposition
    object_registry_version: Annotated[int, Field(ge=1)]
    event_id: str | None = None


class BindingMutationResult(Contract):
    result: Literal["binding_mutation"] = "binding_mutation"
    binding: EvidenceObjectBinding
    disposition: BindingDisposition
    binding_watermark: Annotated[int, Field(ge=1)]
    event_id: str | None = None


class MergeMutationResult(Contract):
    result: Literal["merge_mutation"] = "merge_mutation"
    merge: ObjectMerge
    representative: Object
    object_registry_version: Annotated[int, Field(ge=1)]
    event_id: NonEmpty


ObjectCommandResult = Annotated[
    ObjectMutationResult | BindingMutationResult | MergeMutationResult,
    Field(discriminator="result"),
]


class ObjectEventKind(StrEnum):
    OBJECT_REGISTERED = "object_registered"
    ALIAS_ADDED = "alias_added"
    SOURCE_REFERENCE_ADDED = "source_reference_added"
    ALIAS_STATUS_CHANGED = "alias_status_changed"
    SOURCE_REFERENCE_REASSIGNED = "source_reference_reassigned"
    CANONICAL_NAME_CHANGED = "canonical_name_changed"
    BINDING_DECIDED = "binding_decided"
    BINDING_CORRECTED = "binding_corrected"
    OBJECT_MERGED = "object_merged"


class ObjectOutboxStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    PUBLISHED = "published"


class ObjectOutboxEvent(Contract):
    event_id: NonEmpty
    tenant_id: TenantId
    event_kind: ObjectEventKind
    object_id: ObjectId | None = None
    binding_id: str | None = None
    merge_id: str | None = None
    object_registry_version: Annotated[int, Field(ge=0)]
    binding_sequence: Annotated[int, Field(ge=0)]
    status: ObjectOutboxStatus
    attempts: Annotated[int, Field(ge=0)]
    created_at: datetime
    lease_until: datetime | None = None
    claimed_by: str | None = None

    @model_validator(mode="after")
    def validate_subject_and_lease(self) -> "ObjectOutboxEvent":
        is_binding = self.event_kind in {
            ObjectEventKind.BINDING_DECIDED,
            ObjectEventKind.BINDING_CORRECTED,
        }
        is_merge = self.event_kind == ObjectEventKind.OBJECT_MERGED
        if is_binding and self.binding_id is None:
            raise ValueError("binding events require binding_id")
        if is_merge and self.merge_id is None:
            raise ValueError("Object merge events require merge_id")
        if not is_merge and self.merge_id is not None:
            raise ValueError("only Object merge events may carry merge_id")
        if not is_binding and self.object_id is None:
            raise ValueError("Object events require object_id")
        leased = self.lease_until is not None or self.claimed_by is not None
        if self.status == ObjectOutboxStatus.PROCESSING:
            if self.lease_until is None or self.claimed_by is None:
                raise ValueError("processing events require a complete lease")
        elif leased:
            raise ValueError("only processing events may hold a lease")
        return self
