import json
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import datetime
from typing import Any, Protocol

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
    SystemClock,
    TenantId,
)
from fyralis.objects.errors import (
    BindingConflict,
    EvidenceMentionMismatch,
    EvidenceNotAccessible,
    ObjectAccessDenied,
    ObjectCommandConflict,
    ObjectMergeConflict,
    ObjectNotFound,
    ObjectOutboxClaimConflict,
    ObjectSourceIdentityConflict,
)
from fyralis.objects.payload import (
    alias_id_for,
    binding_id_for,
    merge_id_for,
    normalize_alias,
    object_command_digest,
    object_event_id,
    object_id_for,
    source_reference_id_for,
)
from fyralis.objects.resolution import GroundingCandidate, exact_grounding_matches
from fyralis.objects.types import (
    AddAliasRequest,
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    BindingDisposition,
    BindingMutationResult,
    ContextualBindEvidenceRequest,
    CorrectIdentityRequest,
    EvidenceObjectBinding,
    GroundingResult,
    Mention,
    MergeMutationResult,
    MergeObjectsRequest,
    Object,
    ObjectCommandResult,
    ObjectEventKind,
    ObjectKind,
    ObjectMerge,
    ObjectMutationDisposition,
    ObjectMutationResult,
    ObjectOutboxEvent,
    ObjectOutboxStatus,
    RegisterObjectRequest,
    Resolution,
    ResolutionKind,
    SourceReferenceInput,
)

