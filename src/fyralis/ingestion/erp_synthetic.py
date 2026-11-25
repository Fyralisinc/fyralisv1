"""Narrow fabricated ERP snapshot adapter; canonical custody remains shared."""

from __future__ import annotations

import hashlib
import json
from typing import Final, Literal

from pydantic import Field, model_validator

from fyralis.evidence import EvidenceCandidate, SourceDescriptor, stable_payload_digest
from fyralis.foundation import AccessLabel, Contract
from fyralis.ingestion.api import AdapterRejectionReasonV1, RejectedNormalizedEnvelopeV1
from fyralis.ingestion.commands import derive_evidence_append_command_v1
from fyralis.ingestion.types import (
    AdaptedEvidenceCommandV1,
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedSourceAuthorityV1,
)

ERP_NORMALIZER_VERSION: Final = "erp-synthetic-normalizer-v1"
ERP_REFERENCE_NAMESPACE: Final = "erp_synthetic.resource.identity.v1"
ERP_RELATIONSHIP: Final = "record_belongs_to_synthetic_erp_resource"
ERP_RESOURCES = ("parties", "products", "invoices", "inventory_movements")


class TrustedErpSyntheticAuthorityV1(Contract):
    installation: TrustedSourceAuthorityV1
    authority_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    required_compartments: frozenset[str] = Field(min_length=1)
    allowed_resources: tuple[Literal["parties", "products", "invoices", "inventory_movements"], ...]

    @model_validator(mode="after")
    def synthetic_binding(self) -> TrustedErpSyntheticAuthorityV1:
        source = self.installation
        if (
            source.source_type != "erp_synthetic"
            or str(source.tenant_id) not in {"synthetic_company_a", "synthetic_company_b"}
            or str(source.source_instance_id) != f"erp_synthetic:{source.tenant_id}"
            or not self.allowed_resources
            or len(set(self.allowed_resources)) != len(self.allowed_resources)
        ):
            raise ValueError("synthetic authority binding differs")
        return self


def erp_access_digest(authority: TrustedErpSyntheticAuthorityV1) -> str:
    return hashlib.sha256(
        json.dumps(sorted(authority.required_compartments), separators=(",", ":")).encode()
    ).hexdigest()


def adapt_erp_synthetic_snapshot_v1(
    envelope: NormalizedEnvelopeV1,
    *,
    authority: TrustedErpSyntheticAuthorityV1,
    active_descriptor: SourceDescriptor,
) -> AdaptedEvidenceCommandV1 | RejectedNormalizedEnvelopeV1:
    def rejected(reason: AdapterRejectionReasonV1) -> RejectedNormalizedEnvelopeV1:
        return RejectedNormalizedEnvelopeV1(outcome="rejected", reason=reason)

    trusted = TrustedErpSyntheticAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    envelope = NormalizedEnvelopeV1.model_validate(envelope.model_dump(mode="python"), strict=True)
    installation = trusted.installation
    if not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1):
        return rejected(AdapterRejectionReasonV1.UNSUPPORTED_RECORD_KIND)
    if not installation.active:
        return rejected(AdapterRejectionReasonV1.INACTIVE_INSTALLATION)
    asserted = envelope.authority_assertion
    if asserted.installation_generation != installation.installation_generation:
        return rejected(AdapterRejectionReasonV1.STALE_INSTALLATION_GENERATION)
    if asserted.model_dump(mode="json") != installation.model_dump(mode="json", exclude={"active"}):
        return rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    payload = envelope.root.payload
    if (
        active_descriptor.tenant_id != installation.tenant_id
        or active_descriptor.source_instance_id != installation.source_instance_id
        or active_descriptor.source_type != "erp_synthetic"
        or active_descriptor.revision_capability != payload.revision_capability
    ):
        return rejected(AdapterRejectionReasonV1.SOURCE_DESCRIPTOR_MISMATCH)
    attributes = dict(payload.attributes)
    resource = attributes.get("erp_synthetic_resource")
    claim = payload.primary_object_claim
    prefix = f"{installation.tenant_id}/{resource}/"
    if (
        resource not in trusted.allowed_resources
        or not payload.source_item_key.startswith(prefix)
        or claim.reference_namespace != ERP_REFERENCE_NAMESPACE
        or claim.relationship != ERP_RELATIONSHIP
        or claim.reference_value != f"{installation.tenant_id}/{resource}"
        or claim.object_kind != "other"
    ):
        return rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    if attributes != {"erp_synthetic_resource": resource}:
        return rejected(AdapterRejectionReasonV1.NATIVE_SIGNAL_SEMANTICS_MISMATCH)
    if (
        payload.access_assertion.tenant_id != installation.tenant_id
        or payload.access_assertion.required_compartments != trusted.required_compartments
    ):
        return rejected(AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH)
    candidate = EvidenceCandidate(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        source_item_key=payload.source_item_key,
        revision_key=payload.revision_key,
        predecessor_revision_key=payload.predecessor_revision_key,
        revision_order=payload.revision_order,
        kind=payload.kind,
        content=payload.content,
        source_created_at=payload.source_created_at,
        source_updated_at=payload.source_updated_at,
        author_locator=payload.author_locator,
        source_locator=payload.source_locator,
        access=AccessLabel(
            tenant_id=installation.tenant_id, required_compartments=trusted.required_compartments
        ),
        attributes=payload.attributes,
    )
    command = derive_evidence_append_command_v1(installation, candidate)
    if envelope.command_domain != command.basis.domain:
        return rejected(AdapterRejectionReasonV1.COMMAND_DOMAIN_MISMATCH)
    if envelope.command_id_assertion != command.command_id:
        return rejected(AdapterRejectionReasonV1.COMMAND_ASSERTION_MISMATCH)
    return AdaptedEvidenceCommandV1(
        candidate=candidate,
        candidate_digest=stable_payload_digest(candidate),
        primary_object_claim=claim,
        command_id=command.command_id,
        command_basis_digest=command.command_basis_digest,
    )
