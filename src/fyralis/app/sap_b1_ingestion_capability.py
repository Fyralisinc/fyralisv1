"""Explicit SAP binding to existing raw and canonical process capabilities."""

from collections.abc import Callable
from datetime import datetime

from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    TrustedAuthorityV1,
    native_source_descriptor,
)
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.app.sap_b1_authority import (
    ConnectionFactory,
    current_sap_b1_alternate_authority_v1,
    current_sap_b1_authority_v1,
    current_sap_b1_expanded_authority_v3,
    current_sap_b1_real_authority_v2,
    observe_sap_b1_authority_v1,
)
from fyralis.connectors import (
    SapB1AlternateConfig,
    SapB1DatabaseConfigV2,
    SapB1DiApiConfigV2,
    SapB1RealConfigV2,
    alternate_ingress,
    guard_acquisition_effects_v1,
)
from fyralis.connectors.runtime import AcquisitionInstallationV1, RawDeliveryV1
from fyralis.connectors.runtime.kafka import KafkaConfirmedPublisher, KafkaNormalizationBroker
from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
from fyralis.connectors.sap_b1.real_types_v3 import (
    SapB1DatabaseConfigV3,
    SapB1DiApiConfigV3,
    SapB1ExpandedConfigV3,
)
from fyralis.connectors.sap_b1.types import SapB1ConfigV1
from fyralis.evidence import EvidenceLedger, SourceDescriptor
from fyralis.ingestion.coordinator import IngestionCoordinator
from fyralis.ingestion.outcomes import IngestionDeliveryOutcomeV1, NormalizedDeliveryV1
from fyralis.ingestion.sap_b1 import (
    SAP_GROUNDING_POLICY,
    SAP_NORMALIZER_VERSION,
    TrustedSapB1AuthorityV1,
    sap_b1_expanded_binding_configs_v3,
    sap_b1_real_binding_configs_v2,
    sap_b1_registered_format,
    sap_b1_registered_format_v2,
    sap_b1_registered_format_v3,
)
from fyralis.ingestion.types import AuthorityAssertionV1, NormalizedEnvelopeV1


def sap_b1_raw_registration_v1(
    bindings: dict[
        tuple[str, str],
        tuple[
            SapB1ConfigV1 | SapB1AlternateConfig | SapB1RealConfigV2 | SapB1ExpandedConfigV3, ...
        ],
    ],
) -> RawNormalizerRegistrationV1:
    return RawNormalizerRegistrationV1(
        source="sap_b1",
        ingress_kinds=frozenset(
            "sap_b1_poll"
            if isinstance(config, SapB1ConfigV1)
            else sap_b1_registered_format_v3(config).ingress_kind
            if isinstance(config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
            else sap_b1_registered_format_v2(config).ingress_kind
            if isinstance(config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2))
            else alternate_ingress(config)
            for configs in bindings.values()
            for config in configs
        ),
        normalizer=SapB1RawNormalizerV1(bindings),
    )


def sap_b1_broker_for_delivery_v1(
    publisher: KafkaConfirmedPublisher, delivery: RawDeliveryV1, *, topic_partitions: int
) -> KafkaNormalizationBroker:
    if (
        delivery.stream_name != "fyralis.v1.raw.sap_b1"
        or not 1 <= topic_partitions <= 256
        or not 0 <= delivery.partition < topic_partitions
    ):
        raise ValueError("SAP raw partition scope differs")
    return KafkaNormalizationBroker(publisher, partition_key=f"{delivery.partition:064x}")


