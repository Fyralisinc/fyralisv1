import json
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from datetime import datetime
from typing import Any, Protocol

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter, ValidationError

from fyralis.evidence import EvidenceLedger, EvidenceReader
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
from fyralis.objects.identity_family import visible_identity_representatives
from fyralis.objects.identity_views import visible_identity_ids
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

    def _evidence_on(self, connection: Connection[Any]) -> EvidenceReader:
        # Structural and grounding readers supply their own visibility policy.
        if type(self._evidence_reader) is EvidenceLedger:
            return self._evidence_reader.on_connection(connection)
        return self._evidence_reader

    def on_connection(self, connection: Connection[Any]) -> "ObjectRegistry":
        """Use the caller's transaction for a source observation and its identity."""
        return ObjectRegistry(
            lambda: nullcontext(connection),
            self._evidence_on(connection),
            clock=self._clock,
            fault_injector=self._fault_injector,
        )

    @contextmanager
    def atomic(self) -> Iterator["ObjectRegistry"]:
        """Reuse existing writers on savepoints under one outer commit."""
        with self._connect() as connection, connection.transaction():

            yield self.on_connection(connection)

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
            reader = self._evidence_on(connection)
            _command_lock(cursor, request.tenant_id, command_id)
            replay = _receipt_result(cursor, request.tenant_id, command_id, "bind_evidence", digest)
            if replay is not None:
                result = _as_binding_result(replay)
                if (
                    self._get_binding(
                        cursor, request.tenant_id, result.binding.binding_id, request.principal
                    )
                    is None
                ):
                    raise EvidenceNotAccessible("replayed binding support is no longer visible")
                return result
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
            identity_support: set[EvidenceId] = set()
            object_ids = tuple(
                o
                for o in _binding_resolution_ids(cursor, request, _support=identity_support)
                if _identity_visible(cursor, request.tenant_id, o, request.principal)
            )
            for support_id in sorted(identity_support, key=str):
                support = reader.get(
                    request.tenant_id,
                    support_id,
                    request.principal,
                )
                if (
                    support is None
                    or not support.candidate.access.required_compartments
                    <= evidence.candidate.access.required_compartments
                    or not _support_can_flow(
                        cursor,
                        request.tenant_id,
                        request.evidence_id,
                        support_id,
                    )
                ):
                    raise EvidenceNotAccessible("identity mapping support exceeds trigger scope")
            for object_id in object_ids:
                cursor.execute(
                    "SELECT evidence_ids,EXISTS (SELECT 1 FROM objects.native_identity_support n "
                    "WHERE n.tenant_id=s.tenant_id AND n.object_id=s.object_id "
                    "AND n.fact_kind='object') AS native FROM "
                    "objects.identity_definition_support s "
                    "WHERE tenant_id=%s AND object_id=%s",
                    (str(request.tenant_id), str(object_id)),
                )
                definition = cursor.fetchone()
                if definition and definition["native"]:
                    # Native observations independently renew the same identity and label.
                    # The original private/obsolete definition is not their conjunction.
                    proofs = cursor.execute(
                        "WITH label AS MATERIALIZED (SELECT objects.native_identity_display_name("
                        "%s,%s,%s,%s) AS name) "
                        "SELECT n.fact_kind,n.evidence_id FROM objects.native_identity_support n "
                        "JOIN evidence.items e USING(tenant_id,evidence_id) "
                        "CROSS JOIN label "
                        "WHERE n.tenant_id=%s AND n.object_id=%s AND (n.fact_kind='object' "
                        "OR (n.fact_kind='label' AND n.fact_key=label.name)) "
                        "AND e.access_compartments <@ %s "
                        "AND evidence.current_document_evidence_visible("
                        "e.tenant_id,e.evidence_id,%s,%s) ORDER BY e.evidence_sequence DESC",
                        (
                            str(request.tenant_id),
                            str(object_id),
                            str(request.principal.principal_id),
                            sorted(request.principal.compartments),
                            str(request.tenant_id),
                            str(object_id),
                            sorted(evidence.candidate.access.required_compartments),
                            str(request.principal.principal_id),
                            sorted(request.principal.compartments),
                        ),
                    ).fetchall()
                    allowed: set[str] = set()
                    for proof in proofs:
                        if proof["fact_kind"] not in allowed and _support_can_flow(
                            cursor,
                            request.tenant_id,
                            request.evidence_id,
                            EvidenceId(proof["evidence_id"]),
                        ):
                            allowed.add(proof["fact_kind"])
                        if allowed == {"object", "label"}:
                            break
                    if allowed != {"object", "label"}:
                        raise EvidenceNotAccessible("native identity support exceeds trigger scope")
                    continue
                if definition:
                    for evidence_id in definition["evidence_ids"]:
                        if not _support_can_flow(
                            cursor, request.tenant_id, request.evidence_id, EvidenceId(evidence_id)
                        ):
                            raise EvidenceNotAccessible(
                                "identity document entitlement exceeds trigger scope"
                            )
                        support = reader.get(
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
            native_reference = request.source_reference
            if current is not None:
                previous_reference = _native_binding_reference(cursor, current, request.principal)
                if native_reference is None and previous_reference is not None:
                    changes_resolution = (
                        current.resolution_kind != resolution_kind
                        or current.object_ids != object_ids
                    )
                    if changes_resolution and not (
                        isinstance(request, ContextualBindEvidenceRequest)
                        and not object_ids
                        and _native_reference_unavailable(cursor, request, previous_reference)
                    ):
                        raise BindingConflict(
                            "native source identity protects this exact Evidence span; "
                            "select the subject's body mention instead, or correct the native "
                            "binding with an explicit source_reference and current binding ID"
                        )
                    native_reference = previous_reference
            if request.mention is None and (
                current is None
                or current.binding_id != request.expected_current_binding_id
                or current.decision_key != getattr(request, "decision_key", None)
                or current.subject != getattr(request, "subject", None)
            ):
                raise BindingConflict("source-local invalidation must preserve its current anchor")
            watermark = _binding_watermark(cursor, request.tenant_id)
            support_complete = True
            if current is not None and identity_support:
                stored_support = cursor.execute(
                    "SELECT evidence_ids FROM objects.contextual_binding_support "
                    "WHERE tenant_id=%s AND binding_id=%s",
                    (str(request.tenant_id), current.binding_id),
                ).fetchone()
                support_complete = stored_support is not None and identity_support <= set(
                    stored_support["evidence_ids"]
                )
            if current is not None and (
                current.resolution_kind == resolution_kind
                and current.object_ids == object_ids
                and current.resolver_version == request.resolver_version
                and support_complete
                and self._get_binding(
                    cursor, request.tenant_id, current.binding_id, request.principal
                )
                is not None
            ):
                if native_reference is not None:
                    cursor.execute(
                        "UPDATE objects.evidence_binding_decisions "
                        "SET native_source_reference=%s WHERE tenant_id=%s AND binding_id=%s "
                        "AND native_source_reference IS NULL",
                        (
                            Jsonb(native_reference.model_dump(mode="json")),
                            str(request.tenant_id),
                            current.binding_id,
                        ),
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
                    decision_key,
                    subject,
                    resolution_kind,
                    resolver_version,
                    binding_sequence,
                    object_registry_version,
                    supersedes_binding_id,
                    native_source_reference,
                    created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    binding_id,
                    str(request.evidence_id),
                    request.mention.text if request.mention else None,
                    request.mention.start if request.mention else None,
                    request.mention.end if request.mention else None,
                    getattr(request, "decision_key", None),
                    getattr(request, "subject", None),
                    resolution_kind.value,
                    request.resolver_version,
                    sequence,
                    registry_version,
                    None if current is None else current.binding_id,
                    None
                    if native_reference is None
                    else Jsonb(native_reference.model_dump(mode="json")),
                    now,
                ),
            )
            binding_support = identity_support | (
                set(request.support_evidence_ids)
                if isinstance(request, ContextualBindEvidenceRequest)
                else set()
            )
            if binding_support:
                cursor.execute(
                    "INSERT INTO objects.contextual_binding_support VALUES (%s,%s,%s)",
                    (str(request.tenant_id), binding_id, sorted(binding_support, key=str)),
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
                        request.mention.start if request.mention else None,
                        request.mention.end if request.mention else None,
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
                        request.mention.start if request.mention else None,
                        request.mention.end if request.mention else None,
                        getattr(request, "decision_key", None),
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
                        request.mention.start if request.mention else None,
                        request.mention.end if request.mention else None,
                        getattr(request, "decision_key", None),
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
            _validate_merge_dependencies(cursor, request)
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
        reader = self._evidence_on(cursor.connection)
        source = reader.get(request.tenant_id, request.evidence_id, request.principal)
        if source is None or request.quote not in source.candidate.content:
            raise EvidenceNotAccessible("identity correction requires visible exact source support")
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
            evidence = reader.get(request.tenant_id, support_target, request.principal)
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

    def visible_ids(
        self, tenant_id: TenantId, object_ids: tuple[ObjectId, ...], principal: PrincipalContext
    ) -> frozenset[ObjectId]:
        """Check exact identity access in one query without loading names or aliases."""
        if principal.tenant_id != tenant_id or not object_ids:
            return frozenset()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return visible_identity_ids(cursor, tenant_id, object_ids, principal)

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
            representative = visible_identity_representatives(
                cursor, tenant_id, principal, (object_id,)
            ).get(object_id)
            if representative is None:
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
            if merge is not None:
                row = cursor.execute(
                    "SELECT correction_support IS NULL OR objects.identity_support_visible("
                    "tenant_id,ARRAY[correction_support->>'evidence_id'],%s,%s::text[]) "
                    "AS visible FROM objects.object_merges WHERE tenant_id=%s AND merge_id=%s",
                    (
                        str(principal.principal_id),
                        sorted(principal.compartments),
                        str(tenant_id),
                        merge_id,
                    ),
                ).fetchone()
                if row is None or not row["visible"]:
                    return None
            return merge

    def get_binding(
        self, tenant_id: TenantId, binding_id: str, principal: PrincipalContext
    ) -> EvidenceObjectBinding | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return self._get_binding(cursor, tenant_id, binding_id, principal)

    def _get_binding(
        self,
        cursor: Any,
        tenant_id: TenantId,
        binding_id: str,
        principal: PrincipalContext,
    ) -> EvidenceObjectBinding | None:
        reader = self._evidence_on(cursor.connection)
        cursor.execute(
            "SELECT evidence_id,native_source_reference "
            "FROM objects.evidence_binding_decisions "
            "WHERE tenant_id = %s AND binding_id = %s",
            (str(tenant_id), binding_id),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        evidence = reader.get(tenant_id, EvidenceId(row["evidence_id"]), principal)
        if evidence is None:
            return None
        cursor.execute(
            "SELECT evidence_ids FROM objects.contextual_binding_support "
            "WHERE tenant_id=%s AND binding_id=%s",
            (str(tenant_id), binding_id),
        )
        support_row = cursor.fetchone()
        if support_row and not all(
            reader.get(tenant_id, EvidenceId(e), principal) for e in support_row["evidence_ids"]
        ):
            return None
        binding = _load_binding(cursor, tenant_id, binding_id)
        if binding.object_ids and row["native_source_reference"] is not None:
            reference = SourceReferenceInput.model_validate(row["native_source_reference"])
            if not _reference_visible(cursor, tenant_id, reference, principal):
                return None
            origin = _source_reference_object_id(cursor, tenant_id, reference)
            # Reauthorize the original native path at its saved Registry cutoff.
            # Later merges do not change which identities this binding used.
            representative = (
                None
                if origin is None
                else visible_identity_representatives(
                    cursor,
                    tenant_id,
                    principal,
                    (origin,),
                    cutoff=binding.object_registry_version,
                ).get(origin)
            )
            if representative is None or binding.object_ids != (representative,):
                return None
        if not all(_identity_visible(cursor, tenant_id, o, principal) for o in binding.object_ids):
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
            if object_id is None:
                return None
            representative = visible_identity_representatives(
                cursor,
                tenant_id,
                principal,
                (object_id,),
            ).get(object_id)
            if representative is None:
                return None
            return _visible_aliases(
                cursor,
                _load_object(cursor, tenant_id, representative),
                principal,
            )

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
            selected = tuple(dict.fromkeys(ObjectId(handle.token) for handle in candidate_handles))
            if principal is None:
                # Retain the existing unscoped administrative/legacy path. Current
                # assimilation always supplies its Principal and uses the full path below.
                representative_ids = {
                    _representative_id(cursor, tenant_id, object_id) for object_id in selected
                }
            else:
                representatives = visible_identity_representatives(
                    cursor,
                    tenant_id,
                    principal,
                    selected,
                )
                if set(representatives) != set(selected):
                    raise ObjectAccessDenied("grounding identity path is not visible")
                representative_ids = set(representatives.values())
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
            return self._get_binding(
                cursor, request.tenant_id, binding.binding_id, request.principal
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
            now = self._clock.now()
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
                  AND lease_until > %s
                """,
                (now, str(tenant_id), event_id, worker_id, now),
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
    anchor = (
        f"{request.mention.start}:{request.mention.end}"
        if request.mention is not None
        else f"decision:{getattr(request, 'decision_key', None)}"
    )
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


def _binding_resolution_ids(
    cursor: Any,
    request: BindEvidenceRequest,
    *,
    _support: set[EvidenceId] | None = None,
) -> tuple[ObjectId, ...]:
    if isinstance(request, ContextualBindEvidenceRequest):
        representatives = visible_identity_representatives(
            cursor,
            request.tenant_id,
            request.principal,
            request.selected_object_ids,
        )
        if set(representatives) != set(request.selected_object_ids):
            raise EvidenceNotAccessible("selected identity path is not visible")
        if _support is not None:
            _support.update(
                _identity_correction_support(cursor, request.tenant_id, tuple(representatives))
            )
        return tuple(sorted(set(representatives.values()), key=str))
    if request.source_reference is not None:
        if not _reference_visible(
            cursor, request.tenant_id, request.source_reference, request.principal
        ):
            return ()
        object_id = _source_reference_object_id(cursor, request.tenant_id, request.source_reference)
        if object_id is None:
            return ()
        representative = visible_identity_representatives(
            cursor,
            request.tenant_id,
            request.principal,
            (object_id,),
        ).get(object_id)
        if representative is not None and _support is not None:
            _support.update(_identity_correction_support(cursor, request.tenant_id, (object_id,)))
        return () if representative is None else (representative,)
    return _visible_exact_ids(
        cursor, request.tenant_id, request.mention.text, request.principal, _support=_support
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
          AND mention_start IS NOT DISTINCT FROM %s
          AND mention_end IS NOT DISTINCT FROM %s
          AND decision_key IS NOT DISTINCT FROM %s{suffix}
        """,
        (
            str(request.tenant_id),
            str(request.evidence_id),
            request.mention.start if request.mention else None,
            request.mention.end if request.mention else None,
            getattr(request, "decision_key", None),
        ),
    )
    row = cursor.fetchone()
    return None if row is None else _load_binding(cursor, request.tenant_id, row["binding_id"])


def _native_reference_unavailable(
    cursor: Any, request: BindEvidenceRequest, reference: SourceReferenceInput
) -> bool:
    object_id = _source_reference_object_id(cursor, request.tenant_id, reference)
    return (
        object_id is None
        or not _reference_visible(cursor, request.tenant_id, reference, request.principal)
        or object_id
        not in visible_identity_representatives(
            cursor,
            request.tenant_id,
            request.principal,
            (object_id,),
        )
    )


def _validate_merge_dependencies(cursor: Any, request: MergeObjectsRequest) -> None:
    """Family projection covers v2 State/Goals/inquiries, not operational authority.

    Keep this check in the registry transaction before publishing a representative.
    Optional installed components are discovered from their existing tables; there
    is no bypass flag and no semantic runtime dependency in the Object registry.
    """
    cursor.execute(
        "WITH RECURSIVE family(object_id) AS (SELECT %s::text UNION "
        "SELECT m.source_object_id FROM objects.object_merges m JOIN family f "
        "ON m.target_object_id=f.object_id WHERE m.tenant_id=%s) "
        "SELECT object_id FROM family",
        (str(request.source_object_id), str(request.tenant_id)),
    )
    family = [row["object_id"] for row in cursor.fetchall()]
    dependencies = (
        ("semantic_runs.authority_binding_versions", "subject_object_id=ANY(%s)", family),
        (
            "semantic_runs.delegation_versions",
            "delegator_object_id=ANY(%s) OR delegate_object_id=ANY(%s)",
            family,
        ),
        ("semantic_runs.scenario_versions", "creator_object_id=ANY(%s)", family),
    )
    for table, condition, ids in dependencies:
        cursor.execute("SELECT to_regclass(%s) AS relation", (table,))
        if cursor.fetchone()["relation"] is None:
            continue
        cursor.execute(
            f"SELECT 1 FROM {table} WHERE tenant_id=%s AND ({condition}) LIMIT 1",
            (str(request.tenant_id), *([ids] * condition.count("%s"))),
        )
        if cursor.fetchone() is not None:
            raise ObjectMergeConflict(f"merge cannot transfer existing authority in {table}")

    for table, payload in (
        ("semantic_runs.capability_versions", "record"),
        ("semantic_runs.capability_request_versions", "record"),
        ("semantic_runs.decision_versions", "record"),
        ("tool_execution.capability_bindings", "payload_json::jsonb"),
        ("tool_execution.grants", "payload_json::jsonb"),
    ):
        cursor.execute("SELECT to_regclass(%s) AS relation", (table,))
        if cursor.fetchone()["relation"] is None:
            continue
        scalar = (
            " OR provider_object_id=ANY(%s) OR actor_object_id=ANY(%s)"
            if table == "semantic_runs.capability_request_versions"
            else ""
        )
        cursor.execute(
            f"SELECT 1 FROM {table} WHERE tenant_id=%s AND ("
            f"jsonb_path_exists({payload}, '$.** ? (@ == $family[*])', %s)"
            f"{scalar}) LIMIT 1",
            (
                str(request.tenant_id),
                Jsonb({"family": family}),
                *([family, family] if scalar else []),
            ),
        )
        if cursor.fetchone() is not None:
            raise ObjectMergeConflict(f"merge cannot transfer operational identity in {table}")

    cursor.execute("SELECT to_regclass('semantic_runs.object_local_state_effects') AS relation")
    if cursor.fetchone()["relation"] is not None:
        cursor.execute(
            "SELECT 1 FROM (SELECT DISTINCT ON (object_id,access_scope_digest) "
            "state_contract_version FROM semantic_runs.object_local_state_effects "
            "WHERE tenant_id=%s AND object_id=ANY(%s) "
            "ORDER BY object_id,access_scope_digest,state_version DESC) heads "
            "WHERE state_contract_version=1 LIMIT 1",
            (str(request.tenant_id), family),
        )
        if cursor.fetchone() is not None:
            raise ObjectMergeConflict("merge cannot project a legacy State contract-1 source head")


def _assert_unmerged_dependency_objects(
    cursor: Any, tenant: TenantId, payload: Any, conflict: type[Exception]
) -> None:
    """Fence an operational append against merge without redirecting its authority.

    Writers take the shared registry lock before their own publication locks, and
    call this after receipt replay, immediately before their new durable append.
    Exact persisted reads and replays retain their originally named identities.
    """
    _registry_lock(cursor, tenant, shared=True)
    pending = [payload]
    values: set[str] = set()
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            pending.extend(value.values())
        elif isinstance(value, (list, tuple, set, frozenset)):
            pending.extend(value)
        elif isinstance(value, str):
            values.add(value)
    installed = cursor.execute("SELECT to_regclass('objects.object_merges') AS relation").fetchone()
    if (installed["relation"] if isinstance(installed, dict) else installed[0]) is None:
        return
    if (
        values
        and cursor.execute(
            "SELECT 1 FROM objects.object_merges WHERE tenant_id=%s "
            "AND source_object_id=ANY(%s) LIMIT 1",
            (str(tenant), sorted(values)),
        ).fetchone()
        is not None
    ):
        raise conflict(
            "operational publication names an Object already merged; review its current "
            "representative and explicitly reauthorize the intended publication"
        )


class ObjectPublicationFence:
    """Fence operational publication in its caller-owned registry transaction.

    Acquire before the writer's own lock, replay its exact receipt, then check
    new dependencies immediately before append. Both calls use that connection.
    """

    @staticmethod
    def acquire(cursor: Any, tenant: TenantId, *, shared: bool = False) -> None:
        _registry_lock(cursor, tenant, shared=shared)

    @staticmethod
    def check(cursor: Any, tenant: TenantId, payload: Any, conflict: type[Exception]) -> None:
        _assert_unmerged_dependency_objects(cursor, tenant, payload, conflict)


def _native_binding_reference(
    cursor: Any, binding: EvidenceObjectBinding, principal: PrincipalContext
) -> SourceReferenceInput | None:
    cursor.execute(
        "SELECT native_source_reference FROM objects.evidence_binding_decisions "
        "WHERE tenant_id=%s AND binding_id=%s",
        (str(binding.tenant_id), binding.binding_id),
    )
    saved = cursor.fetchone()["native_source_reference"]
    if saved is not None:
        return SourceReferenceInput.model_validate(saved)
    if binding.mention is None or not binding.object_ids:
        return None

    # Old bindings have no provenance column. A resolver label or an Object's
    # mere possession of a native ID is insufficient: prove the original native
    # request against its immutable command digest. Saved typed principals let
    # a different caller verify it without inheriting the original authority.
    cursor.execute(
        "SELECT request_digest FROM objects.object_command_receipts "
        "WHERE tenant_id=%s AND command_kind='bind_evidence' "
        "AND result_json #>> '{binding,binding_id}'=%s",
        (str(binding.tenant_id), binding.binding_id),
    )
    digests = {row["request_digest"] for row in cursor.fetchall()}
    if not digests:
        return None
    cursor.execute(
        "SELECT source_instance_id,reference_namespace,reference_value "
        "FROM objects.object_source_refs WHERE tenant_id=%s AND object_id=ANY(%s) "
        "AND created_registry_version<=%s",
        (
            str(binding.tenant_id),
            list(map(str, binding.object_ids)),
            binding.object_registry_version,
        ),
    )
    references = cursor.fetchall()
    if not references:
        return None
    cursor.execute(
        "SELECT DISTINCT request_json #> '{request,principal}' AS principal "
        "FROM objects.identity_runs WHERE tenant_id=%s "
        "AND jsonb_typeof(request_json #> '{request,principal}')='object'",
        (str(binding.tenant_id),),
    )
    principals = [principal]
    for row in cursor.fetchall():
        try:
            candidate = PrincipalContext.model_validate_json(json.dumps(row["principal"]))
        except ValidationError:
            continue
        if candidate.tenant_id == binding.tenant_id and candidate not in principals:
            principals.append(candidate)
    for row in references:
        reference = SourceReferenceInput(
            source_instance_id=row["source_instance_id"],
            namespace=row["reference_namespace"],
            value=row["reference_value"],
        )
        for original_principal in principals:
            for expected in {None, binding.supersedes_binding_id, binding.binding_id}:
                original = BindEvidenceRequest(
                    tenant_id=binding.tenant_id,
                    evidence_id=binding.evidence_id,
                    mention=binding.mention,
                    resolver_version=binding.resolver_version,
                    principal=original_principal,
                    source_reference=reference,
                    expected_current_binding_id=expected,
                )
                if object_command_digest(original) in digests:
                    return reference
    return None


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
        mention=None
        if row["mention_text"] is None
        else Mention(
            text=row["mention_text"],
            start=row["mention_start"],
            end=row["mention_end"],
        ),
        decision_key=row.get("decision_key"),
        subject=row.get("subject"),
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
        "SELECT objects.native_identity_display_name(%s,%s,%s,%s) AS name",
        (
            str(item.tenant_id),
            str(item.object_id),
            str(principal.principal_id),
            sorted(principal.compartments),
        ),
    )
    name = cursor.fetchone()["name"]
    if name is None:
        raise ObjectAccessDenied("native identity has no currently authorized display label")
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
    return item.model_copy(
        update={
            "canonical_name": name,
            "aliases": tuple(row["alias"] for row in cursor.fetchall()),
        }
    )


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
    cursor: Any,
    tenant: TenantId,
    text: str,
    principal: PrincipalContext,
    *,
    _support: set[EvidenceId] | None = None,
) -> tuple[ObjectId, ...]:
    visible = []
    for object_id in _resolve_text_ids(cursor, tenant, text):
        if not _identity_visible(cursor, tenant, object_id, principal):
            continue
        item = _visible_aliases(cursor, _load_object(cursor, tenant, object_id), principal)
        names = {normalize_alias(item.canonical_name), *(normalize_alias(a) for a in item.aliases)}
        if normalize_alias(text) in names:
            visible.append(object_id)
    representatives = visible_identity_representatives(cursor, tenant, principal, tuple(visible))
    if _support is not None:
        _support.update(_identity_correction_support(cursor, tenant, tuple(representatives)))
    return tuple(sorted(set(representatives.values()), key=str))


def _identity_correction_support(
    cursor: Any,
    tenant: TenantId,
    origins: tuple[ObjectId, ...],
) -> set[EvidenceId]:
    """Bind the correction facts actually used by this authorized resolution.

    Endpoints may remain readable after their mapping proof is revoked. Keep that
    proof in the existing binding support closure; do not conjoin independent native
    observations or rewrite historical bindings whose original selection was not stored.
    The registry lock held by bind keeps these paths stable through publication.
    """
    if not origins:
        return set()
    cursor.execute(
        "WITH RECURSIVE path(object_id) AS (SELECT unnest(%s::text[]) UNION "
        "SELECT mapping.target_object_id FROM path JOIN objects.object_merges mapping "
        "ON mapping.tenant_id=%s AND mapping.source_object_id=path.object_id) "
        "SELECT DISTINCT mapping.correction_support->>'evidence_id' AS evidence_id "
        "FROM path JOIN objects.object_merges mapping ON mapping.tenant_id=%s "
        "AND mapping.source_object_id=path.object_id WHERE mapping.correction_support IS NOT NULL",
        (list(map(str, origins)), str(tenant), str(tenant)),
    )
    return {EvidenceId(row["evidence_id"]) for row in cursor.fetchall()}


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
