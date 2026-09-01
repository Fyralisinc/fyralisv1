from typing import Protocol

from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, TenantId
from fyralis.retrieval.types import (
    BootstrapRequest,
    CandidateBackendResult,
    CandidateBackendSnapshot,
    CanonicalExposure,
    ContextBundle,
    EvidenceHydration,
    RetrievalSnapshot,
    SearchRequest,
    SearchResultBundle,
)


class Bootstrapper(Protocol):
    def bootstrap(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        request: BootstrapRequest,
    ) -> ContextBundle: ...


class Retriever(Protocol):
    def search(
        self, tenant_id: TenantId, principal: PrincipalContext, request: SearchRequest
    ) -> SearchResultBundle: ...


class ExposureResolver(Protocol):
    def expose(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        context: ContextBundle,
    ) -> CanonicalExposure: ...


class EvidenceHydrator(Protocol):
    def hydrate_evidence(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        evidence_ids: tuple[EvidenceId, ...],
    ) -> EvidenceHydration: ...


class CandidateSearchBackend(Protocol):
    """Optional candidate-only acceleration; canonical PostgreSQL always rehydrates hits."""

    def freeze_generation(
        self,
        tenant_id: TenantId,
        snapshot: RetrievalSnapshot,
    ) -> CandidateBackendSnapshot | None: ...

    def search_candidates(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        query: str,
        snapshot: RetrievalSnapshot,
        *,
        include_historical: bool,
        required_object_ids: tuple[ObjectId, ...],
        max_candidates: int,
    ) -> CandidateBackendResult: ...


class EmbeddingTransport(Protocol):
    """Provider-neutral embedding boundary used by the retrieval-owned index."""

    @property
    def model_id(self) -> str: ...

    @property
    def model_digest(self) -> str: ...

    @property
    def dimensions(self) -> int: ...

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]: ...