ConnectionFactory = Callable[[], AbstractContextManager[Connection[Any]]]
_RESULT_ADAPTER: TypeAdapter[ObjectCommandResult] = TypeAdapter(ObjectCommandResult)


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
        fault_injector: ObjectFaultInjector | None = None,
    ) -> None:
        self._connect = connect
        self._evidence_reader = evidence_reader
        self._clock = clock or SystemClock()
        self._fault_injector = fault_injector

    @contextmanager
    def atomic(self) -> Iterator["ObjectRegistry"]:
        """Reuse existing writers on savepoints under one outer commit."""
        with self._connect() as connection, connection.transaction():

            @contextmanager
            def borrowed() -> Iterator[Connection[Any]]:
                yield connection

            yield ObjectRegistry(
                borrowed,
                self._evidence_reader,
                clock=self._clock,
                fault_injector=self._fault_injector,
            )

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
            if request.source_reference is not None:
                _insert_source_reference(
                    cursor,
                    request.tenant_id,
                    object_id,
                    request.source_reference,
                    version,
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
                SELECT 1 FROM objects.object_aliases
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

    def bind(self, request: BindEvidenceRequest, command_id: str) -> BindingMutationResult:
        _validate_command_id(command_id)
        evidence = self._evidence_reader.get(
            request.tenant_id, request.evidence_id, request.principal
        )
        if evidence is None:
            raise EvidenceNotAccessible(
                "Evidence is absent or not visible to the binding Principal"
            )
        if request.mention is not None:
            _validate_mention(evidence.candidate.content, request.mention)
        elif not isinstance(request, ContextualBindEvidenceRequest):
            raise BindingConflict("source-key bindings require an explicit contextual decision")
        if isinstance(request, ContextualBindEvidenceRequest):
            for support_id in request.support_evidence_ids:
                support = self._evidence_reader.get(
                    request.tenant_id, support_id, request.principal
                )
                if support is None or not (
                    support.candidate.access.required_compartments
                    <= evidence.candidate.access.required_compartments
                ):
                    raise EvidenceNotAccessible("context support cannot exceed trigger visibility")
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
            _registry_lock(cursor, request.tenant_id, shared=True)
            _binding_lock(cursor, request)
            registry_version = _registry_version(cursor, request.tenant_id)
            if isinstance(request, ContextualBindEvidenceRequest):
                for support_id in request.support_evidence_ids:
                    if not _support_can_flow(
                        cursor, request.tenant_id, request.evidence_id, support_id
                    ):
                        raise EvidenceNotAccessible(
                            "context document entitlement exceeds trigger scope"
                        )
            if isinstance(request, ContextualBindEvidenceRequest):
                if registry_version != request.expected_registry_version:
                    raise BindingConflict("identity candidate registry changed")
                for selected in request.selected_object_ids:
                    if not _identity_visible(
                        cursor, request.tenant_id, selected, request.principal
                    ):
                        raise EvidenceNotAccessible("selected identity is not visible")
                    _load_object(cursor, request.tenant_id, selected)
            object_ids = tuple(
                o
                for o in _binding_resolution_ids(cursor, request)
                if _identity_visible(cursor, request.tenant_id, o, request.principal)
            )
            for object_id in object_ids:
                cursor.execute(
                    "SELECT evidence_ids FROM objects.identity_definition_support "
                    "WHERE tenant_id=%s AND object_id=%s",
                    (str(request.tenant_id), str(object_id)),
                )
                definition = cursor.fetchone()
                if definition:
                    for evidence_id in definition["evidence_ids"]:
                        if not _support_can_flow(
                            cursor, request.tenant_id, request.evidence_id, EvidenceId(evidence_id)
                        ):
                            raise EvidenceNotAccessible(
                                "identity document entitlement exceeds trigger scope"
                            )
                        support = self._evidence_reader.get(
                            request.tenant_id, EvidenceId(evidence_id), request.principal
                        )
                        if support is None or not (
                            support.candidate.access.required_compartments
                            <= evidence.candidate.access.required_compartments
                        ):
                            raise EvidenceNotAccessible(
                                "binding cannot expose a restricted identity"
                            )
            resolution_kind = (
                ResolutionKind.ATTRIBUTED
                if isinstance(request, ContextualBindEvidenceRequest) and request.author_fallback
                else ResolutionKind.RESOLVED
                if isinstance(request, ContextualBindEvidenceRequest) and request.collective
                else _resolution_kind(object_ids)
            )
            current = _current_binding(cursor, request, for_update=True)
            watermark = _binding_watermark(cursor, request.tenant_id)
            if current is not None and (
                current.resolution_kind == resolution_kind
                and current.object_ids == object_ids
                and current.resolver_version == request.resolver_version
            ):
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
                    decision_key,
                    subject,
                    resolution_kind,
                    resolver_version,
                    binding_sequence,
                    object_registry_version,
                    supersedes_binding_id,
                    created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    binding_id,
                    str(request.evidence_id),
                    None if request.mention is None else request.mention.text,
                    None if request.mention is None else request.mention.start,
                    None if request.mention is None else request.mention.end,
                    request.decision_key,
                    request.subject,
                    resolution_kind.value,
                    request.resolver_version,
                    sequence,
                    registry_version,
                    None if current is None else current.binding_id,
                    now,
                ),
            )
            if isinstance(request, ContextualBindEvidenceRequest):
                cursor.execute(
                    "INSERT INTO objects.contextual_binding_support VALUES (%s,%s,%s)",
                    (str(request.tenant_id), binding_id, list(request.support_evidence_ids)),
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
                        None if request.mention is None else request.mention.start,
                        None if request.mention is None else request.mention.end,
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
                        decision_key,
                        binding_id,
                        updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        str(request.tenant_id),
                        str(request.evidence_id),
                        None if request.mention is None else request.mention.start,
                        None if request.mention is None else request.mention.end,
                        request.decision_key,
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
                      AND mention_start IS NOT DISTINCT FROM %s
                      AND mention_end IS NOT DISTINCT FROM %s
                      AND decision_key IS NOT DISTINCT FROM %s
                      AND binding_id = %s
                    """,
                    (
                        binding_id,
                        now,
                        str(request.tenant_id),
                        str(request.evidence_id),
                        None if request.mention is None else request.mention.start,
                        None if request.mention is None else request.mention.end,
                        request.decision_key,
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
            _registry_lock(cursor, request.tenant_id)
            if isinstance(request, CorrectIdentityRequest):
                self._validate_identity_correction(cursor, request)
            replay = _receipt_result(cursor, request.tenant_id, command_id, "merge_objects", digest)
            if replay is not None:
                return _as_merge_result(replay)
            current_version = _registry_version(cursor, request.tenant_id)
            if current_version != request.expected_object_registry_version:
                raise ObjectMergeConflict("Object merge used a stale Registry version")
            source = _load_object(cursor, request.tenant_id, request.source_object_id)
            target = _load_object(cursor, request.tenant_id, request.target_object_id)
            if source.kind != target.kind and not isinstance(request, CorrectIdentityRequest):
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
            if isinstance(request, CorrectIdentityRequest):
                cursor.execute(
                    "UPDATE objects.object_merges SET correction_support=%s "
                    "WHERE tenant_id=%s AND merge_id=%s",
                    (Jsonb(request.model_dump(mode="json")), str(request.tenant_id), merge_id),
                )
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

    def _validate_identity_correction(self, cursor: Any, request: CorrectIdentityRequest) -> None:
        source = self._evidence_reader.get(
            request.tenant_id, request.evidence_id, request.principal
        )
        if source is None:
            raise EvidenceNotAccessible("identity correction requires visible Evidence support")
        for key in (request.source_object_id, request.target_object_id):
            if not _identity_visible(cursor, request.tenant_id, key, request.principal):
                raise EvidenceNotAccessible("identity correction Objects are not visible")
            _load_object(cursor, request.tenant_id, key)
        cursor.execute(
            "WITH RECURSIVE family(object_id) AS (SELECT %s::text UNION "
            "SELECT m.source_object_id FROM objects.object_merges m JOIN family f "
            "ON m.target_object_id=f.object_id WHERE m.tenant_id=%s) "
            "SELECT object_id FROM family",
            (str(request.source_object_id), str(request.tenant_id)),
        )
        source_family = [r["object_id"] for r in cursor.fetchall()]
        cursor.execute(
            "SELECT 1 FROM objects.object_source_refs WHERE tenant_id=%s AND "
            "object_id=ANY(%s) LIMIT 1",
            (str(request.tenant_id), source_family),
        )
        if cursor.fetchone() is not None:
            raise ObjectMergeConflict("identity correction cannot redirect a native-key identity")
        cursor.execute(
            "SELECT 1 FROM objects.identity_definition_support WHERE tenant_id=%s AND object_id=%s",
            (str(request.tenant_id), str(request.source_object_id)),
        )
        if cursor.fetchone() is None:
            raise ObjectMergeConflict(
                "identity correction requires a source-derived mistaken Object"
            )
        cursor.execute(
            "SELECT unnest(evidence_ids) AS evidence_id FROM objects.identity_definition_support "
            "WHERE tenant_id=%s AND object_id=ANY(%s) UNION "
            "SELECT b.evidence_id FROM objects.current_evidence_bindings c "
            "JOIN objects.evidence_binding_decisions b USING (tenant_id,binding_id) "
            "JOIN objects.evidence_binding_objects o USING (tenant_id,binding_id) "
            "WHERE o.tenant_id=%s AND o.object_id=ANY(%s)",
            (
                str(request.tenant_id),
                [*source_family, str(request.target_object_id)],
                str(request.tenant_id),
                [*source_family, str(request.target_object_id)],
            ),
        )
        affected = cursor.fetchall()
        for row in affected:
            support_target = EvidenceId(row["evidence_id"])
            evidence = self._evidence_reader.get(
                request.tenant_id, support_target, request.principal
            )
            if (
                evidence is None
                or not (
                    source.candidate.access.required_compartments
                    <= evidence.candidate.access.required_compartments
                )
                or not _support_can_flow(
                    cursor, request.tenant_id, support_target, request.evidence_id
                )
            ):
                raise EvidenceNotAccessible(
                    "identity correction cannot broaden affected source authority"
                )

    def get(
        self, tenant_id: TenantId, object_id: ObjectId, principal: PrincipalContext
    ) -> Object | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            if not _identity_visible(cursor, tenant_id, object_id, principal):
                return None
            item = _load_object_or_none(cursor, tenant_id, object_id)
            return None if item is None else _visible_aliases(cursor, item, principal)

    def representative(
        self, tenant_id: TenantId, object_id: ObjectId, principal: PrincipalContext
    ) -> Object | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            if _load_object_or_none(cursor, tenant_id, object_id) is None:
                return None
            representative = _representative_id(cursor, tenant_id, object_id)
            if not _identity_visible(cursor, tenant_id, representative, principal):
                return None
            return _visible_aliases(
                cursor, _load_object(cursor, tenant_id, representative), principal
            )

    def get_merge(
        self, tenant_id: TenantId, merge_id: str, principal: PrincipalContext
    ) -> ObjectMerge | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            merge = _load_merge_or_none(cursor, tenant_id, merge_id)
            if merge is not None and not all(
                _identity_visible(cursor, tenant_id, o, principal)
                for o in (merge.source_object_id, merge.target_object_id)
            ):
                return None
            return merge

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
            cursor.execute(
                "SELECT evidence_ids FROM objects.contextual_binding_support "
                "WHERE tenant_id=%s AND binding_id=%s",
                (str(tenant_id), binding_id),
            )
            support_row = cursor.fetchone()
            if support_row and not all(
                self._evidence_reader.get(tenant_id, EvidenceId(e), principal)
                for e in support_row["evidence_ids"]
            ):
                return None
            binding = _load_binding(cursor, tenant_id, binding_id)
            if not all(
                _identity_visible(cursor, tenant_id, o, principal) for o in binding.object_ids
            ):
                return None
            return binding

    def object_registry_version(self, tenant_id: TenantId) -> int:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _registry_version(cursor, tenant_id)

    def binding_watermark(self, tenant_id: TenantId) -> int:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _binding_watermark(cursor, tenant_id)

    def resolve(self, tenant_id: TenantId, text: str, principal: PrincipalContext) -> Resolution:
        if principal.tenant_id != tenant_id:
            raise ObjectAccessDenied("Object resolution cannot cross tenants")
        mention = Mention(text=text, start=0, end=len(text))
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            ids = _visible_exact_ids(cursor, tenant_id, text, principal)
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
            if not _reference_visible(cursor, tenant_id, reference, principal):
                return None
            object_id = _source_reference_object_id(cursor, tenant_id, reference)
            if object_id is not None:
                object_id = _representative_id(cursor, tenant_id, object_id)
            if object_id is None or not _identity_visible(cursor, tenant_id, object_id, principal):
                return None
            return _visible_aliases(cursor, _load_object(cursor, tenant_id, object_id), principal)

    def ground(
        self,
        tenant_id: TenantId,
        meaning: str,
        candidate_handles: tuple[RunHandle, ...],
        *,
        principal: PrincipalContext | None = None,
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
                if principal is None:
                    cursor.execute(
                        "SELECT 1 FROM objects.identity_definition_support "
                        "WHERE tenant_id=%s AND object_id=%s",
                        (str(tenant_id), str(object_id)),
                    )
                    if cursor.fetchone():
                        raise ObjectAccessDenied("source-derived grounding requires a principal")
                else:
                    if principal.tenant_id != tenant_id or not _identity_visible(
                        cursor, tenant_id, object_id, principal
                    ):
                        raise ObjectAccessDenied("grounding identity is not visible")
                    item = _visible_aliases(cursor, item, principal)
                candidates.append(
                    GroundingCandidate(
                        object_id=item.object_id,
                        names=(item.canonical_name, *item.aliases),
                        is_person=item.kind == ObjectKind.PERSON,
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
        if request.mention is not None:
            _validate_mention(evidence.candidate.content, request.mention)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            binding = _current_binding(cursor, request)
            if binding is None:
                return None
            return self.get_binding(request.tenant_id, binding.binding_id, request.principal)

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
    if request.decision_key is not None:
        anchor = request.decision_key
    else:
        assert request.mention is not None
        anchor = f"{request.mention.start}:{request.mention.end}"
    key = f"binding:{request.tenant_id}:{request.evidence_id}:{anchor}"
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
        SELECT alias FROM objects.object_aliases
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
        SELECT object_id FROM objects.object_aliases
        WHERE tenant_id = %s AND normalized_alias = %s
        ORDER BY object_id
        """,
        (str(tenant_id), normalized, str(tenant_id), normalized),
    )
    return tuple(ObjectId(row["object_id"]) for row in cursor.fetchall())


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
    cursor.execute(
        """
        SELECT object_id FROM objects.object_source_refs
        WHERE tenant_id = %s
          AND source_instance_id = %s
          AND reference_namespace = %s
          AND reference_value = %s
        """,
        (
            str(tenant_id),
            str(reference.source_instance_id),
            reference.namespace,
            reference.value,
        ),
    )
    row = cursor.fetchone()
    return None if row is None else ObjectId(row["object_id"])


