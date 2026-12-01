from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from fyralis.foundation import Contract, EvidenceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]
NonNegativeInteger = Annotated[int, Field(ge=0)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class NormalizedDeliveryV1(Contract):
    cluster_id: NonBlank
    stream_name: NonBlank
    partition: NonNegativeInteger
    offset: NonNegativeInteger
    envelope_bytes: bytes


class EvidenceStoredPendingGroundingV1(Contract):
    outcome: Literal["EVIDENCE_STORED_PENDING_GROUNDING"]
    tenant_id: TenantId
    command_id: NonBlank
    evidence_id: EvidenceId
    candidate_digest: Sha256Hex
    append_disposition: Literal["inserted_initial", "inserted_head_advance"]
    semantic_route: Literal["assimilate", "reconcile"]
    route_event_id: NonBlank
    route_readiness_policy: Literal["source_ingestion_v1"]
    grounding_work_id: NonBlank
    readiness_state: Literal["PENDING_GROUNDING"]
    normalized_wire_digest: Sha256Hex
    committed_at: datetime


class NoRouteCompleteV1(Contract):
    outcome: Literal["NO_ROUTE_COMPLETE"]
    tenant_id: TenantId
    command_id: NonBlank
    evidence_id: EvidenceId
    candidate_digest: Sha256Hex
    append_disposition: Literal[
        "inserted_historical", "inserted_revision_gap", "inserted_revision_conflict"
    ]
    normalized_wire_digest: Sha256Hex
    committed_at: datetime


class QuarantinedIngestionDeliveryV1(Contract):
    outcome: Literal["QUARANTINED"]
    tenant_id: TenantId
    normalized_wire_digest: Sha256Hex
    reason: NonBlank
    committed_at: datetime


class ControlCompleteV1(Contract):
    outcome: Literal["CONTROL_COMPLETE"]
    payload_digest: Sha256Hex
    schema_version: NonBlank
    committed_at: datetime


class AuthorityTransitionCompleteV1(Contract):
    outcome: Literal["AUTHORITY_TRANSITION_COMPLETE"]
    tenant_id: TenantId
    normalized_wire_digest: Sha256Hex
    record_kind: Literal[
        "access_transition", "item_lifecycle_transition", "project_lifecycle_transition"
    ]
    committed_at: datetime


class UnboundQuarantinedDeliveryV1(Contract):
    outcome: Literal["QUARANTINED"]
    payload_digest: Sha256Hex
    reason: NonBlank
    committed_at: datetime


IngestionDeliveryOutcomeV1 = (
    EvidenceStoredPendingGroundingV1 | NoRouteCompleteV1 | QuarantinedIngestionDeliveryV1
)

PipelineDeliveryOutcomeV1 = (
    ControlCompleteV1 | AuthorityTransitionCompleteV1 | UnboundQuarantinedDeliveryV1
)
