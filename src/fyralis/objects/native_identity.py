"""Deterministic admission of typed, source-native identity claims.

Only typed importers and exact directory rows call this internal path. Model
output and arbitrary links in source prose are not inputs to native admission.
"""

import hashlib
import json

from psycopg import Cursor

from fyralis.evidence import Evidence, EvidenceCandidate, EvidenceKind, NormalizedDocumentRevision
from fyralis.foundation import Contract, EvidenceId, ObjectId, PrincipalContext, TenantId
from fyralis.objects.errors import EvidenceNotAccessible
from fyralis.objects.payload import normalize_alias, source_reference_id_for
from fyralis.objects.postgres import ObjectRegistry, _registry_lock
from fyralis.objects.types import (
    AddAliasRequest,
    AddSourceReferenceRequest,
    ObjectKind,
    ObjectMutationDisposition,
    ObjectMutationResult,
    RegisterObjectRequest,
    SourceReferenceInput,
)


class NativeIdentityClaim(Contract):
    kind: ObjectKind
    canonical_name: str
    source_reference: SourceReferenceInput
    aliases: tuple[str, ...] = ()
    additional_references: tuple[SourceReferenceInput, ...] = ()


def _command(command_id: str, operation: str, value: object) -> str:
    digest = hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:24]
    return f"{command_id}:{operation}:{digest}"


def admit_native_identity(
    registry: ObjectRegistry,
    evidence: Evidence,
    principal: PrincipalContext,
    claim: NativeIdentityClaim,
    command_id: str,
    *,
    directory_row: tuple[str, str, str] | None = None,
    source_proof: EvidenceCandidate | NormalizedDocumentRevision | None = None,
) -> ObjectMutationResult:
    """Admit one source-backed fact using the registry's native-key serialization.

    Stored canonical labels remain stable; authorized readers project native labels
    from these proofs. Names are deliberately not unique identity keys.
    """
    tenant = evidence.candidate.tenant_id
    visible = registry._evidence_reader.get(tenant, evidence.evidence_id, principal)
    if principal.tenant_id != tenant or visible != evidence:
        raise EvidenceNotAccessible("native identity requires its exact authorized Evidence")
    if directory_row is None:
        if isinstance(source_proof, EvidenceCandidate):
            supported = source_proof == evidence.candidate
        elif isinstance(source_proof, NormalizedDocumentRevision):
            occurrence = source_proof.occurrence
            candidate = evidence.candidate
            supported = (
                candidate.tenant_id == occurrence.tenant_id
                and candidate.source_instance_id == occurrence.source_instance_id
                and candidate.access == occurrence.access
                and candidate.kind == EvidenceKind.DOCUMENT
                and candidate.revision_order == occurrence.revision_order
                and candidate.author_locator == occurrence.author_locator
                and candidate.source_created_at == occurrence.source_created_at
                and candidate.source_updated_at == occurrence.source_updated_at
                and any(
                    candidate.source_item_key
                    == f"{occurrence.document_key}/section/{section.section_key}"
                    and candidate.revision_key
                    == f"{occurrence.revision_key}/{section.content_digest[:16]}"
                    and candidate.content == section.content
                    and candidate.source_locator == section.source_locator
                    and dict(candidate.attributes).get("document_key") == occurrence.document_key
                    and dict(candidate.attributes).get("section_key") == section.section_key
                    and dict(candidate.attributes).get("content_digest") == section.content_digest
                    and dict(candidate.attributes).get("normalizer_policy_id")
                    == source_proof.normalizer_policy_id
                    for section in source_proof.sections
                )
            )
        else:
            supported = False
        if not supported:
            raise ValueError("native identity requires its exact typed source normalization proof")
    else:
        native_id, handle, full_name = directory_row
        if (
            claim.kind != ObjectKind.PERSON
            or claim.source_reference.namespace != "directory-user"
            or claim.source_reference.value != native_id
            or claim.canonical_name != full_name
            or not set(claim.aliases) <= {native_id, handle, full_name}
            or claim.additional_references
            or not any(
                (line.strip()[2:] if line.strip().startswith("- ") else line.strip()).startswith(
                    f"{native_id} | {handle} | {full_name} |"
                )
                for line in evidence.candidate.content.splitlines()
            )
        ):
            raise ValueError("native directory identity requires its exact structured source row")
    references = (claim.source_reference, *claim.additional_references)
    if any(ref.source_instance_id != evidence.candidate.source_instance_id for ref in references):
        raise ValueError("native identity claim crosses its explicit source workspace")
    if not claim.canonical_name.strip() or any(not alias.strip() for alias in claim.aliases):
        raise ValueError("native identity names cannot be blank")
    with registry.atomic() as atomic:
        result = atomic.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=claim.kind,
                canonical_name=claim.canonical_name,
                source_reference=claim.source_reference,
            ),
            _command(command_id, "native-register", claim.model_dump(mode="json")),
        )
        object_id = result.object.object_id
        with atomic._connect() as connection, connection.cursor() as cursor:
            # Register receipt replay does not reacquire the registry lock. Hold it
            # while reading current facts and deciding which real writes remain.
            _registry_lock(cursor, tenant)
            if result.disposition == ObjectMutationDisposition.CREATED:
                cursor.execute(
                    "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s) "
                    "ON CONFLICT DO NOTHING",
                    (str(tenant), str(object_id), [str(evidence.evidence_id)]),
                )
            cursor.execute(
                "SELECT o.canonical_name,ARRAY(SELECT normalized_alias "
                "FROM objects.object_aliases a WHERE a.tenant_id=o.tenant_id "
                "AND a.object_id=o.object_id),ARRAY(SELECT source_reference_id "
                "FROM objects.object_source_refs r WHERE r.tenant_id=o.tenant_id "
                "AND r.object_id=o.object_id),EXISTS(SELECT 1 "
                "FROM objects.identity_definition_support s WHERE s.tenant_id=o.tenant_id "
                "AND s.object_id=o.object_id) FROM objects.objects o "
                "WHERE o.tenant_id=%s AND o.object_id=%s",
                (str(tenant), str(object_id)),
            )
            source_row = cursor.fetchone()
            assert source_row is not None
            known_aliases = {normalize_alias(source_row[0]), *source_row[1]}
            known_references = set(source_row[2])
            source_derived = bool(source_row[3])
            _record_native_fact(
                cursor,
                tenant,
                object_id,
                "object",
                str(object_id),
                evidence.evidence_id,
                source_derived,
            )
            _record_native_fact(
                cursor,
                tenant,
                object_id,
                "label",
                claim.canonical_name,
                evidence.evidence_id,
                source_derived,
            )
            for reference in references:
                reference_id = source_reference_id_for(
                    str(tenant),
                    str(reference.source_instance_id),
                    reference.namespace,
                    reference.value,
                )
                primary = reference == claim.source_reference
                new_reference = primary and result.disposition == ObjectMutationDisposition.CREATED
                if not primary and reference_id not in known_references:
                    reference_result = atomic.add_source_reference(
                        AddSourceReferenceRequest(
                            tenant_id=tenant, object_id=object_id, source_reference=reference
                        ),
                        _command(command_id, "native-reference", reference.model_dump(mode="json")),
                    )
                    new_reference = (
                        reference_result.disposition
                        == ObjectMutationDisposition.SOURCE_REFERENCE_ADDED
                    )
                    known_references.add(reference_id)
                if new_reference:
                    cursor.execute(
                        "INSERT INTO objects.identity_reference_support "
                        "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                        (str(tenant), reference_id, [str(evidence.evidence_id)]),
                    )
                _record_native_fact(
                    cursor,
                    tenant,
                    object_id,
                    "reference",
                    reference_id,
                    evidence.evidence_id,
                    new_reference,
                )
            for alias in dict.fromkeys((claim.canonical_name, *claim.aliases)):
                normalized = normalize_alias(alias)
                new_alias = normalized not in known_aliases
                if new_alias:
                    alias_result = atomic.add_alias(
                        AddAliasRequest(tenant_id=tenant, object_id=object_id, alias=alias),
                        _command(command_id, "native-alias", alias),
                    )
                    new_alias = alias_result.disposition == ObjectMutationDisposition.ALIAS_ADDED
                    known_aliases.add(normalized)
                if new_alias:
                    cursor.execute(
                        "INSERT INTO objects.identity_alias_support VALUES (%s,%s,%s,%s) "
                        "ON CONFLICT DO NOTHING",
                        (
                            str(tenant),
                            str(object_id),
                            normalized,
                            [str(evidence.evidence_id)],
                        ),
                    )
                _record_native_fact(
                    cursor,
                    tenant,
                    object_id,
                    "alias",
                    normalized,
                    evidence.evidence_id,
                    new_alias,
                )
        return result