def _insert_source_reference(
    cursor: Any,
    tenant_id: TenantId,
    object_id: ObjectId,
    reference: SourceReferenceInput,
    registry_version: int,
    now: datetime,
) -> None:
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
            created_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            str(tenant_id),
            source_reference_id_for(
                str(tenant_id),
                str(reference.source_instance_id),
                reference.namespace,
                reference.value,
            ),
            str(object_id),
            str(reference.source_instance_id),
            reference.namespace,
            reference.value,
            registry_version,
            now,
        ),
    )


def _identity_visible(
    cursor: Any, tenant: TenantId, object_id: ObjectId, principal: PrincipalContext
) -> bool:
    cursor.execute(
        "SELECT objects.identity_visible(%s,%s,%s,%s) AS visible",
        (str(tenant), str(object_id), str(principal.principal_id), sorted(principal.compartments)),
    )
    return bool(cursor.fetchone()["visible"])


def _binding_resolution_ids(cursor: Any, request: BindEvidenceRequest) -> tuple[ObjectId, ...]:
    if isinstance(request, ContextualBindEvidenceRequest):
        return _representative_ids(cursor, request.tenant_id, request.selected_object_ids)
    if request.source_reference is not None:
        if not _reference_visible(
            cursor, request.tenant_id, request.source_reference, request.principal
        ):
            return ()
        object_id = _source_reference_object_id(cursor, request.tenant_id, request.source_reference)
        return (
            () if object_id is None else (_representative_id(cursor, request.tenant_id, object_id),)
        )
    assert request.mention is not None
    return _visible_exact_ids(cursor, request.tenant_id, request.mention.text, request.principal)


