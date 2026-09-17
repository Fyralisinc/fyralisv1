import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from fyralis.evidence import EvidenceReader
from fyralis.foundation import (
    Clock,
    EvidenceId,
    HandleKind,
    ObjectId,
    PrincipalContext,
    RunHandle,
    SourceInstanceId,
    SystemClock,
    TenantId,
)
from fyralis.objects.errors import (
    BindingConflict,
    EvidenceMentionMismatch,
    EvidenceNotAccessible,
    ObjectAccessDenied,
    ObjectCommandConflict,
    ObjectIdentityLifecycleConflict,
    ObjectMergeConflict,
    ObjectNotFound,
    ObjectOutboxClaimConflict,
    ObjectSourceIdentityConflict,
)
from fyralis.objects.payload import (
    alias_decision_id_for,
    alias_id_for,
    binding_id_for,
    canonical_name_decision_id_for,
    merge_id_for,
    normalize_alias,
    object_command_digest,
    object_event_id,
    object_id_for,
    source_reference_assignment_id_for,
    source_reference_id_for,
)
from fyralis.objects.resolution import GroundingCandidate, exact_grounding_matches
from fyralis.objects.types import (
    AddAliasRequest,
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    BindingDecisionReason,
    BindingDisposition,
    BindingExplanationInput,
    BindingMutationResult,
    BindingResolutionBasis,
    EvidenceObjectBinding,
    GroundingResult,
    Mention,
    MergeMutationResult,
    MergeObjectsRequest,
    Object,
    ObjectAliasDecision,
    ObjectAliasStatus,
    ObjectBindingContextItem,
    ObjectBindingContextSnapshot,
    ObjectCanonicalNameDecision,
    ObjectCommandResult,
    ObjectEventKind,
    ObjectIdentityAliasSnapshot,
    ObjectIdentityHistory,
    ObjectIdentitySnapshot,
    ObjectIdentitySnapshotItem,
    ObjectIdentitySourceReferenceSnapshot,
    ObjectKind,
    ObjectMerge,
    ObjectMutationDisposition,
    ObjectMutationResult,
    ObjectOutboxEvent,
    ObjectOutboxStatus,
    ObjectSourceReference,
    ReassignSourceReferenceRequest,
    RegisterObjectRequest,
    Resolution,
    ResolutionKind,
    SetAliasStatusRequest,
    SetCanonicalNameRequest,
    SourceReferenceInput,
)

ConnectionFactory = Callable[[], Connection[Any]]
_RESULT_ADAPTER: TypeAdapter[ObjectCommandResult] = TypeAdapter(ObjectCommandResult)


@dataclass(frozen=True)
class _BindingResolution:
    object_ids: tuple[ObjectId, ...]
    basis: BindingResolutionBasis
    matched_source_reference_id: str | None
    matched_alias_ids: tuple[str, ...]
    candidate_set_digest: str
    reason_codes: tuple[BindingDecisionReason, ...]


class ObjectFaultInjector(Protocol):
    def hit(self, point: str) -> None: ...