def _record_native_fact(
    cursor: Cursor,
    tenant: TenantId,
    object_id: ObjectId,
    kind: str,
    key: str,
    evidence_id: EvidenceId,
    newly_created: bool,
) -> None:
    # Administrator facts retain their authority. Typed native observations may
    # independently reassert facts previously supported by semantic observations;
    # the original conjunctive proof rows remain unchanged.
    cursor.execute(
        "INSERT INTO objects.native_identity_support "
        "SELECT %s,%s,%s,%s,%s WHERE %s OR EXISTS ("
        "SELECT 1 FROM objects.native_identity_support WHERE tenant_id=%s AND object_id=%s "
        "AND fact_kind=%s AND fact_key=%s) OR ("
        "%s='reference' AND EXISTS (SELECT 1 FROM objects.native_identity_support "
        "WHERE tenant_id=%s AND object_id=%s AND fact_kind='object') "
        "AND EXISTS (SELECT 1 FROM objects.identity_reference_support "
        "WHERE tenant_id=%s AND source_reference_id=%s)) ON CONFLICT DO NOTHING",
        (
            str(tenant),
            str(object_id),
            kind,
            key,
            str(evidence_id),
            newly_created,
            str(tenant),
            str(object_id),
            kind,
            key,
            kind,
            str(tenant),
            str(object_id),
            str(tenant),
            key,
        ),
    )