def _current_binding(
    cursor: Any, request: BindEvidenceRequest, *, for_update: bool = False
) -> EvidenceObjectBinding | None:
    suffix = " FOR UPDATE" if for_update else ""
    cursor.execute(
        f"""
        SELECT binding_id FROM objects.current_evidence_bindings
        WHERE tenant_id = %s
          AND evidence_id = %s
          AND mention_start IS NOT DISTINCT FROM %s
          AND mention_end IS NOT DISTINCT FROM %s
          AND decision_key IS NOT DISTINCT FROM %s{suffix}
        """,
        (
            str(request.tenant_id),
            str(request.evidence_id),
            None if request.mention is None else request.mention.start,
            None if request.mention is None else request.mention.end,
            request.decision_key,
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
        mention=(
            Mention(text=row["mention_text"], start=row["mention_start"], end=row["mention_end"])
            if row["mention_text"] is not None
            else None
        ),
        decision_key=row["decision_key"],
        subject=row["subject"],
        resolution_kind=ResolutionKind(row["resolution_kind"]),
        object_ids=object_ids,
        resolver_version=row["resolver_version"],
        binding_sequence=row["binding_sequence"],
        object_registry_version=row["object_registry_version"],
        supersedes_binding_id=row["supersedes_binding_id"],
        superseded_by_binding_id=None if successor is None else successor["binding_id"],
        created_at=row["created_at"],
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


def _visible_aliases(cursor: Any, item: Object, principal: PrincipalContext) -> Object:
    cursor.execute(
        "SELECT alias FROM objects.object_aliases WHERE tenant_id=%s AND object_id=%s "
        "AND objects.identity_alias_visible(tenant_id,object_id,normalized_alias,%s,%s) "
        "ORDER BY normalized_alias,alias_id",
        (
            str(item.tenant_id),
            str(item.object_id),
            str(principal.principal_id),
            sorted(principal.compartments),
        ),
    )
    return item.model_copy(update={"aliases": tuple(row["alias"] for row in cursor.fetchall())})


def _reference_visible(
    cursor: Any, tenant: TenantId, reference: SourceReferenceInput, principal: PrincipalContext
) -> bool:
    cursor.execute(
        "SELECT objects.identity_reference_visible(%s,%s,%s,%s,%s,%s) AS visible",
        (
            str(tenant),
            str(reference.source_instance_id),
            reference.namespace,
            reference.value,
            str(principal.principal_id),
            sorted(principal.compartments),
        ),
    )
    return bool(cursor.fetchone()["visible"])


def _visible_exact_ids(
    cursor: Any, tenant: TenantId, text: str, principal: PrincipalContext
) -> tuple[ObjectId, ...]:
    visible = []
    for object_id in _resolve_text_ids(cursor, tenant, text):
        if not _identity_visible(cursor, tenant, object_id, principal):
            continue
        item = _visible_aliases(cursor, _load_object(cursor, tenant, object_id), principal)
        names = {normalize_alias(item.canonical_name), *(normalize_alias(a) for a in item.aliases)}
        if normalize_alias(text) in names:
            representative = _representative_id(cursor, tenant, object_id)
            if _identity_visible(cursor, tenant, representative, principal):
                visible.append(representative)
    return tuple(sorted(set(visible), key=str))


def _support_can_flow(
    cursor: Any, tenant: TenantId, trigger: EvidenceId, support: EvidenceId
) -> bool:
    if trigger == support:
        return True

    def scopes(evidence_id: EvidenceId) -> list[Any]:
        cursor.execute(
            "SELECT h.* FROM evidence.document_revision_sections s "
            "JOIN evidence.document_entitlement_heads h "
            "USING (tenant_id,source_instance_id,document_key) "
            "WHERE s.tenant_id=%s AND s.evidence_id=%s",
            (str(tenant), str(evidence_id)),
        )
        return list(cursor.fetchall())

    required = scopes(support)
    inherited = scopes(trigger)
    return all(
        row["is_active"]
        and (
            row["tenant_visible"]
            or any(
                other["is_active"]
                and not other["tenant_visible"]
                and other["acl_digest"] == row["acl_digest"]
                for other in inherited
            )
        )
        for row in required
    )
