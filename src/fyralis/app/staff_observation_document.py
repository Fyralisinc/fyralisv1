"""Admit a signed native workflow observation and its entity on the same transaction."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fyralis.app.receivables_case_evidence import observation_key
from fyralis.connectors import normalize_document
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
)
from fyralis.foundation import AccessLabel, PrincipalContext
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    NativeIdentityClaim,
    ObjectKind,
    admit_native_identity,
)
from fyralis.tools import ArtifactRef, canonical_json

if TYPE_CHECKING:
    from fyralis.app.company_work_installation import CompanyWorkInstallation
    from fyralis.evidence import EvidenceLedger
    from fyralis.objects import ObjectRegistry, SourceReferenceInput


@dataclass(frozen=True)
class ObservationFormat:
    command_prefix: str
    locator_family: str
    heading_id: str
    block_id: str
    resolver_version: str
    title_suffix: str


def source_line(ref: ArtifactRef, rows: tuple[int, ...] | None, *, absent: str) -> str:
    positions = ", ".join(map(str, rows)) if rows else "unverified" if rows is None else absent
    return (
        f"Original {ref.resource_id}/{ref.artifact_id}, revision {ref.logical_revision}, "
        f"rows {positions}. Evidence {ref.evidence_id}. SHA-256 {ref.sha256}."
    )


def publish_staff_observation(
    host: CompanyWorkInstallation,
    objects: ObjectRegistry,
    evidence: EvidenceLedger,
    principal: PrincipalContext,
    *,
    format: ObservationFormat,
    reference: SourceReferenceInput,
    series_key: str,
    subscription_id: str,
    record_id: str,
    name: str,
    refs: tuple[ArtifactRef, ...],
    lines: list[str],
    audience: frozenset[str],
    attributes: tuple[tuple[str, str], ...],
) -> None:
    text = "\n".join(lines)
    payload = canonical_json([subscription_id, record_id, sorted(audience), text])
    digest = hashlib.sha256(payload.encode()).hexdigest()
    source_id = reference.source_instance_id
    document_key = observation_key(series_key, digest)
    if evidence.current_document_lineage(principal.tenant_id, source_id, document_key):
        return
    resources = frozenset(ref.resource_id for ref in refs)
    if not resources <= host.artifact_read_resources(principal, "preview"):
        return
    access = AccessLabel(
        tenant_id=principal.tenant_id,
        required_compartments=frozenset().union(
            *(
                host.artifacts.label(principal, resource).required_compartments
                for resource in resources
            )
        ),
    )
    now = host.clock.now()
    locator = f"fyralis://{format.locator_family}/{record_id}/{digest}"
    normalized = normalize_document(
        DocumentOccurrence(
            tenant_id=principal.tenant_id,
            source_instance_id=source_id,
            document_key=document_key,
            revision_key=digest,
            revision_order=1,
            title=f"{name}. {format.title_suffix}",
            source_locator=locator,
            source_updated_at=now,
            mime_type="text/plain",
            access=access,
            entitlement=DocumentEntitlement(
                capability=EntitlementCapability.FINE_GRAINED,
                allowed_principal_ids=tuple(sorted(audience)),
                observed_at=now,
            ),
            raw_content_digest=hashlib.sha256(text.encode()).hexdigest(),
            blocks=(
                DocumentBlock(
                    kind=DocumentBlockKind.HEADING,
                    heading_level=1,
                    text=name,
                    native_block_id=format.heading_id,
                    source_locator=locator,
                ),
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    text=text,
                    native_block_id=format.block_id,
                    source_locator=locator,
                ),
            ),
            attributes=(
                *attributes,
                ("authority_connection", host.connection_id),
                *(
                    (f"authority_resource_{i}", resource)
                    for i, resource in enumerate(sorted(resources))
                ),
            ),
        )
    )
    prefix = format.command_prefix
    receipt = evidence.append_document_revision(normalized, f"{prefix}:{digest}:{series_key}")
    for entry in receipt.inserted_evidence:
        offset = entry.candidate.content.index(name)
        request = BindEvidenceRequest(
            tenant_id=principal.tenant_id,
            principal=principal,
            evidence_id=entry.evidence_id,
            mention=Mention(text=name, start=offset, end=offset + len(name)),
            resolver_version=format.resolver_version,
            source_reference=reference,
        )
        result = admit_native_identity(
            objects,
            entry,
            principal,
            NativeIdentityClaim(
                kind=ObjectKind.DOCUMENT, canonical_name=name, source_reference=reference
            ),
            f"{prefix}-identity:{entry.evidence_id}",
            source_proof=normalized,
        )
        binding = objects.bind(request, f"{prefix}-binding:{entry.evidence_id}").binding
        if binding is None or binding.object_ids != (result.object.object_id,):
            raise ValueError("The approved workflow observation did not bind to its exact record.")
