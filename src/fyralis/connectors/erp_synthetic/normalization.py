"""Credential-free deterministic normalization of fabricated ERP resource pages."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from typing import Literal, TypedDict, cast

from pydantic import Field, model_validator

from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.evidence import EvidenceKind, RevisionCapability
from fyralis.foundation import Contract, SourceInstanceId, TenantId
from fyralis.ingestion.commands import derive_evidence_append_command_assertion_v1
from fyralis.ingestion.erp_synthetic import (
    ERP_NORMALIZER_VERSION,
    ERP_REFERENCE_NAMESPACE,
    ERP_RELATIONSHIP,
)
from fyralis.ingestion.types import (
    AccessAssertionV1,
    AccessScopeKindV1,
    AccessStateV1,
    AccessTransitionEnvelopeV1,
    AccessTransitionPayloadV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    ItemLifecycleTransitionEnvelopeV1,
    ItemLifecycleTransitionKindV1,
    ItemLifecycleTransitionPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedSourceAuthorityV1,
)
from fyralis.ingestion.wire import serialize_normalized_envelope_v1

from .types import CompanyId, ErpBoundsV1, ErpProviderFailure, ResourceKind, decode_page


def canonical_json(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def synthetic_compartments(company: str) -> frozenset[str]:
    return frozenset({f"erp_synthetic.company:{company}"})


def transition_command_id(payload: object) -> str:
    return hashlib.sha256(canonical_json(payload)).hexdigest()


class _Record(Contract):
    record_id: str = Field(pattern=r"^[a-z_]+-[0-9]{4}$")
    revision: int = Field(ge=1)
    occurred_at: str = Field(pattern=r"^2026-11-25T00:00:[0-9]{2}Z$")


class PartyRecord(_Record):
    event_kind: Literal["snapshot", "update", "access_revoked"]
    party_name: str = Field(min_length=1)
    party_role: Literal["customer"]
    access_state: Literal["restricted", "revoked"]

    @model_validator(mode="after")
    def access_matches_event(self) -> PartyRecord:
        if (self.event_kind == "access_revoked") != (self.access_state == "revoked"):
            raise ValueError("synthetic party access event differs")
        return self


class ProductRecord(_Record):
    event_kind: Literal["snapshot", "update", "delete"]
    sku: str = Field(min_length=1)
    product_name: str = Field(min_length=1)
    unit: Literal["piece"]


class InvoiceRecord(_Record):
    event_kind: Literal["snapshot", "update", "cancel"]
    invoice_number: str = Field(min_length=1)
    party_id: str = Field(pattern=r"^parties-[0-9]{4}$")
    currency: Literal["USD"]
    total_minor_units: int = Field(ge=0)
    invoice_state: Literal["issued", "cancelled"]

    @model_validator(mode="after")
    def cancellation_matches_event(self) -> InvoiceRecord:
        if (self.event_kind == "cancel") != (self.invoice_state == "cancelled"):
            raise ValueError("synthetic invoice cancellation differs")
        return self


class InventoryRecord(_Record):
    event_kind: Literal["snapshot", "update"]
    product_id: str = Field(pattern=r"^products-[0-9]{4}$")
    warehouse_code: Literal["FAB-WH-1"]
    quantity_delta: int
    movement_reason: Literal["receipt"]


class ErpNormalizationControlV1(Contract):
    schema_version: Literal["erp-synthetic-control-v1"] = "erp-synthetic-control-v1"
    company_id: Literal["synthetic_company_a", "synthetic_company_b"]
    resource_kind: Literal["parties", "products", "invoices", "inventory_movements"]
    capture_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    raw_content_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    reason: Literal["empty_page"] = "empty_page"


_RECORDS: dict[
    str, type[PartyRecord] | type[ProductRecord] | type[InvoiceRecord] | type[InventoryRecord]
] = {
    "parties": PartyRecord,
    "products": ProductRecord,
    "invoices": InvoiceRecord,
    "inventory_movements": InventoryRecord,
}


class _EnvelopeHeader(TypedDict):
    schema_version: Literal[1]
    authority_assertion: AuthorityAssertionV1
    raw_lineage: RawLineageV1
    producer_versions: ProducerVersionsV1
    normalized_at: datetime


def normalize_erp_synthetic_raw_page_v1(
    message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
) -> tuple[NormalizationOutputV1, ...]:
    if not isinstance(message, RawCaptureMessageV3):
        raise ValueError("synthetic ERP requires timestamped raw custody")
    company, resource = str(message.tenant_id), message.resource_kind
    if (
        message.source_instance_id != f"erp_synthetic:{company}"
        or resource not in _RECORDS
        or message.resource_id not in {resource, resource + ":live", resource + ":backfill"}
        or message.ingress_kind != "erp_synthetic_poll"
        or message.stream_name != "fyralis.v1.raw.erp_synthetic"
        or delivery.stream_name != message.stream_name
        or hashlib.sha256(raw_page).hexdigest() != message.object_content_digest
        or len(raw_page) != message.object_content_length
    ):
        raise ValueError("synthetic raw binding differs")
    # decode_page performs duplicate-key, non-finite, UTF-8 and strict page checks.
    value = json.loads(raw_page)
    if not isinstance(value, dict) or not isinstance(value.get("cursor_before"), str):
        raise ValueError("synthetic page object is invalid")
    try:
        page = decode_page(
            raw_page,
            company_id=cast(CompanyId, company),
            resource_kind=cast(ResourceKind, resource),
            cursor_before=value["cursor_before"],
            installation_generation=message.installation_generation,
            bounds=ErpBoundsV1(),
        ).envelope
    except ErpProviderFailure:
        raise ValueError("synthetic page normalization rejected") from None
    lane = message.resource_id.removeprefix(resource + ":") if ":" in message.resource_id else None
    cursor_prefix = f"opaque:{company}:{resource}:" + (f"{lane}:" if lane else "")
    if any(
        re.fullmatch(re.escape(cursor_prefix) + r"[0-9]{3}", cursor) is None
        for cursor in (page.cursor_before, page.cursor_after)
    ):
        raise ValueError("synthetic cursor lane binding differs")
    records = [_RECORDS[resource].model_validate(record, strict=True) for record in page.records]
    if any(not record.record_id.startswith(resource + "-") for record in records):
        raise ValueError("synthetic record resource differs")
    if not records:
        control = ErpNormalizationControlV1(
            company_id=cast(CompanyId, company),
            resource_kind=cast(ResourceKind, resource),
            capture_id=message.capture_id,
            raw_content_digest=message.object_content_digest,
        )
        control_payload = canonical_json(control.model_dump(mode="json"))
        return (
            NormalizationOutputV1(
                stream_name="fyralis.v1.control.erp_synthetic",
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=hashlib.sha256(control_payload).hexdigest(),
                payload=control_payload,
            ),
        )
    authority = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=TenantId(company),
        source_instance_id=SourceInstanceId(str(message.source_instance_id)),
        connector_installation_id=message.connector_installation_id,
        installation_generation=message.installation_generation,
        source_type="erp_synthetic",
    )
    header: _EnvelopeHeader = dict(
        schema_version=1,
        authority_assertion=AuthorityAssertionV1(**authority.model_dump(exclude={"active"})),
        raw_lineage=RawLineageV1(
            raw_object_key=message.object_key,
            raw_content_digest_algorithm="sha256",
            raw_content_digest=message.object_content_digest,
            raw_topic=delivery.stream_name,
            partition=delivery.partition,
            offset=delivery.offset,
            ingress_kind=message.ingress_kind,
            delivery_id=message.capture_id,
        ),
        producer_versions=ProducerVersionsV1(
            connector_version="erp-synthetic-capture-v1",
            parser_version="erp-synthetic-page-v1",
            normalizer_version=ERP_NORMALIZER_VERSION,
        ),
        normalized_at=message.captured_at,
    )
    outputs = []
    for record in records:
        root: (
            EvidenceSnapshotEnvelopeV1
            | AccessTransitionEnvelopeV1
            | ItemLifecycleTransitionEnvelopeV1
        )
        item = f"{company}/{resource}/{record.record_id}"
        if record.event_kind in {"snapshot", "update"}:
            command = derive_evidence_append_command_assertion_v1(
                authority, source_item_key=item, revision_key=str(record.revision)
            )
            body = record.model_dump(mode="json", exclude={"event_kind", "revision", "occurred_at"})
            payload = EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=item,
                revision_key=str(record.revision),
                predecessor_revision_key=None,
                revision_order=record.revision,
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                kind=EvidenceKind.DOCUMENT,
                content=canonical_json(body).decode(),
                source_created_at=None,
                source_updated_at=datetime.fromisoformat(record.occurred_at.replace("Z", "+00:00")),
                author_locator=None,
                source_locator=f"synthetic-erp://{company}/{resource}/{record.record_id}",
                access_assertion=AccessAssertionV1(
                    tenant_id=TenantId(company),
                    required_compartments=synthetic_compartments(company),
                ),
                attributes=(("erp_synthetic_resource", resource),),
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship=ERP_RELATIONSHIP,
                    object_kind="other",
                    reference_namespace=ERP_REFERENCE_NAMESPACE,
                    reference_value=f"{company}/{resource}",
                ),
            )
            root = EvidenceSnapshotEnvelopeV1(
                **header,
                command_domain=command.basis.domain,
                command_id_assertion=command.command_id,
                record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
                payload=payload,
            )
        elif record.event_kind == "access_revoked":
            access_transition = AccessTransitionPayloadV1(
                scope_kind=AccessScopeKindV1.ITEM,
                scope_reference_namespace="source.item.key",
                scope_reference_value=item,
                authority_version=record.revision,
                access_state=AccessStateV1.REVOKED,
                access_digest=hashlib.sha256(
                    canonical_json(sorted(synthetic_compartments(company)))
                ).hexdigest(),
            )
            root = AccessTransitionEnvelopeV1(
                **header,
                command_domain="fyralis.erp_synthetic.transition.v1",
                command_id_assertion=transition_command_id(
                    access_transition.model_dump(mode="json")
                ),
                record_kind=NormalizedRecordKindV1.ACCESS_TRANSITION,
                payload=access_transition,
            )
        else:
            lifecycle_transition = ItemLifecycleTransitionPayloadV1(
                source_item_key=item,
                transition_kind=ItemLifecycleTransitionKindV1.RETRACTED
                if record.event_kind == "cancel"
                else ItemLifecycleTransitionKindV1.DELETED,
                authority_version=record.revision,
                destination_primary_object_claim=None,
            )
            root = ItemLifecycleTransitionEnvelopeV1(
                **header,
                command_domain="fyralis.erp_synthetic.transition.v1",
                command_id_assertion=transition_command_id(
                    lifecycle_transition.model_dump(mode="json")
                ),
                record_kind=NormalizedRecordKindV1.ITEM_LIFECYCLE_TRANSITION,
                payload=lifecycle_transition,
            )
        wire = serialize_normalized_envelope_v1(NormalizedEnvelopeV1(root))
        outputs.append(
            NormalizationOutputV1(
                stream_name="fyralis.v1.normalized.erp_synthetic",
                kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
                message_key=hashlib.sha256(wire).hexdigest(),
                payload=wire,
            )
        )
    return tuple(outputs)
