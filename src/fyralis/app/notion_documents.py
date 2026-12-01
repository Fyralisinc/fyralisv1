from __future__ import annotations

import hashlib
import json
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.connectors import (
    NotionAuthorityRestrictionV1,
    NotionDataSourceAuthorityRestrictionV1,
    NotionDocumentAdaptationV1,
    NotionPageTombstoneV1,
    normalize_notion_document_v1,
)
from fyralis.connectors.notion.managed_documents import (
    ManagedNotionDocumentAdaptationV2,
    ManagedNotionDocumentAdaptationV3,
)
from fyralis.evidence import (
    DocumentEntitlement,
    DocumentEntitlementReceipt,
    DocumentHeadConflict,
    DocumentIngestReceipt,
    EntitlementCapability,
    EvidenceLedger,
)
from fyralis.foundation import AccessLabel, Contract, ObjectId, PrincipalContext
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
)


class NotionDocumentProjectionReceiptV1(Contract):
    document: DocumentIngestReceipt
    document_object_id: ObjectId
    binding_ids: tuple[str, ...]
    capture_inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    data_source_inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    property_inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    attachment_inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None

    @model_validator(mode="after")
    def data_source_receipts_are_consistent(self) -> NotionDocumentProjectionReceiptV1:
        if (self.data_source_inventory_digest is None) != (self.property_inventory_digest is None):
            raise ValueError("Notion data-source receipt lineage is inconsistent")
        return self


class NotionDocumentLifecycleReceiptV1(Contract):
    document: DocumentIngestReceipt
    capture_inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class NotionDocumentLifecycleService:
    """Apply only explicit restrictive page tombstones to an existing canonical document."""

    def __init__(self, evidence: EvidenceLedger) -> None:
        self._evidence = evidence

    def project_tombstone(
        self, tombstone: NotionPageTombstoneV1, *, command_id: str
    ) -> NotionDocumentLifecycleReceiptV1:
        if type(tombstone) is not NotionPageTombstoneV1:
            raise TypeError("Notion lifecycle projection requires an exact tombstone contract")
        if not command_id.strip():
            raise ValueError("Notion lifecycle command ID cannot be blank")
        value = NotionPageTombstoneV1.model_validate(
            tombstone.model_dump(mode="python"), strict=True
        )
        occurrence = value.occurrence
        prior = self._evidence.prior_document_sections(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            occurrence.predecessor_revision_key,
        )
        if not prior:
            raise ValueError("Notion tombstone has no exact predecessor document")
        normalized = normalize_notion_document_v1(occurrence, prior_sections=prior)
        document = self._evidence.append_document_revision(normalized, command_id)
        return NotionDocumentLifecycleReceiptV1(
            document=document,
            capture_inventory_digest=value.capture_inventory_digest,
        )


class NotionAuthorityRestrictionReceiptV1(Contract):
    restriction_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    entitlement_receipts: tuple[DocumentEntitlementReceipt, ...]
    unknown_page_ids: tuple[str, ...]


class NotionAuthorityRestrictionService:
    """Apply only restrictive trusted configuration deltas; never infer provider deletion."""

    def __init__(self, evidence: EvidenceLedger) -> None:
        self._evidence = evidence

    def apply(
        self, restriction: NotionAuthorityRestrictionV1
    ) -> NotionAuthorityRestrictionReceiptV1:
        if type(restriction) is not NotionAuthorityRestrictionV1:
            raise TypeError("Notion authority restriction requires an exact contract")
        value = NotionAuthorityRestrictionV1.model_validate(
            restriction.model_dump(mode="python"), strict=True
        )
        page_ids = tuple(sorted((*value.revoked_page_ids, *value.policy_changed_page_ids)))
        receipts: list[DocumentEntitlementReceipt] = []
        unknown: list[str] = []
        for page_id in page_ids:
            entitlement = DocumentEntitlement(
                capability=EntitlementCapability.UNAVAILABLE,
                source_acl_version=f"notion-authority:{value.restriction_digest}",
                observed_at=value.observed_at,
            )
            try:
                receipt = self._evidence.append_document_entitlement(
                    value.tenant_id,
                    value.source_instance_id,
                    f"notion:page:{page_id}",
                    entitlement,
                    _command("notion-restrict-page", value.restriction_digest, page_id),
                )
            except DocumentHeadConflict:
                unknown.append(page_id)
            else:
                receipts.append(receipt)
        return NotionAuthorityRestrictionReceiptV1(
            restriction_digest=value.restriction_digest,
            entitlement_receipts=tuple(receipts),
            unknown_page_ids=tuple(unknown),
        )


