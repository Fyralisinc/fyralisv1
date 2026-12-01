from datetime import datetime
from typing import Protocol

from fyralis.foundation import ObjectId, PrincipalContext, RunHandle, TenantId
from fyralis.objects.types import (
    AddAliasRequest,
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    BindingMutationResult,
    EvidenceObjectBinding,
    GroundingResult,
    MergeMutationResult,
    MergeObjectsRequest,
    Object,
    ObjectEventKind,
    ObjectMerge,
    ObjectMutationResult,
    ObjectOutboxEvent,
    RegisterObjectRequest,
    Resolution,
    SourceReferenceInput,
)


class ObjectReader(Protocol):
    def visible_ids(
        self, tenant_id: TenantId, object_ids: tuple[ObjectId, ...], principal: PrincipalContext
    ) -> frozenset[ObjectId]: ...

    def get(
        self, tenant_id: TenantId, object_id: ObjectId, principal: PrincipalContext
    ) -> Object | None: ...

    def object_registry_version(self, tenant_id: TenantId) -> int: ...

    def representative(
        self, tenant_id: TenantId, object_id: ObjectId, principal: PrincipalContext
    ) -> Object | None: ...

    def get_merge(
        self, tenant_id: TenantId, merge_id: str, principal: PrincipalContext
    ) -> ObjectMerge | None: ...

    def get_binding(
        self, tenant_id: TenantId, binding_id: str, principal: PrincipalContext
    ) -> EvidenceObjectBinding | None: ...


class ObjectResolver(Protocol):
    def resolve(
        self, tenant_id: TenantId, text: str, principal: PrincipalContext
    ) -> Resolution: ...

    def resolve_source_reference(
        self,
        tenant_id: TenantId,
        reference: SourceReferenceInput,
        principal: PrincipalContext,
    ) -> Object | None: ...


class ObjectGrounder(Protocol):
    def object_registry_version(self, tenant_id: TenantId) -> int: ...

    def ground(
        self,
        tenant_id: TenantId,
        meaning: str,
        candidate_handles: tuple[RunHandle, ...],
        *,
        principal: PrincipalContext | None = None,
    ) -> GroundingResult: ...


class ObjectWriter(Protocol):
    def register(self, request: RegisterObjectRequest, command_id: str) -> ObjectMutationResult: ...

    def add_alias(self, request: AddAliasRequest, command_id: str) -> ObjectMutationResult: ...

    def add_source_reference(
        self, request: AddSourceReferenceRequest, command_id: str
    ) -> ObjectMutationResult: ...


class ObjectMerger(Protocol):
    def merge(self, request: MergeObjectsRequest, command_id: str) -> MergeMutationResult: ...


class EvidenceObjectBinder(Protocol):
    def bind(self, request: BindEvidenceRequest, command_id: str) -> BindingMutationResult: ...

    def current_binding(self, request: BindEvidenceRequest) -> EvidenceObjectBinding | None: ...

    def binding_watermark(self, tenant_id: TenantId) -> int: ...


class ObjectOutbox(Protocol):
    def claim_outbox(
        self,
        tenant_id: TenantId,
        worker_id: str,
        limit: int,
        lease_until: datetime,
        *,
        event_kinds: frozenset[ObjectEventKind] | None = None,
    ) -> tuple[ObjectOutboxEvent, ...]: ...

    def acknowledge_outbox(self, tenant_id: TenantId, event_id: str, worker_id: str) -> None: ...