def sap_b1_evidence_registration_v1(
    connect: ConnectionFactory,
    installations: tuple[AcquisitionInstallationV1, ...],
    *,
    authority_connect: ConnectionFactory,
    clock: Callable[[], datetime],
    bindings: dict[
        tuple[str, str],
        tuple[
            SapB1ConfigV1 | SapB1AlternateConfig | SapB1RealConfigV2 | SapB1ExpandedConfigV3, ...
        ],
    ]
    | None = None,
) -> EvidenceCapabilityRegistrationV1:
    approved = {
        (str(i.tenant_id), str(i.source_instance_id), i.connector_installation_id): i
        for i in installations
    }
    if not approved or len(approved) != len(installations):
        raise ValueError("SAP requires unique approved installations")
    alternate_configs = {}
    expanded_configs: dict[tuple[str, str, str], tuple[SapB1ExpandedConfigV3, ...]] = {}
    real_configs: dict[tuple[str, str, str], tuple[SapB1RealConfigV2, ...]] = {}
    for installation in installations:
        configs = (bindings or {}).get(
            (str(installation.tenant_id), str(installation.source_instance_id)), ()
        )
        expanded = tuple(
            c for c in configs if isinstance(c, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
        )
        if expanded:
            if len(expanded) != len(configs):
                raise ValueError("SAP installation cannot mix schema versions")
            expanded = sap_b1_expanded_binding_configs_v3(expanded)
            if (
                sap_b1_registered_format_v3(expanded[0]).authority_digest
                != installation.authority_digest
                or expanded[0].credential_ref != installation.credential_reference
            ):
                raise ValueError("SAP V3 installation binding differs")
            expanded_configs[
                (
                    str(installation.tenant_id),
                    str(installation.source_instance_id),
                    installation.connector_installation_id,
                )
            ] = expanded
            continue
        real = tuple(
            c for c in configs if isinstance(c, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2))
        )
        if real:
            if len(real) != len(configs):
                raise ValueError("SAP installation cannot mix schema versions")
            real = sap_b1_real_binding_configs_v2(real)
            if (
                sap_b1_registered_format_v2(real[0]).authority_digest
                != installation.authority_digest
                or real[0].credential_ref != installation.credential_reference
            ):
                raise ValueError("SAP V2 installation binding differs")
            real_configs[
                (
                    str(installation.tenant_id),
                    str(installation.source_instance_id),
                    installation.connector_installation_id,
                )
            ] = real
            continue
        alternatives = tuple(
            c
            for c in configs
            if not isinstance(
                c,
                (
                    SapB1ConfigV1,
                    SapB1DatabaseConfigV2,
                    SapB1DiApiConfigV2,
                    SapB1DatabaseConfigV3,
                    SapB1DiApiConfigV3,
                ),
            )
        )
        if alternatives:
            if (
                len(alternatives) != len(configs)
                or len({sap_b1_registered_format(c).authority_digest for c in alternatives}) != 1
            ):
                raise ValueError("SAP installation method bindings differ")
            selected = alternatives[0]
            if (
                sap_b1_registered_format(selected).authority_digest != installation.authority_digest
                or selected.credential_ref != installation.credential_reference
            ):
                raise ValueError("SAP alternate installation binding differs")
            alternate_configs[
                (
                    str(installation.tenant_id),
                    str(installation.source_instance_id),
                    installation.connector_installation_id,
                )
            ] = selected
    accepted_versions = frozenset(
        {SAP_NORMALIZER_VERSION}
        | {
            sap_b1_registered_format(c).versions.normalizer_version
            for c in alternate_configs.values()
        }
        | {
            sap_b1_registered_format_v3(configs[0]).versions.normalizer_version
            for configs in expanded_configs.values()
        }
        | {
            sap_b1_registered_format_v2(configs[0]).versions.normalizer_version
            for configs in real_configs.values()
        }
    )
    coordinator = IngestionCoordinator(
        connect,
        EvidenceLedger(connect),
        clock=clock,
        accepted_normalizer_version=SAP_NORMALIZER_VERSION,
        accepted_normalizer_versions=accepted_versions,
        source_grounding_policy_version=SAP_GROUNDING_POLICY,
    )
    descriptors = EvidenceLedger(authority_connect)

    def load(assertion: AuthorityAssertionV1) -> TrustedSapB1AuthorityV1:
        installation = approved.get(
            (
                str(assertion.tenant_id),
                str(assertion.source_instance_id),
                assertion.connector_installation_id,
            )
        )
        if (
            installation is None
            or assertion.source_type != "sap_b1"
            or assertion.installation_generation != installation.installation_generation
        ):
            raise PermissionError("SAP delivery installation not approved")
        expanded = expanded_configs.get(
            (
                str(assertion.tenant_id),
                str(assertion.source_instance_id),
                assertion.connector_installation_id,
            )
        )
        if expanded is not None:
            return current_sap_b1_expanded_authority_v3(authority_connect, installation, expanded)
        real = real_configs.get(
            (
                str(assertion.tenant_id),
                str(assertion.source_instance_id),
                assertion.connector_installation_id,
            )
        )
        if real is not None:
            return current_sap_b1_real_authority_v2(authority_connect, installation, real)
        config = alternate_configs.get(
            (
                str(assertion.tenant_id),
                str(assertion.source_instance_id),
                assertion.connector_installation_id,
            )
        )
        if config is not None:
            return current_sap_b1_alternate_authority_v1(authority_connect, installation, config)
        return current_sap_b1_authority_v1(authority_connect, installation)

    def coordinate(
        delivery: NormalizedDeliveryV1, authority: TrustedAuthorityV1, descriptor: SourceDescriptor
    ) -> IngestionDeliveryOutcomeV1:
        if not isinstance(authority, TrustedSapB1AuthorityV1):
            raise TypeError("SAP capability requires SAP authority")
        with guard_acquisition_effects_v1(authority_connect, authority.installation):
            fresh = load(
                AuthorityAssertionV1(**authority.installation.model_dump(exclude={"active"}))
            )
            return coordinator.coordinate_sap_b1_v1(
                delivery, authority=fresh, active_descriptor=descriptor
            )

    def observe(envelope: NormalizedEnvelopeV1, authority: TrustedAuthorityV1) -> None:
        if not isinstance(authority, TrustedSapB1AuthorityV1):
            raise TypeError("SAP observer requires SAP authority")
        observe_sap_b1_authority_v1(authority_connect, envelope, authority)

    return EvidenceCapabilityRegistrationV1(
        source="sap_b1",
        accepted_normalizer_version=SAP_NORMALIZER_VERSION,
        accepted_normalizer_versions=accepted_versions,
        authority_loader=load,
        descriptor_loader=lambda a: native_source_descriptor(descriptors, a),
        coordinator=coordinate,
        authority_observer=observe,
    )