class NotionDataSourceAuthorityRestrictionReceiptV1(Contract):
    restriction_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    entitlement_receipts: tuple[DocumentEntitlementReceipt, ...]
    changed_document_keys: tuple[str, ...]
    unchanged_document_keys: tuple[str, ...]
    empty_data_source_ids: tuple[str, ...]
    lineage_changed_document_keys: tuple[str, ...]


class NotionDataSourceAuthorityRestrictionService:
    """Restrict every current row mapped to a trusted data-source authority delta."""

    def __init__(self, evidence: EvidenceLedger) -> None:
        self._evidence = evidence

    def apply(
        self, restriction: NotionDataSourceAuthorityRestrictionV1
    ) -> NotionDataSourceAuthorityRestrictionReceiptV1:
        if type(restriction) is not NotionDataSourceAuthorityRestrictionV1:
            raise TypeError("Notion data-source restriction requires an exact contract")
        value = NotionDataSourceAuthorityRestrictionV1.model_validate(
            restriction.model_dump(mode="python"), strict=True
        )
        data_source_ids = tuple(
            sorted(
                (
                    *value.revoked_data_source_ids,
                    *value.policy_changed_data_source_ids,
                )
            )
        )
        entitlement = DocumentEntitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            source_acl_version=f"notion-data-source-authority:{value.restriction_digest}",
            observed_at=value.observed_at,
        )
        receipts: list[DocumentEntitlementReceipt] = []
        changed: list[str] = []
        unchanged: list[str] = []
        empty: list[str] = []
        lineage_changed: list[str] = []
        for data_source_id in data_source_ids:
            document_keys = self._evidence.current_document_keys_by_attribute(
                value.tenant_id,
                value.source_instance_id,
                "notion_data_source_id",
                data_source_id,
            )
            if not document_keys:
                empty.append(data_source_id)
                continue
            for document_key in document_keys:
                receipt = self._evidence.append_document_entitlement_if_current_attribute(
                    value.tenant_id,
                    value.source_instance_id,
                    document_key,
                    entitlement,
                    _command(
                        "notion-restrict-data-source-row",
                        value.restriction_digest,
                        data_source_id,
                        document_key,
                    ),
                    attribute_key="notion_data_source_id",
                    attribute_value=data_source_id,
                )
                if receipt is None:
                    lineage_changed.append(document_key)
                else:
                    receipts.append(receipt)
                    target = changed if receipt.changed else unchanged
                    target.append(document_key)
        return NotionDataSourceAuthorityRestrictionReceiptV1(
            restriction_digest=value.restriction_digest,
            entitlement_receipts=tuple(receipts),
            changed_document_keys=tuple(changed),
            unchanged_document_keys=tuple(unchanged),
            empty_data_source_ids=tuple(empty),
            lineage_changed_document_keys=tuple(lineage_changed),
        )


