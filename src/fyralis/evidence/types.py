from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import AccessLabel, Contract, EvidenceId, SourceInstanceId, TenantId

NonEmpty = Annotated[str, Field(min_length=1)]


class EvidenceKind(StrEnum):
    MESSAGE = "message"
    DOCUMENT = "document"
    TICKET = "ticket"
    EVENT = "event"


class RevisionCapability(StrEnum):
    FULL_SNAPSHOT_TOTAL_ORDER = "full_snapshot_total_order"
    PATCH_PREDECESSOR_CHAIN = "patch_predecessor_chain"
    IMMUTABLE_EVENT = "immutable_event"


class SourceDescriptor(Contract):
    source_instance_id: SourceInstanceId
    tenant_id: TenantId
    descriptor_version: Annotated[int, Field(ge=1)]
    source_type: NonEmpty
    semantic_role: NonEmpty
    authority_notes: NonEmpty
    freshness_notes: NonEmpty
    revision_capability: RevisionCapability


class EvidenceCandidate(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    source_item_key: NonEmpty
    revision_key: NonEmpty
    predecessor_revision_key: str | None = None
    revision_order: Annotated[int, Field(ge=0)] | None = None
    kind: EvidenceKind
    content: NonEmpty
    source_created_at: datetime | None = None
    source_updated_at: datetime | None = None
    author_locator: str | None = None
    source_locator: NonEmpty
    access: AccessLabel
    attributes: tuple[tuple[str, str], ...] = ()

    @model_validator(mode="after")
    def tenant_matches_access(self) -> "EvidenceCandidate":
        if self.tenant_id != self.access.tenant_id:
            raise ValueError("Evidence tenant must match its access label")
        if not self.content.strip():
            raise ValueError("Evidence content cannot be blank")
        timestamps = (self.source_created_at, self.source_updated_at)
        if any(value is not None and value.tzinfo is None for value in timestamps):
            raise ValueError("source timestamps must be timezone-aware")
        keys = [key for key, _ in self.attributes]
        if len(keys) != len(set(keys)):
            raise ValueError("Evidence attribute keys must be unique")
        return self


class Evidence(Contract):
    evidence_id: EvidenceId
    evidence_sequence: Annotated[int, Field(ge=1)]
    source_descriptor_version: Annotated[int, Field(ge=1)]
    candidate: EvidenceCandidate
    stable_payload_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    recorded_at: datetime
    historical_no_semantic_route: bool = False


class SemanticRoute(StrEnum):
    ASSIMILATE = "assimilate"
    RECONCILE = "reconcile"
    NONE = "none"


class AppendDisposition(StrEnum):
    INSERTED_INITIAL = "inserted_initial"
    INSERTED_HEAD_ADVANCE = "inserted_head_advance"
    INSERTED_HISTORICAL = "inserted_historical"
    INSERTED_REVISION_GAP = "inserted_revision_gap"
    INSERTED_REVISION_CONFLICT = "inserted_revision_conflict"
    DUPLICATE = "duplicate"


class AppendResult(Contract):
    evidence: Evidence
    disposition: AppendDisposition
    semantic_route: SemanticRoute
    old_head_evidence_id: EvidenceId | None = None
    new_head_evidence_id: EvidenceId | None = None

    @model_validator(mode="after")
    def disposition_matches_route(self) -> "AppendResult":
        expected = {
            AppendDisposition.INSERTED_INITIAL: SemanticRoute.ASSIMILATE,
            AppendDisposition.INSERTED_HEAD_ADVANCE: SemanticRoute.RECONCILE,
            AppendDisposition.INSERTED_HISTORICAL: SemanticRoute.NONE,
            AppendDisposition.INSERTED_REVISION_GAP: SemanticRoute.NONE,
            AppendDisposition.INSERTED_REVISION_CONFLICT: SemanticRoute.NONE,
            AppendDisposition.DUPLICATE: SemanticRoute.NONE,
        }[self.disposition]
        if self.semantic_route != expected:
            raise ValueError("append disposition and semantic route disagree")
        if self.semantic_route != SemanticRoute.NONE and self.new_head_evidence_id is None:
            raise ValueError("a routed append requires a new head")
        return self


class SourceHead(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    source_item_key: NonEmpty
    evidence_id: EvidenceId
    revision_key: NonEmpty
    revision_order: int | None = None
    revision_capability: RevisionCapability


class OutboxStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    PUBLISHED = "published"


class RouteReadinessPolicy(StrEnum):
    SOURCE_INGESTION_V1 = "source_ingestion_v1"


class EvidenceRouteEvent(Contract):
    event_id: NonEmpty
    tenant_id: TenantId
    evidence_id: EvidenceId
    semantic_route: SemanticRoute
    old_head_evidence_id: EvidenceId | None = None
    new_head_evidence_id: EvidenceId
    status: OutboxStatus
    attempts: Annotated[int, Field(ge=0)]
    created_at: datetime
    lease_until: datetime | None = None
    claimed_by: str | None = None
    route_readiness_policy: RouteReadinessPolicy | None = None

    @model_validator(mode="after")
    def validate_route_and_lease(self) -> "EvidenceRouteEvent":
        if self.semantic_route == SemanticRoute.NONE:
            raise ValueError("outbox events require assimilation or reconciliation")
        leased = self.lease_until is not None or self.claimed_by is not None
        if self.status == OutboxStatus.PROCESSING:
            if self.lease_until is None or self.claimed_by is None:
                raise ValueError("processing events require a complete lease")
        elif leased:
            raise ValueError("only processing events may hold a lease")
        return self
