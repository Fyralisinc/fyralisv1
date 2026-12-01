"""Source-driven identity planning, validated atomic commit, and replay."""

import hashlib
import json

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.evidence import EvidenceReader
from fyralis.foundation import (
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects.discovery import (
    IdentityContext,
    IdentityModel,
    IdentityOutput,
    IdentitySupport,
    IdentityValidationError,
    new_native_reference,
    validate_identity_output,
)
from fyralis.objects.identity_context import (
    IdentityContextReader,
    _IdentityContextRead,
    identity_candidate_names,
)
from fyralis.objects.native_identity import NativeIdentityClaim, admit_native_identity
from fyralis.objects.payload import normalize_alias
from fyralis.objects.postgres import (
    ConnectionFactory,
    ObjectRegistry,
    _registry_lock,
    _registry_version,
    _support_can_flow,
)
from fyralis.objects.types import (
    AddAliasRequest,
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    ContextualBindEvidenceRequest,
    CorrectIdentityRequest,
    Mention,
    MergeMutationResult,
    ObjectKind,
    ObjectMutationDisposition,
    RegisterObjectRequest,
    SourceReferenceInput,
)


def _whole_name_occurrences(source: str, name: str) -> int:
    if not name:
        return 0
    count = start = 0
    while (index := source.find(name, start)) >= 0:
        end = index + len(name)
        if (index == 0 or not source[index - 1].isalnum()) and (
            end == len(source) or not source[end].isalnum()
        ):
            count += 1
        start = end
    return count


class DirectoryIdentity(Contract):
    native_id: str
    handle: str
    name: str
    mention: Mention


class IdentityResult(Contract):
    created_object_ids: tuple[ObjectId, ...] = ()
    binding_ids: tuple[str, ...] = ()
    unresolved_count: int = 0


class IdentityCheckpoint(Contract):
    object_before: int
    object_after: int
    binding_before: int
    binding_after: int


class PreparedIdentity(Contract):
    """Read-only projection of a durable identity request; never write authority."""

    context: IdentityContext
    result: IdentityResult | None = None
    output: IdentityOutput | None = None


class IdentityService:
    """No worker or implicit retries. The ingestion caller owns scheduling and budgets."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence: EvidenceReader,
        objects: ObjectRegistry,
        model: IdentityModel,
    ) -> None:
        self._connect = connect
        self._evidence = evidence
        self._objects = objects
        self._model = model
        self._contexts = IdentityContextReader(connect, evidence, objects)

    def correct_identity(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        source_object_id: ObjectId,
        command_id: str,
        *,
        name: str,
        kind: ObjectKind,
        support: IdentitySupport,
        reason: str,
    ) -> MergeMutationResult:
        """Operator correction when no correctly classified target exists yet.

        Create its source-backed representative and redirect the mistaken Object atomically.
        The model interpretation port cannot invoke this operation.
        """
        evidence = self._evidence.get(tenant, support.evidence_id, principal)
        if (
            principal.tenant_id != tenant
            or evidence is None
            or support.quote not in evidence.candidate.content
        ):
            raise IdentityValidationError("identity correction needs visible exact source support")
        with (
            self._objects.atomic() as registry,
            registry._connect() as connection,
            connection.cursor() as cursor,
        ):
            replay = cursor.execute(
                "SELECT 1 FROM objects.object_command_receipts "
                "WHERE tenant_id=%s AND command_id=%s",
                (str(tenant), command_id + ":correction"),
            ).fetchone()
            if not replay:
                candidates = registry.resolve(tenant, name, principal).object_handles
                existing = [
                    handle.token
                    for handle in candidates
                    if (candidate := registry.get(tenant, ObjectId(handle.token), principal))
                    is not None
                    and candidate.kind == kind
                    and candidate.object_id != source_object_id
                ]
                if existing:
                    raise IdentityValidationError(
                        "a correctly classified candidate already exists; review it and use "
                        "an explicit evidence-backed merge instead of creating a representative: "
                        + repr(existing)
                    )
            registration = registry.register(
                RegisterObjectRequest(
                    tenant_id=tenant,
                    canonical_name=name,
                    kind=kind,
                ),
                command_id + ":representative",
            )
            cursor.execute(
                "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s) "
                "ON CONFLICT DO NOTHING",
                (str(tenant), str(registration.object.object_id), [str(support.evidence_id)]),
            )
            return registry.merge(
                CorrectIdentityRequest(
                    tenant_id=tenant,
                    principal=principal,
                    source_object_id=source_object_id,
                    target_object_id=registration.object.object_id,
                    expected_object_registry_version=registration.object_registry_version,
                    evidence_id=support.evidence_id,
                    quote=support.quote,
                    reason=reason,
                ),
                command_id + ":correction",
            )

    def resolve(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        trigger_id: EvidenceId,
        command_id: str,
        *,
        context_ids: tuple[EvidenceId, ...] = (),
        as_of_sequence: int | None = None,
    ) -> IdentityResult:
        prepared = self.prepare(
            tenant,
            principal,
            trigger_id,
            command_id,
            context_ids=context_ids,
            as_of_sequence=as_of_sequence,
        )
        if prepared.result is not None:
            return prepared.result
        context = prepared.context
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            saved = cursor.execute(
                "SELECT * FROM objects.identity_runs WHERE tenant_id=%s AND command_id=%s",
                (str(tenant), command_id),
            ).fetchone()
        assert saved is not None
        version = saved["request_json"]["registry_version"]
        try:
            self._authorize_context(tenant, principal, context)
            output = (
                IdentityOutput.model_validate_json(json.dumps(saved["output_json"]))
                if saved and saved["output_json"]
                else self._model.identify(context)
            )
            with self._connect() as connection, connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE objects.identity_runs SET output_json=%s WHERE tenant_id=%s "
                    "AND command_id=%s AND output_json IS NULL AND status!='completed'",
                    (Jsonb(output.model_dump(mode="json")), str(tenant), command_id),
                )
                cursor.execute(
                    "SELECT output_json FROM objects.identity_runs "
                    "WHERE tenant_id=%s AND command_id=%s",
                    (str(tenant), command_id),
                )
                winner = cursor.fetchone()
                assert winner is not None
                output = IdentityOutput.model_validate_json(json.dumps(winner[0]))
            output = validate_identity_output(context, output)
            return self._commit(tenant, principal, trigger_id, command_id, context, version, output)
        except Exception as error:
            with self._connect() as connection, connection.cursor() as cursor:
                raw = getattr(error, "diagnostic_response_bytes", None)
                if isinstance(raw, bytes):
                    cursor.execute(
                        "UPDATE objects.identity_runs SET output_json=%s "
                        "WHERE tenant_id=%s AND command_id=%s AND output_json IS NULL "
                        "AND status!='completed'",
                        (
                            Jsonb({"unvalidated_response": raw.decode("utf-8", errors="replace")}),
                            str(tenant),
                            command_id,
                        ),
                    )
                cursor.execute(
                    "UPDATE objects.identity_runs SET status='failed', error_type=%s "
                    "WHERE tenant_id=%s AND command_id=%s AND status!='completed'",
                    (type(error).__name__, str(tenant), command_id),
                )
            raise

    def preview_compact(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        trigger_id: EvidenceId,
        *,
        names: tuple[str, ...] | None = None,
        candidate_ids: tuple[ObjectId, ...] = (),
        exclude_candidate_ids: tuple[ObjectId, ...] = (),
        as_of_sequence: int,
        exact_names_only: bool = False,
    ) -> IdentityContext:
        """Candidate orientation without prematurely preparing a later batch member."""
        request = self._compact_read(
            trigger_id,
            names,
            candidate_ids,
            exclude_candidate_ids,
            exact_names_only,
        )
        return self._contexts.read_many(tenant, principal, (request,), as_of_sequence)[0][0]

    def preview_compact_many(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        lookups: tuple[tuple[EvidenceId, tuple[str, ...], tuple[ObjectId, ...]], ...],
        *,
        as_of_sequence: int,
    ) -> tuple[IdentityContext, ...]:
        """Independent candidate pages sharing one currently checked read operation."""
        reads = tuple(
            self._compact_read(source, names, (), excluded, False)
            for source, names, excluded in lookups
        )
        return tuple(
            context
            for context, _ in self._contexts.read_many(
                tenant,
                principal,
                reads,
                as_of_sequence,
            )
        )

    @staticmethod
    def _compact_read(
        trigger_id: EvidenceId,
        names: tuple[str, ...] | None,
        candidate_ids: tuple[ObjectId, ...],
        exclude_candidate_ids: tuple[ObjectId, ...],
        exact_names_only: bool,
    ) -> _IdentityContextRead:
        if names is not None and (len(names) > 8 or any(len(n) > 200 for n in names)):
            raise IdentityValidationError("bounded lookup requires at most eight names")
        if len(candidate_ids) > 64 or (candidate_ids and names is not None):
            raise IdentityValidationError("bounded lookup requires one candidate route")
        normalized = tuple(normalize_alias(n) for n in names) if names is not None else ()
        return _IdentityContextRead(
            trigger_id=trigger_id,
            candidate_names=() if candidate_ids or names is None else normalized,
            checked_names=normalized,
            candidate_ids=candidate_ids,
            exclude_candidate_ids=exclude_candidate_ids,
            exact_names_only=exact_names_only,
            derive_candidate_names=names is None and not candidate_ids,
        )

    def preview_exact_source_names(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        trigger_id: EvidenceId,
        *,
        as_of_sequence: int,
        visible_names: tuple[str, ...] | None = None,
    ) -> IdentityContext:
        """Prepare exact source-written name/alias hits, never a semantic binding.

        This uses the same source/access/snapshot checks as on-demand lookup. The
        bounded initial hit list is only a hint; other names remain discoverable
        through lookup_objects.
        """
        trigger = self._evidence.get(tenant, trigger_id, principal)
        if trigger is None:
            raise IdentityValidationError("trigger not visible")
        source_text = normalize_alias(trigger.candidate.content)
        labels = (
            self._contexts.visible_exact_names(tenant, principal)
            if visible_names is None
            else visible_names
        )
        counts = {
            name: count for name in labels if (count := _whole_name_occurrences(source_text, name))
        }
        names = tuple(sorted(counts, key=lambda name: (-counts[name], -len(name), name))[:64])
        context, _ = self._contexts.read(
            tenant,
            principal,
            trigger_id,
            (),
            as_of_sequence,
            candidate_names=names,
            exact_names_only=True,
        )
        priorities = {
            ObjectKind.ORGANIZATION: 0,
            ObjectKind.PROJECT: 1,
            ObjectKind.SYSTEM: 2,
            ObjectKind.PERSON: 3,
            ObjectKind.DOCUMENT: 4,
            ObjectKind.OTHER: 5,
        }
        return context.model_copy(
            update={
                "candidates": tuple(
                    sorted(context.candidates, key=lambda item: priorities[item.kind])
                )
            }
        )

    def visible_exact_names(self, tenant: TenantId, principal: PrincipalContext) -> tuple[str, ...]:
        return self._contexts.visible_exact_names(tenant, principal)

    def prepare(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        trigger_id: EvidenceId,
        command_id: str,
        *,
        context_ids: tuple[EvidenceId, ...] = (),
        as_of_sequence: int | None = None,
        compact: bool = False,
        candidate_names: tuple[str, ...] | None = None,
        expected_registry_version: int | None = None,
    ) -> PreparedIdentity:
        """Freeze identity context without invoking a model or releasing source routing."""
        if tenant != principal.tenant_id or not command_id.strip():
            raise IdentityValidationError("invalid identity request")
        request: dict[str, object] = dict(
            tenant=str(tenant),
            principal=principal.model_dump(mode="json"),
            trigger=str(trigger_id),
            context=list(context_ids),
            model=self._model.model_version,
            as_of_sequence=as_of_sequence,
        )
        if compact:
            request["identity_protocol"] = "compact-v1"
            if candidate_names is not None:
                request["prepared_candidate_names"] = list(candidate_names)
        digest = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT * FROM objects.identity_runs WHERE tenant_id=%s AND command_id=%s",
                (str(tenant), command_id),
            )
            saved = cursor.fetchone()
        if saved:
            if saved["request_digest"] != digest:
                raise IdentityValidationError("identity replay request changed")
            if saved["status"] == "invalidated":
                raise IdentityValidationError("identity decision invalidated; use a new command")
            for support_id in saved["support_ids"]:
                if self._evidence.get(tenant, EvidenceId(support_id), principal) is None:
                    raise IdentityValidationError("identity replay support is no longer visible")
            if saved["status"] == "completed":
                result = IdentityResult.model_validate_json(json.dumps(saved["result_json"]))
                if any(
                    self._objects.get_binding(tenant, b, principal) is None
                    for b in result.binding_ids
                ):
                    raise IdentityValidationError("identity replay binding is no longer visible")
                return PreparedIdentity(
                    context=IdentityContext.model_validate_json(
                        json.dumps(saved["request_json"]["context"])
                    ),
                    result=result,
                    output=IdentityOutput.model_validate_json(json.dumps(saved["output_json"])),
                )
            context = IdentityContext.model_validate_json(
                json.dumps(saved["request_json"]["context"])
            )
        else:
            trigger = self._evidence.get(tenant, trigger_id, principal)
            if trigger is None:
                raise IdentityValidationError("trigger not visible")
            names = (
                candidate_names
                if compact and candidate_names is not None
                else identity_candidate_names(trigger.candidate.content)
                if compact
                else None
            )
            context, version = self._contexts.read(
                tenant,
                principal,
                trigger_id,
                context_ids,
                as_of_sequence,
                candidate_names=names,
            )
            if expected_registry_version is not None and version != expected_registry_version:
                raise IdentityValidationError("shared identity registry fence changed")
            envelope = dict(
                context=context.model_dump(mode="json"), registry_version=version, request=request
            )
            with self._connect() as connection, connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO objects.identity_runs "
                    "(tenant_id,command_id,request_digest,request_json,status,support_ids) "
                    "VALUES (%s,%s,%s,%s,'prepared',%s) ON CONFLICT DO NOTHING",
                    (
                        str(tenant),
                        command_id,
                        digest,
                        Jsonb(envelope),
                        [str(s.evidence_id) for s in (context.trigger, *context.context)],
                    ),
                )
                if cursor.rowcount != 1:
                    raise IdentityValidationError(
                        "concurrent identity request; replay after completion"
                    )
        if (
            saved
            and expected_registry_version is not None
            and (saved["request_json"]["registry_version"] != expected_registry_version)
        ):
            raise IdentityValidationError("shared identity prepared fence changed")
        self._authorize_context(tenant, principal, context)
        return PreparedIdentity(context=context)

    def checkpoint(
        self, tenant: TenantId, principal: PrincipalContext, command_id: str
    ) -> IdentityCheckpoint:
        """Read the cutoffs recorded atomically with an accepted identity."""
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = cursor.execute(
                "SELECT request_json,support_ids FROM objects.identity_runs "
                "WHERE tenant_id=%s AND command_id=%s AND status='completed'",
                (str(tenant), command_id),
            ).fetchone()
        if (
            row is None
            or tenant != principal.tenant_id
            or row["request_json"]["request"]["principal"] != principal.model_dump(mode="json")
            or any(
                self._evidence.get(tenant, EvidenceId(s), principal) is None
                for s in row["support_ids"]
            )
        ):
            raise IdentityValidationError("identity checkpoint is not visible")
        if "identity_checkpoint" not in row["request_json"]:
            raise IdentityValidationError("historical identity has no continuation checkpoint")
        return IdentityCheckpoint.model_validate_json(
            json.dumps(row["request_json"]["identity_checkpoint"])
        )

    def extend_prepared_context(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        trigger_id: EvidenceId,
        command_id: str,
        evidence_ids: tuple[EvidenceId, ...],
    ) -> IdentityContext:
        """Add actually retrieved source IDs before acceptance, retaining the registry fence."""
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            saved = cursor.execute(
                "SELECT * FROM objects.identity_runs "
                "WHERE tenant_id=%s AND command_id=%s FOR UPDATE",
                (str(tenant), command_id),
            ).fetchone()
            if saved is None:
                raise IdentityValidationError("identity request has not been prepared")
            request = saved["request_json"]["request"]
            if (
                tenant != principal.tenant_id
                or request["principal"] != principal.model_dump(mode="json")
                or request["trigger"] != str(trigger_id)
                or request["model"] != self._model.model_version
            ):
                raise IdentityValidationError("prepared identity request changed")
            if saved["status"] != "prepared" or saved["output_json"] is not None:
                raise IdentityValidationError("identity context is already decided")
            old = IdentityContext.model_validate_json(json.dumps(saved["request_json"]["context"]))
            ids = tuple(dict.fromkeys((*(s.evidence_id for s in old.context), *evidence_ids)))
            context, version = self._contexts.read(
                tenant,
                principal,
                trigger_id,
                ids,
                request["as_of_sequence"],
                candidate_names=() if request.get("identity_protocol") == "compact-v1" else None,
            )
            if request.get("identity_protocol") == "compact-v1":
                context = context.model_copy(
                    update={
                        "candidates": old.candidates,
                        "checked_candidate_names": old.checked_candidate_names,
                    }
                )
                self._authorize_context(tenant, principal, context)
            if version != saved["request_json"]["registry_version"]:
                raise IdentityValidationError("identity registry changed; prepare a new request")
            cursor.execute(
                "UPDATE objects.identity_runs SET request_json=request_json || %s,support_ids=%s "
                "WHERE tenant_id=%s AND command_id=%s",
                (
                    Jsonb({"context": context.model_dump(mode="json")}),
                    [str(s.evidence_id) for s in context.sources],
                    str(tenant),
                    command_id,
                ),
            )
            return context

    def lookup_prepared_objects(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        trigger_id: EvidenceId,
        command_id: str,
        names: tuple[str, ...],
        *,
        exact_names_only: bool = False,
    ) -> IdentityContext:
        """Persist scoped collision checks before creation; no LLM or global enumeration."""
        if not 1 <= len(names) <= 8 or any(not n.strip() or len(n) > 200 for n in names):
            raise IdentityValidationError(
                "lookup requires one to eight names of at most 200 characters"
            )
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            saved = cursor.execute(
                "SELECT * FROM objects.identity_runs "
                "WHERE tenant_id=%s AND command_id=%s FOR UPDATE",
                (str(tenant), command_id),
            ).fetchone()
            if saved is None:
                raise IdentityValidationError("identity request has not been prepared")
            request = saved["request_json"]["request"]
            if (
                tenant != principal.tenant_id
                or request["principal"] != principal.model_dump(mode="json")
                or request["trigger"] != str(trigger_id)
                or request["model"] != self._model.model_version
                or request.get("identity_protocol") != "compact-v1"
            ):
                raise IdentityValidationError("prepared identity request changed")
            if saved["status"] != "prepared" or saved["output_json"] is not None:
                raise IdentityValidationError("identity context is already decided")
            old = IdentityContext.model_validate_json(json.dumps(saved["request_json"]["context"]))
            checked = tuple(
                dict.fromkeys((*old.checked_candidate_names, *(normalize_alias(n) for n in names)))
            )
            if len(checked) > 64:
                raise IdentityValidationError(
                    "identity lookup budget exhausted; retain uncertainty"
                )
            scope = tuple(dict.fromkeys(normalize_alias(n) for n in names))
            found, version = self._contexts.read(
                tenant,
                principal,
                trigger_id,
                tuple(s.evidence_id for s in old.context),
                request["as_of_sequence"],
                candidate_names=scope,
                checked_names=scope,
                exclude_candidate_ids=tuple(c.object_id for c in old.candidates),
                exact_names_only=exact_names_only,
            )
            if version != saved["request_json"]["registry_version"]:
                raise IdentityValidationError("identity registry changed; prepare a new request")
            candidates = {c.object_id: c for c in (*old.candidates, *found.candidates)}
            context = old.model_copy(
                update={
                    "candidates": tuple(candidates.values()),
                    "checked_candidate_names": tuple(
                        dict.fromkeys(
                            (*old.checked_candidate_names, *found.checked_candidate_names)
                        )
                    ),
                }
            )
            self._authorize_context(tenant, principal, context)
            cursor.execute(
                "UPDATE objects.identity_runs SET request_json=request_json || %s "
                "WHERE tenant_id=%s AND command_id=%s",
                (Jsonb({"context": context.model_dump(mode="json")}), str(tenant), command_id),
            )
            return context

    def issue_prepared_objects(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        trigger_id: EvidenceId,
        command_id: str,
        object_ids: tuple[ObjectId, ...],
    ) -> IdentityContext:
        """Trusted coordinator supplies exact previously delivered IDs, never novelty checks."""
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            saved = cursor.execute(
                "SELECT * FROM objects.identity_runs "
                "WHERE tenant_id=%s AND command_id=%s FOR UPDATE",
                (str(tenant), command_id),
            ).fetchone()
            if saved is None:
                raise IdentityValidationError("identity request has not been prepared")
            request = saved["request_json"]["request"]
            if (
                tenant != principal.tenant_id
                or request["principal"] != principal.model_dump(mode="json")
                or request["trigger"] != str(trigger_id)
                or request["model"] != self._model.model_version
                or request.get("identity_protocol") != "compact-v1"
            ):
                raise IdentityValidationError("prepared identity request changed")
            if saved["status"] != "prepared" or saved["output_json"] is not None:
                raise IdentityValidationError("identity context is already decided")
            old = IdentityContext.model_validate_json(json.dumps(saved["request_json"]["context"]))
            found, version = self._contexts.read(
                tenant,
                principal,
                trigger_id,
                tuple(s.evidence_id for s in old.context),
                request["as_of_sequence"],
                candidate_names=(),
                candidate_ids=object_ids,
            )
            if version != saved["request_json"]["registry_version"]:
                raise IdentityValidationError("identity registry changed; prepare a new request")
            if not set(object_ids) <= {c.object_id for c in found.candidates}:
                raise IdentityValidationError(
                    "issued candidate is no longer visible in source scope"
                )
            candidates = {c.object_id: c for c in (*old.candidates, *found.candidates)}
            context = old.model_copy(update={"candidates": tuple(candidates.values())})
            self._authorize_context(tenant, principal, context)
            cursor.execute(
                "UPDATE objects.identity_runs SET request_json=request_json || %s "
                "WHERE tenant_id=%s AND command_id=%s",
                (Jsonb({"context": context.model_dump(mode="json")}), str(tenant), command_id),
            )
            return context

    def apply_prepared(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        trigger_id: EvidenceId,
        command_id: str,
        output: IdentityOutput,
    ) -> IdentityResult:
        """Apply a trusted, source-anchored proposal without another model call.

        Reload the authority envelope from storage. Rejected proposals do not consume it;
        acceptance and the exact output are committed atomically with Objects and bindings.
        """
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            saved = cursor.execute(
                "SELECT * FROM objects.identity_runs WHERE tenant_id=%s AND command_id=%s",
                (str(tenant), command_id),
            ).fetchone()
        if saved is None:
            raise IdentityValidationError("identity request has not been prepared")
        request = saved["request_json"]["request"]
        if (
            tenant != principal.tenant_id
            or request["principal"] != principal.model_dump(mode="json")
            or request["trigger"] != str(trigger_id)
            or request["model"] != self._model.model_version
        ):
            raise IdentityValidationError("prepared identity request changed")
        if saved["status"] == "invalidated":
            raise IdentityValidationError("identity decision invalidated; use a new command")
        context = IdentityContext.model_validate_json(json.dumps(saved["request_json"]["context"]))
        self._authorize_context(tenant, principal, context)
        output = validate_identity_output(context, output)
        result = self._commit(
            tenant,
            principal,
            trigger_id,
            command_id,
            context,
            saved["request_json"]["registry_version"],
            output,
            accept_output=True,
        )
        if any(self._objects.get_binding(tenant, b, principal) is None for b in result.binding_ids):
            raise IdentityValidationError("identity replay binding is no longer visible")
        return result

    def _authorize_context(
        self, tenant: TenantId, principal: PrincipalContext, context: IdentityContext
    ) -> None:
        for candidate in context.candidates:
            current = self._objects.get(tenant, candidate.object_id, principal)
            if current is None:
                raise IdentityValidationError("prepared identity candidate access changed")
            for alias in {candidate.name, *candidate.aliases} - {
                current.canonical_name,
                *current.aliases,
            }:
                if str(candidate.object_id) not in {
                    handle.token
                    for handle in self._objects.resolve(tenant, alias, principal).object_handles
                }:
                    raise IdentityValidationError(
                        "prepared identity candidate alias access changed"
                    )
            for reference in candidate.native_references:
                resolved = self._objects.resolve_source_reference(tenant, reference, principal)
                if resolved is None or resolved.object_id != candidate.object_id:
                    raise IdentityValidationError("prepared native identity access changed")
        for source in context.sources:
            actual = self._evidence.get(tenant, source.evidence_id, principal)
            if actual is None or source.text not in actual.candidate.content:
                raise IdentityValidationError("prepared identity source access changed")

    def _commit(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        trigger_id: EvidenceId,
        command: str,
        context: IdentityContext,
        version: int,
        output: IdentityOutput,
        *,
        accept_output: bool = False,
    ) -> IdentityResult:
        created = []
        bindings = []
        local: dict[str, ObjectId] = {}
        unresolved = len(output.unanchored_mentions)
        with (
            self._objects.atomic() as registry,
            registry._connect() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _registry_lock(cursor, tenant)
            cursor.execute(
                "SELECT status,result_json,output_json,request_json FROM objects.identity_runs "
                "WHERE tenant_id=%s AND command_id=%s FOR UPDATE",
                (str(tenant), command),
            )
            run = cursor.fetchone()
            assert run is not None
            if run["status"] == "invalidated":
                raise IdentityValidationError("identity decision invalidated; use a new command")
            if accept_output:
                if run["request_json"]["context"] != context.model_dump(mode="json"):
                    raise IdentityValidationError(
                        "prepared identity context changed; read it again"
                    )
                if run["output_json"] is not None and run["output_json"] != output.model_dump(
                    mode="json"
                ):
                    raise IdentityValidationError(
                        "identity already accepted; changed decisions need explicit correction"
                    )
                cursor.execute(
                    "UPDATE objects.identity_runs SET output_json=%s "
                    "WHERE tenant_id=%s AND command_id=%s",
                    (Jsonb(output.model_dump(mode="json")), str(tenant), command),
                )
            if run["status"] == "completed":
                return IdentityResult.model_validate_json(json.dumps(run["result_json"]))
            if _registry_version(cursor, tenant) != version:
                raise IdentityValidationError("identity registry changed; prepare a new request")
            before_binding = cursor.execute(
                "SELECT COALESCE((SELECT last_binding_sequence FROM objects.binding_sequences "
                "WHERE tenant_id=%s),0) AS n",
                (str(tenant),),
            ).fetchone()
            assert before_binding is not None
            for source in context.sources:
                if self._evidence.get(tenant, source.evidence_id, principal) is None:
                    raise IdentityValidationError("support access changed before commit")
            for index, p in enumerate(output.proposals):
                base = BindEvidenceRequest(
                    tenant_id=tenant,
                    evidence_id=trigger_id,
                    mention=p.mention,
                    resolver_version=self._model.model_version,
                    principal=principal,
                )
                current = registry.current_binding(base)
                if p.action == "not_entity" and current is None:
                    continue
                for support in p.support:
                    support_source = self._evidence.get(tenant, support.evidence_id, principal)
                    if (
                        support_source is None
                        or support.quote not in support_source.candidate.content
                    ):
                        raise IdentityValidationError(
                            "identity support is not exact source evidence"
                        )
                support_ids = tuple(
                    dict.fromkeys((trigger_id, *(s.evidence_id for s in p.support)))
                )
                if p.action == "create":
                    assert p.name is not None and p.kind is not None and p.local_id is not None
                    reference = (
                        new_native_reference(context, p.mention)
                        if context.creation_policy is not None
                        else None
                    )
                    if reference is not None:
                        expected_kind = (
                            ObjectKind.OTHER
                            if reference.namespace == "jira.issue.key"
                            else ObjectKind.PERSON
                        )
                        if p.kind != expected_kind:
                            raise IdentityValidationError(
                                "source-native reference requires kind "
                                + expected_kind.value
                                + "; correct the identity or retain unresolved"
                            )
                    registration = registry.register(
                        RegisterObjectRequest(
                            tenant_id=tenant,
                            kind=p.kind,
                            canonical_name=p.name,
                            source_reference=reference,
                        ),
                        f"{command}:create:{index}",
                    )
                    if registration.disposition != ObjectMutationDisposition.CREATED:
                        raise IdentityValidationError(
                            "create is unavailable for this source-native reference; use an "
                            "authorized identity lookup and match, or retain unresolved"
                        )
                    obj = registration.object
                    cursor.execute(
                        "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
                        (str(tenant), str(obj.object_id), list(support_ids)),
                    )
                    if reference is not None:
                        cursor.execute(
                            "INSERT INTO objects.identity_reference_support "
                            "SELECT tenant_id,source_reference_id,%s "
                            "FROM objects.object_source_refs "
                            "WHERE tenant_id=%s AND object_id=%s AND source_instance_id=%s "
                            "AND reference_namespace=%s AND reference_value=%s",
                            (
                                list(support_ids),
                                str(tenant),
                                str(obj.object_id),
                                str(reference.source_instance_id),
                                reference.namespace,
                                reference.value,
                            ),
                        )
                    created.append(obj.object_id)
                    local[p.local_id] = obj.object_id
                    targets: tuple[ObjectId, ...] = (obj.object_id,)
                else:
                    targets = tuple(local[t] if t in local else ObjectId(t) for t in p.targets)
                if p.action in ("unresolved", "ambiguous") or p.author_fallback:
                    unresolved += 1
                req = ContextualBindEvidenceRequest(
                    **base.model_dump(),
                    selected_object_ids=targets,
                    collective=p.action == "match" and len(targets) > 1,
                    author_fallback=p.author_fallback,
                    support_evidence_ids=support_ids,
                    expected_registry_version=_registry_version(cursor, tenant),
                )
                if current:
                    req = req.model_copy(update={"expected_current_binding_id": current.binding_id})
                binding_result = registry.bind(req, f"{command}:bind:{index}")
                bindings.append(binding_result.binding.binding_id)
            result = IdentityResult(
                created_object_ids=tuple(created),
                binding_ids=tuple(bindings),
                unresolved_count=unresolved,
            )
            after_binding = cursor.execute(
                "SELECT COALESCE((SELECT last_binding_sequence FROM objects.binding_sequences "
                "WHERE tenant_id=%s),0) AS n",
                (str(tenant),),
            ).fetchone()
            assert after_binding is not None
            cursor.execute(
                "UPDATE objects.identity_runs SET request_json=request_json || %s "
                "WHERE tenant_id=%s AND command_id=%s",
                (
                    Jsonb(
                        {
                            "identity_checkpoint": {
                                "object_before": version,
                                "object_after": _registry_version(cursor, tenant),
                                "binding_before": before_binding["n"],
                                "binding_after": after_binding["n"],
                            }
                        }
                    ),
                    str(tenant),
                    command,
                ),
            )
            # Freeze bounded late-discovery work with the primary commit. A native parent link
            # permits reconsideration, never an automatic identity match or a global noun sweep.
            late_targets = []
            parent = dict(context.trigger.attributes).get("parent_item_id")
            if parent:
                for source in context.context:
                    if (
                        source.source_item_key != parent
                        or source.source_instance_id != context.trigger.source_instance_id
                    ):
                        continue
                    earlier = self._evidence.get(tenant, source.evidence_id, principal)
                    later = self._evidence.get(tenant, trigger_id, principal)
                    if (
                        earlier is None
                        or later is None
                        or not later.candidate.access.required_compartments
                        <= earlier.candidate.access.required_compartments
                        or not _support_can_flow(cursor, tenant, source.evidence_id, trigger_id)
                    ):
                        continue
                    previous = cursor.execute(
                        "SELECT output_json FROM objects.identity_runs WHERE tenant_id=%s "
                        "AND status='completed' AND "
                        "request_json->'context'->'trigger'->>'evidence_id'=%s "
                        "ORDER BY (request_json->>'registry_version')::bigint DESC,"
                        "command_id LIMIT 1",
                        (str(tenant), str(source.evidence_id)),
                    ).fetchone()
                    if previous:
                        late_targets.append(str(source.evidence_id))
            cursor.execute(
                "UPDATE objects.identity_runs SET request_json=request_json || %s "
                "WHERE tenant_id=%s AND command_id=%s",
                (Jsonb({"late_reconsideration_ids": late_targets}), str(tenant), command),
            )
            cursor.execute(
                "UPDATE objects.identity_runs SET status='completed',result_json=%s,"
                "error_type=NULL,support_ids=%s WHERE tenant_id=%s AND command_id=%s",
                (
                    Jsonb(result.model_dump(mode="json")),
                    list(
                        dict.fromkeys(
                            [str(s.evidence_id) for s in (context.trigger, *context.context)]
                            + [str(s.evidence_id) for p in output.proposals for s in p.support]
                        )
                    ),
                    str(tenant),
                    command,
                ),
            )
            registry._hit("after_identity_commit_writes")
        return result

    def reconsideration_targets(
        self, tenant: TenantId, principal: PrincipalContext, command_id: str
    ) -> tuple[EvidenceId, ...]:
        """Read the committed caller-owned work list, including on interrupted retries."""
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = cursor.execute(
                "SELECT request_json FROM objects.identity_runs WHERE tenant_id=%s "
                "AND command_id=%s AND status='completed'",
                (str(tenant), command_id),
            ).fetchone()
            if row is None or row["request_json"]["request"]["principal"] != principal.model_dump(
                mode="json"
            ):
                raise IdentityValidationError("reconsideration request is not visible")
            return tuple(
                EvidenceId(k) for k in row["request_json"].get("late_reconsideration_ids", [])
            )

    def invalidate_support(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        evidence_id: EvidenceId,
        command_id: str,
    ) -> tuple[str, ...]:
        """Conservatively unbind affected current decisions; caller schedules a new resolution."""
        if (
            principal.tenant_id != tenant
            or self._evidence.get(tenant, evidence_id, principal) is None
        ):
            raise IdentityValidationError("support invalidation is not authorized")
        digest = hashlib.sha256(
            json.dumps(
                {"principal": principal.model_dump(mode="json"), "support": str(evidence_id)},
                sort_keys=True,
            ).encode()
        ).hexdigest()
        affected = []
        with (
            self._objects.atomic() as registry,
            registry._connect() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _registry_lock(cursor, tenant)
            cursor.execute(
                "SELECT * FROM objects.identity_invalidations WHERE tenant_id=%s AND command_id=%s",
                (str(tenant), command_id),
            )
            prior = cursor.fetchone()
            if prior is not None:
                if prior["request_digest"] != digest:
                    raise IdentityValidationError("invalidation command changed")
                if not all(
                    self._evidence.get(tenant, EvidenceId(e), principal)
                    for e in prior["affected_evidence_ids"]
                ):
                    raise IdentityValidationError("invalidation replay support unavailable")
                return tuple(prior["affected_evidence_ids"])
            cursor.execute(
                "SELECT b.binding_id,b.evidence_id FROM objects.contextual_binding_support s "
                "JOIN objects.current_evidence_bindings b USING (tenant_id,binding_id) "
                "WHERE s.tenant_id=%s AND %s=ANY(s.evidence_ids)",
                (str(tenant), str(evidence_id)),
            )
            for row in cursor.fetchall():
                binding = registry.get_binding(tenant, row["binding_id"], principal)
                if binding is None:
                    raise IdentityValidationError("affected binding not visible")
                req = ContextualBindEvidenceRequest(
                    tenant_id=tenant,
                    evidence_id=binding.evidence_id,
                    mention=binding.mention,
                    decision_key=binding.decision_key,
                    subject=binding.subject,
                    resolver_version="identity-invalidated-v1",
                    principal=principal,
                    expected_current_binding_id=binding.binding_id,
                    selected_object_ids=(),
                    support_evidence_ids=(binding.evidence_id,),
                    expected_registry_version=_registry_version(cursor, tenant),
                )
                registry.bind(req, command_id + ":" + binding.binding_id)
                affected.append(str(binding.evidence_id))
            cursor.execute(
                "UPDATE objects.identity_runs SET status='invalidated' WHERE tenant_id=%s "
                "AND %s=ANY(support_ids) AND status='completed' RETURNING request_json",
                (str(tenant), str(evidence_id)),
            )
            affected.extend(
                row["request_json"]["context"]["trigger"]["evidence_id"]
                for row in cursor.fetchall()
            )
            cursor.execute(
                "INSERT INTO objects.identity_invalidations VALUES (%s,%s,%s,%s)",
                (str(tenant), command_id, digest, list(dict.fromkeys(affected))),
            )
        return tuple(dict.fromkeys(affected))

    def reconsider(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        trigger_id: EvidenceId,
        old_support_id: EvidenceId,
        new_support_id: EvidenceId,
        command_id: str,
        *,
        as_of_sequence: int,
    ) -> IdentityResult:
        """Resolve an affected occurrence with new support, retaining the original decision."""
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            saved = cursor.execute(
                "SELECT request_json FROM objects.identity_runs WHERE tenant_id=%s AND "
                "command_id=%s",
                (str(tenant), command_id),
            ).fetchone()
            if saved:
                original = saved["request_json"]["request"]
                context_ids = tuple(EvidenceId(e) for e in original["context"])
            else:
                previous = cursor.execute(
                    "SELECT request_json FROM objects.identity_runs WHERE tenant_id=%s "
                    "AND request_json->'context'->'trigger'->>'evidence_id'=%s "
                    "ORDER BY (request_json->>'registry_version')::bigint DESC,"
                    "command_id LIMIT 1",
                    (str(tenant), str(trigger_id)),
                ).fetchone()
                keys = (
                    [s["evidence_id"] for s in previous["request_json"]["context"]["context"]]
                    if previous
                    else []
                )
                # Keep the historical antecedent and add its correction when it may flow into
                # this occurrence. Missing/private context does not grant broader authority.
                keys = list(dict.fromkeys([str(new_support_id), str(old_support_id), *keys]))
                trigger = self._evidence.get(tenant, trigger_id, principal)
                if trigger is None:
                    raise IdentityValidationError("reconsideration trigger is unavailable")
                allowed = []
                for key in keys:
                    source = self._evidence.get(tenant, EvidenceId(key), principal)
                    if (
                        source is not None
                        and source.evidence_sequence <= as_of_sequence
                        and (
                            source.candidate.access.required_compartments
                            <= trigger.candidate.access.required_compartments
                        )
                        and _support_can_flow(cursor, tenant, trigger_id, EvidenceId(key))
                    ):
                        allowed.append(EvidenceId(key))
                context_ids = tuple(allowed[:8])
        return self.resolve(
            tenant,
            principal,
            trigger_id,
            command_id,
            context_ids=context_ids,
            as_of_sequence=as_of_sequence,
        )

    def register_directory(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        evidence_id: EvidenceId,
        command: str,
        rows: tuple[DirectoryIdentity, ...],
    ) -> IdentityResult:
        source = self._evidence.get(tenant, evidence_id, principal)
        if source is None or not rows or len({r.native_id for r in rows}) != len(rows):
            raise IdentityValidationError("invalid directory source or identities")
        candidate = source.candidate
        for row in rows:
            if (
                candidate.content[row.mention.start : row.mention.end] != row.name
                or row.mention.text != row.name
                or f"{row.native_id} | {row.handle} | {row.name} |" not in candidate.content
            ):
                raise IdentityValidationError(
                    "directory identity is not supported by its source row"
                )
        objects = []
        bindings = []
        with (
            self._objects.atomic() as registry,
            registry._connect() as connection,
            connection.cursor() as cursor,
        ):
            for row in rows:
                ref = SourceReferenceInput(
                    source_instance_id=candidate.source_instance_id,
                    namespace="directory-user",
                    value=row.native_id,
                )
                # Pre-helper commands replay through their original exact requests. New
                # directory rows use the same supported native admission as importers.
                legacy = cursor.execute(
                    "SELECT 1 FROM objects.object_command_receipts "
                    "WHERE tenant_id=%s AND command_id=%s",
                    (str(tenant), command + ":person:" + row.native_id),
                ).fetchone()
                if not legacy:
                    registration = admit_native_identity(
                        registry,
                        source,
                        principal,
                        NativeIdentityClaim(
                            kind=ObjectKind.PERSON,
                            canonical_name=row.name,
                            source_reference=ref,
                            aliases=(row.name, row.handle, row.native_id),
                        ),
                        command + ":person:" + row.native_id,
                        directory_row=(row.native_id, row.handle, row.name),
                    )
                    obj = registration.object
                else:
                    registration = registry.register(
                        RegisterObjectRequest(
                            tenant_id=candidate.tenant_id,
                            kind=ObjectKind.PERSON,
                            canonical_name=row.name,
                            source_reference=ref,
                        ),
                        command + ":person:" + row.native_id,
                    )
                    obj = registration.object
                    if registration.disposition == ObjectMutationDisposition.CREATED:
                        cursor.execute(
                            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s) "
                            "ON CONFLICT DO NOTHING",
                            (str(candidate.tenant_id), str(obj.object_id), [str(evidence_id)]),
                        )
                        cursor.execute(
                            "INSERT INTO objects.identity_reference_support "
                            "SELECT tenant_id,source_reference_id,%s "
                            "FROM objects.object_source_refs "
                            "WHERE tenant_id=%s AND object_id=%s AND source_instance_id=%s "
                            "AND reference_namespace='directory-user' "
                            "AND reference_value=%s ON CONFLICT DO NOTHING",
                            (
                                [str(evidence_id)],
                                str(candidate.tenant_id),
                                str(obj.object_id),
                                str(candidate.source_instance_id),
                                row.native_id,
                            ),
                        )
                    # Only structured source identifiers and the exact full name become aliases.
                    # First names such as Alex are intentionally left to contextual resolution.
                    for alias in (row.name, row.handle, row.native_id):
                        alias_result = registry.add_alias(
                            AddAliasRequest(
                                tenant_id=candidate.tenant_id, object_id=obj.object_id, alias=alias
                            ),
                            command + ":alias:" + row.native_id + ":" + alias,
                        )
                        if alias_result.disposition == ObjectMutationDisposition.ALIAS_ADDED:
                            cursor.execute(
                                "INSERT INTO objects.identity_alias_support VALUES (%s,%s,%s,%s) "
                                "ON CONFLICT DO NOTHING",
                                (
                                    str(candidate.tenant_id),
                                    str(obj.object_id),
                                    normalize_alias(alias),
                                    [str(evidence_id)],
                                ),
                            )
                mention = row.mention
                request = BindEvidenceRequest(
                    tenant_id=candidate.tenant_id,
                    evidence_id=evidence_id,
                    mention=mention,
                    resolver_version="directory-v1",
                    principal=principal,
                    source_reference=ref,
                )
                result = registry.bind(request, command + ":bind:" + row.native_id)
                if registration.disposition == ObjectMutationDisposition.CREATED:
                    objects.append(obj.object_id)
                bindings.append(result.binding.binding_id)
        return IdentityResult(created_object_ids=tuple(objects), binding_ids=tuple(bindings))

    def bind_native_author(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        evidence_id: EvidenceId,
        directory_source: SourceInstanceId,
        command_id: str,
    ) -> None:
        source = self._evidence.get(tenant, evidence_id, principal)
        if source is None:
            raise IdentityValidationError("author source is not visible")
        candidate = source.candidate
        if candidate.author_locator is None:
            return
        author = self._objects.resolve_source_reference(
            candidate.tenant_id,
            SourceReferenceInput(
                source_instance_id=directory_source,
                namespace="directory-user",
                value=candidate.author_locator,
            ),
            principal,
        )
        if author is not None:
            with (
                self._objects.atomic() as registry,
                registry._connect() as connection,
                connection.cursor() as cursor,
            ):
                reference_result = registry.add_source_reference(
                    AddSourceReferenceRequest(
                        tenant_id=candidate.tenant_id,
                        object_id=author.object_id,
                        source_reference=SourceReferenceInput(
                            source_instance_id=candidate.source_instance_id,
                            namespace="author",
                            value=candidate.author_locator,
                        ),
                    ),
                    command_id + ":author",
                )
                if reference_result.disposition != ObjectMutationDisposition.SOURCE_REFERENCE_ADDED:
                    return
                cursor.execute(
                    "INSERT INTO objects.identity_reference_support "
                    "SELECT tenant_id,source_reference_id,%s "
                    "FROM objects.object_source_refs "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND reference_namespace='author' "
                    "AND reference_value=%s ON CONFLICT DO NOTHING",
                    (
                        [str(evidence_id)],
                        str(candidate.tenant_id),
                        str(candidate.source_instance_id),
                        candidate.author_locator,
                    ),
                )