class ObjectRegistry:
    """The sole PostgreSQL writer and exact resolver for canonical Objects."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence_reader: EvidenceReader,
        *,
        clock: Clock | None = None,
        require_binding_explanations: bool = False,
        fault_injector: ObjectFaultInjector | None = None,
    ) -> None:
        self._connect = connect
        self._evidence_reader = evidence_reader
        self._clock = clock or SystemClock()
        self._require_binding_explanations = require_binding_explanations
        self._fault_injector = fault_injector

    def register(self, request: RegisterObjectRequest, command_id: str) -> ObjectMutationResult:
        _validate_command_id(command_id)
        digest = object_command_digest(request)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _command_lock(cursor, request.tenant_id, command_id)
            replay = _receipt_result(cursor, request.tenant_id, command_id, "register", digest)
            if replay is not None:
                return _as_object_result(replay)
            _registry_lock(cursor, request.tenant_id)
            if request.source_reference is not None:
                _source_reference_lock(cursor, request.tenant_id, request.source_reference)
                existing_id = _source_reference_object_id(
                    cursor, request.tenant_id, request.source_reference
                )
                if existing_id is not None:
                    existing_id = _representative_id(cursor, request.tenant_id, existing_id)
                    existing = _load_object(cursor, request.tenant_id, existing_id)
                    if existing.kind != request.kind:
                        raise ObjectSourceIdentityConflict(
                            "exact source identity already belongs to a different Object kind"
                        )
                    result = ObjectMutationResult(
                        object=existing,
                        disposition=(ObjectMutationDisposition.MATCHED_EXISTING_SOURCE_REFERENCE),
                        object_registry_version=_registry_version(cursor, request.tenant_id),
                    )
                    _insert_receipt(
                        cursor,
                        request.tenant_id,
                        command_id,
                        "register",
                        digest,
                        result,
                        now,
                    )
                    self._hit("after_object_receipt_insert")
                    return result

            version = _next_registry_version(cursor, request.tenant_id)
            self._hit("after_object_registry_version")
            object_id = ObjectId(object_id_for(str(request.tenant_id), command_id))
            cursor.execute(
                """
                INSERT INTO objects.objects (
                    tenant_id,
                    object_id,
                    object_kind,
                    canonical_name,
                    normalized_name,
                    object_version,
                    created_registry_version,
                    created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    str(object_id),
                    request.kind.value,
                    request.canonical_name,
                    normalize_alias(request.canonical_name),
                    version,
                    version,
                    now,
                ),
            )
            self._hit("after_object_insert")
            _insert_canonical_name_decision(
                cursor,
                tenant_id=request.tenant_id,
                object_id=object_id,
                canonical_name=request.canonical_name,
                registry_version=version,
                command_id=command_id,
                evidence_id=None,
                provenance_id=None,
                now=now,
            )
            self._hit("after_object_canonical_name_decision_insert")
            if request.source_reference is not None:
                _insert_source_reference(
                    cursor,
                    request.tenant_id,
                    object_id,
                    request.source_reference,
                    version,
                    command_id,
                    now,
                )
                self._hit("after_object_source_reference_insert")
            event_id = _insert_event(
                cursor,
                tenant_id=request.tenant_id,
                command_id=command_id,
                event_kind=ObjectEventKind.OBJECT_REGISTERED,
                object_id=object_id,
                binding_id=None,
                object_version=version,
                binding_sequence=0,
                now=now,
            )
            self._hit("after_object_outbox_insert")
            result = ObjectMutationResult(
                object=_load_object(cursor, request.tenant_id, object_id),
                disposition=ObjectMutationDisposition.CREATED,
                object_registry_version=version,
                event_id=event_id,
            )
            _insert_receipt(
                cursor,
                request.tenant_id,
                command_id,
                "register",
                digest,
                result,
                now,
            )
            self._hit("after_object_receipt_insert")
            return result

    def add_alias(self, request: AddAliasRequest, command_id: str) -> ObjectMutationResult:
        _validate_command_id(command_id)
        digest = object_command_digest(request)
        now = self._clock.now()
        normalized = normalize_alias(request.alias)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _command_lock(cursor, request.tenant_id, command_id)
            replay = _receipt_result(cursor, request.tenant_id, command_id, "add_alias", digest)
            if replay is not None:
                return _as_object_result(replay)
            _registry_lock(cursor, request.tenant_id)
            current = _load_object(cursor, request.tenant_id, request.object_id, for_update=True)
            cursor.execute(
                """
                SELECT 1 FROM objects.current_object_aliases
                WHERE tenant_id = %s AND object_id = %s AND normalized_alias = %s
                """,
                (str(request.tenant_id), str(request.object_id), normalized),
            )
            already_present = (
                normalize_alias(current.canonical_name) == normalized
                or cursor.fetchone() is not None
            )
            if already_present:
                result = ObjectMutationResult(
                    object=current,
                    disposition=ObjectMutationDisposition.ALIAS_ALREADY_PRESENT,
                    object_registry_version=_registry_version(cursor, request.tenant_id),
                )
                _insert_receipt(
                    cursor,
                    request.tenant_id,
                    command_id,
                    "add_alias",
                    digest,
                    result,
                    now,
                )
                self._hit("after_object_receipt_insert")
                return result

            version = _next_registry_version(cursor, request.tenant_id)
            self._hit("after_object_registry_version")
            cursor.execute(
                """
                INSERT INTO objects.object_aliases (
                    tenant_id, alias_id, object_id, alias, normalized_alias,
                    created_registry_version, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, alias_id) DO NOTHING
                """,
                (
                    str(request.tenant_id),
                    alias_id_for(str(request.tenant_id), str(request.object_id), normalized),
                    str(request.object_id),
                    request.alias,
                    normalized,
                    version,
                    now,
                ),
            )
            self._hit("after_object_alias_insert")
            _insert_alias_decision(
                cursor,
                tenant_id=request.tenant_id,
                object_id=request.object_id,
                alias_id=alias_id_for(
                    str(request.tenant_id), str(request.object_id), normalized
                ),
                status=ObjectAliasStatus.APPROVED,
                registry_version=version,
                command_id=command_id,
                evidence_id=None,
                provenance_id=None,
                now=now,
            )
            self._hit("after_object_alias_decision_insert")
            _update_object_version(cursor, request.tenant_id, request.object_id, version)
            self._hit("after_object_version_update")
            event_id = _insert_event(
                cursor,
                tenant_id=request.tenant_id,
                command_id=command_id,
                event_kind=ObjectEventKind.ALIAS_ADDED,
                object_id=request.object_id,
                binding_id=None,
                object_version=version,
                binding_sequence=0,
                now=now,
            )
            self._hit("after_object_outbox_insert")
            result = ObjectMutationResult(
                object=_load_object(cursor, request.tenant_id, request.object_id),
                disposition=ObjectMutationDisposition.ALIAS_ADDED,
                object_registry_version=version,
                event_id=event_id,
            )
            _insert_receipt(
                cursor,
                request.tenant_id,
                command_id,
                "add_alias",
                digest,
                result,
                now,
            )
            self._hit("after_object_receipt_insert")
            return result

    def add_source_reference(
        self, request: AddSourceReferenceRequest, command_id: str
    ) -> ObjectMutationResult:
        _validate_command_id(command_id)
        digest = object_command_digest(request)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _command_lock(cursor, request.tenant_id, command_id)
            replay = _receipt_result(
                cursor, request.tenant_id, command_id, "add_source_reference", digest
            )
            if replay is not None:
                return _as_object_result(replay)
            _registry_lock(cursor, request.tenant_id)
            _source_reference_lock(cursor, request.tenant_id, request.source_reference)
            _load_object(cursor, request.tenant_id, request.object_id)
            object_id = _representative_id(cursor, request.tenant_id, request.object_id)
            current = _load_object(cursor, request.tenant_id, object_id, for_update=True)
            existing_id = _source_reference_object_id(
                cursor, request.tenant_id, request.source_reference
            )
            if existing_id is not None:
                existing_id = _representative_id(cursor, request.tenant_id, existing_id)
                if existing_id != object_id:
                    raise ObjectSourceIdentityConflict(
                        "exact source reference already belongs to another Object"
                    )
                result = ObjectMutationResult(
                    object=current,
                    disposition=ObjectMutationDisposition.SOURCE_REFERENCE_ALREADY_PRESENT,
                    object_registry_version=_registry_version(cursor, request.tenant_id),
                )
                _insert_receipt(
                    cursor,
                    request.tenant_id,
                    command_id,
                    "add_source_reference",
                    digest,
                    result,
                    now,
                )
                self._hit("after_object_receipt_insert")
                return result

            version = _next_registry_version(cursor, request.tenant_id)
            self._hit("after_object_registry_version")
            _insert_source_reference(
                cursor,
                request.tenant_id,
                object_id,
                request.source_reference,
                version,
                command_id,
                now,
            )
            self._hit("after_object_source_reference_insert")
            _update_object_version(cursor, request.tenant_id, object_id, version)
            self._hit("after_object_version_update")
            event_id = _insert_event(
                cursor,
                tenant_id=request.tenant_id,
                command_id=command_id,
                event_kind=ObjectEventKind.SOURCE_REFERENCE_ADDED,
                object_id=object_id,
                binding_id=None,
                object_version=version,
                binding_sequence=0,
                now=now,
            )
            self._hit("after_object_outbox_insert")
            result = ObjectMutationResult(
                object=_load_object(cursor, request.tenant_id, object_id),
                disposition=ObjectMutationDisposition.SOURCE_REFERENCE_ADDED,
                object_registry_version=version,
                event_id=event_id,
            )
            _insert_receipt(
                cursor,
                request.tenant_id,
                command_id,
                "add_source_reference",
                digest,
                result,
                now,
            )
            self._hit("after_object_receipt_insert")
            return result

    def set_alias_status(
        self, request: SetAliasStatusRequest, command_id: str
    ) -> ObjectMutationResult:
        _validate_command_id(command_id)
        digest = object_command_digest(request)
        now = self._clock.now()
        normalized = normalize_alias(request.alias)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _command_lock(cursor, request.tenant_id, command_id)
            replay = _receipt_result(
                cursor, request.tenant_id, command_id, "set_alias_status", digest
            )
            if replay is not None:
                return _as_object_result(replay)
            _registry_lock(cursor, request.tenant_id)
            current = _load_object(cursor, request.tenant_id, request.object_id, for_update=True)
            if normalize_alias(current.canonical_name) == normalized:
                raise ObjectIdentityLifecycleConflict(
                    "canonical name lifecycle must use set_canonical_name"
                )
            alias_id = alias_id_for(
                str(request.tenant_id), str(request.object_id), normalized
            )
            current_status = _current_alias_status(cursor, request.tenant_id, alias_id)
            if current_status == request.status:
                result = ObjectMutationResult(
                    object=current,
                    disposition=ObjectMutationDisposition.ALIAS_STATUS_UNCHANGED,
                    object_registry_version=_registry_version(cursor, request.tenant_id),
                )
                _insert_receipt(
                    cursor,
                    request.tenant_id,
                    command_id,
                    "set_alias_status",
                    digest,
                    result,
                    now,
                )
                self._hit("after_object_receipt_insert")
                return result

            version = _next_registry_version(cursor, request.tenant_id)
            self._hit("after_object_registry_version")
            cursor.execute(
                """
                INSERT INTO objects.object_aliases (
                    tenant_id, alias_id, object_id, alias, normalized_alias,
                    created_registry_version, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, alias_id) DO NOTHING
                """,
                (
                    str(request.tenant_id),
                    alias_id,
                    str(request.object_id),
                    request.alias,
                    normalized,
                    version,
                    now,
                ),
            )
            self._hit("after_object_alias_insert")
            _insert_alias_decision(
                cursor,
                tenant_id=request.tenant_id,
                object_id=request.object_id,
                alias_id=alias_id,
                status=request.status,
                registry_version=version,
                command_id=command_id,
                evidence_id=request.evidence_id,
                provenance_id=request.provenance_id,
                now=now,
            )
            self._hit("after_object_alias_decision_insert")
            _update_object_version(cursor, request.tenant_id, request.object_id, version)
            self._hit("after_object_version_update")
            event_id = _insert_event(
                cursor,
                tenant_id=request.tenant_id,
                command_id=command_id,
                event_kind=ObjectEventKind.ALIAS_STATUS_CHANGED,
                object_id=request.object_id,
                binding_id=None,
                object_version=version,
                binding_sequence=0,
                now=now,
            )
            disposition = {
                ObjectAliasStatus.APPROVED: ObjectMutationDisposition.ALIAS_APPROVED,
                ObjectAliasStatus.REJECTED: ObjectMutationDisposition.ALIAS_REJECTED,
                ObjectAliasStatus.SUPERSEDED: ObjectMutationDisposition.ALIAS_SUPERSEDED,
            }[request.status]
            result = ObjectMutationResult(
                object=_load_object(cursor, request.tenant_id, request.object_id),
                disposition=disposition,
                object_registry_version=version,
                event_id=event_id,
            )
            _insert_receipt(
                cursor,
                request.tenant_id,
                command_id,
                "set_alias_status",
                digest,
                result,
                now,
            )
            self._hit("after_object_receipt_insert")
            return result

    def reassign_source_reference(
        self, request: ReassignSourceReferenceRequest, command_id: str
    ) -> ObjectMutationResult:
        _validate_command_id(command_id)
        digest = object_command_digest(request)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _command_lock(cursor, request.tenant_id, command_id)
            replay = _receipt_result(
                cursor, request.tenant_id, command_id, "reassign_source_reference", digest
            )
            if replay is not None:
                return _as_object_result(replay)
            _registry_lock(cursor, request.tenant_id)
            _source_reference_lock(cursor, request.tenant_id, request.source_reference)
            target_id = _representative_id(
                cursor,
                request.tenant_id,
                _load_object(
                    cursor, request.tenant_id, request.target_object_id
                ).object_id,
            )
            _load_object(cursor, request.tenant_id, target_id, for_update=True)
            current_row = _current_source_reference_row(
                cursor, request.tenant_id, request.source_reference, for_update=True
            )
            if current_row is None:
                raise ObjectIdentityLifecycleConflict(
                    "source-reference reassignment requires a current assignment"
                )
            if current_row["source_reference_id"] != request.expected_current_source_reference_id:
                raise ObjectIdentityLifecycleConflict(
                    "source-reference reassignment named a stale current assignment"
                )
            if ObjectId(current_row["object_id"]) == target_id:
                raise ObjectIdentityLifecycleConflict(
                    "source reference is already assigned to the target Object"
                )
            if (
                current_row["valid_from"] is not None
                and request.valid_from <= current_row["valid_from"]
            ):
                raise ObjectIdentityLifecycleConflict(
                    "reassignment valid_from must follow the current assignment"
                )

            version = _next_registry_version(cursor, request.tenant_id)
            self._hit("after_object_registry_version")
            cursor.execute(
                """
                UPDATE objects.object_source_refs
                SET valid_to = %s, retired_registry_version = %s
                WHERE tenant_id = %s AND source_reference_id = %s
                  AND retired_registry_version IS NULL
                """,
                (
                    request.valid_from,
                    version,
                    str(request.tenant_id),
                    request.expected_current_source_reference_id,
                ),
            )
            if cursor.rowcount != 1:
                raise ObjectIdentityLifecycleConflict(
                    "source-reference current assignment changed concurrently"
                )
            self._hit("after_object_source_reference_retire")
            _insert_source_reference(
                cursor,
                request.tenant_id,
                target_id,
                request.source_reference,
                version,
                command_id,
                now,
                valid_from=request.valid_from,
                valid_to=request.valid_to,
                evidence_id=request.evidence_id,
                provenance_id=request.provenance_id,
                force_assignment_id=True,
            )
            self._hit("after_object_source_reference_insert")
            old_object_id = ObjectId(current_row["object_id"])
            _update_object_version(cursor, request.tenant_id, old_object_id, version)
            if target_id != old_object_id:
                _update_object_version(cursor, request.tenant_id, target_id, version)
            self._hit("after_object_version_update")
            event_id = _insert_event(
                cursor,
                tenant_id=request.tenant_id,
                command_id=command_id,
                event_kind=ObjectEventKind.SOURCE_REFERENCE_REASSIGNED,
                object_id=target_id,
                binding_id=None,
                object_version=version,
                binding_sequence=0,
                now=now,
            )
            self._hit("after_object_outbox_insert")
            result = ObjectMutationResult(
                object=_load_object(cursor, request.tenant_id, target_id),
                disposition=ObjectMutationDisposition.SOURCE_REFERENCE_REASSIGNED,
                object_registry_version=version,
                event_id=event_id,
            )
            _insert_receipt(
                cursor,
                request.tenant_id,
                command_id,
                "reassign_source_reference",
                digest,
                result,
                now,
            )
            self._hit("after_object_receipt_insert")
            return result

    def set_canonical_name(
        self, request: SetCanonicalNameRequest, command_id: str
    ) -> ObjectMutationResult:
        _validate_command_id(command_id)
        digest = object_command_digest(request)
        now = self._clock.now()
        normalized = normalize_alias(request.canonical_name)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _command_lock(cursor, request.tenant_id, command_id)
            replay = _receipt_result(
                cursor, request.tenant_id, command_id, "set_canonical_name", digest
            )
            if replay is not None:
                return _as_object_result(replay)
            _registry_lock(cursor, request.tenant_id)
            current = _load_object(cursor, request.tenant_id, request.object_id, for_update=True)
            if normalize_alias(current.canonical_name) == normalized:
                result = ObjectMutationResult(
                    object=current,
                    disposition=ObjectMutationDisposition.CANONICAL_NAME_UNCHANGED,
                    object_registry_version=_registry_version(cursor, request.tenant_id),
                )
                _insert_receipt(
                    cursor,
                    request.tenant_id,
                    command_id,
                    "set_canonical_name",
                    digest,
                    result,
                    now,
                )
                self._hit("after_object_receipt_insert")
                return result
            version = _next_registry_version(cursor, request.tenant_id)
            self._hit("after_object_registry_version")
            cursor.execute(
                """
                UPDATE objects.objects
                SET canonical_name = %s, normalized_name = %s, object_version = %s
                WHERE tenant_id = %s AND object_id = %s
                """,
                (
                    request.canonical_name,
                    normalized,
                    version,
                    str(request.tenant_id),
                    str(request.object_id),
                ),
            )
            if cursor.rowcount != 1:
                raise ObjectNotFound(f"unknown Object {request.object_id}")
            self._hit("after_object_version_update")
            _insert_canonical_name_decision(
                cursor,
                tenant_id=request.tenant_id,
                object_id=request.object_id,
                canonical_name=request.canonical_name,
                registry_version=version,
                command_id=command_id,
                evidence_id=request.evidence_id,
                provenance_id=request.provenance_id,
                now=now,
            )
            self._hit("after_object_canonical_name_decision_insert")
            event_id = _insert_event(
                cursor,
                tenant_id=request.tenant_id,
                command_id=command_id,
                event_kind=ObjectEventKind.CANONICAL_NAME_CHANGED,
                object_id=request.object_id,
                binding_id=None,
                object_version=version,
                binding_sequence=0,
                now=now,
            )
            self._hit("after_object_outbox_insert")
            result = ObjectMutationResult(
                object=_load_object(cursor, request.tenant_id, request.object_id),
                disposition=ObjectMutationDisposition.CANONICAL_NAME_CHANGED,
                object_registry_version=version,
                event_id=event_id,
            )
            _insert_receipt(
                cursor,
                request.tenant_id,
                command_id,
                "set_canonical_name",
                digest,
                result,
                now,
            )
            self._hit("after_object_receipt_insert")
            return result

    def bind(self, request: BindEvidenceRequest, command_id: str) -> BindingMutationResult:
        _validate_command_id(command_id)
        evidence = self._evidence_reader.get(
            request.tenant_id, request.evidence_id, request.principal
        )
        if evidence is None:
            raise EvidenceNotAccessible(
                "Evidence is absent or not visible to the binding Principal"
            )
        _validate_mention(evidence.candidate.content, request.mention)
        digest = object_command_digest(request)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _command_lock(cursor, request.tenant_id, command_id)
            replay = _receipt_result(cursor, request.tenant_id, command_id, "bind_evidence", digest)
            if replay is not None:
                return _as_binding_result(replay)
            if self._require_binding_explanations and request.explanation is None:
                raise BindingConflict(
                    "new runtime binding commands require persisted ER explanation provenance"
                )
            _registry_lock(cursor, request.tenant_id, shared=True)
            _binding_lock(cursor, request)
            registry_version = _registry_version(cursor, request.tenant_id)
            if (
                request.expected_object_registry_version is not None
                and registry_version != request.expected_object_registry_version
            ):
                raise BindingConflict(
                    "Object Registry changed after contextual candidate selection"
                )
            watermark = (
                _locked_binding_watermark(cursor, request.tenant_id)
                if request.expected_binding_watermark is not None
                else _binding_watermark(cursor, request.tenant_id)
            )
            if (
                request.expected_binding_watermark is not None
                and watermark != request.expected_binding_watermark
            ):
                raise BindingConflict("binding state changed after contextual candidate selection")
            resolution = _binding_resolution(
                cursor,
                request,
                effective_at=(
                    evidence.candidate.source_updated_at
                    or evidence.candidate.source_created_at
                    or evidence.recorded_at
                ),
            )
            object_ids = resolution.object_ids
            resolution_kind = _resolution_kind(object_ids)
            current = _current_binding(cursor, request, for_update=True)
            if current is not None and (
                current.resolution_kind == resolution_kind
                and current.object_ids == object_ids
                and current.resolver_version == request.resolver_version
            ):
                if not _binding_explanation_matches(current, request.explanation, resolution):
                    raise BindingConflict(
                        "binding explanation changed without a resolver-version change"
                    )
                result = BindingMutationResult(
                    binding=current,
                    disposition=BindingDisposition.UNCHANGED,
                    binding_watermark=watermark,
                )
                _insert_receipt(
                    cursor,
                    request.tenant_id,
                    command_id,
                    "bind_evidence",
                    digest,
                    result,
                    now,
                )
                self._hit("after_object_receipt_insert")
                return result

            if current is None:
                if request.expected_current_binding_id is not None:
                    raise BindingConflict("expected binding does not exist")
                disposition = BindingDisposition.CREATED
            else:
                if request.expected_current_binding_id != current.binding_id:
                    raise BindingConflict(
                        "binding correction must name the current binding it supersedes"
                    )
                disposition = BindingDisposition.CORRECTED

            sequence = _next_binding_sequence(cursor, request.tenant_id)
            self._hit("after_binding_sequence")
            binding_id = binding_id_for(str(request.tenant_id), command_id)
            cursor.execute(
                """
                INSERT INTO objects.evidence_binding_decisions (
                    tenant_id,
                    binding_id,
                    evidence_id,
                    mention_text,
                    mention_start,
                    mention_end,
                    resolution_kind,
                    resolver_version,
                    binding_sequence,
                    object_registry_version,
                    supersedes_binding_id,
                    resolution_basis,
                    matched_source_reference_id,
                    matched_alias_ids,
                    mention_observation_id,
                    extraction_id,
                    extractor_id,
                    extractor_version,
                    normalizer_version,
                    source_profile_digest,
                    resolver_configuration_digest,
                    candidate_set_digest,
                    review_case_id,
                    review_decision_id,
                    contextual_shadow_receipt_id,
                    contextual_scorer_configuration_digest,
                    contextual_calibration_digest,
                    contextual_policy_digest,
                    contextual_qualification_digest,
                    ambiguity_case_id,
                    ambiguity_attempt_id,
                    decision_reason_codes,
                    created_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    str(request.tenant_id),
                    binding_id,
                    str(request.evidence_id),
                    request.mention.text,
                    request.mention.start,
                    request.mention.end,
                    resolution_kind.value,
                    request.resolver_version,
                    sequence,
                    registry_version,
                    None if current is None else current.binding_id,
                    None if request.explanation is None else resolution.basis.value,
                    (
                        None
                        if request.explanation is None
                        else resolution.matched_source_reference_id
                    ),
                    None if request.explanation is None else list(resolution.matched_alias_ids),
                    (
                        None
                        if request.explanation is None
                        else request.explanation.mention_observation_id
                    ),
                    None if request.explanation is None else request.explanation.extraction_id,
                    None if request.explanation is None else request.explanation.extractor_id,
                    None if request.explanation is None else request.explanation.extractor_version,
                    None if request.explanation is None else request.explanation.normalizer_version,
                    (
                        None
                        if request.explanation is None
                        else request.explanation.source_profile_digest
                    ),
                    (
                        None
                        if request.explanation is None
                        else request.explanation.resolver_configuration_digest
                    ),
                    None if request.explanation is None else resolution.candidate_set_digest,
                    None if request.explanation is None else request.explanation.review_case_id,
                    (
                        None
                        if request.explanation is None
                        else request.explanation.review_decision_id
                    ),
                    (
                        None
                        if request.explanation is None
                        else request.explanation.contextual_shadow_receipt_id
                    ),
                    (
                        None
                        if request.explanation is None
                        else request.explanation.contextual_scorer_configuration_digest
                    ),
                    (
                        None
                        if request.explanation is None
                        else request.explanation.contextual_calibration_digest
                    ),
                    (
                        None
                        if request.explanation is None
                        else request.explanation.contextual_policy_digest
                    ),
                    (
                        None
                        if request.explanation is None
                        else request.explanation.contextual_qualification_digest
                    ),
                    None if request.explanation is None else request.explanation.ambiguity_case_id,
                    (
                        None
                        if request.explanation is None
                        else request.explanation.ambiguity_attempt_id
                    ),
                    (
                        None
                        if request.explanation is None
                        else [item.value for item in resolution.reason_codes]
                    ),
                    now,
                ),
            )
            self._hit("after_binding_decision_insert")
            for ordinal, object_id in enumerate(object_ids):
                cursor.execute(
                    """
                    INSERT INTO objects.evidence_binding_objects (
                        tenant_id, binding_id, object_id, ordinal
                    ) VALUES (%s, %s, %s, %s)
                    """,
                    (str(request.tenant_id), binding_id, str(object_id), ordinal),
                )
            self._hit("after_binding_objects_insert")
            if current is not None:
                cursor.execute(
                    """
                    UPDATE objects.evidence_object_postings
                    SET valid_until_binding_sequence = %s
                    WHERE tenant_id = %s
                      AND binding_id = %s
                      AND valid_until_binding_sequence IS NULL
                    """,
                    (sequence, str(request.tenant_id), current.binding_id),
                )
            self._hit("after_evidence_object_postings_close")
            posting_object_ids = object_ids if resolution_kind == ResolutionKind.RESOLVED else ()
            for object_id in posting_object_ids:
                cursor.execute(
                    """
                    INSERT INTO objects.evidence_object_postings (
                        tenant_id,
                        object_id,
                        evidence_id,
                        evidence_sequence,
                        mention_start,
                        mention_end,
                        binding_id,
                        valid_from_binding_sequence,
                        valid_until_binding_sequence
                    )
                    SELECT %s, %s, %s, evidence_sequence, %s, %s, %s, %s, NULL
                    FROM evidence.items
                    WHERE tenant_id = %s AND evidence_id = %s
                    """,
                    (
                        str(request.tenant_id),
                        str(object_id),
                        str(request.evidence_id),
                        request.mention.start,
                        request.mention.end,
                        binding_id,
                        sequence,
                        str(request.tenant_id),
                        str(request.evidence_id),
                    ),
                )
                if cursor.rowcount != 1:
                    raise BindingConflict("binding Evidence disappeared during posting update")
            self._hit("after_evidence_object_postings_insert")
            if current is None:
                cursor.execute(
                    """
                    INSERT INTO objects.current_evidence_bindings (
                        tenant_id,
                        evidence_id,
                        mention_start,
                        mention_end,
                        binding_id,
                        updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        str(request.tenant_id),
                        str(request.evidence_id),
                        request.mention.start,
                        request.mention.end,
                        binding_id,
                        now,
                    ),
                )
            else:
                cursor.execute(
                    """
                    UPDATE objects.current_evidence_bindings
                    SET binding_id = %s, updated_at = %s
                    WHERE tenant_id = %s
                      AND evidence_id = %s
                      AND mention_start = %s
                      AND mention_end = %s
                      AND binding_id = %s
                    """,
                    (
                        binding_id,
                        now,
                        str(request.tenant_id),
                        str(request.evidence_id),
                        request.mention.start,
                        request.mention.end,
                        current.binding_id,
                    ),
                )
                if cursor.rowcount != 1:
                    raise BindingConflict("current binding changed during correction")
            self._hit("after_current_binding_update")
            event_kind = (
                ObjectEventKind.BINDING_DECIDED
                if disposition == BindingDisposition.CREATED
                else ObjectEventKind.BINDING_CORRECTED
            )
            event_id = _insert_event(
                cursor,
                tenant_id=request.tenant_id,
                command_id=command_id,
                event_kind=event_kind,
                object_id=None,
                binding_id=binding_id,
                object_version=registry_version,
                binding_sequence=sequence,
                now=now,
            )
            self._hit("after_object_outbox_insert")
            binding = _load_binding(cursor, request.tenant_id, binding_id)
            result = BindingMutationResult(
                binding=binding,
                disposition=disposition,
                binding_watermark=sequence,
                event_id=event_id,
            )
            _insert_receipt(
                cursor,
                request.tenant_id,
                command_id,
                "bind_evidence",
                digest,
                result,
                now,
            )
            self._hit("after_object_receipt_insert")
            return result

    def merge(self, request: MergeObjectsRequest, command_id: str) -> MergeMutationResult:
        _validate_command_id(command_id)
        digest = object_command_digest(request)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _command_lock(cursor, request.tenant_id, command_id)
            replay = _receipt_result(cursor, request.tenant_id, command_id, "merge_objects", digest)
            if replay is not None:
                return _as_merge_result(replay)
            _registry_lock(cursor, request.tenant_id)
            current_version = _registry_version(cursor, request.tenant_id)
            if current_version != request.expected_object_registry_version:
                raise ObjectMergeConflict("Object merge used a stale Registry version")
            source = _load_object(cursor, request.tenant_id, request.source_object_id)
            target = _load_object(cursor, request.tenant_id, request.target_object_id)
            if source.kind != target.kind:
                raise ObjectMergeConflict("only Objects of the same kind may be merged")
            source_merge = _direct_merge_target(cursor, request.tenant_id, request.source_object_id)
            if source_merge is not None:
                raise ObjectMergeConflict("source Object was already merged")
            target_merge = _direct_merge_target(cursor, request.tenant_id, request.target_object_id)
            if target_merge is not None:
                raise ObjectMergeConflict("merge target must be a current representative")
            version = _next_registry_version(cursor, request.tenant_id)
            self._hit("after_object_registry_version")
            merge_id = merge_id_for(str(request.tenant_id), command_id)
            cursor.execute(
                """
                INSERT INTO objects.object_merges (
                    tenant_id, merge_id, source_object_id, target_object_id,
                    object_registry_version, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    merge_id,
                    str(request.source_object_id),
                    str(request.target_object_id),
                    version,
                    now,
                ),
            )
            self._hit("after_object_merge_insert")
            _update_object_version(cursor, request.tenant_id, request.source_object_id, version)
            _update_object_version(cursor, request.tenant_id, request.target_object_id, version)
            self._hit("after_object_version_update")
            event_id = _insert_event(
                cursor,
                tenant_id=request.tenant_id,
                command_id=command_id,
                event_kind=ObjectEventKind.OBJECT_MERGED,
                object_id=request.source_object_id,
                binding_id=None,
                merge_id=merge_id,
                object_version=version,
                binding_sequence=0,
                now=now,
            )
            self._hit("after_object_outbox_insert")
            result = MergeMutationResult(
                merge=_load_merge(cursor, request.tenant_id, merge_id),
                representative=_load_object(cursor, request.tenant_id, request.target_object_id),
                object_registry_version=version,
                event_id=event_id,
            )
            _insert_receipt(
                cursor,
                request.tenant_id,
                command_id,
                "merge_objects",
                digest,
                result,
                now,
            )
            self._hit("after_object_receipt_insert")
            return result

    def get(
        self, tenant_id: TenantId, object_id: ObjectId, principal: PrincipalContext
    ) -> Object | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _load_object_or_none(cursor, tenant_id, object_id)

    def representative(
        self, tenant_id: TenantId, object_id: ObjectId, principal: PrincipalContext
    ) -> Object | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            if _load_object_or_none(cursor, tenant_id, object_id) is None:
                return None
            return _load_object(cursor, tenant_id, _representative_id(cursor, tenant_id, object_id))

    def get_merge(
        self, tenant_id: TenantId, merge_id: str, principal: PrincipalContext
    ) -> ObjectMerge | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _load_merge_or_none(cursor, tenant_id, merge_id)

    def get_binding(
        self, tenant_id: TenantId, binding_id: str, principal: PrincipalContext
    ) -> EvidenceObjectBinding | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT evidence_id FROM objects.evidence_binding_decisions "
                "WHERE tenant_id = %s AND binding_id = %s",
                (str(tenant_id), binding_id),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            evidence = self._evidence_reader.get(
                tenant_id, EvidenceId(row["evidence_id"]), principal
            )
            if evidence is None:
                return None
            return _load_binding(cursor, tenant_id, binding_id)

    def identity_history(
        self, tenant_id: TenantId, object_id: ObjectId, principal: PrincipalContext
    ) -> ObjectIdentityHistory | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            if _load_object_or_none(cursor, tenant_id, object_id) is None:
                return None
            cursor.execute(
                """
                SELECT decision.*, alias.alias, alias.normalized_alias
                FROM objects.object_alias_decisions AS decision
                JOIN objects.object_aliases AS alias
                  ON alias.tenant_id = decision.tenant_id
                 AND alias.alias_id = decision.alias_id
                WHERE decision.tenant_id = %s AND decision.object_id = %s
                ORDER BY decision.object_registry_version, decision.alias_decision_id
                """,
                (str(tenant_id), str(object_id)),
            )
            aliases = tuple(
                _row_to_alias_decision(row, principal, self._evidence_reader)
                for row in cursor.fetchall()
            )
            cursor.execute(
                """
                SELECT * FROM objects.object_source_refs
                WHERE tenant_id = %s AND object_id = %s
                ORDER BY created_registry_version, source_reference_id
                """,
                (str(tenant_id), str(object_id)),
            )
            references = tuple(
                _row_to_source_reference(row, principal, self._evidence_reader)
                for row in cursor.fetchall()
            )
            cursor.execute(
                """
                SELECT * FROM objects.object_canonical_name_decisions
                WHERE tenant_id = %s AND object_id = %s
                ORDER BY object_registry_version, canonical_name_decision_id
                """,
                (str(tenant_id), str(object_id)),
            )
            names = tuple(
                _row_to_canonical_name_decision(row, principal, self._evidence_reader)
                for row in cursor.fetchall()
            )
            return ObjectIdentityHistory(
                tenant_id=tenant_id,
                object_id=object_id,
                aliases=aliases,
                source_references=references,
                canonical_names=names,
            )

    def object_registry_version(self, tenant_id: TenantId) -> int:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _registry_version(cursor, tenant_id)

    def binding_watermark(self, tenant_id: TenantId) -> int:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _binding_watermark(cursor, tenant_id)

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
    ) -> ObjectIdentitySnapshot:
        if principal.tenant_id != tenant_id:
            raise ObjectAccessDenied("Object identity snapshots cannot cross tenants")
        if not mention_text.strip():
            raise ValueError("identity snapshot mention text cannot be blank")
        if not allowed_kinds or len(set(allowed_kinds)) != len(allowed_kinds):
            raise ValueError("identity snapshot Object kinds must be non-empty and unique")
        if not 1 <= object_scan_limit <= 10_000:
            raise ValueError("object_scan_limit must be between 1 and 10000")
        if len(set(hint_object_ids)) != len(hint_object_ids) or len(hint_object_ids) > 100:
            raise ValueError("identity snapshot Object hints must be unique and bounded to 100")
        effective_at: datetime | None = None
        if evidence_id is not None:
            evidence = self._evidence_reader.get(tenant_id, evidence_id, principal)
            if evidence is None:
                raise EvidenceNotAccessible(
                    "identity snapshot Evidence is absent or not visible"
                )
            effective_at = (
                evidence.candidate.source_updated_at
                or evidence.candidate.source_created_at
                or evidence.recorded_at
            )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            _registry_lock(cursor, tenant_id, shared=True)
            version = _registry_version(cursor, tenant_id)
            binding_cutoff = _binding_watermark(cursor, tenant_id)
            objects, truncated = _identity_snapshot_objects(
                cursor,
                tenant_id=tenant_id,
                mention_text=mention_text,
                source_reference=source_reference,
                allowed_kinds=allowed_kinds,
                object_scan_limit=object_scan_limit,
                registry_version=version,
                effective_at=effective_at,
                hint_object_ids=hint_object_ids,
            )
            return ObjectIdentitySnapshot(
                tenant_id=tenant_id,
                object_registry_version=version,
                binding_cutoff=binding_cutoff,
                object_scan_limit=object_scan_limit,
                object_scan_truncated=truncated,
                objects=objects,
            )

    def binding_context_snapshot(
        self,
        tenant_id: TenantId,
        object_ids: tuple[ObjectId, ...],
        binding_cutoff: int,
        per_object_limit: int,
        principal: PrincipalContext,
    ) -> ObjectBindingContextSnapshot:
        if principal.tenant_id != tenant_id:
            raise ObjectAccessDenied("Object binding-context snapshots cannot cross tenants")
        if len(set(object_ids)) != len(object_ids) or len(object_ids) > 100:
            raise ValueError("binding-context Object IDs must be unique and bounded to 100")
        if binding_cutoff < 0:
            raise ValueError("binding_cutoff cannot be negative")
        if not 1 <= per_object_limit <= 16:
            raise ValueError("per_object_limit must be between 1 and 16")
        items: list[ObjectBindingContextItem] = []
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            _registry_lock(cursor, tenant_id, shared=True)
            if binding_cutoff > _binding_watermark(cursor, tenant_id):
                raise ValueError("binding cutoff is ahead of the Object Registry")
            for object_id in sorted(object_ids, key=str):
                cursor.execute(
                    """
                    SELECT posting.object_id, posting.evidence_id, posting.binding_id,
                           posting.valid_from_binding_sequence AS binding_sequence,
                           decision.mention_text, decision.mention_start,
                           decision.mention_end
                    FROM objects.evidence_object_postings AS posting
                    JOIN objects.evidence_binding_decisions AS decision
                      ON decision.tenant_id = posting.tenant_id
                     AND decision.binding_id = posting.binding_id
                    WHERE posting.tenant_id = %s
                      AND posting.object_id = %s
                      AND posting.valid_from_binding_sequence <= %s
                      AND (
                          posting.valid_until_binding_sequence IS NULL
                          OR %s < posting.valid_until_binding_sequence
                      )
                    ORDER BY posting.valid_from_binding_sequence DESC,
                             posting.evidence_sequence DESC,
                             posting.evidence_id,
                             posting.binding_id
                    LIMIT %s
                    """,
                    (
                        str(tenant_id),
                        str(object_id),
                        binding_cutoff,
                        binding_cutoff,
                        per_object_limit * 8,
                    ),
                )
                visible = 0
                for row in cursor.fetchall():
                    if visible >= per_object_limit:
                        break
                    evidence = self._evidence_reader.get(
                        tenant_id,
                        EvidenceId(row["evidence_id"]),
                        principal,
                    )
                    if evidence is None:
                        continue
                    items.append(
                        ObjectBindingContextItem(
                            object_id=ObjectId(row["object_id"]),
                            evidence_id=EvidenceId(row["evidence_id"]),
                            binding_id=row["binding_id"],
                            binding_sequence=row["binding_sequence"],
                            mention=Mention(
                                text=row["mention_text"],
                                start=row["mention_start"],
                                end=row["mention_end"],
                            ),
                        )
                    )
                    visible += 1
        return ObjectBindingContextSnapshot(
            tenant_id=tenant_id,
            binding_cutoff=binding_cutoff,
            per_object_limit=per_object_limit,
            items=tuple(items),
        )

    def resolve(self, tenant_id: TenantId, text: str, principal: PrincipalContext) -> Resolution:
        if principal.tenant_id != tenant_id:
            raise ObjectAccessDenied("Object resolution cannot cross tenants")
        mention = Mention(text=text, start=0, end=len(text))
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            ids = _representative_ids(cursor, tenant_id, _resolve_text_ids(cursor, tenant_id, text))
        return _resolution(mention, ids, "exact canonical-name/alias resolution")

    def resolve_source_reference(
        self,
        tenant_id: TenantId,
        reference: SourceReferenceInput,
        principal: PrincipalContext,
    ) -> Object | None:
        if principal.tenant_id != tenant_id:
            raise ObjectAccessDenied("source-reference resolution cannot cross tenants")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            _, object_id = _source_reference_match(
                cursor, tenant_id, reference, effective_at=self._clock.now()
            )
            if object_id is not None:
                object_id = _representative_id(cursor, tenant_id, object_id)
            return None if object_id is None else _load_object(cursor, tenant_id, object_id)

    def resolve_source_reference_at(
        self,
        tenant_id: TenantId,
        reference: SourceReferenceInput,
        effective_at: datetime,
        principal: PrincipalContext,
    ) -> Object | None:
        if principal.tenant_id != tenant_id:
            raise ObjectAccessDenied("source-reference resolution cannot cross tenants")
        if effective_at.tzinfo is None:
            raise ValueError("source-reference effective_at must be timezone-aware")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            _, object_id = _source_reference_match(
                cursor, tenant_id, reference, effective_at=effective_at
            )
            if object_id is not None:
                object_id = _representative_id(cursor, tenant_id, object_id)
            return None if object_id is None else _load_object(cursor, tenant_id, object_id)

    def ground(
        self, tenant_id: TenantId, meaning: str, candidate_handles: tuple[RunHandle, ...]
    ) -> GroundingResult:
        if any(handle.kind != HandleKind.OBJECT for handle in candidate_handles):
            raise ValueError("grounding candidates must be Object handles")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _registry_lock(cursor, tenant_id, shared=True)
            version = _registry_version(cursor, tenant_id)
            candidates: list[GroundingCandidate] = []
            representative_ids = {
                _representative_id(cursor, tenant_id, ObjectId(handle.token))
                for handle in candidate_handles
            }
            for object_id in sorted(representative_ids, key=str):
                item = _load_object(cursor, tenant_id, object_id)
                candidates.append(
                    GroundingCandidate(
                        object_id=item.object_id,
                        names=(item.canonical_name, *item.aliases),
                    )
                )
            matches = exact_grounding_matches(meaning, tuple(candidates))
            resolutions = tuple(
                _resolution(
                    Mention(text=match.text, start=match.start, end=match.end),
                    match.object_ids,
                    "exact generated-meaning grounding",
                )
                for match in matches
            )
            return GroundingResult(
                meaning=meaning,
                resolutions=resolutions,
                object_registry_version=version,
            )

    def current_binding(self, request: BindEvidenceRequest) -> EvidenceObjectBinding | None:
        evidence = self._evidence_reader.get(
            request.tenant_id, request.evidence_id, request.principal
        )
        if evidence is None:
            raise EvidenceNotAccessible(
                "Evidence is absent or not visible to the binding Principal"
            )
        _validate_mention(evidence.candidate.content, request.mention)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _current_binding(cursor, request)

    def current_binding_for_mention(
        self,
        tenant_id: TenantId,
        evidence_id: EvidenceId,
        mention: Mention,
        principal: PrincipalContext,
    ) -> EvidenceObjectBinding | None:
        return self.current_binding(
            BindEvidenceRequest(
                tenant_id=tenant_id,
                evidence_id=evidence_id,
                mention=mention,
                resolver_version="current-binding-read-v1",
                principal=principal,
            )
        )

    def claim_outbox(
        self,
        tenant_id: TenantId,
        worker_id: str,
        limit: int,
        lease_until: datetime,
        *,
        event_kinds: frozenset[ObjectEventKind] | None = None,
    ) -> tuple[ObjectOutboxEvent, ...]:
        now = self._clock.now()
        if not worker_id.strip():
            raise ValueError("worker_id cannot be blank")
        if not 1 <= limit <= 100:
            raise ValueError("outbox claim limit must be between 1 and 100")
        if lease_until.tzinfo is None or lease_until <= now:
            raise ValueError("lease_until must be a future timezone-aware instant")
        kind_values = None
        if event_kinds is not None:
            if not event_kinds:
                return ()
            kind_values = [kind.value for kind in sorted(event_kinds, key=lambda item: item.value)]
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                WITH claimable AS (
                    SELECT tenant_id, event_id
                    FROM objects.object_outbox
                    WHERE tenant_id = %s
                      AND (%s::text[] IS NULL OR event_kind = ANY(%s::text[]))
                      AND (
                          status = 'pending'
                          OR (status = 'processing' AND lease_until <= %s)
                      )
                    ORDER BY created_at, event_id
                    FOR UPDATE SKIP LOCKED
                    LIMIT %s
                )
                UPDATE objects.object_outbox AS outbox
                SET status = 'processing',
                    attempts = outbox.attempts + 1,
                    lease_until = %s,
                    claimed_by = %s
                FROM claimable
                WHERE outbox.tenant_id = claimable.tenant_id
                  AND outbox.event_id = claimable.event_id
                RETURNING outbox.*
                """,
                (
                    str(tenant_id),
                    kind_values,
                    kind_values,
                    now,
                    limit,
                    lease_until,
                    worker_id,
                ),
            )
            return tuple(_row_to_event(row) for row in cursor.fetchall())

    def acknowledge_outbox(self, tenant_id: TenantId, event_id: str, worker_id: str) -> None:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor() as cursor,
        ):
            cursor.execute(
                """
                UPDATE objects.object_outbox
                SET status = 'published',
                    published_at = %s,
                    lease_until = NULL,
                    claimed_by = NULL
                WHERE tenant_id = %s
                  AND event_id = %s
                  AND status = 'processing'
                  AND claimed_by = %s
                """,
                (self._clock.now(), str(tenant_id), event_id, worker_id),
            )
            if cursor.rowcount != 1:
                raise ObjectOutboxClaimConflict(
                    "Object outbox event is not held by the acknowledging worker"
                )

    def _hit(self, point: str) -> None:
        if self._fault_injector is not None:
            self._fault_injector.hit(point)


