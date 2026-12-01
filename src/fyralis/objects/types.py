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


class ObjectKind(StrEnum):
    PERSON = "person"
    ORGANIZATION = "organization"
    PROJECT = "project"
    SYSTEM = "system"
    DOCUMENT = "document"
    REPOSITORY = "repository"
    MEETING = "meeting"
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
    created_at: datetime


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


class ResolutionKind(StrEnum):
    RESOLVED = "resolved"
    AMBIGUOUS = "ambiguous"
    UNRESOLVED = "unresolved"
    ATTRIBUTED = "attributed"


class Resolution(Contract):
    mention: Mention
    kind: ResolutionKind
    object_handles: tuple[RunHandle, ...] = ()
    explanation: NonEmpty

    @model_validator(mode="after")
    def shape_matches_kind(self) -> "Resolution":
        if any(handle.kind != HandleKind.OBJECT for handle in self.object_handles):
            raise ValueError("Object resolutions may contain only Object handles")
        if self.kind == ResolutionKind.ATTRIBUTED:
            raise ValueError("exact-name resolution cannot establish speaker attribution")
        count = len(self.object_handles)
        if self.kind == ResolutionKind.RESOLVED and count != 1:
            raise ValueError("resolved mentions require exactly one Object")
        if self.kind == ResolutionKind.AMBIGUOUS and count < 2:
            raise ValueError("ambiguous mentions require at least two candidates")
        if self.kind == ResolutionKind.UNRESOLVED and count:
            raise ValueError("unresolved mentions cannot contain candidates")
        return self


class EvidenceObjectBinding(Contract):
    binding_id: NonEmpty
    tenant_id: TenantId
    evidence_id: EvidenceId
    mention: Mention | None = None
    decision_key: NonEmpty | None = Field(default=None, exclude_if=lambda v: v is None)
    subject: NonEmpty | None = Field(default=None, exclude_if=lambda v: v is None)
    resolution_kind: ResolutionKind
    object_ids: tuple[ObjectId, ...] = ()
    resolver_version: NonEmpty
    binding_sequence: Annotated[int, Field(ge=1)]
    object_registry_version: Annotated[int, Field(ge=0)]
    supersedes_binding_id: str | None = None
    superseded_by_binding_id: str | None = None
    created_at: datetime

    @model_validator(mode="after")
    def objects_match_resolution(self) -> "EvidenceObjectBinding":
        if self.mention is None:
            if self.decision_key is None or self.subject is None:
                raise ValueError("source-local binding requires its decision key and subject")
        elif self.decision_key is not None or self.subject is not None:
            raise ValueError("binding has either a mention or a source-local decision")
        count = len(self.object_ids)
        if self.resolution_kind == ResolutionKind.ATTRIBUTED and count != 1:
            raise ValueError("attributed bindings require exactly one author")
        if self.resolution_kind == ResolutionKind.RESOLVED and count < 1:
            raise ValueError("resolved bindings require a nonempty set of identified Objects")
        if self.resolution_kind == ResolutionKind.AMBIGUOUS and count < 2:
            raise ValueError("ambiguous decisions require at least two Object candidates")
        if self.resolution_kind == ResolutionKind.UNRESOLVED and count:
            raise ValueError("unresolved decisions cannot contain Objects")
        if len(set(self.object_ids)) != count:
            raise ValueError("binding Object candidates must be unique")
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


class BindEvidenceRequest(Contract):
    tenant_id: TenantId
    evidence_id: EvidenceId
    mention: Mention
    resolver_version: NonEmpty
    principal: PrincipalContext
    source_reference: SourceReferenceInput | None = None
    expected_current_binding_id: str | None = None

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> "BindEvidenceRequest":
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("binding Principal and request tenant must match")
        return self


class ContextualBindEvidenceRequest(BindEvidenceRequest):
    """Trusted contextual commit; source references retain their independent exact route."""

    # Trusted historical invalidation below admits no new source-local identity.
    mention: Mention | None = None  # type: ignore[assignment]
    decision_key: NonEmpty | None = Field(default=None, exclude_if=lambda v: v is None)
    subject: NonEmpty | None = Field(default=None, exclude_if=lambda v: v is None)
    selected_object_ids: tuple[ObjectId, ...]
    collective: bool = False
    author_fallback: bool = False
    support_evidence_ids: tuple[EvidenceId, ...] = Field(min_length=1)
    expected_registry_version: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def no_source_override(self) -> "ContextualBindEvidenceRequest":
        if self.mention is None:
            if (
                self.expected_current_binding_id is None
                or self.decision_key is None
                or self.subject is None
                or self.selected_object_ids
                or self.author_fallback
                or self.collective
            ):
                raise ValueError("source-local history permits only explicit existing invalidation")
        elif self.decision_key is not None or self.subject is not None:
            raise ValueError("mention binding cannot replace a source-local decision")
        if self.source_reference is not None:
            raise ValueError("contextual binding cannot override a native source identity")
        if self.author_fallback and (self.collective or len(self.selected_object_ids) != 1):
            raise ValueError("author fallback requires one author and no collective")
        if self.collective and len(self.selected_object_ids) < 2:
            raise ValueError("collective binding requires at least two identified members")
        if len(set(self.selected_object_ids)) != len(self.selected_object_ids):
            raise ValueError("duplicate selected identities")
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


class CorrectIdentityRequest(MergeObjectsRequest):
    """Explicit operator correction of a source-derived identity, including a mistaken kind."""

    principal: PrincipalContext
    evidence_id: EvidenceId
    quote: NonEmpty
    reason: NonEmpty

    @model_validator(mode="after")
    def correction_scope(self) -> "CorrectIdentityRequest":
        if (
            self.principal.tenant_id != self.tenant_id
            or not self.quote.strip()
            or not self.reason.strip()
        ):
            raise ValueError("identity correction requires matching principal and nonblank support")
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
