"""Credential-free exact replay of approved SAP pages into observation snapshots."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from urllib.parse import quote

from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.evidence import EvidenceKind, RevisionCapability
from fyralis.ingestion.commands import derive_evidence_append_command_assertion_v1
from fyralis.ingestion.sap_b1 import (
    SAP_NORMALIZER_VERSION,
    SAP_REFERENCE_NAMESPACE,
    SAP_RELATIONSHIP,
    sap_b1_expanded_binding_configs_v3,
    sap_b1_real_binding_configs_v2,
    sap_b1_registered_format,
    sap_b1_registered_format_v2,
    sap_b1_registered_format_v3,
    sap_compartments,
    sap_source_prefix,
)
from fyralis.ingestion.types import (
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedSourceAuthorityV1,
)
from fyralis.ingestion.wire import serialize_normalized_envelope_v1

from .alternate_types import SapB1AlternateConfig, alternate_ingress
from .mapping import native_record_key_v2
from .mapping_v3 import native_record_key_v3
from .real_types import SapB1DatabaseConfigV2, SapB1DiApiConfigV2, SapB1RealConfigV2
from .real_types_v3 import SapB1DatabaseConfigV3, SapB1DiApiConfigV3, SapB1ExpandedConfigV3
from .resource_catalog import resource_record_key
from .service_layer import decode_page
from .types import SapB1ConfigV1, SapB1Failure, sap_b1_canonical_json


def canonical(value: object) -> bytes:
    return sap_b1_canonical_json(value).encode()


class SapB1RawNormalizerV1:
    def __init__(
        self,
        bindings: dict[
            tuple[str, str],
            tuple[
                SapB1ConfigV1 | SapB1AlternateConfig | SapB1RealConfigV2 | SapB1ExpandedConfigV3,
                ...,
            ],
        ],
    ):
        for configs in bindings.values():
            expanded = tuple(
                c for c in configs if isinstance(c, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
            )
            if expanded:
                if len(expanded) != len(configs):
                    raise ValueError("SAP raw bindings cannot mix schema versions")
                sap_b1_expanded_binding_configs_v3(expanded)
            real = tuple(
                c for c in configs if isinstance(c, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2))
            )
            if real:
                if len(real) != len(configs):
                    raise ValueError("SAP raw bindings cannot mix schema versions")
                sap_b1_real_binding_configs_v2(real)
        self.bindings = bindings

    def __call__(
        self, message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        if not isinstance(message, RawCaptureMessageV3):
            raise ValueError("SAP requires raw V3")
        configs = self.bindings.get((str(message.tenant_id), str(message.source_instance_id)), ())
        selected = [
            config
            for config in configs
            if config.resource.lower() == message.resource_kind
            and message.ingress_kind
            == (
                "sap_b1_poll"
                if isinstance(config, SapB1ConfigV1)
                else sap_b1_registered_format_v3(config).ingress_kind
                if isinstance(config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
                else sap_b1_registered_format_v2(config).ingress_kind
                if isinstance(config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2))
                else alternate_ingress(config)
            )
        ]
        if (
            len(selected) != 1
            or message.stream_name != "fyralis.v1.raw.sap_b1"
            or delivery.stream_name != message.stream_name
            or message.resource_id
            not in {
                selected[0].resource if selected else "",
                (selected[0].resource + ":live") if selected else "",
                (selected[0].resource + ":backfill") if selected else "",
            }
            or hashlib.sha256(raw_page).hexdigest() != message.object_content_digest
            or len(raw_page) != message.object_content_length
        ):
            raise ValueError("SAP raw approval/integrity differs")
        config = selected[0]
        try:
            page = (
                decode_page(config, raw_page)
                if isinstance(config, SapB1ConfigV1)
                else sap_b1_registered_format_v3(config).decoder(config, raw_page)
                if isinstance(config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
                else sap_b1_registered_format_v2(config).decoder(config, raw_page)
                if isinstance(config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2))
                else sap_b1_registered_format(config).decoder(config, raw_page)
            )
        except SapB1Failure:
            raise ValueError("SAP raw page invalid") from None
        if not page.records:
            control_payload = canonical(
                {
                    "schema_version": "sap-b1-control-v1",
                    "reason": "empty_page",
                    "capture_id": message.capture_id,
                    "raw_digest": message.object_content_digest,
                }
            )
            return (
                NormalizationOutputV1(
                    stream_name="fyralis.v1.control.sap_b1",
                    kind=NormalizationOutputKindV1.CONTROL,
                    message_key=hashlib.sha256(control_payload).hexdigest(),
                    payload=control_payload,
                ),
            )
        authority = TrustedSourceAuthorityV1(
            active=True,
            tenant_id=message.tenant_id,
            source_instance_id=message.source_instance_id,
            connector_installation_id=message.connector_installation_id,
            installation_generation=message.installation_generation,
            source_type="sap_b1",
        )
        source_prefix = sap_source_prefix(str(message.source_instance_id))
        # This is Fyralis observation order, never an SAP change sequence or ETag ordering.
        epoch = datetime(1970, 1, 1, tzinfo=UTC)
        delta = message.captured_at - epoch
        observation_order = (delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds
        outputs = []
        for record in page.records:
            if isinstance(config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2)):
                native_key = record.get(
                    native_record_key_v2(config.resource, config.profile_version)
                )
                if (
                    isinstance(native_key, bool)
                    or not isinstance(native_key, (str, int))
                    or str(native_key) == ""
                ):
                    raise ValueError("SAP record key missing or unsupported")
            else:
                native_key = (
                    native_record_key_v3(config.resource, record)
                    if isinstance(config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
                    else resource_record_key(config.resource, record)
                )
            item = f"{source_prefix}/{config.resource}/{quote(str(native_key), safe='')}"
            body = canonical(record)
            revision = message.capture_id + ":" + hashlib.sha256(body).hexdigest()
            command = derive_evidence_append_command_assertion_v1(
                authority, source_item_key=item, revision_key=revision
            )
            payload = EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=item,
                revision_key=revision,
                predecessor_revision_key=None,
                revision_order=observation_order,
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                kind=EvidenceKind.DOCUMENT,
                content=body.decode(),
                source_created_at=None,
                source_updated_at=None,
                author_locator=None,
                source_locator=f"sap-b1://{source_prefix}/{config.resource}/{quote(str(native_key), safe='')}",
                access_assertion=AccessAssertionV1(
                    tenant_id=message.tenant_id,
                    required_compartments=sap_compartments(str(message.source_instance_id)),
                ),
                attributes=(("sap_b1_resource", config.resource),),
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship=SAP_RELATIONSHIP,
                    object_kind="other",
                    reference_namespace=SAP_REFERENCE_NAMESPACE,
                    reference_value=f"{source_prefix}/{config.resource}",
                ),
            )
            envelope = NormalizedEnvelopeV1(
                EvidenceSnapshotEnvelopeV1(
                    schema_version=1,
                    authority_assertion=AuthorityAssertionV1(
                        **authority.model_dump(exclude={"active"})
                    ),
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
                    producer_versions=(
                        ProducerVersionsV1(
                            connector_version="sap-b1-capture-v1",
                            parser_version="sap-b1-page-v1",
                            normalizer_version=SAP_NORMALIZER_VERSION,
                        )
                        if isinstance(config, SapB1ConfigV1)
                        else sap_b1_registered_format_v3(config).versions
                        if isinstance(config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
                        else sap_b1_registered_format_v2(config).versions
                        if isinstance(config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2))
                        else sap_b1_registered_format(config).versions
                    ),
                    normalized_at=message.captured_at,
                    command_domain=command.basis.domain,
                    command_id_assertion=command.command_id,
                    record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
                    payload=payload,
                )
            )
            wire = serialize_normalized_envelope_v1(envelope)
            outputs.append(
                NormalizationOutputV1(
                    stream_name="fyralis.v1.normalized.sap_b1",
                    kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
                    message_key=hashlib.sha256(wire).hexdigest(),
                    payload=wire,
                )
            )
        return tuple(outputs)
