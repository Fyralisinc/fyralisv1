from datetime import datetime
from typing import Protocol

from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, RunHandle, TenantId
from fyralis.objects.types import (
    AddAliasRequest,
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    BindingMutationResult,
    EvidenceObjectBinding,
    GroundingResult,
    Mention,
    MergeMutationResult,
    MergeObjectsRequest,
    Object,
    ObjectBindingContextSnapshot,
    ObjectEventKind,
    ObjectIdentityHistory,
    ObjectIdentitySnapshot,
    ObjectKind,
    ObjectMerge,
    ObjectMutationResult,
    ObjectOutboxEvent,
    ReassignSourceReferenceRequest,
    RegisterObjectRequest,
    Resolution,
    SetAliasStatusRequest,
    SetCanonicalNameRequest,
    SourceReferenceInput,
)


class ObjectReader(Protocol):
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

    def identity_history(
        self, tenant_id: TenantId, object_id: ObjectId, principal: PrincipalContext
    ) -> ObjectIdentityHistory | None: ...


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

    def resolve_source_reference_at(
        self,
        tenant_id: TenantId,
        reference: SourceReferenceInput,
        effective_at: datetime,
        principal: PrincipalContext,
    ) -> Object | None: ...


class ObjectIdentitySnapshotReader(Protocol):
    def identity_snapshot(
        self,
        tenant_id: TenantId,
        mention_text: str,
        source_reference: SourceReferenceInput | None,
        allowed_kinds: tuple[ObjectKind, ...],
        object_scan_limit: int,
        principal: PrincipalContext,
        *,
        evidence_id: EvidenceId | None = None,
        hint_object_ids: tuple[ObjectId, ...] = (),
    ) -> ObjectIdentitySnapshot: ...


class ObjectBindingContextSnapshotReader(Protocol):
    def binding_context_snapshot(
        self,
        tenant_id: TenantId,
        object_ids: tuple[ObjectId, ...],
        binding_cutoff: int,
        per_object_limit: int,
        principal: PrincipalContext,
    ) -> ObjectBindingContextSnapshot: ...


class ObjectGrounder(Protocol):
    def ground(
        self, tenant_id: TenantId, meaning: str, candidate_handles: tuple[RunHandle, ...]
    ) -> GroundingResult: ...


class ObjectWriter(Protocol):
    def register(self, request: RegisterObjectRequest, command_id: str) -> ObjectMutationResult: ...

    def add_alias(self, request: AddAliasRequest, command_id: str) -> ObjectMutationResult: ...

    def add_source_reference(
        self, request: AddSourceReferenceRequest, command_id: str
    ) -> ObjectMutationResult: ...

    def set_alias_status(
        self, request: SetAliasStatusRequest, command_id: str
    ) -> ObjectMutationResult: ...

    def reassign_source_reference(
        self, request: ReassignSourceReferenceRequest, command_id: str
    ) -> ObjectMutationResult: ...

    def set_canonical_name(
        self, request: SetCanonicalNameRequest, command_id: str
    ) -> ObjectMutationResult: ...


class ObjectMerger(Protocol):
    def merge(self, request: MergeObjectsRequest, command_id: str) -> MergeMutationResult: ...


class EvidenceObjectBinder(Protocol):
    def bind(self, request: BindEvidenceRequest, command_id: str) -> BindingMutationResult: ...

    def current_binding(self, request: BindEvidenceRequest) -> EvidenceObjectBinding | None: ...

    def current_binding_for_mention(
        self,
        tenant_id: TenantId,
        evidence_id: EvidenceId,
        mention: Mention,
        principal: PrincipalContext,
    ) -> EvidenceObjectBinding | None: ...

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