class NotionDocumentProjectionService:
    """Persist one accepted Notion revision and bind its new sections to its exact page Object."""

    def __init__(self, evidence: EvidenceLedger, objects: ObjectRegistry) -> None:
        self._evidence = evidence
        self._objects = objects

    def project(
        self,
        adaptation: NotionDocumentAdaptationV1
        | ManagedNotionDocumentAdaptationV2
        | ManagedNotionDocumentAdaptationV3,
        *,
        principal: PrincipalContext,
        command_id: str,
    ) -> NotionDocumentProjectionReceiptV1:
        if type(adaptation) not in {
            NotionDocumentAdaptationV1,
            ManagedNotionDocumentAdaptationV2,
            ManagedNotionDocumentAdaptationV3,
        }:
            raise TypeError("Notion projection requires an exact adaptation contract")
        if not command_id.strip():
            raise ValueError("Notion projection command ID cannot be blank")
        value = type(adaptation).model_validate(adaptation.model_dump(mode="python"), strict=True)
        occurrence = value.occurrence
        if principal.tenant_id != occurrence.tenant_id:
            raise ValueError("Notion projection principal tenant does not match the document")
        if not _principal_can_project(occurrence.entitlement, occurrence.access, principal):
            raise ValueError("Notion projection principal lacks current document authorization")
        claim = value.primary_object_claim
        reference = SourceReferenceInput(
            source_instance_id=occurrence.source_instance_id,
            namespace=claim.reference_namespace,
            value=claim.reference_value,
        )
        registered = self._objects.register(
            RegisterObjectRequest(
                tenant_id=occurrence.tenant_id,
                kind=ObjectKind.DOCUMENT,
                canonical_name=occurrence.title,
                source_reference=reference,
            ),
            _command(
                "notion-register-page",
                str(occurrence.tenant_id),
                str(occurrence.source_instance_id),
                claim.reference_value,
                occurrence.title,
            ),
        )
        prior = self._evidence.prior_document_sections(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            occurrence.predecessor_revision_key,
        )
        managed_entitlement = (
            occurrence.entitlement
            if str(principal.principal_id) == "notion-ingestion"
            and (occurrence.entitlement.source_acl_version or "").startswith(
                "notion-ingestion-service-v1:"
            )
            else None
        )
        immutable_occurrence = occurrence
        if managed_entitlement is not None:
            if occurrence.source_created_at is None:
                raise ValueError("managed Notion content requires its provider creation timestamp")
            # Grant observations rotate independently of immutable provider content. The current
            # native guard rejects this content basis until the exact mutable grant is committed.
            immutable_occurrence = occurrence.model_copy(
                update={
                    "entitlement": DocumentEntitlement(
                        capability=EntitlementCapability.FINE_GRAINED,
                        allowed_principal_ids=("notion-ingestion",),
                        source_acl_version="notion-ingestion-service-content-v1",
                        observed_at=occurrence.source_created_at,
                    )
                }
            )
        normalized = normalize_notion_document_v1(immutable_occurrence, prior_sections=prior)
        document = (
            self._evidence.verify_current_document_revision(normalized)
            if managed_entitlement is not None
            else None
        )
        if document is None:
            document = self._evidence.append_document_revision(normalized, command_id)
        if managed_entitlement is not None:
            self._evidence.append_document_entitlement(
                occurrence.tenant_id,
                occurrence.source_instance_id,
                occurrence.document_key,
                managed_entitlement,
                _command(
                    "notion-ingestion-service-entitlement",
                    command_id,
                    managed_entitlement.source_acl_version or "",
                ),
            )
        binding_ids: list[str] = []
        for item in document.inserted_evidence:
            start = item.candidate.content.find(occurrence.title)
            if start < 0:
                raise RuntimeError("Notion document title is absent from a new section")
            bound = self._objects.bind(
                BindEvidenceRequest(
                    tenant_id=occurrence.tenant_id,
                    evidence_id=item.evidence_id,
                    mention=Mention(
                        text=occurrence.title,
                        start=start,
                        end=start + len(occurrence.title),
                    ),
                    resolver_version="notion-page-source-reference-v1",
                    principal=principal,
                    source_reference=reference,
                ),
                _command(
                    "notion-bind-page",
                    str(occurrence.tenant_id),
                    str(item.evidence_id),
                    claim.reference_value,
                    *(
                        (managed_entitlement.source_acl_version or "",)
                        if managed_entitlement is not None
                        else ()
                    ),
                ),
            )
            if (
                bound.binding.resolution_kind is not ResolutionKind.RESOLVED
                or bound.binding.object_ids != (registered.object.object_id,)
            ):
                raise RuntimeError("Notion page source reference did not ground exactly")
            binding_ids.append(bound.binding.binding_id)
        return NotionDocumentProjectionReceiptV1(
            document=document,
            document_object_id=registered.object.object_id,
            binding_ids=tuple(binding_ids),
            capture_inventory_digest=value.capture_inventory_digest,
            data_source_inventory_digest=value.data_source_inventory_digest,
            property_inventory_digest=value.property_inventory_digest,
            attachment_inventory_digest=value.attachment_inventory_digest,
        )


def _command(kind: str, *parts: str) -> str:
    body = json.dumps([kind, *parts], ensure_ascii=False, separators=(",", ":")).encode()
    return f"{kind}:{hashlib.sha256(body).hexdigest()}"


def _principal_can_project(
    entitlement: DocumentEntitlement,
    access: AccessLabel,
    principal: PrincipalContext,
) -> bool:
    if not access.required_compartments.issubset(principal.compartments):
        return False
    if entitlement.capability is EntitlementCapability.UNAVAILABLE:
        return False
    if entitlement.capability is EntitlementCapability.COARSE_ORGANIZATION:
        return entitlement.tenant_visible
    return str(
        principal.principal_id
    ) in entitlement.allowed_principal_ids or not principal.compartments.isdisjoint(
        entitlement.allowed_group_ids
    )
