from datetime import datetime
from typing import Protocol

from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, PropositionId, TenantId
from fyralis.memory.edits import MemoryEditBatch
from fyralis.memory.types import (
    MemoryCommit,
    MemoryOutboxEvent,
    MemoryRunContext,
    Proposition,
    PropositionHistory,
)

MAX_MEMORY_READ_PAGE_SIZE = 1_000


class MemoryReader(Protocol):
    def get(
        self,
        tenant_id: TenantId,
        proposition_id: PropositionId,
        principal: PrincipalContext,
        as_of: datetime | None = None,
    ) -> Proposition | None: ...

    def get_many(
        self,
        tenant_id: TenantId,
        proposition_ids: frozenset[PropositionId],
        principal: PrincipalContext,
        as_of: datetime | None = None,
    ) -> tuple[Proposition, ...]: ...

    def current(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        as_of: datetime | None = None,
        *,
        limit: int | None = None,
        after: PropositionId | None = None,
    ) -> tuple[Proposition, ...]: ...

    def current_for_objects(
        self,
        tenant_id: TenantId,
        object_ids: frozenset[ObjectId],
        principal: PrincipalContext,
        as_of: datetime | None = None,
        *,
        limit: int | None = None,
        after: PropositionId | None = None,
    ) -> tuple[Proposition, ...]: ...

    def by_evidence(
        self,
        tenant_id: TenantId,
        evidence_ids: frozenset[EvidenceId],
        principal: PrincipalContext,
        as_of: datetime | None = None,
        *,
        limit: int | None = None,
        after: PropositionId | None = None,
    ) -> tuple[Proposition, ...]: ...

    def history(
        self, tenant_id: TenantId, proposition_id: PropositionId, principal: PrincipalContext
    ) -> PropositionHistory: ...


class MemoryWriter(Protocol):
    def apply(self, batch: MemoryEditBatch, context: MemoryRunContext) -> MemoryCommit: ...


class MemoryOutbox(Protocol):
    def claim_outbox(
        self, tenant_id: TenantId, worker_id: str, limit: int, lease_until: datetime
    ) -> tuple[MemoryOutboxEvent, ...]: ...

    def acknowledge_outbox(self, tenant_id: TenantId, event_id: str, worker_id: str) -> None: ...
