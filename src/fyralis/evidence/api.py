from datetime import datetime
from typing import Protocol

from fyralis.evidence.document_types import (
    DocumentCitationMetadata,
    DocumentEntitlement,
    DocumentEntitlementReceipt,
    DocumentHeadLineage,
    DocumentIngestReceipt,
    DocumentManifest,
    DocumentRouteEvent,
    NormalizedDocumentRevision,
    PriorDocumentSection,
)
from fyralis.evidence.types import (
    AppendResult,
    Evidence,
    EvidenceCandidate,
    EvidenceRouteEvent,
    RouteReadinessPolicy,
    SemanticRoute,
    SourceDescriptor,
    SourceHead,
)
from fyralis.foundation import EvidenceId, PrincipalContext, SourceInstanceId, TenantId


class EvidenceReader(Protocol):
    def visible_ids(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> frozenset[EvidenceId]: ...

    def source_locators(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> dict[EvidenceId, str]: ...

    def get(
        self, tenant_id: TenantId, evidence_id: EvidenceId, principal: PrincipalContext
    ) -> Evidence | None: ...

    def get_many(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> tuple[Evidence, ...]: ...

    def through_sequence(
        self, tenant_id: TenantId, maximum_sequence: int, principal: PrincipalContext
    ) -> tuple[Evidence, ...]: ...


class EvidenceWriter(Protocol):
    def append(
        self,
        candidate: EvidenceCandidate,
        command_id: str,
        *,
        route_readiness_policy: RouteReadinessPolicy | None = None,
    ) -> AppendResult: ...
    def append_for_identity(
        self, candidate: EvidenceCandidate, command_id: str
    ) -> AppendResult: ...

    def release_identity_route(self, tenant_id: TenantId, command_id: str) -> None: ...


class DocumentEvidenceWriter(Protocol):
    def append_document_revision(
        self, revision: NormalizedDocumentRevision, command_id: str
    ) -> DocumentIngestReceipt: ...

    def append_document_entitlement(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        document_key: str,
        entitlement: DocumentEntitlement,
        command_id: str,
        *,
        legacy_command_id: str | None = None,
    ) -> DocumentEntitlementReceipt: ...

    def append_document_entitlement_if_current_attribute(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        document_key: str,
        entitlement: DocumentEntitlement,
        command_id: str,
        *,
        attribute_key: str,
        attribute_value: str,
    ) -> DocumentEntitlementReceipt | None: ...

    def prior_document_sections(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        document_key: str,
        revision_key: str | None,
    ) -> tuple[PriorDocumentSection, ...]: ...

    def current_document_lineage(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        document_key: str,
    ) -> DocumentHeadLineage | None: ...


class DocumentCatalog(Protocol):
    def current_document_keys_by_attribute(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        attribute_key: str,
        attribute_value: str,
    ) -> tuple[str, ...]: ...

    def document_manifest(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        document_key: str,
        principal: PrincipalContext,
        *,
        revision_key: str | None = None,
    ) -> DocumentManifest | None: ...

    def document_citation(
        self,
        tenant_id: TenantId,
        evidence_id: EvidenceId,
        *,
        catalog_version: int,
    ) -> DocumentCitationMetadata | None: ...

    def document_citations(
        self,
        tenant_id: TenantId,
        evidence_ids: tuple[EvidenceId, ...],
        *,
        catalog_version: int,
    ) -> tuple[DocumentCitationMetadata, ...]: ...


class EvidenceVisibilityReader(Protocol):
    def current_document_versions(self, tenant_id: TenantId) -> tuple[int, int]: ...

    def visible_evidence_ids(
        self,
        tenant_id: TenantId,
        evidence_ids: frozenset[EvidenceId],
        principal: PrincipalContext,
        *,
        catalog_version: int | None = None,
        entitlement_version: int | None = None,
    ) -> frozenset[EvidenceId]: ...


class DocumentOutbox(Protocol):
    def claim_document_outbox(
        self,
        tenant_id: TenantId,
        worker_id: str,
        limit: int,
        lease_until: datetime,
        *,
        event_ids: tuple[str, ...] | None = None,
        source_instance_id: SourceInstanceId | None = None,
    ) -> tuple[DocumentRouteEvent, ...]: ...

    def acknowledge_document_outbox(
        self, tenant_id: TenantId, event_id: str, worker_id: str
    ) -> None: ...


class SourceCatalog(Protocol):
    def descriptor(
        self, tenant_id: TenantId, source_instance_id: SourceInstanceId, version: int
    ) -> SourceDescriptor: ...

    def head(
        self, tenant_id: TenantId, source_instance_id: SourceInstanceId, source_item_key: str
    ) -> SourceHead | None: ...


class SourceCatalogWriter(Protocol):
    def register_source(self, descriptor: SourceDescriptor) -> SourceDescriptor: ...


class EvidenceOutbox(Protocol):
    def claim_outbox(
        self,
        tenant_id: TenantId,
        worker_id: str,
        limit: int,
        lease_until: datetime,
        *,
        semantic_route: SemanticRoute | None = None,
        minimum: int = 1,
        source_instance_id: SourceInstanceId | None = None,
        source_principal: PrincipalContext | None = None,
    ) -> tuple[EvidenceRouteEvent, ...]: ...

    def claim_outbox_events(
        self,
        tenant_id: TenantId,
        event_ids: tuple[str, ...],
        worker_id: str,
        lease_until: datetime,
    ) -> tuple[EvidenceRouteEvent, ...]: ...

    def acknowledge_outbox(self, tenant_id: TenantId, event_id: str, worker_id: str) -> None: ...

    def acknowledge_outbox_batch(
        self, tenant_id: TenantId, event_ids: tuple[str, ...], worker_id: str
    ) -> None: ...

    def release_outbox_batch(
        self, tenant_id: TenantId, event_ids: tuple[str, ...], worker_id: str
    ) -> None: ...