def _validate_command_id(command_id: str) -> None:
    if not command_id.strip():
        raise ValueError("command_id cannot be blank")


def _validate_mention(content: str, mention: Mention) -> None:
    if mention.end > len(content) or content[mention.start : mention.end] != mention.text:
        raise EvidenceMentionMismatch("mention span does not exactly match Evidence content")


def _command_lock(cursor: Any, tenant_id: TenantId, command_id: str) -> None:
    _advisory_lock(cursor, f"object-command:{tenant_id}:{command_id}")


def _registry_lock(cursor: Any, tenant_id: TenantId, *, shared: bool = False) -> None:
    function = "pg_advisory_xact_lock_shared" if shared else "pg_advisory_xact_lock"
    cursor.execute(f"SELECT {function}(hashtextextended(%s, 0))", (f"registry:{tenant_id}",))


def _binding_lock(cursor: Any, request: BindEvidenceRequest) -> None:
    key = (
        f"binding:{request.tenant_id}:{request.evidence_id}:"
        f"{request.mention.start}:{request.mention.end}"
    )
    _advisory_lock(cursor, key)


def _source_reference_lock(
    cursor: Any, tenant_id: TenantId, reference: SourceReferenceInput
) -> None:
    key = (
        f"source-ref:{tenant_id}:{reference.source_instance_id}:"
        f"{reference.namespace}:{reference.value}"
    )
    _advisory_lock(cursor, key)


