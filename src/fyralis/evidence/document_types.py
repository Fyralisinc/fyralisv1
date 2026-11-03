from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.evidence.types import Evidence
from fyralis.foundation import AccessLabel, Contract, EvidenceId, SourceInstanceId, TenantId

NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class DocumentBlockKind(StrEnum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST_ITEM = "list_item"
    TABLE = "table"
    CODE = "code"
    QUOTE = "quote"
    CALLOUT = "callout"
    SEPARATOR = "separator"


class DocumentSectionKind(StrEnum):
    TEXT = "text"
    TABLE = "table"
    CODE = "code"


class DocumentAlignment(StrEnum):
    NATIVE_EXACT = "native_exact"
    DIGEST_EXACT = "digest_exact"
    DETERMINISTIC_STRUCTURAL = "deterministic_structural"
    NEW = "new"
    AMBIGUOUS_NEW = "ambiguous_new"


class DocumentChangeKind(StrEnum):
    UNCHANGED = "unchanged"
    MOVED = "moved"
    ADDED = "added"
    CHANGED = "changed"
    REMOVED = "removed"


class EntitlementCapability(StrEnum):
    FINE_GRAINED = "fine_grained"
    COARSE_ORGANIZATION = "coarse_organization"
    UNAVAILABLE = "unavailable"


class DocumentRouteStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    PUBLISHED = "published"


class DocumentBlock(Contract):
    kind: DocumentBlockKind
    text: str = ""
    native_block_id: str | None = None
    parent_native_block_id: str | None = None
    heading_level: Annotated[int, Field(ge=1, le=6)] | None = None
    source_locator: str | None = None
    attributes: tuple[tuple[str, str], ...] = ()

    @model_validator(mode="after")
    def valid_shape(self) -> "DocumentBlock":
        if self.kind == DocumentBlockKind.HEADING and self.heading_level is None:
            raise ValueError("heading blocks require heading_level")
        if self.kind != DocumentBlockKind.HEADING and self.heading_level is not None:
            raise ValueError("only heading blocks may set heading_level")
        keys = [key for key, _ in self.attributes]
        if len(keys) != len(set(keys)):
            raise ValueError("document block attribute keys must be unique")
        if self.kind != DocumentBlockKind.SEPARATOR and not self.text.strip():
            raise ValueError("non-separator document blocks require text")
        return self


class DocumentEntitlement(Contract):
    capability: EntitlementCapability
    tenant_visible: bool = False
    allowed_principal_ids: tuple[NonEmpty, ...] = ()
    allowed_group_ids: tuple[NonEmpty, ...] = ()
    source_acl_version: str | None = None
    observed_at: datetime

    @model_validator(mode="after")
    def valid_entitlement(self) -> "DocumentEntitlement":
        if self.observed_at.tzinfo is None:
            raise ValueError("entitlement observation time must be timezone-aware")
        if len(self.allowed_principal_ids) != len(set(self.allowed_principal_ids)):
            raise ValueError("allowed principal IDs must be unique")
        if len(self.allowed_group_ids) != len(set(self.allowed_group_ids)):
            raise ValueError("allowed group IDs must be unique")
        if self.capability == EntitlementCapability.UNAVAILABLE and (
            self.tenant_visible or self.allowed_principal_ids or self.allowed_group_ids
        ):
            raise ValueError("unavailable entitlement cannot assert an allow list")
        if self.capability == EntitlementCapability.COARSE_ORGANIZATION and not self.tenant_visible:
            raise ValueError("coarse organization entitlement requires tenant visibility")
        return self


class DocumentOccurrence(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    document_key: NonEmpty
    revision_key: NonEmpty
    predecessor_revision_key: str | None = None
    revision_order: Annotated[int, Field(ge=0)]
    title: NonEmpty
    source_locator: NonEmpty
    mime_type: NonEmpty
    source_created_at: datetime | None = None
    source_updated_at: datetime | None = None
    author_locator: str | None = None
    access: AccessLabel
    entitlement: DocumentEntitlement
    is_deleted: bool = False
    is_complete: bool = True
    raw_content_digest: Digest
    blocks: tuple[DocumentBlock, ...] = ()
    attributes: tuple[tuple[str, str], ...] = ()

    @model_validator(mode="after")
    def coherent_occurrence(self) -> "DocumentOccurrence":
        if self.access.tenant_id != self.tenant_id:
            raise ValueError("document and arrival access tenants must match")
        for instant in (self.source_created_at, self.source_updated_at):
            if instant is not None and instant.tzinfo is None:
                raise ValueError("document source timestamps must be timezone-aware")
        keys = [key for key, _ in self.attributes]
        if len(keys) != len(set(keys)):
            raise ValueError("document attribute keys must be unique")
        if any(not key.strip() or not value.strip() for key, value in self.attributes):
            raise ValueError("document attributes cannot be blank")
        if self.is_deleted and self.blocks:
            raise ValueError("deleted document occurrences cannot contain blocks")
        if self.is_complete and not self.is_deleted and not self.blocks:
            raise ValueError("complete live document occurrences require blocks")
        return self


class PriorDocumentSection(Contract):
    section_key: NonEmpty
    ordinal: Annotated[int, Field(ge=1)]
    heading_path: tuple[NonEmpty, ...]
    content_digest: Digest
    native_block_ids: tuple[NonEmpty, ...] = ()
    evidence_id: EvidenceId | None = None


class DocumentSectionCandidate(Contract):
    section_key: NonEmpty
    ordinal: Annotated[int, Field(ge=1)]
    parent_section_key: str | None = None
    heading_path: tuple[NonEmpty, ...]
    section_kind: DocumentSectionKind
    content: NonEmpty
    content_digest: Digest
    native_block_ids: tuple[NonEmpty, ...] = ()
    source_locator: NonEmpty
    alignment: DocumentAlignment
    prior_section_key: str | None = None

    @model_validator(mode="after")
    def valid_section(self) -> "DocumentSectionCandidate":
        if not self.content.strip():
            raise ValueError("document section content cannot be blank")
        if len(self.native_block_ids) != len(set(self.native_block_ids)):
            raise ValueError("native block IDs must be unique within a section")
        if (
            self.alignment
            in {
                DocumentAlignment.NATIVE_EXACT,
                DocumentAlignment.DIGEST_EXACT,
                DocumentAlignment.DETERMINISTIC_STRUCTURAL,
            }
            and self.prior_section_key is None
        ):
            raise ValueError("aligned sections require a prior section key")
        return self


class NormalizedDocumentRevision(Contract):
    occurrence: DocumentOccurrence
    normalizer_policy_id: NonEmpty
    normalizer_policy_digest: Digest
    normalized_content_digest: Digest
    sections: tuple[DocumentSectionCandidate, ...]
    removed_prior_section_keys: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def complete_manifest(self) -> "NormalizedDocumentRevision":
        if not self.occurrence.is_complete:
            raise ValueError("only complete occurrences can become normalized revisions")
        if self.occurrence.is_deleted:
            if self.sections:
                raise ValueError("deleted revisions cannot contain sections")
        elif not self.sections:
            raise ValueError("live normalized revisions require sections")
        ordinals = [section.ordinal for section in self.sections]
        if ordinals != list(range(1, len(self.sections) + 1)):
            raise ValueError("document section ordinals must be contiguous and ordered")
        section_keys = [section.section_key for section in self.sections]
        if len(section_keys) != len(set(section_keys)):
            raise ValueError("document section keys must be unique")
        if set(section_keys) & set(self.removed_prior_section_keys):
            raise ValueError("active and removed section keys cannot overlap")
        return self


class DocumentManifestSection(Contract):
    section_key: NonEmpty
    ordinal: Annotated[int, Field(ge=1)]
    parent_section_key: str | None = None
    heading_path: tuple[NonEmpty, ...]
    section_kind: DocumentSectionKind
    evidence_id: EvidenceId
    content_digest: Digest
    native_block_ids: tuple[NonEmpty, ...] = ()
    source_locator: NonEmpty
    alignment: DocumentAlignment
    change_kind: DocumentChangeKind


class DocumentManifest(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    document_key: NonEmpty
    revision_key: NonEmpty
    title: NonEmpty
    source_locator: NonEmpty
    generation: Annotated[int, Field(ge=1)]
    catalog_version: Annotated[int, Field(ge=1)]
    entitlement_version: Annotated[int, Field(ge=1)]
    is_active: bool
    sections: tuple[DocumentManifestSection, ...]


class DocumentHeadLineage(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    document_key: NonEmpty
    current_revision_key: NonEmpty
    predecessor_revision_key: str | None = None


class DocumentCitationMetadata(Contract):
    evidence_id: EvidenceId
    document_key: NonEmpty
    document_title: NonEmpty
    document_revision_key: NonEmpty
    section_key: NonEmpty
    section_ordinal: Annotated[int, Field(ge=1)]
    section_kind: DocumentSectionKind
    heading_path: tuple[NonEmpty, ...]
    source_locator: NonEmpty
    catalog_version: Annotated[int, Field(ge=1)]


class DocumentRouteMember(Contract):
    ordinal: Annotated[int, Field(ge=1)]
    change_kind: DocumentChangeKind
    section_key: NonEmpty
    old_evidence_id: EvidenceId | None = None
    new_evidence_id: EvidenceId | None = None

    @model_validator(mode="after")
    def change_shape(self) -> "DocumentRouteMember":
        expected = {
            DocumentChangeKind.ADDED: self.old_evidence_id is None
            and self.new_evidence_id is not None,
            DocumentChangeKind.CHANGED: self.old_evidence_id is not None
            and self.new_evidence_id is not None,
            DocumentChangeKind.REMOVED: self.old_evidence_id is not None
            and self.new_evidence_id is None,
            DocumentChangeKind.UNCHANGED: False,
            DocumentChangeKind.MOVED: False,
        }[self.change_kind]
        if not expected:
            raise ValueError("document route member IDs do not match change kind")
        return self


class DocumentRouteEvent(Contract):
    event_id: NonEmpty
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    document_key: NonEmpty
    revision_key: NonEmpty
    generation: Annotated[int, Field(ge=1)]
    manifest_digest: Digest
    entitlement_version: Annotated[int, Field(ge=1)]
    members: tuple[DocumentRouteMember, ...]
    status: DocumentRouteStatus
    attempts: Annotated[int, Field(ge=0)]
    created_at: datetime
    lease_until: datetime | None = None
    claimed_by: str | None = None

    @model_validator(mode="after")
    def route_lease(self) -> "DocumentRouteEvent":
        if not self.members:
            raise ValueError("document routes require semantic changes")
        if self.status == DocumentRouteStatus.PROCESSING:
            if self.lease_until is None or self.claimed_by is None:
                raise ValueError("processing document routes require a complete lease")
        elif self.lease_until is not None or self.claimed_by is not None:
            raise ValueError("only processing document routes may hold a lease")
        return self


class DocumentIngestReceipt(Contract):
    command_id: NonEmpty
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    document_key: NonEmpty
    revision_key: NonEmpty
    request_digest: Digest
    manifest_digest: Digest
    generation: Annotated[int, Field(ge=1)]
    catalog_version: Annotated[int, Field(ge=1)]
    entitlement_version: Annotated[int, Field(ge=1)]
    section_count: Annotated[int, Field(ge=0)]
    inserted_evidence: tuple[Evidence, ...]
    unchanged_sections: Annotated[int, Field(ge=0)]
    moved_sections: Annotated[int, Field(ge=0)]
    added_sections: Annotated[int, Field(ge=0)]
    changed_sections: Annotated[int, Field(ge=0)]
    removed_sections: Annotated[int, Field(ge=0)]
    route_event_id: str | None = None
    committed_at: datetime


class DocumentEntitlementReceipt(Contract):
    command_id: NonEmpty
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    document_key: NonEmpty
    request_digest: Digest
    entitlement_version: Annotated[int, Field(ge=1)]
    changed: bool
    committed_at: datetime
