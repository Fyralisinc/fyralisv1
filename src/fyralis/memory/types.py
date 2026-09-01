from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import (
    AccessLabel,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PropositionId,
    RunId,
    TenantId,
)

NonEmpty = Annotated[str, Field(min_length=1)]


class EvidenceRole(StrEnum):
    BASIS = "basis"
    CORROBORATES = "corroborates"


class PropositionEvidence(Contract):
    proposition_id: PropositionId
    evidence_id: EvidenceId
    role: EvidenceRole


class Proposition(Contract):
    proposition_id: PropositionId
    tenant_id: TenantId
    meaning: NonEmpty
    object_ids: frozenset[ObjectId]
    access: AccessLabel
    basis_evidence_ids: frozenset[EvidenceId]
    corroborating_evidence_ids: frozenset[EvidenceId] = frozenset()
    proposition_version: Annotated[int, Field(ge=1)]
    created_by_run: RunId
    created_at: datetime
    retired_at: datetime | None = None
    superseded_by: PropositionId | None = None

    @model_validator(mode="after")
    def validate_semantics(self) -> "Proposition":
        if not self.basis_evidence_ids:
            raise ValueError("a Proposition requires basis Evidence")
        if self.access.tenant_id != self.tenant_id:
            raise ValueError("Proposition and access label tenants must match")
        return self

    @property
    def is_current(self) -> bool:
        return self.retired_at is None and self.superseded_by is None


class MemoryCommit(Contract):
    commit_id: NonEmpty
    tenant_id: TenantId
    semantic_run_id: RunId
    batch_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    semantic_version: Annotated[int, Field(ge=1)]
    created_proposition_ids: tuple[PropositionId, ...]
    affected_proposition_ids: tuple[PropositionId, ...]
    outbox_event_id: NonEmpty
    committed_at: datetime


class MemoryRunContext(Contract):
    tenant_id: TenantId
    semantic_run_id: RunId
    principal: PrincipalContext
    expected_object_registry_version: Annotated[int, Field(ge=0)]
    expected_current_binding_ids: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def principal_matches_tenant(self) -> "MemoryRunContext":
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("Memory run Principal and tenant must match")
        if len(self.expected_current_binding_ids) != len(set(self.expected_current_binding_ids)):
            raise ValueError("expected current binding IDs must be unique")
        return self


class PropositionHistory(Contract):
    requested_proposition_id: PropositionId
    propositions: tuple[Proposition, ...]


class MemoryOutboxEvent(Contract):
    event_id: NonEmpty
    tenant_id: TenantId
    commit_id: NonEmpty
    semantic_version: Annotated[int, Field(ge=1)]
    status: Annotated[str, Field(pattern=r"^(pending|processing|published)$")]
    attempts: Annotated[int, Field(ge=0)]
    created_at: datetime
    lease_until: datetime | None = None
    claimed_by: str | None = None

    @model_validator(mode="after")
    def validate_lease(self) -> "MemoryOutboxEvent":
        leased = self.lease_until is not None or self.claimed_by is not None
        if self.status == "processing":
            if self.lease_until is None or self.claimed_by is None:
                raise ValueError("processing Memory events require a complete lease")
        elif leased:
            raise ValueError("only processing Memory events may hold a lease")
        return self
