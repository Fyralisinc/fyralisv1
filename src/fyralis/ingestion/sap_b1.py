"""SAP observation snapshots; source history is not inferred from paging or ETags."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, DecimalException
from typing import Final, cast
from urllib.parse import quote

from pydantic import Field, model_validator

from fyralis.connectors import (
    REAL_CONFIG_ADAPTER,
    SapB1AlternateConfig,
    SapB1Failure,
    SapB1PageV1,
    SapB1RealConfigV2,
    SapB1Resource,
    alternate_ingress,
    decode_extraction,
    decode_native_extraction_v2,
    decode_projected_record_v1,
    decode_projected_record_v2,
    native_record_key_v2,
    sap_b1_alternate_authority_digest,
    sap_b1_canonical_json,
    sap_b1_real_authority_digest,
)
from fyralis.connectors.sap_b1.extraction_v3 import (
    decode_native_extraction_v3,
    decode_projected_record_v3,
)
from fyralis.connectors.sap_b1.mapping_v3 import native_record_key_v3
from fyralis.connectors.sap_b1.real_types_v3 import (
    EXPANDED_CONFIG_ADAPTER,
    SapB1ExpandedConfigV3,
    sap_b1_expanded_authority_digest,
)
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG, resource_record_key
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
    SourceDescriptor,
    stable_payload_digest,
)
from fyralis.foundation import AccessLabel, Contract
from fyralis.ingestion.api import AdapterRejectionReasonV1, RejectedNormalizedEnvelopeV1
from fyralis.ingestion.commands import derive_evidence_append_command_v1
from fyralis.ingestion.types import (
    AdaptedEvidenceCommandV1,
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    TrustedSourceAuthorityV1,
)

SAP_GROUNDING_POLICY: Final = "sap-b1-resource-v1"
SAP_NORMALIZER_VERSION: Final = "sap-b1-observation-normalizer-v1"
SAP_REFERENCE_NAMESPACE: Final = "sap_b1.resource.identity.v1"
SAP_RELATIONSHIP: Final = "record_belongs_to_sap_b1_resource"
SAP_RESOURCES: Final[tuple[SapB1Resource, ...]] = cast(
    tuple[SapB1Resource, ...], tuple(RESOURCE_CATALOG)
)


def sap_source_prefix(source: str) -> str:
    """Opaque approved source identity; never derive identity from a CompanyDB name."""
    return hashlib.sha256(source.encode()).hexdigest()


def sap_compartments(source: str) -> frozenset[str]:
    return frozenset({"sap_b1.source:" + sap_source_prefix(source)})


class TrustedSapB1AuthorityV1(Contract):
    installation: TrustedSourceAuthorityV1
    authority_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    required_compartments: frozenset[str] = Field(min_length=1)
    allowed_resources: tuple[SapB1Resource, ...]

    @model_validator(mode="after")
    def bound(self) -> "TrustedSapB1AuthorityV1":
        if (
            self.installation.source_type != "sap_b1"
            or not self.allowed_resources
            or len(set(self.allowed_resources)) != len(self.allowed_resources)
            or self.required_compartments
            != sap_compartments(str(self.installation.source_instance_id))
        ):
            raise ValueError("SAP trusted authority binding differs")
        return self


@dataclass(frozen=True)
class SapB1RegisteredFormatV1:
    method: str
    authority_digest: str
    ingress_kind: str
    versions: ProducerVersionsV1
    decoder: Callable[[SapB1AlternateConfig, bytes], SapB1PageV1]


def sap_b1_registered_format(config: SapB1AlternateConfig) -> SapB1RegisteredFormatV1:
    # Closed method registration; callers cannot supply versions or a decoder.
    method_name = {"database": "database", "di_api": "di-api"}[config.method]
    return SapB1RegisteredFormatV1(
        method=config.method,
        authority_digest=sap_b1_alternate_authority_digest(config),
        ingress_kind=alternate_ingress(config),
        versions=ProducerVersionsV1(
            connector_version=f"sap-b1-{method_name}-capture-v1",
            parser_version="sap-b1-typed-extraction-v1",
            normalizer_version=f"sap-b1-{method_name}-observation-normalizer-v1",
        ),
        decoder=decode_extraction,
    )


@dataclass(frozen=True)
class SapB1RegisteredFormatV2:
    method: str
    authority_digest: str
    ingress_kind: str
    versions: ProducerVersionsV1
    decoder: Callable[[SapB1RealConfigV2, bytes], SapB1PageV1]


def sap_b1_registered_format_v2(config: SapB1RealConfigV2) -> SapB1RegisteredFormatV2:
    config = REAL_CONFIG_ADAPTER.validate_python(config.model_dump(mode="python"), strict=True)
    method_name = {"database": "database", "di_api": "di-api"}[config.method]
    return SapB1RegisteredFormatV2(
        method=config.method,
        authority_digest=sap_b1_real_authority_digest(config),
        ingress_kind={"database": "sap_b1_database_poll", "di_api": "sap_b1_di_api_poll"}[
            config.method
        ],
        versions=ProducerVersionsV1(
            connector_version=f"sap-b1-{method_name}-capture-v2",
            parser_version="sap-b1-native-extraction-v2",
            normalizer_version=f"sap-b1-{method_name}-observation-normalizer-v2",
        ),
        decoder=decode_native_extraction_v2,
    )


def sap_b1_real_binding_configs_v2(
    configs: tuple[SapB1RealConfigV2, ...],
) -> tuple[SapB1RealConfigV2, ...]:
    if type(configs) is not tuple or not 1 <= len(configs) <= 4:
        raise ValueError("SAP V2 requires a bounded exact config set")
    checked = tuple(
        REAL_CONFIG_ADAPTER.validate_python(c.model_dump(mode="python"), strict=True)
        for c in configs
    )
    if (
        len({c.resource for c in checked}) != len(checked)
        or len({sap_b1_real_authority_digest(c) for c in checked}) != 1
    ):
        raise ValueError("SAP V2 installation bindings differ")
    return checked


class TrustedSapB1RealAuthorityV2(TrustedSapB1AuthorityV1):
    approved_configs: tuple[SapB1RealConfigV2, ...]

    @model_validator(mode="after")
    def exact_real_binding(self) -> "TrustedSapB1RealAuthorityV2":
        configs = sap_b1_real_binding_configs_v2(self.approved_configs)
        if self.authority_digest != sap_b1_real_authority_digest(configs[0]) or not set(
            self.allowed_resources
        ) <= {c.resource for c in configs}:
            raise ValueError("SAP V2 authority binding differs")
        return self


@dataclass(frozen=True)
class SapB1RegisteredFormatV3:
    method: str
    authority_digest: str
    ingress_kind: str
    versions: ProducerVersionsV1
    decoder: Callable[[SapB1ExpandedConfigV3, bytes], SapB1PageV1]


def sap_b1_registered_format_v3(config: SapB1ExpandedConfigV3) -> SapB1RegisteredFormatV3:
    config = EXPANDED_CONFIG_ADAPTER.validate_python(config.model_dump(mode="python"), strict=True)
    method_name = {"database": "database", "di_api": "di-api"}[config.method]
    return SapB1RegisteredFormatV3(
        method=config.method,
        authority_digest=sap_b1_expanded_authority_digest(config),
        ingress_kind={"database": "sap_b1_database_poll", "di_api": "sap_b1_di_api_poll"}[
            config.method
        ],
        versions=ProducerVersionsV1(
            connector_version=f"sap-b1-{method_name}-capture-v3",
            parser_version="sap-b1-native-extraction-v3",
            normalizer_version=f"sap-b1-{method_name}-observation-normalizer-v3",
        ),
        decoder=decode_native_extraction_v3,
    )


def sap_b1_expanded_binding_configs_v3(
    configs: tuple[SapB1ExpandedConfigV3, ...],
) -> tuple[SapB1ExpandedConfigV3, ...]:
    if type(configs) is not tuple or not 1 <= len(configs) <= len(SAP_RESOURCES):
        raise ValueError("SAP V3 requires a bounded exact config set")
    checked = tuple(
        EXPANDED_CONFIG_ADAPTER.validate_python(c.model_dump(mode="python"), strict=True)
        for c in configs
    )
    if (
        len({c.resource for c in checked}) != len(checked)
        or len({sap_b1_expanded_authority_digest(c) for c in checked}) != 1
    ):
        raise ValueError("SAP V3 installation bindings differ")
    return checked


class TrustedSapB1ExpandedAuthorityV3(TrustedSapB1AuthorityV1):
    approved_configs: tuple[SapB1ExpandedConfigV3, ...]

    @model_validator(mode="after")
    def exact_expanded_binding(self) -> "TrustedSapB1ExpandedAuthorityV3":
        configs = sap_b1_expanded_binding_configs_v3(self.approved_configs)
        if self.authority_digest != sap_b1_expanded_authority_digest(configs[0]) or not set(
            self.allowed_resources
        ) <= {c.resource for c in configs}:
            raise ValueError("SAP V3 authority binding differs")
        return self


class TrustedSapB1AlternateAuthorityV1(TrustedSapB1AuthorityV1):
    approved_config: SapB1AlternateConfig

    @model_validator(mode="after")
    def exact_alternate_binding(self) -> "TrustedSapB1AlternateAuthorityV1":
        if (
            self.authority_digest != sap_b1_alternate_authority_digest(self.approved_config)
            or self.approved_config.resource not in self.allowed_resources
        ):
            raise ValueError("SAP alternate authority binding differs")
        return self


def sap_b1_envelope_format_matches(
    envelope: NormalizedEnvelopeV1, authority: TrustedSapB1AuthorityV1
) -> bool:
    if isinstance(authority, TrustedSapB1ExpandedAuthorityV3):
        if not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1):
            return False
        payload = envelope.root.payload
        resource = dict(payload.attributes).get("sap_b1_resource")
        selected_v3 = [c for c in authority.approved_configs if c.resource == resource]
        if len(selected_v3) != 1 or resource not in authority.allowed_resources:
            return False
        config_v3 = selected_v3[0]
        registered_v3 = sap_b1_registered_format_v3(config_v3)
        if (
            envelope.raw_lineage.ingress_kind != registered_v3.ingress_kind
            or envelope.producer_versions != registered_v3.versions
        ):
            return False
        try:
            record = decode_projected_record_v3(config_v3.resource, payload.content)
            key = native_record_key_v3(config_v3.resource, record)
        except (SapB1Failure, ValueError, KeyError, TypeError):
            return False
        source = sap_source_prefix(str(authority.installation.source_instance_id))
        return payload.source_item_key == f"{source}/{config_v3.resource}/{quote(key, safe='')}"
    if isinstance(authority, TrustedSapB1RealAuthorityV2):
        if not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1):
            return False
        payload = envelope.root.payload
        resource = dict(payload.attributes).get("sap_b1_resource")
        selected = [c for c in authority.approved_configs if c.resource == resource]
        if len(selected) != 1 or resource not in authority.allowed_resources:
            return False
        config = selected[0]
        registered_v2 = sap_b1_registered_format_v2(config)
        if (
            envelope.raw_lineage.ingress_kind != registered_v2.ingress_kind
            or envelope.producer_versions != registered_v2.versions
        ):
            return False
        try:
            record = decode_projected_record_v2(
                config.resource, payload.content, profile_version=config.profile_version
            )
        except SapB1Failure:
            return False
        key_name = native_record_key_v2(config.resource, config.profile_version)
        source = sap_source_prefix(str(authority.installation.source_instance_id))
        return payload.source_item_key == (
            f"{source}/{config.resource}/{quote(str(record[key_name]), safe='')}"
        )
    if isinstance(authority, TrustedSapB1AlternateAuthorityV1):
        if not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1):
            return False
        registered = sap_b1_registered_format(authority.approved_config)
        if not (
            dict(envelope.root.payload.attributes).get("sap_b1_resource")
            == authority.approved_config.resource
            and envelope.raw_lineage.ingress_kind == registered.ingress_kind
            and envelope.producer_versions == registered.versions
        ):
            return False
        try:
            record = decode_projected_record_v1(envelope.root.payload.content)
        except SapB1Failure:
            return False
        source = sap_source_prefix(str(authority.installation.source_instance_id))
        item = f"{source}/{authority.approved_config.resource}/{quote(record['ItemCode'], safe='')}"
        return envelope.root.payload.source_item_key == item
    return (
        envelope.raw_lineage.ingress_kind == "sap_b1_poll"
        and envelope.producer_versions.normalizer_version == SAP_NORMALIZER_VERSION
    )


def adapt_sap_b1_snapshot_v1(
    envelope: NormalizedEnvelopeV1,
    *,
    authority: TrustedSapB1AuthorityV1,
    active_descriptor: SourceDescriptor,
) -> AdaptedEvidenceCommandV1 | RejectedNormalizedEnvelopeV1:
    def reject(reason: AdapterRejectionReasonV1) -> RejectedNormalizedEnvelopeV1:
        return RejectedNormalizedEnvelopeV1(outcome="rejected", reason=reason)

    authority_type = (
        TrustedSapB1ExpandedAuthorityV3
        if isinstance(authority, TrustedSapB1ExpandedAuthorityV3)
        else TrustedSapB1RealAuthorityV2
        if isinstance(authority, TrustedSapB1RealAuthorityV2)
        else TrustedSapB1AlternateAuthorityV1
        if isinstance(authority, TrustedSapB1AlternateAuthorityV1)
        else TrustedSapB1AuthorityV1
    )
    trusted = authority_type.model_validate(authority.model_dump(mode="python"), strict=True)
    installation = trusted.installation
    root = envelope.root
    if not isinstance(root, EvidenceSnapshotEnvelopeV1):
        return reject(AdapterRejectionReasonV1.UNSUPPORTED_RECORD_KIND)
    if not installation.active:
        return reject(AdapterRejectionReasonV1.INACTIVE_INSTALLATION)
    if envelope.authority_assertion.model_dump(mode="json") != installation.model_dump(
        mode="json", exclude={"active"}
    ):
        return reject(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    payload = root.payload
    if (
        active_descriptor.tenant_id != installation.tenant_id
        or active_descriptor.source_instance_id != installation.source_instance_id
        or active_descriptor.source_type != "sap_b1"
        or active_descriptor.revision_capability != payload.revision_capability
    ):
        return reject(AdapterRejectionReasonV1.SOURCE_DESCRIPTOR_MISMATCH)
    attrs = dict(payload.attributes)
    resource = attrs.get("sap_b1_resource")
    claim = payload.primary_object_claim
    source_prefix = sap_source_prefix(str(installation.source_instance_id))
    if (
        resource not in trusted.allowed_resources
        or not payload.source_item_key.startswith(f"{source_prefix}/{resource}/")
        or claim.reference_namespace != SAP_REFERENCE_NAMESPACE
        or claim.relationship != SAP_RELATIONSHIP
        or claim.reference_value != f"{source_prefix}/{resource}"
        or claim.object_kind != "other"
    ):
        return reject(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    if attrs != {"sap_b1_resource": resource}:
        return reject(AdapterRejectionReasonV1.NATIVE_SIGNAL_SEMANTICS_MISMATCH)
    if (
        payload.access_assertion.tenant_id != installation.tenant_id
        or payload.access_assertion.required_compartments != trusted.required_compartments
    ):
        return reject(AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH)
    try:
        selected_resource = cast(SapB1Resource, resource)
        if isinstance(trusted, TrustedSapB1ExpandedAuthorityV3):
            record = decode_projected_record_v3(str(resource), payload.content)
        elif isinstance(trusted, TrustedSapB1RealAuthorityV2):
            config = next(c for c in trusted.approved_configs if c.resource == selected_resource)
            record = decode_projected_record_v2(
                selected_resource, payload.content, profile_version=config.profile_version
            )
        elif isinstance(trusted, TrustedSapB1AlternateAuthorityV1):
            record = decode_projected_record_v1(payload.content)
        else:
            record = json.loads(payload.content, parse_float=Decimal)
        if not isinstance(record, dict):
            raise ValueError()
        canonical_content = sap_b1_canonical_json(record)
        if isinstance(trusted, TrustedSapB1RealAuthorityV2):
            key = record.get(native_record_key_v2(config.resource, config.profile_version))
            if isinstance(key, bool) or not isinstance(key, (str, int)) or str(key) == "":
                raise ValueError()
        else:
            key = (
                native_record_key_v3(str(resource), record)
                if isinstance(trusted, TrustedSapB1ExpandedAuthorityV3)
                else resource_record_key(str(resource), record)
            )
        item = f"{source_prefix}/{resource}/{quote(str(key), safe='')}"
        delta = root.normalized_at - datetime(1970, 1, 1, tzinfo=UTC)
        observation_order = (delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds
        valid = (
            payload.operation == "upsert_snapshot"
            and payload.kind == EvidenceKind.DOCUMENT
            and payload.revision_capability == RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
            and payload.predecessor_revision_key is None
            and payload.source_created_at is None
            and payload.source_updated_at is None
            and payload.author_locator is None
            and payload.content == canonical_content
            and payload.source_item_key == item
            and payload.source_locator == "sap-b1://" + item
            and root.raw_lineage.delivery_id is not None
            and payload.revision_key
            == root.raw_lineage.delivery_id
            + ":"
            + hashlib.sha256(payload.content.encode()).hexdigest()
            and payload.revision_order == observation_order
            and sap_b1_envelope_format_matches(envelope, trusted)
            and root.raw_lineage.raw_topic == "fyralis.v1.raw.sap_b1"
        )
    except (ValueError, TypeError, KeyError, RecursionError, DecimalException, SapB1Failure):
        valid = False
    if not valid:
        return reject(AdapterRejectionReasonV1.NATIVE_SIGNAL_SEMANTICS_MISMATCH)
    candidate = EvidenceCandidate(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        source_item_key=payload.source_item_key,
        revision_key=payload.revision_key,
        predecessor_revision_key=None,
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
    if (
        envelope.command_domain != command.basis.domain
        or envelope.command_id_assertion != command.command_id
    ):
        return reject(AdapterRejectionReasonV1.COMMAND_ASSERTION_MISMATCH)
    return AdaptedEvidenceCommandV1(
        candidate=candidate,
        candidate_digest=stable_payload_digest(candidate),
        primary_object_claim=claim,
        command_id=command.command_id,
        command_basis_digest=command.command_basis_digest,
    )