def _advisory_lock(cursor: Any, key: str) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))


def _registry_version(cursor: Any, tenant_id: TenantId) -> int:
    cursor.execute(
        "SELECT last_object_version FROM objects.registry_versions WHERE tenant_id = %s",
        (str(tenant_id),),
    )
    row = cursor.fetchone()
    return 0 if row is None else int(row["last_object_version"])


def _next_registry_version(cursor: Any, tenant_id: TenantId) -> int:
    cursor.execute(
        """
        INSERT INTO objects.registry_versions (tenant_id, last_object_version)
        VALUES (%s, 0)
        ON CONFLICT (tenant_id) DO NOTHING
        """,
        (str(tenant_id),),
    )
    cursor.execute(
        """
        UPDATE objects.registry_versions
        SET last_object_version = last_object_version + 1
        WHERE tenant_id = %s
        RETURNING last_object_version
        """,
        (str(tenant_id),),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("Object registry version update returned no row")
    return int(row["last_object_version"])


def _binding_watermark(cursor: Any, tenant_id: TenantId) -> int:
    cursor.execute(
        "SELECT last_binding_sequence FROM objects.binding_sequences WHERE tenant_id = %s",
        (str(tenant_id),),
    )
    row = cursor.fetchone()
    return 0 if row is None else int(row["last_binding_sequence"])


def _locked_binding_watermark(cursor: Any, tenant_id: TenantId) -> int:
    cursor.execute(
        """
        INSERT INTO objects.binding_sequences (tenant_id, last_binding_sequence)
        VALUES (%s, 0)
        ON CONFLICT (tenant_id) DO NOTHING
        """,
        (str(tenant_id),),
    )
    cursor.execute(
        """
        SELECT last_binding_sequence
        FROM objects.binding_sequences
        WHERE tenant_id = %s
        FOR UPDATE
        """,
        (str(tenant_id),),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("locked binding watermark returned no row")
    return int(row["last_binding_sequence"])


def _next_binding_sequence(cursor: Any, tenant_id: TenantId) -> int:
    cursor.execute(
        """
        INSERT INTO objects.binding_sequences (tenant_id, last_binding_sequence)
        VALUES (%s, 0)
        ON CONFLICT (tenant_id) DO NOTHING
        """,
        (str(tenant_id),),
    )
    cursor.execute(
        """
        UPDATE objects.binding_sequences
        SET last_binding_sequence = last_binding_sequence + 1
        WHERE tenant_id = %s
        RETURNING last_binding_sequence
        """,
        (str(tenant_id),),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("binding sequence update returned no row")
    return int(row["last_binding_sequence"])


def _update_object_version(
    cursor: Any, tenant_id: TenantId, object_id: ObjectId, version: int
) -> None:
    cursor.execute(
        """
        UPDATE objects.objects SET object_version = %s
        WHERE tenant_id = %s AND object_id = %s
        """,
        (version, str(tenant_id), str(object_id)),
    )
    if cursor.rowcount != 1:
        raise ObjectNotFound(f"unknown Object {object_id}")


def _current_alias_status(
    cursor: Any,
    tenant_id: TenantId,
    alias_id: str,
) -> ObjectAliasStatus | None:
    cursor.execute(
        """
        SELECT status
        FROM objects.object_alias_decisions
        WHERE tenant_id = %s AND alias_id = %s
        ORDER BY object_registry_version DESC, alias_decision_id DESC
        LIMIT 1
        """,
        (str(tenant_id), alias_id),
    )
    row = cursor.fetchone()
    return None if row is None else ObjectAliasStatus(row["status"])


def _insert_alias_decision(
    cursor: Any,
    *,
    tenant_id: TenantId,
    object_id: ObjectId,
    alias_id: str,
    status: ObjectAliasStatus,
    registry_version: int,
    command_id: str,
    evidence_id: EvidenceId | None,
    provenance_id: str | None,
    now: datetime,
) -> None:
    cursor.execute(
        """
        INSERT INTO objects.object_alias_decisions (
            tenant_id, alias_decision_id, alias_id, object_id, status,
            object_registry_version, evidence_id, provenance_id, command_id, decided_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            str(tenant_id),
            alias_decision_id_for(str(tenant_id), command_id),
            alias_id,
            str(object_id),
            status.value,
            registry_version,
            None if evidence_id is None else str(evidence_id),
            provenance_id,
            command_id,
            now,
        ),
    )


def _insert_canonical_name_decision(
    cursor: Any,
    *,
    tenant_id: TenantId,
    object_id: ObjectId,
    canonical_name: str,
    registry_version: int,
    command_id: str,
    evidence_id: EvidenceId | None,
    provenance_id: str | None,
    now: datetime,
) -> None:
    cursor.execute(
        """
        INSERT INTO objects.object_canonical_name_decisions (
            tenant_id, canonical_name_decision_id, object_id, canonical_name,
            normalized_name, object_registry_version, evidence_id, provenance_id,
            command_id, decided_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            str(tenant_id),
            canonical_name_decision_id_for(str(tenant_id), command_id),
            str(object_id),
            canonical_name,
            normalize_alias(canonical_name),
            registry_version,
            None if evidence_id is None else str(evidence_id),
            provenance_id,
            command_id,
            now,
        ),
    )


def _visible_provenance(
    row: dict[str, Any],
    principal: PrincipalContext,
    evidence_reader: EvidenceReader,
) -> tuple[EvidenceId | None, str | None]:
    raw_evidence_id = row.get("evidence_id")
    if raw_evidence_id is None:
        return None, None
    evidence_id = EvidenceId(raw_evidence_id)
    if evidence_reader.get(TenantId(row["tenant_id"]), evidence_id, principal) is None:
        return None, None
    return evidence_id, row.get("provenance_id")


def _row_to_alias_decision(
    row: dict[str, Any],
    principal: PrincipalContext,
    evidence_reader: EvidenceReader,
) -> ObjectAliasDecision:
    evidence_id, provenance_id = _visible_provenance(row, principal, evidence_reader)
    return ObjectAliasDecision(
        alias_decision_id=row["alias_decision_id"],
        tenant_id=TenantId(row["tenant_id"]),
        alias_id=row["alias_id"],
        object_id=ObjectId(row["object_id"]),
        alias=row["alias"],
        normalized_alias=row["normalized_alias"],
        status=ObjectAliasStatus(row["status"]),
        object_registry_version=row["object_registry_version"],
        evidence_id=evidence_id,
        provenance_id=provenance_id,
        command_id=row["command_id"],
        decided_at=row["decided_at"],
    )


def _row_to_source_reference(
    row: dict[str, Any],
    principal: PrincipalContext,
    evidence_reader: EvidenceReader,
) -> ObjectSourceReference:
    evidence_id, provenance_id = _visible_provenance(row, principal, evidence_reader)
    return ObjectSourceReference(
        source_reference_id=row["source_reference_id"],
        tenant_id=TenantId(row["tenant_id"]),
        object_id=ObjectId(row["object_id"]),
        source_instance_id=SourceInstanceId(row["source_instance_id"]),
        namespace=row["reference_namespace"],
        value=row["reference_value"],
        created_registry_version=row["created_registry_version"],
        valid_from=row["valid_from"],
        valid_to=row["valid_to"],
        retired_registry_version=row["retired_registry_version"],
        evidence_id=evidence_id,
        provenance_id=provenance_id,
        created_at=row["created_at"],
    )


def _row_to_canonical_name_decision(
    row: dict[str, Any],
    principal: PrincipalContext,
    evidence_reader: EvidenceReader,
) -> ObjectCanonicalNameDecision:
    evidence_id, provenance_id = _visible_provenance(row, principal, evidence_reader)
    return ObjectCanonicalNameDecision(
        canonical_name_decision_id=row["canonical_name_decision_id"],
        tenant_id=TenantId(row["tenant_id"]),
        object_id=ObjectId(row["object_id"]),
        canonical_name=row["canonical_name"],
        normalized_name=row["normalized_name"],
        object_registry_version=row["object_registry_version"],
        evidence_id=evidence_id,
        provenance_id=provenance_id,
        command_id=row["command_id"],
        decided_at=row["decided_at"],
    )


def _load_object(
    cursor: Any, tenant_id: TenantId, object_id: ObjectId, *, for_update: bool = False
) -> Object:
    item = _load_object_or_none(cursor, tenant_id, object_id, for_update=for_update)
    if item is None:
        raise ObjectNotFound(f"unknown Object {object_id}")
    return item


def _load_object_or_none(
    cursor: Any, tenant_id: TenantId, object_id: ObjectId, *, for_update: bool = False
) -> Object | None:
    suffix = " FOR UPDATE" if for_update else ""
    cursor.execute(
        f"SELECT * FROM objects.objects WHERE tenant_id = %s AND object_id = %s{suffix}",
        (str(tenant_id), str(object_id)),
    )
    row = cursor.fetchone()
    if row is None:
        return None
    cursor.execute(
        """
        SELECT alias FROM objects.current_object_aliases
        WHERE tenant_id = %s AND object_id = %s
        ORDER BY normalized_alias, alias_id
        """,
        (str(tenant_id), str(object_id)),
    )
    aliases = tuple(alias_row["alias"] for alias_row in cursor.fetchall())
    return Object(
        object_id=ObjectId(row["object_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        kind=ObjectKind(row["object_kind"]),
        canonical_name=row["canonical_name"],
        aliases=aliases,
        object_version=row["object_version"],
        created_at=row["created_at"],
    )


def _resolve_text_ids(cursor: Any, tenant_id: TenantId, text: str) -> tuple[ObjectId, ...]:
    normalized = normalize_alias(text)
    cursor.execute(
        """
        SELECT object_id FROM objects.objects
        WHERE tenant_id = %s AND normalized_name = %s
        UNION
        SELECT object_id FROM objects.current_object_aliases
        WHERE tenant_id = %s AND normalized_alias = %s
        ORDER BY object_id
        """,
        (str(tenant_id), normalized, str(tenant_id), normalized),
    )
    return tuple(ObjectId(row["object_id"]) for row in cursor.fetchall())


def _identity_snapshot_objects(
    cursor: Any,
    *,
    tenant_id: TenantId,
    mention_text: str,
    source_reference: SourceReferenceInput | None,
    allowed_kinds: tuple[ObjectKind, ...],
    object_scan_limit: int,
    registry_version: int,
    effective_at: datetime | None,
    hint_object_ids: tuple[ObjectId, ...],
) -> tuple[tuple[ObjectIdentitySnapshotItem, ...], bool]:
    normalized = normalize_alias(mention_text)
    cursor.execute(
        """
        SELECT count(*) AS object_count
        FROM objects.objects
        WHERE tenant_id = %s
          AND created_registry_version <= %s
          AND object_kind = ANY(%s)
        """,
        (str(tenant_id), registry_version, [kind.value for kind in allowed_kinds]),
    )
    count_row = cursor.fetchone()
    truncated = int(count_row["object_count"]) > object_scan_limit
    cursor.execute(
        """
        SELECT object_id
        FROM objects.objects
        WHERE tenant_id = %s
          AND created_registry_version <= %s
          AND object_kind = ANY(%s)
        ORDER BY normalized_name, object_id
        LIMIT %s
        """,
        (
            str(tenant_id),
            registry_version,
            [kind.value for kind in allowed_kinds],
            object_scan_limit,
        ),
    )
    selected_ids = {ObjectId(row["object_id"]) for row in cursor.fetchall()}
    selected_ids.update(hint_object_ids)
    cursor.execute(
        """
        SELECT object_id FROM (
            SELECT object_id
            FROM objects.objects
            WHERE tenant_id = %s
              AND created_registry_version <= %s
              AND normalized_name = %s
            UNION
            SELECT object_id
            FROM objects.current_object_aliases
            WHERE tenant_id = %s
              AND created_registry_version <= %s
              AND normalized_alias = %s
        ) AS exact_matches
        ORDER BY object_id
        LIMIT %s
        """,
        (
            str(tenant_id),
            registry_version,
            normalized,
            str(tenant_id),
            registry_version,
            normalized,
            object_scan_limit + 1,
        ),
    )
    exact_rows = tuple(cursor.fetchall())
    if len(exact_rows) > object_scan_limit:
        truncated = True
    selected_ids.update(ObjectId(row["object_id"]) for row in exact_rows[:object_scan_limit])
    if source_reference is not None:
        _, exact_source_id = _source_reference_match(
            cursor, tenant_id, source_reference, effective_at=effective_at
        )
        if exact_source_id is not None:
            selected_ids.add(exact_source_id)
    selected_ids.update(
        _representative_id(cursor, tenant_id, object_id) for object_id in tuple(selected_ids)
    )

    snapshots: list[ObjectIdentitySnapshotItem] = []
    for object_id in sorted(selected_ids, key=str):
        cursor.execute(
            """
            SELECT object_id, object_kind, canonical_name, created_registry_version
            FROM objects.objects
            WHERE tenant_id = %s AND object_id = %s
              AND created_registry_version <= %s
            """,
            (str(tenant_id), str(object_id), registry_version),
        )
        object_row = cursor.fetchone()
        if object_row is None:
            continue
        cursor.execute(
            """
            SELECT alias_id, alias, created_registry_version
            FROM objects.current_object_aliases
            WHERE tenant_id = %s AND object_id = %s
              AND created_registry_version <= %s
            ORDER BY (normalized_alias = %s) DESC, normalized_alias, alias_id
            LIMIT %s
            """,
            (
                str(tenant_id),
                str(object_id),
                registry_version,
                normalized,
                object_scan_limit + 1,
            ),
        )
        alias_rows = tuple(cursor.fetchall())
        if len(alias_rows) > object_scan_limit:
            truncated = True
        aliases = tuple(
            ObjectIdentityAliasSnapshot(
                alias_id=row["alias_id"],
                value=row["alias"],
                created_registry_version=row["created_registry_version"],
            )
            for row in alias_rows[:object_scan_limit]
        )
        reference_identity = (
            "",
            "",
            "",
        )
        if source_reference is not None:
            reference_identity = (
                str(source_reference.source_instance_id),
                source_reference.namespace,
                source_reference.value,
            )
        cursor.execute(
            """
            SELECT source_reference_id, source_instance_id, reference_namespace,
                   reference_value, created_registry_version, valid_from, valid_to
            FROM objects.object_source_refs
            WHERE tenant_id = %s AND object_id = %s
              AND created_registry_version <= %s
              AND (
                  (%s::timestamptz IS NULL AND retired_registry_version IS NULL)
                  OR (
                      %s::timestamptz IS NOT NULL
                      AND (valid_from IS NULL OR valid_from <= %s)
                      AND (valid_to IS NULL OR %s < valid_to)
                  )
              )
            ORDER BY (
                         source_instance_id = %s
                         AND reference_namespace = %s
                         AND reference_value = %s
                     ) DESC,
                     source_instance_id, reference_namespace, reference_value,
                     source_reference_id
            LIMIT %s
            """,
            (
                str(tenant_id),
                str(object_id),
                registry_version,
                effective_at,
                effective_at,
                effective_at,
                effective_at,
                *reference_identity,
                object_scan_limit + 1,
            ),
        )
        reference_rows = tuple(cursor.fetchall())
        if len(reference_rows) > object_scan_limit:
            truncated = True
        references = tuple(
            ObjectIdentitySourceReferenceSnapshot(
                source_reference_id=row["source_reference_id"],
                source_instance_id=SourceInstanceId(row["source_instance_id"]),
                namespace=row["reference_namespace"],
                value=row["reference_value"],
                created_registry_version=row["created_registry_version"],
                valid_from=row["valid_from"],
                valid_to=row["valid_to"],
            )
            for row in reference_rows[:object_scan_limit]
        )
        snapshots.append(
            ObjectIdentitySnapshotItem(
                object_id=object_id,
                representative_object_id=_representative_id(cursor, tenant_id, object_id),
                kind=ObjectKind(object_row["object_kind"]),
                canonical_name=object_row["canonical_name"],
                created_registry_version=object_row["created_registry_version"],
                aliases=aliases,
                source_references=references,
            )
        )
    return tuple(sorted(snapshots, key=lambda item: str(item.object_id))), truncated


def _direct_merge_target(cursor: Any, tenant_id: TenantId, object_id: ObjectId) -> ObjectId | None:
    cursor.execute(
        """
        SELECT target_object_id
        FROM objects.object_merges
        WHERE tenant_id = %s AND source_object_id = %s
        """,
        (str(tenant_id), str(object_id)),
    )
    row = cursor.fetchone()
    return None if row is None else ObjectId(row["target_object_id"])


def _representative_id(cursor: Any, tenant_id: TenantId, object_id: ObjectId) -> ObjectId:
    current = object_id
    visited: set[ObjectId] = set()
    while True:
        if current in visited:
            raise ObjectMergeConflict("Object merge lineage contains a cycle")
        visited.add(current)
        target = _direct_merge_target(cursor, tenant_id, current)
        if target is None:
            return current
        current = target


def _representative_ids(
    cursor: Any, tenant_id: TenantId, object_ids: tuple[ObjectId, ...]
) -> tuple[ObjectId, ...]:
    return tuple(
        sorted(
            {_representative_id(cursor, tenant_id, object_id) for object_id in object_ids},
            key=str,
        )
    )


def _resolution(mention: Mention, ids: tuple[ObjectId, ...], explanation: str) -> Resolution:
    kind = _resolution_kind(ids)
    return Resolution(
        mention=mention,
        kind=kind,
        object_handles=tuple(
            RunHandle(kind=HandleKind.OBJECT, token=str(object_id)) for object_id in ids
        ),
        explanation=explanation,
    )


def _resolution_kind(ids: tuple[ObjectId, ...]) -> ResolutionKind:
    if len(ids) == 1:
        return ResolutionKind.RESOLVED
    if ids:
        return ResolutionKind.AMBIGUOUS
    return ResolutionKind.UNRESOLVED


def _source_reference_object_id(
    cursor: Any, tenant_id: TenantId, reference: SourceReferenceInput
) -> ObjectId | None:
    _, object_id = _source_reference_match(cursor, tenant_id, reference)
    return object_id


def _source_reference_match(
    cursor: Any,
    tenant_id: TenantId,
    reference: SourceReferenceInput,
    *,
    effective_at: datetime | None = None,
) -> tuple[str | None, ObjectId | None]:
    cursor.execute(
        """
        SELECT source_reference_id, object_id FROM objects.object_source_refs
        WHERE tenant_id = %s
          AND source_instance_id = %s
          AND reference_namespace = %s
          AND reference_value = %s
          AND (
              (%s::timestamptz IS NULL AND retired_registry_version IS NULL)
              OR (
                  %s::timestamptz IS NOT NULL
                  AND (valid_from IS NULL OR valid_from <= %s)
                  AND (valid_to IS NULL OR %s < valid_to)
              )
          )
        ORDER BY created_registry_version DESC, source_reference_id DESC
        LIMIT 2
        """,
        (
            str(tenant_id),
            str(reference.source_instance_id),
            reference.namespace,
            reference.value,
            effective_at,
            effective_at,
            effective_at,
            effective_at,
        ),
    )
    rows = tuple(cursor.fetchall())
    if not rows:
        return None, None
    if len(rows) > 1:
        raise ObjectIdentityLifecycleConflict(
            "source-reference validity intervals overlap"
        )
    row = rows[0]
    return row["source_reference_id"], ObjectId(row["object_id"])


def _current_source_reference_row(
    cursor: Any,
    tenant_id: TenantId,
    reference: SourceReferenceInput,
    *,
    for_update: bool = False,
) -> dict[str, Any] | None:
    suffix = " FOR UPDATE" if for_update else ""
    cursor.execute(
        """
        SELECT * FROM objects.object_source_refs
        WHERE tenant_id = %s
          AND source_instance_id = %s
          AND reference_namespace = %s
          AND reference_value = %s
          AND retired_registry_version IS NULL
        """ + suffix,
        (
            str(tenant_id),
            str(reference.source_instance_id),
            reference.namespace,
            reference.value,
        ),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _insert_source_reference(
    cursor: Any,
    tenant_id: TenantId,
    object_id: ObjectId,
    reference: SourceReferenceInput,
    registry_version: int,
    command_id: str,
    now: datetime,
    *,
    valid_from: datetime | None = None,
    valid_to: datetime | None = None,
    evidence_id: EvidenceId | None = None,
    provenance_id: str | None = None,
    force_assignment_id: bool = False,
) -> None:
    legacy_id = source_reference_id_for(
        str(tenant_id),
        str(reference.source_instance_id),
        reference.namespace,
        reference.value,
    )
    cursor.execute(
        "SELECT 1 FROM objects.object_source_refs "
        "WHERE tenant_id = %s AND source_reference_id = %s",
        (str(tenant_id), legacy_id),
    )
    if force_assignment_id or cursor.fetchone() is not None:
        source_reference_id = source_reference_assignment_id_for(
            str(tenant_id),
            str(reference.source_instance_id),
            reference.namespace,
            reference.value,
            str(object_id),
            command_id,
        )
    else:
        source_reference_id = legacy_id
    cursor.execute(
        """
        INSERT INTO objects.object_source_refs (
            tenant_id,
            source_reference_id,
            object_id,
            source_instance_id,
            reference_namespace,
            reference_value,
            created_registry_version,
            valid_from,
            valid_to,
            evidence_id,
            provenance_id,
            created_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            str(tenant_id),
            source_reference_id,
            str(object_id),
            str(reference.source_instance_id),
            reference.namespace,
            reference.value,
            registry_version,
            valid_from,
            valid_to,
            None if evidence_id is None else str(evidence_id),
            provenance_id,
            now,
        ),
    )


def _binding_resolution(
    cursor: Any,
    request: BindEvidenceRequest,
    *,
    effective_at: datetime,
) -> _BindingResolution:
    if request.adjudicated_object_id is not None:
        explanation = request.explanation
        if explanation is None or explanation.candidate_set_digest is None:
            raise BindingConflict("LLM-adjudicated selection lacks candidate provenance")
        if (
            _load_object_or_none(cursor, request.tenant_id, request.adjudicated_object_id)
            is None
        ):
            raise ObjectNotFound(f"unknown Object {request.adjudicated_object_id}")
        representative_id = _representative_id(
            cursor,
            request.tenant_id,
            request.adjudicated_object_id,
        )
        if not _object_kind_allowed(
            cursor,
            request.tenant_id,
            representative_id,
            request.allowed_object_kinds,
        ):
            raise BindingConflict("LLM-adjudicated Object kind is not allowed")
        adjudicated_reasons = [BindingDecisionReason.LLM_SELECTED_OBJECT]
        if representative_id != request.adjudicated_object_id:
            adjudicated_reasons.append(BindingDecisionReason.MERGE_REPRESENTATIVE_APPLIED)
        return _BindingResolution(
            object_ids=(representative_id,),
            basis=BindingResolutionBasis.LLM_ADJUDICATED,
            matched_source_reference_id=None,
            matched_alias_ids=(),
            candidate_set_digest=explanation.candidate_set_digest,
            reason_codes=tuple(
                sorted(adjudicated_reasons, key=lambda item: item.value)
            ),
        )
    if request.qualified_contextual_object_id is not None:
        explanation = request.explanation
        if explanation is None or explanation.candidate_set_digest is None:
            raise BindingConflict("qualified contextual selection lacks candidate provenance")
        if (
            _load_object_or_none(
                cursor,
                request.tenant_id,
                request.qualified_contextual_object_id,
            )
            is None
        ):
            raise ObjectNotFound(f"unknown Object {request.qualified_contextual_object_id}")
        representative_id = _representative_id(
            cursor,
            request.tenant_id,
            request.qualified_contextual_object_id,
        )
        contextual_reasons = [
            BindingDecisionReason.QUALIFIED_CONTEXTUAL_POLICY,
            BindingDecisionReason.UNIQUE_CONTEXTUAL_CANDIDATE,
        ]
        if representative_id != request.qualified_contextual_object_id:
            contextual_reasons.append(BindingDecisionReason.MERGE_REPRESENTATIVE_APPLIED)
        return _BindingResolution(
            object_ids=(representative_id,),
            basis=BindingResolutionBasis.QUALIFIED_CONTEXTUAL,
            matched_source_reference_id=None,
            matched_alias_ids=(),
            candidate_set_digest=explanation.candidate_set_digest,
            reason_codes=tuple(sorted(contextual_reasons, key=lambda item: item.value)),
        )
    if request.reviewed_object_id is not None:
        explanation = request.explanation
        if explanation is None or explanation.candidate_set_digest is None:
            raise BindingConflict("reviewed Object selection lacks candidate provenance")
        if _load_object_or_none(cursor, request.tenant_id, request.reviewed_object_id) is None:
            raise ObjectNotFound(f"unknown Object {request.reviewed_object_id}")
        representative_id = _representative_id(
            cursor,
            request.tenant_id,
            request.reviewed_object_id,
        )
        reviewed_reasons = [
            BindingDecisionReason.REVIEWER_SELECTED_OBJECT,
            BindingDecisionReason.UNIQUE_EXACT_MATCH,
        ]
        if representative_id != request.reviewed_object_id:
            reviewed_reasons.append(BindingDecisionReason.MERGE_REPRESENTATIVE_APPLIED)
        return _BindingResolution(
            object_ids=(representative_id,),
            basis=BindingResolutionBasis.REVIEWED_CONTEXTUAL,
            matched_source_reference_id=None,
            matched_alias_ids=(),
            candidate_set_digest=explanation.candidate_set_digest,
            reason_codes=tuple(sorted(reviewed_reasons, key=lambda item: item.value)),
        )
    if request.source_reference is not None:
        matched_reference_id, object_id = _source_reference_match(
            cursor,
            request.tenant_id,
            request.source_reference,
            effective_at=effective_at,
        )
        source_kind_conflict = object_id is not None and not _object_kind_allowed(
            cursor,
            request.tenant_id,
            object_id,
            request.allowed_object_kinds,
        )
        source_raw_ids: tuple[ObjectId, ...] = (
            () if object_id is None or source_kind_conflict else (object_id,)
        )
        object_ids = _representative_ids(cursor, request.tenant_id, source_raw_ids)
        source_reasons = [
            (
                BindingDecisionReason.SOURCE_REFERENCE_MATCHED
                if object_ids
                else BindingDecisionReason.SOURCE_REFERENCE_NOT_REGISTERED
            )
        ]
        if source_kind_conflict:
            source_reasons.append(BindingDecisionReason.OBJECT_KIND_CONFLICT)
        _add_outcome_reason(source_reasons, object_ids)
        if source_raw_ids != object_ids:
            source_reasons.append(BindingDecisionReason.MERGE_REPRESENTATIVE_APPLIED)
        return _BindingResolution(
            object_ids=object_ids,
            basis=BindingResolutionBasis.SOURCE_REFERENCE,
            matched_source_reference_id=matched_reference_id,
            matched_alias_ids=(),
            candidate_set_digest=_binding_candidate_digest(
                request,
                raw_ids=source_raw_ids,
                representative_ids=object_ids,
                matched_source_reference_id=matched_reference_id,
                matched_alias_ids=(),
            ),
            reason_codes=tuple(sorted(set(source_reasons), key=lambda item: item.value)),
        )

    normalized = normalize_alias(request.mention.text)
    cursor.execute(
        """
        SELECT object_id, object_kind, 'canonical_name' AS match_kind, NULL::text AS alias_id
        FROM objects.objects
        WHERE tenant_id = %s AND normalized_name = %s
        UNION ALL
        SELECT alias.object_id, object.object_kind, 'approved_alias' AS match_kind, alias.alias_id
        FROM objects.current_object_aliases AS alias
        JOIN objects.objects AS object
          ON object.tenant_id = alias.tenant_id AND object.object_id = alias.object_id
        WHERE alias.tenant_id = %s AND alias.normalized_alias = %s
        ORDER BY match_kind, object_id, alias_id
        """,
        (str(request.tenant_id), normalized, str(request.tenant_id), normalized),
    )
    all_matches = tuple(cursor.fetchall())
    allowed_values = {item.value for item in request.allowed_object_kinds}
    matches = tuple(
        row
        for row in all_matches
        if not allowed_values or row["object_kind"] in allowed_values
    )
    kind_conflict = bool(all_matches) and not matches
    raw_ids = tuple(sorted({ObjectId(row["object_id"]) for row in matches}, key=str))
    object_ids = _representative_ids(cursor, request.tenant_id, raw_ids)
    alias_ids = tuple(sorted(row["alias_id"] for row in matches if row["alias_id"] is not None))
    canonical_matched = any(row["match_kind"] == "canonical_name" for row in matches)
    alias_matched = bool(alias_ids)
    if canonical_matched and alias_matched:
        basis = BindingResolutionBasis.MIXED_NAME_ALIAS
    elif canonical_matched:
        basis = BindingResolutionBasis.CANONICAL_NAME
    elif alias_matched:
        basis = BindingResolutionBasis.APPROVED_ALIAS
    else:
        basis = BindingResolutionBasis.NO_EXACT_MATCH
    reasons: list[BindingDecisionReason] = []
    if canonical_matched:
        reasons.append(BindingDecisionReason.EXACT_CANONICAL_NAME_MATCHED)
    if alias_matched:
        reasons.append(BindingDecisionReason.EXACT_APPROVED_ALIAS_MATCHED)
    if kind_conflict:
        reasons.append(BindingDecisionReason.OBJECT_KIND_CONFLICT)
    _add_outcome_reason(reasons, object_ids)
    if raw_ids != object_ids:
        reasons.append(BindingDecisionReason.MERGE_REPRESENTATIVE_APPLIED)
    return _BindingResolution(
        object_ids=object_ids,
        basis=basis,
        matched_source_reference_id=None,
        matched_alias_ids=alias_ids,
        candidate_set_digest=_binding_candidate_digest(
            request,
            raw_ids=raw_ids,
            representative_ids=object_ids,
            matched_source_reference_id=None,
            matched_alias_ids=alias_ids,
        ),
        reason_codes=tuple(sorted(set(reasons), key=lambda item: item.value)),
    )


def _object_kind_allowed(
    cursor: Any,
    tenant_id: TenantId,
    object_id: ObjectId,
    allowed_kinds: tuple[ObjectKind, ...],
) -> bool:
    if not allowed_kinds:
        return True
    cursor.execute(
        "SELECT object_kind FROM objects.objects WHERE tenant_id = %s AND object_id = %s",
        (str(tenant_id), str(object_id)),
    )
    row = cursor.fetchone()
    return row is not None and row["object_kind"] in {
        item.value for item in allowed_kinds
    }


def _add_outcome_reason(
    reasons: list[BindingDecisionReason],
    object_ids: tuple[ObjectId, ...],
) -> None:
    if len(object_ids) == 1:
        reasons.append(BindingDecisionReason.UNIQUE_EXACT_MATCH)
    elif object_ids:
        reasons.append(BindingDecisionReason.AMBIGUOUS_EXACT_MATCH)
    else:
        reasons.append(BindingDecisionReason.NO_EXACT_MATCH)


def _binding_candidate_digest(
    request: BindEvidenceRequest,
    *,
    raw_ids: tuple[ObjectId, ...],
    representative_ids: tuple[ObjectId, ...],
    matched_source_reference_id: str | None,
    matched_alias_ids: tuple[str, ...],
) -> str:
    payload = {
        "matched_alias_ids": matched_alias_ids,
        "matched_source_reference_id": matched_source_reference_id,
        "mention": request.mention.model_dump(mode="json"),
        "raw_object_ids": tuple(str(item) for item in raw_ids),
        "representative_object_ids": tuple(str(item) for item in representative_ids),
        "source_reference": (
            None
            if request.source_reference is None
            else request.source_reference.model_dump(mode="json")
        ),
    }
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _binding_explanation_matches(
    current: EvidenceObjectBinding,
    requested: BindingExplanationInput | None,
    resolution: _BindingResolution,
) -> bool:
    if requested is None:
        return current.resolution_basis == BindingResolutionBasis.LEGACY_EXACT_UNKNOWN_BASIS
    return (
        current.resolution_basis == resolution.basis
        and current.matched_source_reference_id == resolution.matched_source_reference_id
        and current.matched_alias_ids == resolution.matched_alias_ids
        and current.mention_observation_id == requested.mention_observation_id
        and current.extraction_id == requested.extraction_id
        and current.extractor_id == requested.extractor_id
        and current.extractor_version == requested.extractor_version
        and current.normalizer_version == requested.normalizer_version
        and current.source_profile_digest == requested.source_profile_digest
        and current.resolver_configuration_digest == requested.resolver_configuration_digest
        and current.candidate_set_digest == resolution.candidate_set_digest
        and current.review_case_id == requested.review_case_id
        and current.review_decision_id == requested.review_decision_id
        and current.contextual_shadow_receipt_id == requested.contextual_shadow_receipt_id
        and current.contextual_scorer_configuration_digest
        == requested.contextual_scorer_configuration_digest
        and current.contextual_calibration_digest == requested.contextual_calibration_digest
        and current.contextual_policy_digest == requested.contextual_policy_digest
        and current.contextual_qualification_digest == requested.contextual_qualification_digest
        and current.ambiguity_case_id == requested.ambiguity_case_id
        and current.ambiguity_attempt_id == requested.ambiguity_attempt_id
        and current.decision_reason_codes == resolution.reason_codes
    )


def _current_binding(
    cursor: Any, request: BindEvidenceRequest, *, for_update: bool = False
) -> EvidenceObjectBinding | None:
    suffix = " FOR UPDATE" if for_update else ""
    cursor.execute(
        f"""
        SELECT binding_id FROM objects.current_evidence_bindings
        WHERE tenant_id = %s
          AND evidence_id = %s
          AND mention_start = %s
          AND mention_end = %s{suffix}
        """,
        (
            str(request.tenant_id),
            str(request.evidence_id),
            request.mention.start,
            request.mention.end,
        ),
    )
    row = cursor.fetchone()
    return None if row is None else _load_binding(cursor, request.tenant_id, row["binding_id"])


def _load_binding(cursor: Any, tenant_id: TenantId, binding_id: str) -> EvidenceObjectBinding:
    cursor.execute(
        """
        SELECT * FROM objects.evidence_binding_decisions
        WHERE tenant_id = %s AND binding_id = %s
        """,
        (str(tenant_id), binding_id),
    )
    row = cursor.fetchone()
    if row is None:
        raise BindingConflict(f"unknown binding {binding_id}")
    cursor.execute(
        """
        SELECT object_id FROM objects.evidence_binding_objects
        WHERE tenant_id = %s AND binding_id = %s
        ORDER BY ordinal
        """,
        (str(tenant_id), binding_id),
    )
    object_ids = tuple(ObjectId(item["object_id"]) for item in cursor.fetchall())
    cursor.execute(
        """
        SELECT binding_id FROM objects.evidence_binding_decisions
        WHERE tenant_id = %s AND supersedes_binding_id = %s
        LIMIT 1
        """,
        (str(tenant_id), binding_id),
    )
    successor = cursor.fetchone()
    return EvidenceObjectBinding(
        binding_id=row["binding_id"],
        tenant_id=TenantId(row["tenant_id"]),
        evidence_id=EvidenceId(row["evidence_id"]),
        mention=Mention(
            text=row["mention_text"],
            start=row["mention_start"],
            end=row["mention_end"],
        ),
        resolution_kind=ResolutionKind(row["resolution_kind"]),
        object_ids=object_ids,
        resolver_version=row["resolver_version"],
        binding_sequence=row["binding_sequence"],
        object_registry_version=row["object_registry_version"],
        supersedes_binding_id=row["supersedes_binding_id"],
        superseded_by_binding_id=None if successor is None else successor["binding_id"],
        created_at=row["created_at"],
        resolution_basis=(
            BindingResolutionBasis.LEGACY_EXACT_UNKNOWN_BASIS
            if row["resolution_basis"] is None
            else BindingResolutionBasis(row["resolution_basis"])
        ),
        matched_source_reference_id=row["matched_source_reference_id"],
        matched_alias_ids=(
            () if row["matched_alias_ids"] is None else tuple(row["matched_alias_ids"])
        ),
        mention_observation_id=row["mention_observation_id"],
        extraction_id=row["extraction_id"],
        extractor_id=row["extractor_id"],
        extractor_version=row["extractor_version"],
        normalizer_version=row["normalizer_version"],
        source_profile_digest=row["source_profile_digest"],
        resolver_configuration_digest=row["resolver_configuration_digest"],
        candidate_set_digest=row["candidate_set_digest"],
        review_case_id=row["review_case_id"],
        review_decision_id=row["review_decision_id"],
        contextual_shadow_receipt_id=row["contextual_shadow_receipt_id"],
        contextual_scorer_configuration_digest=row[
            "contextual_scorer_configuration_digest"
        ],
        contextual_calibration_digest=row["contextual_calibration_digest"],
        contextual_policy_digest=row["contextual_policy_digest"],
        contextual_qualification_digest=row["contextual_qualification_digest"],
        ambiguity_case_id=row["ambiguity_case_id"],
        ambiguity_attempt_id=row["ambiguity_attempt_id"],
        decision_reason_codes=(
            ()
            if row["decision_reason_codes"] is None
            else tuple(BindingDecisionReason(item) for item in row["decision_reason_codes"])
        ),
    )


def _load_merge(cursor: Any, tenant_id: TenantId, merge_id: str) -> ObjectMerge:
    item = _load_merge_or_none(cursor, tenant_id, merge_id)
    if item is None:
        raise ObjectMergeConflict(f"unknown Object merge {merge_id}")
    return item


def _load_merge_or_none(cursor: Any, tenant_id: TenantId, merge_id: str) -> ObjectMerge | None:
    cursor.execute(
        """
        SELECT * FROM objects.object_merges
        WHERE tenant_id = %s AND merge_id = %s
        """,
        (str(tenant_id), merge_id),
    )
    row = cursor.fetchone()
    if row is None:
        return None
    return ObjectMerge(
        merge_id=row["merge_id"],
        tenant_id=TenantId(row["tenant_id"]),
        source_object_id=ObjectId(row["source_object_id"]),
        target_object_id=ObjectId(row["target_object_id"]),
        object_registry_version=row["object_registry_version"],
        created_at=row["created_at"],
    )


def _receipt_result(
    cursor: Any,
    tenant_id: TenantId,
    command_id: str,
    command_kind: str,
    digest: str,
) -> ObjectCommandResult | None:
    cursor.execute(
        """
        SELECT command_kind, request_digest, result_json
        FROM objects.object_command_receipts
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    row = cursor.fetchone()
    if row is None:
        return None
    if row["command_kind"] != command_kind or row["request_digest"] != digest:
        raise ObjectCommandConflict("Object command replay changed kind or payload")
    return _RESULT_ADAPTER.validate_json(json.dumps(row["result_json"]))


def _insert_receipt(
    cursor: Any,
    tenant_id: TenantId,
    command_id: str,
    command_kind: str,
    digest: str,
    result: ObjectCommandResult,
    now: datetime,
) -> None:
    cursor.execute(
        """
        INSERT INTO objects.object_command_receipts (
            tenant_id, command_id, command_kind, request_digest, result_json, committed_at
        ) VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            str(tenant_id),
            command_id,
            command_kind,
            digest,
            Jsonb(result.model_dump(mode="json")),
            now,
        ),
    )


def _insert_event(
    cursor: Any,
    *,
    tenant_id: TenantId,
    command_id: str,
    event_kind: ObjectEventKind,
    object_id: ObjectId | None,
    binding_id: str | None,
    merge_id: str | None = None,
    object_version: int,
    binding_sequence: int,
    now: datetime,
) -> str:
    event_id = object_event_id(str(tenant_id), command_id, event_kind.value)
    cursor.execute(
        """
        INSERT INTO objects.object_outbox (
            tenant_id,
            event_id,
            event_kind,
            object_id,
            binding_id,
            merge_id,
            object_registry_version,
            binding_sequence,
            status,
            created_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s)
        """,
        (
            str(tenant_id),
            event_id,
            event_kind.value,
            None if object_id is None else str(object_id),
            binding_id,
            merge_id,
            object_version,
            binding_sequence,
            now,
        ),
    )
    return event_id


def _row_to_event(row: dict[str, Any]) -> ObjectOutboxEvent:
    return ObjectOutboxEvent(
        event_id=row["event_id"],
        tenant_id=TenantId(row["tenant_id"]),
        event_kind=ObjectEventKind(row["event_kind"]),
        object_id=None if row["object_id"] is None else ObjectId(row["object_id"]),
        binding_id=row["binding_id"],
        merge_id=row["merge_id"],
        object_registry_version=row["object_registry_version"],
        binding_sequence=row["binding_sequence"],
        status=ObjectOutboxStatus(row["status"]),
        attempts=row["attempts"],
        created_at=row["created_at"],
        lease_until=row["lease_until"],
        claimed_by=row["claimed_by"],
    )


def _as_object_result(result: ObjectCommandResult) -> ObjectMutationResult:
    if not isinstance(result, ObjectMutationResult):
        raise ObjectCommandConflict("command receipt contains the wrong result type")
    return result


def _as_binding_result(result: ObjectCommandResult) -> BindingMutationResult:
    if not isinstance(result, BindingMutationResult):
        raise ObjectCommandConflict("command receipt contains the wrong result type")
    return result


def _as_merge_result(result: ObjectCommandResult) -> MergeMutationResult:
    if not isinstance(result, MergeMutationResult):
        raise ObjectCommandConflict("command receipt contains the wrong result type")
    return result
